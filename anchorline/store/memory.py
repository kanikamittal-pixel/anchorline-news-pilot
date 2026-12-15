"""In-memory Store used by tests and DRY_RUN replays. Nothing here touches the network."""
from __future__ import annotations
from datetime import datetime
from anchorline.news.models import NewsItem


class MemoryStore:
    def __init__(self):
        self.news: dict[str, NewsItem] = {}
        self.runs: list[dict] = []
        self.costs: list[dict] = []

    def has_news(self, item_id): return item_id in self.news
    def save_news(self, item): self.news[item.id] = item
    def recent_news(self, since): return [n for n in self.news.values() if n.published_at >= since]

    def last_success(self, job):
        ok = [r["end"] for r in self.runs if r["job"] == job and r["status"] == "ok"]
        return max(ok) if ok else None

    def record_run(self, job, run_key, start, end, status, errors):
        self.runs.append(dict(job=job, run_key=run_key, start=start, end=end, status=status, errors=errors))

    def add_cost(self, day, purpose, input_tokens, output_tokens, usd, priced):
        self.costs.append(dict(day=day, purpose=purpose, input_tokens=input_tokens, output_tokens=output_tokens, usd=usd, priced=priced))
