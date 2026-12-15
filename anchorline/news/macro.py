"""US macro calendar (CPI, jobs report, FOMC) scraped from official BLS / Federal Reserve pages.

Emits one market-wide NewsItem per release in [since, until]. Never invents dates: if a page can't
be parsed the adapter raises and the run records the error.
"""
from __future__ import annotations
import re
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
import httpx
from anchorline.news.models import NewsItem

ET = ZoneInfo("America/New_York")
BLS = {"CPI": "https://www.bls.gov/schedule/news_release/cpi.htm",
       "Jobs report": "https://www.bls.gov/schedule/news_release/empsit.htm"}
FOMC = "https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm"
_BLS_ROW = re.compile(r"([A-Z][a-z]{2})\.? (\d{1,2}), (\d{4}) (\d{1,2}:\d{2} [AP]M)")
_MONTHS = {m: i for i, m in enumerate("Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(), 1)}
_FM_MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September",
              "October", "November", "December"]


def _text(h: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", h))


def parse_bls(html: str, name: str, url: str) -> list[NewsItem]:
    out = []
    for mon, d, y, t in _BLS_ROW.findall(_text(html)):
        dt = datetime.strptime(f"{y}-{_MONTHS[mon]:02d}-{int(d):02d} {t}", "%Y-%m-%d %I:%M %p").replace(tzinfo=ET)
        out.append(NewsItem(url=f"{url}#{dt.date()}", title=f"{name} release", source="macro",
                            summary=f"BLS scheduled release: {name}", published_at=dt.astimezone(timezone.utc),
                            market_wide=True))
    return out


def parse_fomc(html: str, year: int) -> list[NewsItem]:
    """Decision day = last day of each 'Month D-D' meeting listed under the '<year> FOMC Meetings' heading."""
    t = _text(html)
    i = t.find(f"{year} FOMC Meetings")
    if i < 0:
        return []
    j = t.find(f"{year - 1} FOMC Meetings", i)
    block = t[i: j if j > 0 else None]
    out = []
    for mon, d1, d2 in re.findall(r"(" + "|".join(_FM_MONTHS) + r") (\d{1,2})-(\d{1,2})", block):
        dt = datetime(year, _FM_MONTHS.index(mon) + 1, int(d2), 14, 0, tzinfo=ET)   # statement ~2pm ET
        out.append(NewsItem(url=f"{FOMC}#{dt.date()}", title="FOMC rate decision", source="macro",
                            summary="Federal Reserve FOMC statement", published_at=dt.astimezone(timezone.utc),
                            market_wide=True))
    return out


def fetch(http: httpx.Client, ua: str, since: datetime, until: datetime) -> list[NewsItem]:
    items = []
    for name, url in BLS.items():
        r = http.get(url, headers={"User-Agent": ua}); r.raise_for_status()
        items += parse_bls(r.text, name, url)
    r = http.get(FOMC, headers={"User-Agent": ua}); r.raise_for_status()
    for y in {since.year, until.year}:
        items += parse_fomc(r.text, y)
    return [i for i in items if since <= i.published_at <= until]
