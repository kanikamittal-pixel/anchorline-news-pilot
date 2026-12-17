"""Trading-date logic in US/Eastern. Holidays come from an injected calendar (Alpaca /v2/calendar)."""
from __future__ import annotations
from datetime import date, datetime
from zoneinfo import ZoneInfo

ET = ZoneInfo("America/New_York")
FINAL_DAY = date(2026, 12, 18)
MAX_HOLD_TRADING_DAYS = 3


def et_today(now: datetime | None = None) -> date:
    return (now or datetime.now(ET)).astimezone(ET).date()


def trading_days_held(entry: date, today: date, calendar: list[date]) -> int:
    """Number of trading sessions elapsed after the entry session, up to and including today."""
    return sum(1 for d in calendar if entry < d <= today)


def exit_due(entry: date, today: date, calendar: list[date], final_day: date = FINAL_DAY) -> str | None:
    """Entry session counts as day 1, so the 3rd session (2 sessions after entry) is the last allowed.
    Return the reason a position must be closed in today's pre-close run, else None."""
    if today == final_day:
        return "final_day_flatten"
    if trading_days_held(entry, today, calendar) >= MAX_HOLD_TRADING_DAYS - 1:
        return "day3_exit"
    return None
