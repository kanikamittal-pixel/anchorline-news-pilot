"""Run context: everything a job needs, built once. Dry-run swaps in a MemoryStore and blocks orders/emails."""
from __future__ import annotations
import os
from dataclasses import dataclass, fields
from datetime import date, datetime, timezone
from anchorline.broker.alpaca import Alpaca
from anchorline.clock import et_today
from anchorline.config import Settings
from anchorline.risk.gate import RuleParams


@dataclass
class Ctx:
    settings: Settings
    alpaca: Alpaca
    store: object
    llm: object
    gmail: object | None
    rules: RuleParams
    dry_run: bool
    now: datetime
    today: date
    calendar: list[date]


def rules_from_store(store) -> RuleParams:
    v, params = store.latest_rules()
    known = {f.name for f in fields(RuleParams)} - {"version"}
    return RuleParams(version=v, **{k: (tuple(x) if isinstance(x, list) else x) for k, x in params.items() if k in known})


def build(dry_run: bool = False) -> Ctx:
    from anchorline.email.gmail import Gmail
    from anchorline.llm.factory import make_llm
    from anchorline.store.memory import MemoryStore
    from anchorline.store.supabase import SupabaseStore
    s = Settings.from_env()
    store = MemoryStore() if dry_run else SupabaseStore(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_KEY"])
    now = datetime.now(timezone.utc)

    def on_usage(u):
        store.add_cost(u.at.date().isoformat(), u.purpose, u.input_tokens, u.output_tokens, u.usd, u.priced)

    gm = None
    if os.environ.get("GMAIL_REFRESH_TOKEN"):
        gm = Gmail(os.environ["GOOGLE_CLIENT_ID"], os.environ["GOOGLE_CLIENT_SECRET"], os.environ["GMAIL_REFRESH_TOKEN"])
    alp = Alpaca(s)
    today = et_today(now)
    cal = [date.fromisoformat(d) for d in alp.calendar((today.replace(day=1)).isoformat(), "2027-01-31")]
    return Ctx(s, alp, store, make_llm(on_usage), gm, rules_from_store(store), dry_run, now, today, cal)
