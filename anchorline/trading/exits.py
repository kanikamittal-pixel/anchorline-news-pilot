"""Exits: stop-loss (-4%), day-3 exit, final-day flatten. Sells use client_order_id = trade_id-x (idempotent)."""
from __future__ import annotations
from datetime import date
from anchorline.clock import exit_due
from anchorline.risk.gate import stop_hit


def run_exits(ctx, check_time_exits: bool) -> list[dict]:
    out = []
    for t in ctx.store.trades_by_status("open"):
        try:
            last = ctx.alpaca.last_price(t["ticker"])
        except Exception:  # noqa: BLE001
            continue
        reason = "flatten_instruction" if ctx.rules.flatten_now else ("stop_loss" if stop_hit(float(t["entry_price"]), last, ctx.rules) else None)
        if not reason and check_time_exits:
            reason = exit_due(date.fromisoformat(t["entry_date"]), ctx.today, ctx.calendar)
        if not reason:
            continue
        out.append({"ticker": t["ticker"], "reason": reason})
        if ctx.dry_run:
            continue
        ctx.alpaca.cancel_symbol_orders(t["ticker"])          # free the shares held by the broker-side stop
        ctx.alpaca.submit(symbol=t["ticker"], qty=int(t["qty"]), side="sell", trade_id=t["trade_id"] + "-x")
        ctx.store.update_trade(t["trade_id"], {"status": "closing", "exit_reason": reason})
    return out


def clear_flatten_when_done(ctx) -> bool:
    """Close-all is a one-shot instruction: once nothing is left to sell, clear the flag (buying stays paused until a resume email)."""
    if not ctx.rules.flatten_now or ctx.dry_run or ctx.store.trades_by_status("open", "submitted", "closing"):
        return False
    v, params = ctx.store.latest_rules()
    ctx.store.add_rules(v + 1, {**params, "flatten_now": False}, "system: close-all completed (buying stays paused until resumed)", "system")
    return True
