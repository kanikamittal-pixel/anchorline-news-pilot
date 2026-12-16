"""In-memory Store used by tests and DRY_RUN replays. Nothing here touches the network."""
from __future__ import annotations
from dataclasses import asdict
from datetime import datetime, timezone
from anchorline.news.models import NewsItem
from anchorline.risk.gate import RuleParams


class MemoryStore:
    def __init__(self):
        self.news: dict[str, NewsItem] = {}
        self.runs: list[dict] = []
        self.costs: list[dict] = []
        self.trades: dict[str, dict] = {}
        self.events: list[dict] = []
        self.emails: list[dict] = []
        self.trust: list[dict] = []
        self.kv: dict = {}
        self.equity: dict[str, dict] = {}
        self.rules = [{"version": 1, "params": {k: v for k, v in asdict(RuleParams(version=1)).items() if k != "version"},
                       "note": "seed", "source": "seed", "applied_from": datetime.now(timezone.utc).isoformat()}]

    def has_news(self, item_id): return item_id in self.news
    def save_news(self, item): self.news[item.id] = item
    def recent_news(self, since): return [n for n in self.news.values() if n.published_at >= since]

    def last_success(self, job):
        ok = [r["end"] for r in self.runs if r["job"] == job and r["status"] == "ok"]
        return max(ok) if ok else None

    def run_done(self, job, run_key): return any(r["job"] == job and r["run_key"] == run_key and r["status"] == "ok" for r in self.runs)

    def record_run(self, job, run_key, start, end, status, errors):
        self.runs = [r for r in self.runs if not (r["job"] == job and r["run_key"] == run_key)]
        self.runs.append(dict(job=job, run_key=run_key, start=start, end=end, status=status, errors=errors))

    def add_cost(self, day, purpose, input_tokens, output_tokens, usd, priced):
        self.costs.append(dict(day=day, purpose=purpose, input_tokens=input_tokens, output_tokens=output_tokens, llm_usd=usd, priced=priced))

    def latest_rules(self): r = self.rules[-1]; return r["version"], r["params"]
    def add_rules(self, version, params, note, source):
        self.rules.append({"version": version, "params": params, "note": note, "source": source, "applied_from": datetime.now(timezone.utc).isoformat()})

    def get_trade(self, trade_id): return self.trades.get(trade_id)
    def create_trade(self, t): self.trades.setdefault(t["trade_id"], dict(t))
    def update_trade(self, trade_id, fields): self.trades[trade_id].update(fields)
    def trades_by_status(self, *st): return [t for t in self.trades.values() if t["status"] in st]
    def all_trades(self): return list(self.trades.values())

    def upsert_equity(self, day, nav, spy_nav, halted): self.equity[day] = {"day": day, "nav": nav, "spy_nav": spy_nav, "halted": halted}
    def latest_equity(self): return self.equity[max(self.equity)] if self.equity else None

    def add_event(self, e): self.events.append({**e, "created_at": datetime.now(timezone.utc).isoformat()})
    def add_email(self, e):
        if e.get("gmail_id") and any(x.get("gmail_id") == e["gmail_id"] for x in self.emails):
            return
        self.emails.append({**e, "created_at": datetime.now(timezone.utc).isoformat()})
    def email_seen(self, gmail_id): return any(x.get("gmail_id") == gmail_id for x in self.emails)

    def latest_trust(self, source):
        rows = [t for t in self.trust if t["source"] == source]
        if not rows: return None
        r = max(rows, key=lambda t: t["version"]); return r["alpha"], r["beta"], r["version"]
    def add_trust(self, source, alpha, beta, trust, version, trade_id):
        self.trust.append(dict(source=source, alpha=alpha, beta=beta, trust=trust, version=version, trade_id=trade_id))

    def kv_get(self, key): return self.kv.get(key)
    def kv_set(self, key, value): self.kv[key] = value

    def day_costs(self, day):
        rows = [c for c in self.costs if c["day"] == day]
        return sum(c["llm_usd"] for c in rows), sum(c["input_tokens"] + c["output_tokens"] for c in rows)
    def total_costs(self): return sum(c["llm_usd"] for c in self.costs)
    def events_since(self, ts): return [e for e in self.events if e["created_at"] >= ts.isoformat()]
    def emails_since(self, ts): return [e for e in self.emails if e["created_at"] >= ts.isoformat()]
    def rules_since(self, ts): return [r for r in self.rules if r["applied_from"] >= ts.isoformat()]
