"""Entries: scored events -> risk gate -> thesis -> trade row (BEFORE the order) -> idempotent order."""
from __future__ import annotations
import hashlib
from datetime import date
from anchorline.clock import FINAL_DAY
from anchorline.llm.thesis import write_thesis
from datetime import datetime, timedelta, timezone
from anchorline.risk.gate import Account, Proposal, check_buy, check_market, check_portfolio
from anchorline.trading import verify


def trade_id_for(item_id: str, ticker: str) -> str:
    return "T" + hashlib.sha1(f"{item_id}:{ticker}".encode()).hexdigest()[:11]


def _event_row(se, decision: str, reason: str | None) -> dict:
    s = se.score
    return {"news_id": se.item_id, "ticker": s.ticker, "event_type": s.event_type, "direction": s.direction,
            "materiality": s.materiality, "novelty": s.novelty, "horizon_days": s.horizon_days, "why": s.why,
            "source_trust": se.source_trust, "conviction": se.conviction, "decision": decision, "block_reason": reason}


def market_snapshot(alp, ticker: str, price: float) -> dict:
    """Asset flags + 20-day average dollar volume + prior close, all from the broker's data (never the LLM)."""
    a = alp.asset(ticker) or {}
    end = datetime.now(timezone.utc); start = end - timedelta(days=45)
    bars = alp.daily_bars(ticker, start.strftime("%Y-%m-%dT00:00:00Z"), end.strftime("%Y-%m-%dT00:00:00Z"))
    last20 = bars[-20:]
    adv = sum(b["c"] * b["v"] for b in last20) / len(last20) if last20 else 0.0
    return {"tradable": bool(a.get("tradable")), "exchange": a.get("exchange", ""), "name": a.get("name", ""),
            "price": price, "prev_close": bars[-1]["c"] if bars else 0.0, "avg_dollar_volume": adv}


def run_entries(ctx, scored: list, titles: dict[str, str], summaries: dict[str, str] | None = None, fetch=verify.fetch_article) -> list[dict]:
    """Returns per-event outcomes: {ticker, decision, reason}."""
    out = []
    acct_raw = ctx.alpaca.account()
    equity, cash = float(acct_raw["equity"]), float(acct_raw["cash"])
    positions = {p["symbol"]: float(p["market_value"]) for p in ctx.alpaca.positions()}
    spy = ctx.alpaca.last_price("SPY")
    summaries = summaries or {}
    all_t = ctx.store.all_trades()
    live = [t for t in all_t if t["status"] in ("submitted", "open", "closing")]
    n_open = len(live)
    trades_today = sum(1 for t in all_t if t.get("entry_date") == ctx.today.isoformat() and t["status"] != "cancelled")
    recent = {t["ticker"] for t in all_t if t["status"] != "cancelled" and (t.get("entry_date") or "") >= (ctx.today - timedelta(days=1)).isoformat()}
    day_start = ctx.store.kv_get(f"day_start:{ctx.today.isoformat()}") or {"equity": equity}
    day_pnl = equity / float(day_start["equity"]) - 1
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
            reason = check_portfolio(n_open, trades_today, day_pnl, ctx.rules)
        if not reason and s.sector and any(b in s.sector or s.sector in b for b in ctx.rules.blocked_sectors):
            reason = "sector_blocked_by_instruction"
        if not reason and s.ticker in recent:
            reason = "repeat_story"
        if not reason:
            try:
                px = ctx.alpaca.last_price(s.ticker)
                mkt = market_snapshot(ctx.alpaca, s.ticker, px)
                reason = check_market(mkt, ctx.rules)
            except Exception:  # noqa: BLE001
                reason = "no_price"
        if not reason:
            reason = verify.verify_event(ticker=s.ticker, company=mkt.get("name", ""), title=titles.get(se.item_id, ""),
                                         summary=summaries.get(se.item_id, ""), quote=s.quote, url=se.news_url, fetch=fetch)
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
            ctx.alpaca.submit(symbol=s.ticker, qty=d.qty, side="buy", trade_id=tid,
                              stop_price=round(px * (1 - ctx.rules.stop_loss_pct), 2))     # broker-side stop (OTO leg)
            ctx.store.update_trade(tid, {"status": "submitted"})
            ctx.store.add_event(_event_row(se, "traded", None))
            n_open += 1; trades_today += 1; recent.add(s.ticker)
            cash -= d.notional; positions[s.ticker] = positions.get(s.ticker, 0.0) + d.notional   # reserve for next gate check
            out.append({"ticker": s.ticker, "decision": "bought", "qty": d.qty, "conviction": se.conviction})
        except Exception as ex:  # noqa: BLE001
            ctx.store.update_trade(tid, {"status": "cancelled", "exit_reason": f"order_error: {str(ex)[:120]}"})
            ctx.store.add_event(_event_row(se, "blocked", "order_rejected"))
            out.append({"ticker": s.ticker, "decision": "blocked", "reason": "order_rejected"})
    return out
