"""Cross-source dedupe: canonical URL first, then fuzzy title match within a time window."""
from __future__ import annotations
import re
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode

_TRACKING = re.compile(r"^(utm_|fbclid|gclid|mc_|ref$|src$)")
TITLE_JACCARD = 0.8
WINDOW_HOURS = 36
# Lower number wins when two sources carry the same story (primary filings beat wires beat aggregators).
SOURCE_PRIORITY = {"edgar": 0, "macro": 0, "globenewswire": 1, "businesswire": 1, "prnewswire": 1, "alpaca": 2}


def canonical_url(url: str) -> str:
    p = urlsplit(url.strip())
    q = [(k, v) for k, v in parse_qsl(p.query) if not _TRACKING.match(k.lower())]
    return urlunsplit((p.scheme.lower(), p.netloc.lower().removeprefix("www."),
                       p.path.rstrip("/"), urlencode(sorted(q)), ""))


def title_tokens(title: str) -> frozenset[str]:
    return frozenset(t for t in re.sub(r"[^a-z0-9 ]", " ", title.lower()).split() if len(t) > 2)


def is_duplicate(a, b) -> bool:
    """a, b: NewsItem. Same canonical URL, or near-identical title for the same company/time."""
    if canonical_url(a.url) == canonical_url(b.url):
        return True
    if abs((a.published_at - b.published_at).total_seconds()) > WINDOW_HOURS * 3600:
        return False
    if a.tickers and b.tickers and not set(a.tickers) & set(b.tickers):
        return False
    ta, tb = title_tokens(a.title), title_tokens(b.title)
    if len(ta) < 4 or len(tb) < 4:
        return False
    return len(ta & tb) / len(ta | tb) >= TITLE_JACCARD
