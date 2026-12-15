"""SEC EDGAR current-filings Atom feeds (8-K, 6-K) -> NewsItems. Requires a real User-Agent."""
from __future__ import annotations
import html, re
import feedparser
import httpx
from dateutil import parser as dtp
from anchorline.news.models import NewsItem

FEED = "https://www.sec.gov/cgi-bin/browse-edgar?action=getcurrent&type={form}&owner=include&count=100&output=atom"
TICKERS = "https://www.sec.gov/files/company_tickers.json"
_CIK = re.compile(r"\((\d{10})\)")


def load_cik_map(http: httpx.Client, ua: str) -> dict[int, str]:
    r = http.get(TICKERS, headers={"User-Agent": ua}); r.raise_for_status()
    return {int(v["cik_str"]): v["ticker"] for v in r.json().values()}


def _clean(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html.unescape(s))).strip()


def parse_feed(xml: bytes, form: str, cik_map: dict[int, str]) -> list[NewsItem]:
    out = []
    for e in feedparser.parse(xml).entries:
        m = _CIK.search(e.get("title", ""))
        cik = int(m.group(1)) if m else None
        t = cik_map.get(cik)
        link = e.get("link")
        if not link:
            continue
        out.append(NewsItem(
            url=link, title=e["title"], summary=_clean(e.get("summary", "")), source="edgar",
            published_at=dtp.parse(e["updated"]).astimezone(__import__("datetime").timezone.utc),
            tickers=[t] if t else [], raw={"form": form, "cik": cik, "id": e.get("id")}))
    return out


def fetch(http: httpx.Client, ua: str, forms=("8-K", "6-K")) -> list[NewsItem]:
    if not ua or "@" not in ua:
        raise ValueError("SEC_USER_AGENT must include a contact email, e.g. 'Org name you@example.com'")
    cik_map = load_cik_map(http, ua)
    items = []
    for f in forms:
        r = http.get(FEED.format(form=f), headers={"User-Agent": ua}); r.raise_for_status()
        items += parse_feed(r.content, f, cik_map)
    return items
