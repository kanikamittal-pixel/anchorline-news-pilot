"""Wire RSS feeds (GlobeNewswire, Business Wire, PR Newswire) -> NewsItems. Feed URLs are configurable."""
from __future__ import annotations
import re
from datetime import timezone
import feedparser
import httpx
from dateutil import parser as dtp
from anchorline.news.models import NewsItem

FEEDS = {
    "prnewswire": "https://www.prnewswire.com/rss/news-releases-list.rss",
    "businesswire": "https://feed.businesswire.com/rss/home/?rss=G1QFDERJXkJeGVtRVA==",
    "globenewswire": "https://www.globenewswire.com/RssFeed/orgclass/1/feedTitle/GlobeNewswire%20-%20News%20about%20Public%20Companies",
}
BROWSER_UA = "Mozilla/5.0 (compatible; AnchorlineNewsPilot/0.1)"
# Only US-listed tickers are tradeable on Alpaca; ignore TSX/LSE/OTC tags.
_TICKER = re.compile(r"\((?:NASDAQ|NYSE(?: American| Arca)?|AMEX|Nasdaq)\s*[:\-]\s*([A-Z]{1,5}(?:\.[A-Z])?)\)")


def extract_tickers(text: str) -> list[str]:
    return list(dict.fromkeys(_TICKER.findall(text)))[:3]


def parse(xml: bytes, source: str) -> list[NewsItem]:
    out = []
    for e in feedparser.parse(xml).entries:
        link, ts = e.get("link"), e.get("published") or e.get("updated")
        if not link or not ts:
            continue
        text = f"{e.get('title','')} {e.get('summary','')}"
        out.append(NewsItem(url=link, title=e.get("title", ""), summary=re.sub(r"<[^>]+>", " ", e.get("summary", ""))[:1500],
                            source=source, published_at=dtp.parse(ts, tzinfos={"UT": 0, "GMT": 0}).astimezone(timezone.utc),
                            tickers=extract_tickers(text)))
    return out


def fetch(http: httpx.Client, feeds: dict[str, str] | None = None) -> tuple[list[NewsItem], dict[str, str]]:
    """Returns (items, errors). One blocked feed (e.g. a 403) must not stop the others."""
    items, errors = [], {}
    for src, url in (feeds or FEEDS).items():
        try:
            r = http.get(url, headers={"User-Agent": BROWSER_UA}); r.raise_for_status()
            items += parse(r.content, src)
        except Exception as ex:  # noqa: BLE001 - recorded in runs.errors
            errors[src] = f"{type(ex).__name__}: {ex}"
    return items, errors
