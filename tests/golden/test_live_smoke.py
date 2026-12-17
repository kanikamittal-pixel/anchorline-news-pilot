"""Live smoke tests against the deployed system. Run with: LIVE=1 pytest -m live (read-only: no orders, no emails)."""
import os
import httpx
import pytest

pytestmark = [pytest.mark.live, pytest.mark.skipif(os.environ.get("LIVE") != "1", reason="set LIVE=1")]
BASE = "https://anchorline-dashboard-ebon.vercel.app"


def _tok(name):
    return os.environ.get(name, "")


def test_L_DASH_01_home_opens_with_full_detail_and_view_switcher():
    r = httpx.get(BASE + "/", timeout=30)
    assert r.status_code == 200 and "View as" in r.text and "Operator" in r.text and "Equity vs SPY" in r.text


def test_L_DASH_02_wrong_or_cross_tokens_are_404():
    for path in ("/k/wrong", "/f/wrong", "/a/wrong", "/k/", "/k/" + "0" * 32):
        assert httpx.get(BASE + path, timeout=30, follow_redirects=True).status_code == 404, path


def test_L_DASH_03_each_view_link_on_the_home_page_loads_and_family_view_is_scoped():
    import re
    html = httpx.get(BASE + "/", timeout=30).text
    links = set(re.findall(r'href="(/[kfa]/[0-9a-f]{32})"', html)); assert len(links) == 3
    pages = {l[:2]: httpx.get(BASE + l, timeout=30) for l in links}
    assert all(p.status_code == 200 for p in pages.values())
    assert "Family 07" in pages["/f"].text and "Family 03" not in pages["/f"].text
    assert "All trades" not in pages["/f"].text and "Source trust" not in pages["/f"].text and "Rule changes" not in pages["/f"].text      # no firm-wide detail in the family view


def test_L_DASH_04_security_headers_noindex():
    r = httpx.get(BASE + "/", timeout=30)
    assert "noindex" in (r.headers.get("x-robots-tag", "") + r.text).lower()


def test_L_BROKER_01_paper_account_is_locked_down():
    from anchorline.broker.alpaca import Alpaca
    from anchorline.config import Settings
    acc = Alpaca(Settings.from_env()).account()
    assert acc["status"] == "ACTIVE" and str(acc["multiplier"]) == "1" and acc["shorting_enabled"] is False


def test_L_DB_01_anon_key_cannot_read_trades():
    url, anon = os.environ["SUPABASE_URL"], os.environ["SUPABASE_PUBLISHABLE_KEY"]
    assert httpx.get(f"{url}/rest/v1/trades?select=*", headers={"apikey": anon}, timeout=30).status_code in (401, 403)


def test_L_DB_02_invariants_hold_on_live_data():
    from anchorline.store.supabase import SupabaseStore
    s = SupabaseStore(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_KEY"])
    for t in s.all_trades():
        assert t["news_url"] and t["news_ts"] and t["source"] and t["rule_version"]            # no link, no trade
    from anchorline.broker.alpaca import Alpaca
    from anchorline.config import Settings
    a = Alpaca(Settings.from_env()); eq = float(a.account()["equity"])
    for p in a.positions():
        assert float(p["market_value"]) <= eq * 0.10, p["symbol"]                              # 10% cap on the live book
        assert float(p["qty"]) > 0                                                              # long only
