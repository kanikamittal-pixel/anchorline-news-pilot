"""Ingest: run every source (failures isolated), dedupe across sources, persist raw items with URLs.

Every item is stored (even duplicates, flagged with dup_of) so nothing is lost; only non-duplicates
are returned for scoring. Re-running over the same window inserts nothing new.
"""
from __future__ import annotations
from datetime import datetime, timedelta, timezone
from typing import Callable
from anchorline.news.dedupe import SOURCE_PRIORITY, canonical_url, is_duplicate
from anchorline.news.models import NewsItem

Fetcher = Callable[[datetime, datetime], "list[NewsItem] | tuple[list[NewsItem], dict]"]


def ingest(store, fetchers: dict[str, Fetcher], since: datetime, until: datetime | None = None) -> dict:
    until = until or datetime.now(timezone.utc)
    errors: dict[str, str] = {}
    fetched: list[NewsItem] = []
    for name, fn in fetchers.items():
        try:
            res = fn(since, until)
            if isinstance(res, tuple):
                res, errs = res; errors.update(errs)
            fetched += [i for i in res if since <= i.published_at <= until]
        except Exception as ex:  # noqa: BLE001
            errors[name] = f"{type(ex).__name__}: {ex}"

    pool = store.recent_news(since - timedelta(hours=48))
    new_unique, dups, seen_ids = [], 0, set()
    # Index the pool so each new item is only compared with items that could be duplicates (same URL, or sharing a ticker).
    by_url: dict[str, NewsItem] = {}
    by_ticker: dict[str, list[NewsItem]] = {}
    untagged: list[NewsItem] = []

    def index(p: NewsItem):
        if p.dup_of is not None:
            return
        by_url.setdefault(canonical_url(p.url), p)
        for t in p.tickers:
            by_ticker.setdefault(t, []).append(p)
        if not p.tickers:
            untagged.append(p)

    def candidates(it: NewsItem):
        if not it.tickers:
            return [x for xs in by_ticker.values() for x in xs] + untagged
        seen, out = set(), []
        for t in it.tickers:
            for x in by_ticker.get(t, []):
                if id(x) not in seen:
                    seen.add(id(x)); out.append(x)
        return out + untagged

    for p in pool:
        index(p)
    # Primary sources first so a filing is kept over a wire copy of the same story.
    for it in sorted(fetched, key=lambda i: (SOURCE_PRIORITY.get(i.source, 9), i.published_at)):
        if it.id in seen_ids or store.has_news(it.id):
            continue
        seen_ids.add(it.id)
        match = by_url.get(canonical_url(it.url)) or next((p for p in candidates(it) if is_duplicate(it, p)), None)
        if match:
            it.dup_of = match.id; dups += 1
        else:
            new_unique.append(it); index(it)
        store.save_news(it)
    return {"fetched": len(fetched), "new_unique": new_unique, "duplicates": dups, "errors": errors}
