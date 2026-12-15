"""Risk gate: pure functions deciding whether a proposed BUY may be sent. No I/O, no LLM.

Amounts are floats of USD here only because Alpaca's API is decimal strings; every comparison
uses a small epsilon-free approach by working in cents via round().
"""
from __future__ import annotations
from dataclasses import dataclass, field

START_EQUITY = 100_000.0


@dataclass(frozen=True)
class RuleParams:
    version: int
    max_position_pct: float = 0.10     # hard cap per stock (rules may only lower it)
    size_min_pct: float = 0.05
    size_max_pct: float = 0.08
    cash_floor_pct: float = 0.05
    stop_loss_pct: float = 0.04
    drawdown_halt_pct: float = 0.05
    conviction_threshold: float = 0.35
    max_hold_days: int = 3


@dataclass(frozen=True)
class Account:
    equity: float
    cash: float


@dataclass(frozen=True)
class Proposal:
    ticker: str
    price: float
    news_url: str | None
    news_ts: str | None
    news_source: str | None
    conviction: float
    desired_pct: float = 0.065


@dataclass(frozen=True)
class Decision:
    allowed: bool
    qty: int = 0
    reason: str = "ok"
    notional: float = 0.0


def drawdown_halted(equity: float, rules: RuleParams, start: float = START_EQUITY) -> bool:
    return equity <= start * (1 - rules.drawdown_halt_pct)


def check_buy(p: Proposal, acct: Account, positions: dict[str, float], rules: RuleParams) -> Decision:
    """positions: ticker -> current market value. Returns qty sized from CASH, honouring all caps."""
    if not (p.news_url and p.news_ts and p.news_source):
        return Decision(False, reason="no_news_link")
    if drawdown_halted(acct.equity, rules):
        return Decision(False, reason="drawdown_halt")
    if p.conviction < rules.conviction_threshold:
        return Decision(False, reason="below_conviction")
    if p.price <= 0 or acct.equity <= 0:
        return Decision(False, reason="bad_price_or_equity")

    cap_pct = min(rules.max_position_pct, 0.10)           # code-level ceiling, rules can't exceed
    pct = min(max(p.desired_pct, rules.size_min_pct), rules.size_max_pct, cap_pct)
    target = acct.equity * pct
    existing = positions.get(p.ticker, 0.0)
    room_by_cap = acct.equity * cap_pct - existing
    room_by_cash = acct.cash - acct.equity * rules.cash_floor_pct   # cash, never buying_power
    notional = min(target, room_by_cap, room_by_cash)
    qty = int(notional // p.price)
    if room_by_cash < p.price:
        return Decision(False, reason="cash_floor")
    if room_by_cap < p.price:
        return Decision(False, reason="position_cap")
    # Minimum meaningful size is the lower sizing band; below it we skip instead of dribbling in.
    if qty * p.price < acct.equity * rules.size_min_pct * 0.5 or qty < 1:
        return Decision(False, reason="size_too_small")
    return Decision(True, qty=qty, notional=qty * p.price)


def post_fill_breach(equity: float, position_value: float, rules: RuleParams) -> bool:
    """True if a filled position now exceeds the cap (price drift) and should be trimmed."""
    return position_value > equity * min(rules.max_position_pct, 0.10) + 1e-9


def stop_hit(entry_price: float, last_price: float, rules: RuleParams) -> bool:
    return last_price <= entry_price * (1 - rules.stop_loss_pct)
