from datetime import datetime, timedelta, timezone
from pathlib import Path
from anchorline.news import edgar, rss, macro, alpaca_news
from anchorline.news.dedupe import canonical_url, is_duplicate
from anchorline.news.ingest import ingest
from anchorline.news.models import NewsItem
from anchorline.store.memory import MemoryStore

UTC = timezone.utc
T0 = datetime(2026, 12, 15, 20, 0, tzinfo=UTC)
FX = Path(__file__).parent / "fixtures"


def item(url, title, src="prnewswire", t=T0, tickers=("ACME",)):
    return NewsItem(url=url, title=title, source=src, published_at=t, tickers=list(tickers))


def test_canonical_url_strips_tracking_and_www():
    assert canonical_url("https://WWW.Site.com/a/?utm_source=x&id=1#frag") == canonical_url("https://site.com/a?id=1")


def test_edgar_parse_maps_cik_to_ticker_and_keeps_untickered():
    items = edgar.parse_feed((FX / "edgar.atom").read_bytes(), "8-K", {320193: "AAPL"})
    assert [i.tickers for i in items] == [["AAPL"], []]
    assert "Item 2.02" in items[0].summary and items[0].published_at.tzinfo is not None
    assert items[0].published_at == datetime(2026, 12, 15, 20, 5, 50, tzinfo=UTC)


def test_edgar_requires_contact_ua():
    import httpx, pytest
    with pytest.raises(ValueError):
        edgar.fetch(httpx.Client(), "no-contact")


def test_rss_ticker_extraction_us_only():
    assert rss.extract_tickers("Acme Corp. (NASDAQ: ACME) and Beta (TSX: BETA) and Gamma (NYSE: GM)") == ["ACME", "GM"]


def test_alpaca_parse():
    j = {"news": [{"id": 1, "headline": "H", "summary": "S", "url": "https://x.com/a", "created_at": "2026-12-15T14:00:00Z",
                   "source": "benzinga", "symbols": ["AAPL"]}, {"id": 2, "headline": "no url"}]}
    out = alpaca_news.parse(j)
    assert len(out) == 1 and out[0].tickers == ["AAPL"] and out[0].source == "alpaca"


def test_macro_parsers():
    html = "<td>Nov. 10, 2026 08:30 AM</td><td>Dec. 10, 2026 08:30 AM</td>"
    out = macro.parse_bls(html, "CPI", "https://bls/cpi")
    assert out[1].published_at == datetime(2026, 12, 10, 13, 30, tzinfo=UTC) and out[1].market_wide
    f = "2026 FOMC Meetings January 27-28 Statement March 17-18* x December 8-9* 2025 FOMC Meetings January 28-29"
    d = macro.parse_fomc(f, 2026)
    assert len(d) == 3 and d[-1].published_at.date().isoformat() == "2026-12-09"


def test_fuzzy_duplicate_across_sources_and_distinct_stories():
    a = item("https://pr.com/1", "Acme Corp. announces acquisition of Widget Inc. for $2 billion")
    b = item("https://alpaca.news/9", "Acme Corp announces acquisition of Widget Inc for $2 billion", "alpaca", T0 + timedelta(minutes=5))
    c = item("https://pr.com/2", "Acme Corp. announces quarterly dividend of $0.10 per share")
    d = item("https://pr.com/3", "Acme Corp. announces acquisition of Widget Inc. for $2 billion", tickers=("ZZZ",))
    assert is_duplicate(a, b) and not is_duplicate(a, c) and not is_duplicate(a, d)


def test_ingest_dedupes_isolates_failures_and_is_idempotent():
    store = MemoryStore()
    wire = item("https://pr.com/1", "Acme Corp. announces acquisition of Widget Inc. for $2 billion")
    agg = item("https://alpaca.news/9", "Acme Corp announces acquisition of Widget Inc for $2 billion", "alpaca", T0 + timedelta(minutes=3))
    def boom(s, u): raise RuntimeError("403")
    f = {"wire": lambda s, u: [wire], "alpaca": lambda s, u: [agg], "bad": boom}
    since, until = T0 - timedelta(hours=1), T0 + timedelta(hours=1)
    r = ingest(store, f, since, until)
    assert len(r["new_unique"]) == 1 and r["new_unique"][0].source == "prnewswire"
    assert r["duplicates"] == 1 and "bad" in r["errors"] and len(store.news) == 2   # dup still stored with link
    assert store.news[agg.id].dup_of == wire.id
    r2 = ingest(store, f, since, until)
    assert r2["new_unique"] == [] and len(store.news) == 2


def test_items_outside_window_dropped():
    store = MemoryStore()
    old = item("https://pr.com/old", "Old news about Acme Corp merger deal", t=T0 - timedelta(days=3))
    r = ingest(store, {"w": lambda s, u: [old]}, T0 - timedelta(hours=1), T0)
    assert r["fetched"] == 0 and not store.news
