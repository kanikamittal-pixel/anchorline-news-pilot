"""Reconcile local trade rows with Alpaca: fills -> open, sells -> closed (P&L, SPY, post-mortem, trust update),
and the post-fill 10% cap check (trim the excess if price drift pushed a position over the cap)."""
from __future__ import annotations
import math
from datetime import datetime, timezone
from anchorline.learning.trust import update_trust
from anchorline.llm.postmortem import write_postmortem
from anchorline.risk.gate import post_fill_breach

FINAL = {"filled"}
DEAD = {"canceled", "expired", "rejected", "done_for_day"}


def reconcile(ctx) -> dict:
    res = {"opened": 0, "closed": 0, "cancelled": 0, "trimmed": 0}
    for t in ctx.store.trades_by_status("submitted"):
        o = ctx.alpaca.order_by_client_id(t["trade_id"])
        if not o:
            continue
        if o["status"] in FINAL:
            ctx.store.update_trade(t["trade_id"], {"status": "open", "entry_price": float(o["filled_avg_price"]),
                                                   "entry_time": o["filled_at"], "qty": int(float(o["filled_qty"]))})
            res["opened"] += 1
        elif o["status"] in DEAD:
            fq = int(float(o.get("filled_qty") or 0))
            if fq > 0:      # partial fill then cancelled: keep what we hold
                ctx.store.update_trade(t["trade_id"], {"status": "open", "entry_price": float(o["filled_avg_price"]),
                                                       "entry_time": o["filled_at"] or o["updated_at"], "qty": fq})
                res["opened"] += 1
            else:
                ctx.store.update_trade(t["trade_id"], {"status": "cancelled", "exit_reason": f"order_{o['status']}"}); res["cancelled"] += 1
    _trim_over_cap(ctx, res)
    for t in ctx.store.trades_by_status("closing"):
        o = ctx.alpaca.order_by_client_id(t["trade_id"] + "-x")
        if o and o["status"] in FINAL:
            _close(ctx, t, float(o["filled_avg_price"]), o["filled_at"]); res["closed"] += 1
        elif o and o["status"] in DEAD:
            ctx.store.update_trade(t["trade_id"], {"status": "open"})     # sell failed; retried on the next exit run
    return res


def _trim_over_cap(ctx, res):
    acct = ctx.alpaca.account(); equity = float(acct["equity"])
    held = {p["symbol"]: p for p in ctx.alpaca.positions()}
    for t in ctx.store.trades_by_status("open"):
        p = held.get(t["ticker"])
        if not p or ctx.alpaca.order_by_client_id(t["trade_id"] + "-t"):
            continue
        mv, px = float(p["market_value"]), float(p["current_price"])
        if post_fill_breach(equity, mv, ctx.rules):
            excess = mv - equity * min(ctx.rules.max_position_pct, 0.10)
            n = min(int(t["qty"]) - 1, math.ceil(excess / px))
            if n >= 1 and not ctx.dry_run:
                ctx.alpaca.submit(symbol=t["ticker"], qty=n, side="sell", trade_id=t["trade_id"] + "-t")
                ctx.store.update_trade(t["trade_id"], {"qty": int(t["qty"]) - n}); res["trimmed"] += 1


def _close(ctx, t: dict, exit_px: float, exit_time: str):
    entry, qty = float(t["entry_price"]), int(t["qty"])
    ret = exit_px / entry - 1
    spy_now = ctx.alpaca.last_price("SPY")
    spy_ret = spy_now / float(t["spy_entry"]) - 1 if t.get("spy_entry") else 0.0
    beat = ret > spy_ret
    pm = write_postmortem(ctx.llm, {"ticker": t["ticker"], "pnl_pct": f"{ret*100:.2f}", "spy_pct": f"{spy_ret*100:.2f}",
                                    "exit_reason": t.get("exit_reason") or "exit", "beat_spy": beat,
                                    "source": t["source"], "thesis": t["reason"][:300]})
    ctx.store.update_trade(t["trade_id"], {"status": "closed", "exit_price": exit_px, "exit_time": exit_time,
                                           "pnl": round((exit_px - entry) * qty, 4), "spy_return": spy_ret, "postmortem": pm})
    update_trust(ctx.store, t["source"], beat, t["trade_id"])
