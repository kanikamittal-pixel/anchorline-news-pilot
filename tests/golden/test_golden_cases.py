"""Data-driven golden cases (tests/golden/cases.json): expected results are written down, not derived from the code."""
import json
import math
from datetime import date, datetime, timezone
from email.message import EmailMessage
from pathlib import Path
import pytest
from anchorline.clock import exit_due
from anchorline.config import LiveTradingRefused, assert_paper_only
from anchorline.email.rules_diff import validate_diff
from anchorline.email.verify import verify_sender
from anchorline.llm.scorer import conviction, parse_score
from anchorline.news.models import NewsItem
from anchorline.risk.gate import Account, Proposal, RuleParams, check_buy, check_market, check_portfolio

DATA = json.loads((Path(__file__).parent / "cases.json").read_text())
R = RuleParams(version=1)


def params(key):
    return [pytest.param(c, id=c["id"], marks=getattr(pytest.mark, c["cat"])) for c in DATA[key]]


@pytest.mark.parametrize("c", params("buy_gate"))
def test_buy_gate(c):
    p = c["p"]
    prop = Proposal("AAA", p["price"], p.get("url", "https://x/n") if "url" not in p else p["url"],
                    "2026-12-16T12:00:00+00:00" if "ts" not in p else p["ts"], "edgar" if "src" not in p else p["src"],
                    p["conv"], p.get("pct", 0.065))
    d = check_buy(prop, Account(*c["acct"]), c["pos"], R)
    assert d.allowed == c["exp"]["ok"], (c["name"], d)
    if "why" in c["exp"]:
        assert d.reason == c["exp"]["why"], (c["name"], d)
    if "qty" in c["exp"]:
        assert d.qty == c["exp"]["qty"], (c["name"], d)
    if d.allowed:                                     # invariants that must hold for EVERY allowed buy
        eq, cash = c["acct"]
        assert d.qty * p["price"] <= eq * 0.10 - c["pos"].get("AAA", 0.0) + 1e-6
        assert cash - d.qty * p["price"] >= eq * 0.05 - 1e-6


@pytest.mark.parametrize("c", params("market"))
def test_market_checks(c):
    m = c["m"]
    got = check_market({"tradable": m.get("tradable", True), "exchange": m.get("ex", "NASDAQ"), "price": m["price"],
                        "prev_close": m["prev"], "avg_dollar_volume": m["adv"]}, R)
    assert got == c["exp"], c["name"]


@pytest.mark.parametrize("c", params("portfolio"))
def test_portfolio_limits(c):
    assert check_portfolio(*c["a"], R) == c["exp"], c["name"]


@pytest.mark.parametrize("c", params("exit_due"))
def test_exit_schedule(c):
    cal = [date.fromisoformat(d) for d in c.get("cal", ["2026-12-14", "2026-12-15", "2026-12-16", "2026-12-17", "2026-12-18"])]
    kw = {"final_day": date.fromisoformat(c["final"])} if "final" in c else {}
    assert exit_due(date.fromisoformat(c["entry"]), date.fromisoformat(c["today"]), cal, **kw) == c["exp"], c["name"]


def _mail(frm, auth):
    m = EmailMessage()
    m["From"] = frm
    m["Subject"] = "rules"
    if auth:
        m["Authentication-Results"] = auth
    m.set_content("body")
    return m


@pytest.mark.parametrize("c", params("email_verify"))
def test_email_sender_verification(c):
    assert verify_sender(_mail(c["frm"], c["auth"]))[0] is c["exp"], c["name"]


@pytest.mark.parametrize("c", params("rules_diff"))
def test_rules_diff_bounds(c):
    prop = {k: (float(v) if v == "nan" else v) if isinstance(v, str) and v == "nan" else v for k, v in c["prop"].items()}
    ok, bad = validate_diff(prop, R)
    assert ok == c["ok"], c["name"]
    assert sorted(bad) == sorted(c["bad"]), c["name"]
    # Whatever is accepted must still produce rules inside the hard limits.
    from dataclasses import replace
    r2 = replace(R, **ok)
    assert r2.max_position_pct <= 0.10 and r2.stop_loss_pct <= 0.04 and r2.cash_floor_pct >= 0.05 and r2.max_hold_days <= 3


@pytest.mark.parametrize("c", params("paper_guard"))
def test_paper_only_guard(c):
    if c["ok"]:
        assert_paper_only(c["url"], c["key"])
    else:
        with pytest.raises(LiveTradingRefused):
            assert_paper_only(c["url"], c["key"])


@pytest.mark.parametrize("c", params("score_parse"))
def test_score_parsing(c):
    item = NewsItem(url="https://x/a", title="Acme", source="edgar", published_at=datetime(2026, 12, 16, tzinfo=timezone.utc), tickers=["ACME"])
    if not c["exp"]["ok"]:
        with pytest.raises(Exception):
            parse_score(c["text"], item)
        return
    s = parse_score(c["text"], item)
    assert s.direction == c["exp"]["direction"] and s.horizon_days == c["exp"]["hz"]
    assert 0 <= s.materiality <= 1 and 0 <= s.novelty <= 1 and 1 <= s.horizon_days <= 3
    if "mat" in c["exp"]:
        assert s.materiality == c["exp"]["mat"] and s.novelty == c["exp"]["nov"]
    assert conviction(s, 0.8) == round(s.materiality * s.novelty * 0.8, 6)
