"""Verification by code: the LLM cannot invent a company, a quote or a live link.

Checks: the story really names the company (feeds mis-tag tickers), the link is reachable, and the quote the
model gave appears word for word in the story text. Network failures never block silently: they return a reason.
"""
from __future__ import annotations
import re
import httpx

UA = {"User-Agent": "Mozilla/5.0 (compatible; NewsPilot/1.0)"}
SUFFIX = re.compile(r"\b(inc|incorporated|corp|corporation|co|company|ltd|limited|plc|holdings?|group|class [abc]|common stock|"
                    r"ordinary shares?|ads|the|llc|lp|n\.?v\.?|s\.?a\.?)\b\.?,?", re.I)
MIN_QUOTE = 20


def _norm(t: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[‘’“”\"'`]", "", t)).strip().lower()


def company_tokens(name: str) -> list[str]:
    core = SUFFIX.sub(" ", name or "")
    return [w for w in re.findall(r"[A-Za-z0-9&]{3,}", core)]


def mentions_company(name: str, ticker: str, text: str) -> bool:
    """True if the ticker appears as a word (e.g. 'NASDAQ: LIDR') or the company's distinctive name does."""
    if re.search(rf"(?<![A-Za-z]){re.escape(ticker)}(?![A-Za-z])", text):
        return True
    toks = company_tokens(name)
    if not toks:
        return True                                   # nothing to compare: do not block on missing data
    low = text.lower()
    lead = toks[0].lower()
    return lead in low and (len(toks) == 1 or any(t.lower() in low for t in toks[1:2]) or len(lead) >= 5)


def quote_in_text(quote: str, text: str) -> bool:
    q = _norm(quote)
    return len(q) >= MIN_QUOTE and q in _norm(text)


def fetch_article(url: str, http: httpx.Client | None = None) -> tuple[str, str]:
    """Returns (status, text). status: ok | blocked (403/429: alive but not readable) | dead | unreachable."""
    try:
        c = http or httpx.Client(timeout=12, follow_redirects=True, headers=UA)
        r = c.get(url)
    except Exception as ex:  # noqa: BLE001
        return "unreachable", str(ex)[:80]
    if r.status_code in (404, 410):
        return "dead", f"HTTP {r.status_code}"
    if r.status_code in (401, 403, 429) or r.status_code >= 500:
        return "blocked", f"HTTP {r.status_code}"
    text = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", r.text, flags=re.S | re.I)
    return "ok", re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", text))[:30000]


def verify_event(*, ticker: str, company: str, title: str, summary: str, quote: str, url: str, fetch=fetch_article) -> str | None:
    """Returns a block reason, or None if the event passes."""
    status, body = fetch(url)
    if status == "dead":
        return "link_dead"
    if status == "unreachable":
        return "link_unreachable"
    text = f"{title} {summary} {body if status == 'ok' else ''}"
    if not mentions_company(company, ticker, text):
        return "story_does_not_name_company"
    if not quote_in_text(quote, text):
        return "quote_not_in_source"
    return None
