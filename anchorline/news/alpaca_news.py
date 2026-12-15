"""Alpaca News API (data.alpaca.markets/v1beta1/news) -> NewsItems. Paginates up to max_pages."""
from __future__ import annotations
from datetime import datetime, timezone
import httpx
from dateutil import parser as dtp
from anchorline.news.models import NewsItem

URL = "https://data.alpaca.markets/v1beta1/news"


def parse(payload: dict) -> list[NewsItem]:
    out = []
    for n in payload.get("news", []):
        if not n.get("url"):
            continue
        out.append(NewsItem(
            url=n["url"], title=n.get("headline", ""), summary=n.get("summary", "") or "",
            source="alpaca", published_at=dtp.parse(n["created_at"]).astimezone(timezone.utc),
            tickers=list(n.get("symbols") or [])[:5], raw={"id": n.get("id"), "publisher": n.get("source")}))
    return out


def fetch(http: httpx.Client, key_id: str, secret: str, since: datetime, max_pages: int = 5) -> list[NewsItem]:
    h = {"APCA-API-KEY-ID": key_id, "APCA-API-SECRET-KEY": secret}
    params = {"start": since.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
              "limit": 50, "sort": "asc", "include_content": "false"}
    items = []
    for _ in range(max_pages):
        r = http.get(URL, params=params, headers=h); r.raise_for_status()
        j = r.json(); items += parse(j)
        if not j.get("next_page_token"):
            break
        params["page_token"] = j["next_page_token"]
    return items
