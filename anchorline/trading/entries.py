"""Entries: scored events -> risk gate -> thesis -> trade row (BEFORE the order) -> idempotent order."""
from __future__ import annotations
import hashlib
from datetime import date
from anchorline.clock import FINAL_DAY
from anchorline.llm.thesis import write_thesis
from anchorline.risk.gate import Account, Proposal, check_buy


def trade_id_for(item_id: str, ticker: str) -> str:
    return "T" + hashlib.sha1(f"{item_id}:{ticker}".encode()).hexdigest()[:11]


def _event_row(se, decision: str, reason: str | None) -> dict:
    s = se.score
    return {"news_id": se.item_id, "ticker": s.ticker, "event_type": s.event_type, "direction": s.direction,
            "materiality": s.materiality, "novelty": s.novelty, "horizon_days": s.horizon_days, "why": s.why,
            "source_trust": se.source_trust, "conviction": se.conviction, "decision": decision, "block_reason": reason}


def run_entries(ctx, scored: list, titles: dict[str, str]) -> list[dict]:
    """Returns per-event outcomes: {ticker, decision, reason}."""
    out = []
    acct_raw = ctx.alpaca.account()
    equity, cash = float(acct_raw["equity"]), float(acct_raw["cash"])
    positions = {p["symbol"]: float(p["market_value"]) for p in ctx.alpaca.positions()}
    spy = ctx.alpaca.last_price("SPY")
    for se in sorted(scored, key=lambda e: -e.conviction):
        s = se.score
        if s.direction != "long":
            ctx.store.add_event(_event_row(se, "skipped", "direction_skip")); continue
        tid = trade_id_for(se.item_id, s.ticker)
        if ctx.store.get_trade(tid):
            continue                                     # idempotent: already handled in an earlier run
        reason = None
        if ctx.today >= FINAL_DAY:
            reason = "final_day_no_new_buys"
        px = None
        if not reason:
            try:
                px = ctx.alpaca.last_price(s.ticker)
            except Exception:  # noqa: BLE001
                reason = "no_price"
        if not reason:
            d = check_buy(Proposal(s.ticker, px, se.news_url, se.published_at, se.source, se.conviction),
                          Account(equity, cash), positions, ctx.rules)
            reason = None if d.allowed else d.reason
        if reason:
            ctx.store.add_event(_event_row(se, "blocked", reason))
            out.append({"ticker": s.ticker, "decision": "blocked", "reason": reason, "conviction": se.conviction}); continue
        thesis = write_thesis(ctx.llm, {"ticker": s.ticker, "source": se.source, "title": titles.get(se.item_id, ""),
                                        "news_url": se.news_url, "event_type": s.event_type, "conviction": se.conviction,
                                        "why": s.why, "stop_pct": round(ctx.rules.stop_loss_pct * 100, 1),
                                        "max_days": ctx.rules.max_hold_days})
        ctx.store.create_trade({"trade_id": tid, "client_order_id": tid, "ticker": s.ticker, "news_url": se.news_url,
                                "news_ts": se.published_at, "source": se.source, "reason": thesis,
                                "rule_version": ctx.rules.version, "qty": d.qty, "status": "queued",
                                "entry_date": ctx.today.isoformat(), "spy_entry": spy, "conviction": se.conviction})
        if ctx.dry_run:
            ctx.store.add_event(_event_row(se, "dry_run_would_buy", None))
            out.append({"ticker": s.ticker, "decision": "would_buy", "qty": d.qty, "conviction": se.conviction}); continue
        try:
            ctx.alpaca.submit(symbol=s.ticker, qty=d.qty, side="buy", trade_id=tid)
            ctx.store.update_trade(tid, {"status": "submitted"})
            ctx.store.add_event(_event_row(se, "traded", None))
            cash -= d.notional; positions[s.ticker] = positions.get(s.ticker, 0.0) + d.notional   # reserve for next gate check
            out.append({"ticker": s.ticker, "decision": "bought", "qty": d.qty, "conviction": se.conviction})
        except Exception as ex:  # noqa: BLE001
            ctx.store.update_trade(tid, {"status": "cancelled", "exit_reason": f"order_error: {str(ex)[:120]}"})
            ctx.store.add_event(_event_row(se, "blocked", "order_rejected"))
            out.append({"ticker": s.ticker, "decision": "blocked", "reason": "order_rejected"})
    return out
