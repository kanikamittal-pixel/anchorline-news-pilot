"""NewsItem: the one normalized shape every source adapter returns."""
from __future__ import annotations
import hashlib
from datetime import datetime
from pydantic import BaseModel, Field
from anchorline.news.dedupe import canonical_url


class NewsItem(BaseModel):
    url: str
    title: str
    summary: str = ""
    source: str                      # edgar | alpaca | globenewswire | businesswire | prnewswire | macro
    published_at: datetime           # tz-aware UTC
    tickers: list[str] = Field(default_factory=list)
    market_wide: bool = False        # macro events: no single ticker
    raw: dict = Field(default_factory=dict)
    dup_of: str | None = None        # id of the item this duplicates (kept, never deleted)

    @property
    def id(self) -> str:
        return hashlib.sha1(canonical_url(self.url).encode()).hexdigest()[:16]
