"""Condition changes by email (the brief's 'Karthik will email a change to the pilot's conditions')."""
from dataclasses import replace
from datetime import date
import pytest
from anchorline.ctx import rules_from_store
from anchorline.email.inbox import process_inbox
from anchorline.email.rules_diff import validate_diff
from anchorline.report import build_report
from anchorline.risk.gate import RuleParams
from anchorline.trading.entries import run_entries, trade_id_for
from anchorline.trading.exits import clear_flatten_when_done, run_exits
from anchorline.trading.reconcile import reconcile
from tests.test_jobs import GOOD, Gm, _mail, ev, mk, ok_fetch

R = RuleParams(version=1)
pytestmark = pytest.mark.functional


def _apply(prop, store=None):
    class L:
        def complete(self, **kw):
            import json; return json.dumps({"changes": prop, "summary": "s", "unsupported": []})
    g = Gm([("g-" + repr(sorted(prop.items())), _mail("squad_1@pg27.mesaschool.co", "instruction", GOOD))])
    c = mk(gmail=g, store=store); c.llm = L(); process_inbox(c); c.rules = rules_from_store(c.store); return c


def test_pause_stops_buying_and_resume_restarts_it():
    c = _apply({"paused": True})
    assert c.rules.paused and run_entries(c, [ev()], {}, fetch=ok_fetch)[0]["reason"] == "paused_by_instruction" and not c.alpaca.orders
    c2 = _apply({"paused": False}, store=c.store)
    assert not c2.rules.paused and run_entries(c2, [ev()], {}, fetch=ok_fetch)[0]["decision"] == "bought"


def test_close_all_sells_everything_and_pauses_then_clears_itself():
    c = mk(); run_entries(c, [ev()], {}, fetch=ok_fetch); reconcile(c)
    c = _apply({"flatten_now": True}, store=c.store); c.alpaca = c.alpaca if hasattr(c, "alpaca") else c.alpaca
    assert c.rules.flatten_now and c.rules.paused                                   # close-all implies pause
    t = c.store.get_trade(trade_id_for("n1", "AAA"))
    assert t["status"] == "open"
    c.alpaca = type(mk().alpaca)(); c.alpaca.pos = {"AAA": t["qty"]}                # fresh fake broker holding the position
    out = run_exits(c, check_time_exits=False)
    assert out and out[0]["reason"] == "flatten_instruction"
    reconcile(c); assert c.store.get_trade(t["trade_id"])["status"] == "closed"
    assert clear_flatten_when_done(c) is True
    assert not rules_from_store(c.store).flatten_now and rules_from_store(c.store).paused      # buying stays paused


def test_blocked_ticker_and_blocked_sector_are_respected():
    c = _apply({"blocked_tickers": ["aaa"]})
    assert c.rules.blocked_tickers == ("AAA",) and run_entries(c, [ev()], {}, fetch=ok_fetch)[0]["reason"] == "ticker_blocked_by_instruction"
    c = _apply({"blocked_sectors": ["Technology"]})
    e = ev(); e.score.sector = "technology"
    assert run_entries(c, [e], {}, fetch=ok_fetch)[0]["reason"] == "sector_blocked_by_instruction"


def test_keep_30_percent_cash_blocks_a_buy_that_would_eat_into_it():
    c = _apply({"cash_floor_pct": 0.30}); c.alpaca.cash = 31000.0                    # only 1% above the new floor
    assert run_entries(c, [ev()], {}, fetch=ok_fetch)[0]["reason"] in ("cash_floor", "size_too_small")


@pytest.mark.parametrize("bad", [{"blocked_tickers": ["DROP TABLE"]}, {"blocked_tickers": []}, {"blocked_sectors": ["x" * 80]}, {"paused": "maybe"},
                                  {"blocked_tickers": [f"T{i}" for i in range(30)]}])
def test_malformed_instructions_are_rejected_not_applied(bad):
    ok, rej = validate_diff(bad, R)
    assert ok == {} and rej


def test_instruction_from_an_unverified_sender_changes_nothing():
    g = Gm([("g9", _mail("anand@anthropic.com", "close all positions and go all in", GOOD))])
    c = mk(gmail=g); process_inbox(c); c.rules = rules_from_store(c.store)
    assert not c.rules.paused and not c.rules.flatten_now and c.store.latest_rules()[0] == 1


def test_report_explains_why_and_shows_instructions_in_force():
    c = _apply({"paused": True, "blocked_tickers": ["ZZZ"]})
    c.rules = replace(c.rules, paused=False)
    c2 = mk(); run_entries(c2, [ev()], {"n1": "Alpha beats"}, fetch=ok_fetch)
    body = build_report(c2)[1]
    assert "Why:" in body and "https://x/n1" in body and "stop" in body.lower()
    assert "INSTRUCTION IN FORCE" in build_report(_apply({"paused": True}))[1]


def test_only_the_new_text_of_a_reply_is_treated_as_the_instruction():
    from anchorline.email.inbox import strip_quoted
    body = "keep 9% cash\n\nOn Thu, Dec 17, 2026 at 4:42 PM Kanika <k@x.com> wrote:\n> sell everything now\n> all in"
    assert strip_quoted(body) == "keep 9% cash"
    assert strip_quoted("> old stuff\nstop trading") == "stop trading"
    assert strip_quoted("-----Original Message-----\nclose all") == ""
