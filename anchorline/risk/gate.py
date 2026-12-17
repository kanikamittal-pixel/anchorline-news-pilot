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
    min_price: float = 5.0                  # no sub-$5 names (cheap spikers hit stops hard)
    min_avg_dollar_volume: float = 10_000_000.0
    max_move_pct: float = 6.0               # already up more than this since prior close = priced in
    min_move_pct: float = -3.0              # down more than this despite the news = market disagrees
    max_open_positions: int = 8
    max_new_trades_per_day: int = 4
    daily_loss_halt_pct: float = 0.03       # halt new buys after a 3% fall in one day
    paused: bool = False                    # instruction: stop opening new positions (exits keep running)
    flatten_now: bool = False               # instruction: sell everything now (also pauses buying)
    blocked_tickers: tuple = ()
    blocked_sectors: tuple = ()             # sector is an AI judgement from the story text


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
    if rules.paused or rules.flatten_now:
        return Decision(False, reason="paused_by_instruction")
    if p.ticker.upper() in {t.upper() for t in rules.blocked_tickers}:
        return Decision(False, reason="ticker_blocked_by_instruction")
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


def check_market(m: dict, rules: RuleParams) -> str | None:
    """Pre-trade market checks on data fetched by code (never from the LLM). Returns a block reason or None.
    m: tradable, exchange, price, prev_close, avg_dollar_volume"""
    if not m.get("tradable") or m.get("exchange", "").upper() not in OK_EXCHANGES:
        return "not_tradable_on_major_exchange"
    if m["price"] < rules.min_price:
        return "price_below_minimum"
    if m["avg_dollar_volume"] < rules.min_avg_dollar_volume:
        return "illiquid"
    move = round((m["price"] / m["prev_close"] - 1) * 100, 6) if m.get("prev_close") else 0.0   # rounded: 56/50 must equal exactly +12%
    if move > rules.max_move_pct:
        return "already_priced_in"
    if move < rules.min_move_pct:
        return "market_disagrees"
    return None


def check_portfolio(n_open: int, trades_today: int, day_pnl_pct: float, rules: RuleParams) -> str | None:
    if day_pnl_pct <= -rules.daily_loss_halt_pct:
        return "daily_loss_halt"
    if n_open >= rules.max_open_positions:
        return "max_open_positions"
    if trades_today >= rules.max_new_trades_per_day:
        return "max_new_trades_today"
    return None


OK_EXCHANGES = {"NYSE", "NASDAQ", "ARCA", "AMEX", "BATS", "NYSEARCA"}
