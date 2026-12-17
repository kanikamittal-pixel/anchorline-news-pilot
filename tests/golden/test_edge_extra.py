"""Extra edge cases: news handling, verification, time zones, thesis/post-mortem faithfulness."""
from datetime import date, datetime, timedelta, timezone
import pytest
from anchorline.clock import ET, et_today, trading_days_held
from anchorline.llm.postmortem import write_postmortem
from anchorline.llm.scorer import prefilter
from anchorline.llm.thesis import template, valid, write_thesis
from anchorline.news.dedupe import canonical_url, is_duplicate
from anchorline.news.models import NewsItem
from anchorline.trading import verify

pytestmark = pytest.mark.edge
UTC = timezone.utc
T0 = datetime(2026, 12, 16, 12, 0, tzinfo=UTC)
mk = lambda url, title, src="alpaca", t=T0, tk=("ACME",), summary="": NewsItem(url=url, title=title, summary=summary, source=src, published_at=t, tickers=list(tk))


# ---- time zones: the bug class that bit us (a run at 01:25 UTC is still 16 Dec in New York)
def test_E_TIME_01_late_utc_run_is_still_the_previous_us_trading_date():
    assert et_today(datetime(2026, 12, 17, 1, 25, tzinfo=UTC)) == date(2026, 12, 16)


def test_E_TIME_02_et_midnight_boundary():
    assert et_today(datetime(2026, 12, 17, 4, 59, tzinfo=UTC)) == date(2026, 12, 16)
    assert et_today(datetime(2026, 12, 17, 5, 0, tzinfo=UTC)) == date(2026, 12, 17)


def test_E_TIME_03_sessions_held_ignores_non_sessions():
    cal = [date(2026, 12, d) for d in (14, 15, 16)]
    assert trading_days_held(date(2026, 12, 14), date(2026, 12, 20), cal) == 2 and trading_days_held(date(2026, 12, 16), date(2026, 12, 14), cal) == 0


# ---- dedupe
def test_E_NEWS_01_tracking_params_fragments_case_and_trailing_slash_collapse():
    assert canonical_url("HTTPS://WWW.Site.com/A/b/?utm_campaign=x&b=2&a=1#top") == canonical_url("https://site.com/A/b?a=1&b=2")


def test_E_NEWS_02_same_headline_from_two_wires_is_one_story():
    a = mk("https://gnw/1", "Acme Corp announces record fourth quarter revenue and raises guidance", "globenewswire")
    b = mk("https://bw/9", "Acme Corp announces record fourth quarter revenue and raises guidance!", "businesswire", T0 + timedelta(minutes=5))
    assert is_duplicate(a, b)


def test_E_NEWS_03_same_headline_for_a_different_company_is_not_a_duplicate():
    a = mk("https://a/1", "Record fourth quarter revenue and raised guidance announced today", tk=("AAA",))
    b = mk("https://b/1", "Record fourth quarter revenue and raised guidance announced today", tk=("BBB",))
    assert not is_duplicate(a, b)


def test_E_NEWS_04_same_headline_more_than_36h_apart_is_a_new_story():
    a = mk("https://a/1", "Acme Corp announces record fourth quarter revenue and raises guidance")
    b = mk("https://b/1", "Acme Corp announces record fourth quarter revenue and raises guidance", t=T0 + timedelta(hours=40))
    assert not is_duplicate(a, b)


def test_E_NEWS_05_very_short_titles_are_never_fuzzy_matched():
    assert not is_duplicate(mk("https://a/1", "8-K Acme"), mk("https://b/1", "8-K Acme"))


@pytest.mark.parametrize("item,exp", [
    (mk("https://x/1", "t", summary="Item 9.01 Financial Statements", src="edgar"), "routine_items"),
    (mk("https://x/2", "t", summary="Item 5.07 Submission of Matters", src="edgar"), "routine_items"),
    (mk("https://x/3", "t", summary="Item 2.02 Results of Operations", src="edgar"), None),
    (mk("https://x/4", "t", summary="Items 5.02 and 7.01", src="edgar"), None),
    (mk("https://x/5", "t", tk=()), "no_ticker"),
    (NewsItem(url="https://x/6", title="CPI", source="macro", published_at=T0, market_wide=True, tickers=["SPY"]), "no_ticker"),
])
def test_E_NEWS_06_prefilter_decisions(item, exp):
    assert prefilter(item) == exp


# ---- verification by code
@pytest.mark.parametrize("name,ticker,text,exp", [
    ("AEye, Inc. Class A Common Stock", "LIDR", "AEye Signs Multi-Year Agreement with Anduril", True),
    ("AEye, Inc. Class A Common Stock", "LIDR", "Cavotec announces a new crane contract", False),
    ("Acme Corp", "ACME", "NASDAQ: ACME reports", True),
    ("Cat Financial", "CAT", "The category leader reported", False),           # ticker inside a longer word must not match
    ("", "ZZZ", "anything at all", True),                                        # nothing to compare: do not block on missing data
])
def test_E_VER_01_company_mention(name, ticker, text, exp):
    assert verify.mentions_company(name, ticker, text) is exp


@pytest.mark.parametrize("quote,text,exp", [
    ("Acme raised full-year guidance sharply", "Today Acme raised full-year guidance sharply, said the CEO.", True),
    ("Acme  raised\nfull-year guidance sharply", "Acme raised full-year guidance sharply", True),               # whitespace-insensitive
    ("“Acme raised full-year guidance sharply”", "Acme raised full-year guidance sharply", True),               # smart quotes
    ("ACME RAISED FULL-YEAR GUIDANCE SHARPLY", "Acme raised full-year guidance sharply", True),                # case-insensitive
    ("Acme will double its revenue next year for sure", "Acme raised full-year guidance sharply", False),     # invented
    ("too short", "too short", False),                                                                          # below minimum quote length
    ("", "anything", False),
])
def test_E_VER_02_quote_must_appear_verbatim(quote, text, exp):
    assert verify.quote_in_text(quote, text) is exp


def test_E_VER_03_bot_blocked_site_falls_back_to_headline_and_summary():
    r = verify.verify_event(ticker="ACME", company="Acme Corp", title="Acme Corp raises full-year guidance sharply today",
                            summary="", quote="Acme Corp raises full-year guidance sharply today", url="u", fetch=lambda u: ("blocked", "HTTP 403"))
    assert r is None


@pytest.mark.parametrize("status,exp", [("dead", "link_dead"), ("unreachable", "link_unreachable")])
def test_E_VER_04_dead_and_unreachable_links(status, exp):
    assert verify.verify_event(ticker="A", company="Acme", title="t", summary="", quote="x" * 30, url="u", fetch=lambda u: (status, "")) == exp


# ---- AI text faithfulness (numbers must come from our facts)
F = {"ticker": "ACME", "source": "edgar", "title": "Acme beats", "news_url": "https://x/1", "event_type": "earnings_beat",
     "conviction": 0.5, "why": "w", "stop_pct": 4.0, "max_days": 3}


class Say:
    def __init__(self, t): self.t = t
    def complete(self, **kw): return self.t


def test_E_AI_01_thesis_without_the_url_is_replaced_by_the_template():
    assert write_thesis(Say("Buy it. It will go up. Trust me. Exit later. Stop sometime."), F) == template(F)


def test_E_AI_02_valid_thesis_is_kept():
    good = f"Acme beat results ({F['news_url']}). Revenue growth supports a drift higher. We expect a modest move. Exit by day 3. A stop applies."
    assert valid(good, F) and write_thesis(Say(good), F) == good


def test_E_AI_03_postmortem_with_invented_numbers_falls_back():
    f = {"ticker": "ACME", "pnl_pct": "-1.50", "spy_pct": "0.20", "exit_reason": "stop_loss", "beat_spy": False, "source": "edgar", "thesis": "t"}
    assert "37%" not in write_postmortem(Say("ACME surged 37% then fell. It lagged."), f)
    class Down:
        def complete(self, **kw): raise TimeoutError("llm down")
    assert "-1.50" in write_postmortem(Down(), f)
