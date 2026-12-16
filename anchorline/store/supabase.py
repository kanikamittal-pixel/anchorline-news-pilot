"""Supabase (PostgREST) Store. Server-side only: uses the secret key. Idempotent writes via unique keys."""
from __future__ import annotations
from datetime import datetime, timezone
import httpx
from anchorline.news.models import NewsItem


class SupabaseStore:
    def __init__(self, url: str, key: str, http: httpx.Client | None = None):
        self.base = url.rstrip("/") + "/rest/v1"
        self.h = {"apikey": key, "Content-Type": "application/json"}
        self.http = http or httpx.Client(timeout=30)

    def _get(self, path: str, **params):
        r = self.http.get(f"{self.base}/{path}", headers=self.h, params=params); r.raise_for_status(); return r.json()

    def _post(self, path: str, body, prefer: str = "return=minimal", **params):
        r = self.http.post(f"{self.base}/{path}", headers={**self.h, "Prefer": prefer}, params=params, json=body)
        r.raise_for_status(); return r

    def _patch(self, path: str, body, **params):
        r = self.http.patch(f"{self.base}/{path}", headers={**self.h, "Prefer": "return=minimal"}, params=params, json=body)
        r.raise_for_status()

    # --- news ---
    def has_news(self, item_id): return bool(self._get("news_items", select="id", id=f"eq.{item_id}"))

    def save_news(self, it: NewsItem):
        self._post("news_items", {"id": it.id, "url": it.url, "title": it.title, "summary": it.summary[:2000], "source": it.source,
                   "published_at": it.published_at.isoformat(), "tickers": it.tickers, "market_wide": it.market_wide,
                   "dup_of": it.dup_of, "raw": it.raw}, "resolution=ignore-duplicates,return=minimal", on_conflict="id")

    def recent_news(self, since: datetime):
        rows = self._get("news_items", select="*", published_at=f"gte.{since.isoformat()}", limit="2000")
        return [NewsItem(url=r["url"], title=r["title"] or "", summary=r["summary"] or "", source=r["source"],
                         published_at=datetime.fromisoformat(r["published_at"]), tickers=r["tickers"] or [],
                         market_wide=r["market_wide"], dup_of=r["dup_of"]) for r in rows]

    # --- runs (idempotency key: job + run_key) ---
    def last_success(self, job):
        rows = self._get("runs", select="ended_at", job=f"eq.{job}", status="eq.ok", order="ended_at.desc", limit="1")
        return datetime.fromisoformat(rows[0]["ended_at"]) if rows else None

    def run_done(self, job: str, run_key: str) -> bool:
        return bool(self._get("runs", select="id", job=f"eq.{job}", run_key=f"eq.{run_key}", status="eq.ok"))

    def record_run(self, job, run_key, start, end, status, errors):
        self._post("runs", {"job": job, "run_key": run_key, "started_at": start.isoformat(), "ended_at": end.isoformat(),
                            "status": status, "errors": errors}, "resolution=merge-duplicates,return=minimal", on_conflict="job,run_key")

    # --- costs ---
    def add_cost(self, day, purpose, input_tokens, output_tokens, usd, priced):
        self._post("costs", {"day": day, "purpose": purpose, "input_tokens": input_tokens, "output_tokens": output_tokens,
                             "llm_usd": usd, "priced": priced})

    # --- rules ---
    def latest_rules(self) -> tuple[int, dict]:
        r = self._get("rules", select="version,params", order="version.desc", limit="1")[0]
        return r["version"], r["params"]

    def add_rules(self, version: int, params: dict, note: str, source: str):
        self._post("rules", {"version": version, "params": params, "note": note, "source": source})

    # --- trades ---
    def get_trade(self, trade_id):
        rows = self._get("trades", select="*", trade_id=f"eq.{trade_id}"); return rows[0] if rows else None

    def create_trade(self, t: dict):
        """Idempotent: a second insert of the same trade_id is ignored."""
        self._post("trades", t, "resolution=ignore-duplicates,return=minimal", on_conflict="trade_id")

    def update_trade(self, trade_id: str, fields: dict): self._patch("trades", fields, trade_id=f"eq.{trade_id}")
    def trades_by_status(self, *statuses): return self._get("trades", select="*", status=f"in.({','.join(statuses)})")

    # --- equity ---
    def upsert_equity(self, day: str, nav: float, spy_nav: float, halted: bool):
        self._post("equity_snapshots", {"day": day, "nav": nav, "spy_nav": spy_nav, "halted": halted},
                   "resolution=merge-duplicates,return=minimal", on_conflict="day")

    def latest_equity(self):
        rows = self._get("equity_snapshots", select="*", order="day.desc", limit="1"); return rows[0] if rows else None

    # --- events / emails / trust / kv ---
    def add_event(self, e: dict): self._post("events", e)
    def add_email(self, e: dict): self._post("emails", e, "resolution=ignore-duplicates,return=minimal", on_conflict="gmail_id")
    def email_seen(self, gmail_id: str) -> bool: return bool(self._get("emails", select="id", gmail_id=f"eq.{gmail_id}"))

    def latest_trust(self, source: str):
        rows = self._get("source_trust", select="alpha,beta,version", source=f"eq.{source}", order="version.desc", limit="1")
        return (rows[0]["alpha"], rows[0]["beta"], rows[0]["version"]) if rows else None

    def add_trust(self, source, alpha, beta, trust, version, trade_id):
        self._post("source_trust", {"source": source, "alpha": alpha, "beta": beta, "trust": trust, "version": version, "trade_id": trade_id})

    def kv_get(self, key):
        rows = self._get("kv", select="value", key=f"eq.{key}"); return rows[0]["value"] if rows else None

    def kv_set(self, key, value):
        self._post("kv", {"key": key, "value": value}, "resolution=merge-duplicates,return=minimal", on_conflict="key")

    # --- reporting reads ---
    def day_costs(self, day: str) -> tuple[float, int]:
        rows = self._get("costs", select="llm_usd,input_tokens,output_tokens", day=f"eq.{day}")
        return sum(float(r["llm_usd"] or 0) for r in rows), sum((r["input_tokens"] or 0) + (r["output_tokens"] or 0) for r in rows)

    def total_costs(self) -> float:
        return sum(float(r["llm_usd"] or 0) for r in self._get("costs", select="llm_usd"))

    def events_since(self, ts: datetime): return self._get("events", select="*", created_at=f"gte.{ts.isoformat()}", limit="1000")
    def emails_since(self, ts: datetime): return self._get("emails", select="*", created_at=f"gte.{ts.isoformat()}", direction="eq.in")
    def rules_since(self, ts: datetime): return self._get("rules", select="*", applied_from=f"gte.{ts.isoformat()}", order="version.asc")
    def all_trades(self): return self._get("trades", select="*", order="created_at.asc", limit="1000")
