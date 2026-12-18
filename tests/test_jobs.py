"""Integration tests for entries/exits/reconcile/inbox/report with a fake broker and MemoryStore."""
from datetime import date, datetime, timezone
from email.message import EmailMessage
from anchorline.ctx import Ctx
from anchorline.llm.scorer import EventScore, ScoredEvent
from anchorline.risk.gate import RuleParams
from anchorline.store.memory import MemoryStore
from anchorline.trading.entries import run_entries, trade_id_for
from anchorline.trading.exits import run_exits
from anchorline.trading.reconcile import reconcile
from anchorline.email.inbox import process_inbox
from anchorline.report import build_report

CAL = [date(2026, 12, d) for d in (14, 15, 16, 17, 18)]


class FakeLLM:
    def complete(self, **kw): raise RuntimeError("no llm in tests")        # forces deterministic fallbacks


class FakeAlpaca:
    def __init__(self, equity=100000.0, cash=100000.0, prices=None):
        self.eq, self.cash, self.px = equity, cash, prices or {"SPY": 500.0, "AAA": 50.0, "BBB": 20.0}
        self.orders, self.pos = {}, {}
        self.meta = {"AAA": ("Alpha Corp", 5e7), "BBB": ("Beta Inc", 5e7)}
        self.prev = {"AAA": 49.0, "BBB": 19.5}
        self.opens, self.cancelled = [], 0
    def asset(self, s): return {"tradable": True, "exchange": "NASDAQ", "name": self.meta.get(s, ("X", 0))[0]}
    def daily_bars(self, s, a, b): return [{"c": self.prev.get(s, 1.0), "v": self.meta.get(s, ("X", 0))[1] / max(self.prev.get(s, 1.0), 1e-9)}] * 20
    def open_orders(self, s): return list(self.opens)
    def cancel_symbol_orders(self, s): self.cancelled += 1; self.opens = []; return 1
    def last_sell_fill(self, s): return None
    def account(self): return {"equity": str(self.eq), "cash": str(self.cash)}
    def positions(self): return [{"symbol": s, "market_value": str(q * self.px[s]), "current_price": str(self.px[s])} for s, q in self.pos.items()]
    def last_price(self, s): return self.px[s]
    def order_by_client_id(self, c): return self.orders.get(c)
    def submit(self, *, symbol, qty, side, trade_id, tif="day", stop_price=None, order_type="market"):
        if order_type == "stop":
            self.opens.append({"side": "sell", "type": "stop", "stop": stop_price}); self.orders[trade_id] = {"status": "new"}; return {}
        if side == "buy" and stop_price: self.last_stop = stop_price
        if trade_id in self.orders: return self.orders[trade_id]
        o = {"status": "filled", "filled_avg_price": str(self.px[symbol]), "filled_qty": str(qty), "side": side,
             "filled_at": "2026-12-16T15:00:00Z", "updated_at": "2026-12-16T15:00:00Z", "symbol": symbol}
        self.orders[trade_id] = o
        self.pos[symbol] = self.pos.get(symbol, 0) + (qty if side == "buy" else -qty)
        return o


def ok_fetch(url): return "ok", "AAA beats. Alpha Corp raised full-year guidance sharply today."


def mk(today=date(2026, 12, 16), alp=None, gmail=None, store=None):
    st = store or MemoryStore()
    return Ctx(None, alp or FakeAlpaca(), st, FakeLLM(), gmail, RuleParams(version=1), False,
               datetime(2026, 12, 16, 15, tzinfo=timezone.utc), today, CAL)


def ev(item="n1", ticker="AAA", conv=0.5, source="edgar"):
    return ScoredEvent(item_id=item, news_url=f"https://x/{item}", source=source, published_at="2026-12-16T12:00:00+00:00",
                       score=EventScore(ticker=ticker, event_type="earnings_beat", direction="long", materiality=.8, novelty=.8, horizon_days=2, why="w", quote="Alpha Corp raised full-year guidance sharply today."),
                       source_trust=.8, conviction=conv)


def test_entry_links_news_sizes_from_cash_and_is_idempotent():
    c = mk(); out = run_entries(c, [ev()], {"n1": "Beat"}, fetch=ok_fetch)
    assert out[0]["decision"] == "bought"
    t = c.store.get_trade(trade_id_for("n1", "AAA"))
    assert t["news_url"] == "https://x/n1" and t["rule_version"] == 1 and t["status"] == "submitted"
    assert t["qty"] * 50 <= 100000 * 0.08 and t["qty"] * 50 >= 100000 * 0.05 * 0.99
    assert run_entries(c, [ev()], {}, fetch=ok_fetch) == []                       # re-run: no second order
    assert len(c.alpaca.orders) == 1


def test_below_conviction_and_no_buys_on_final_day():
    c = mk(); assert run_entries(c, [ev(conv=0.1)], {}, fetch=ok_fetch)[0]["reason"] == "below_conviction"
    c2 = mk(today=date(2026, 12, 18)); assert run_entries(c2, [ev()], {}, fetch=ok_fetch)[0]["reason"] == "final_day_no_new_buys"
    assert not c2.alpaca.orders


def test_cash_floor_blocks():
    c = mk(alp=FakeAlpaca(cash=5100.0)); assert run_entries(c, [ev()], {}, fetch=ok_fetch)[0]["reason"] in ("cash_floor", "size_too_small")


def _open(c):
    run_entries(c, [ev()], {"n1": "Beat"}, fetch=ok_fetch); reconcile(c)
    return c.store.get_trade(trade_id_for("n1", "AAA"))


def test_fill_opens_then_stop_loss_exit_closes_and_updates_trust():
    c = mk(); t = _open(c); assert t["status"] == "open" and t["entry_price"] == 50.0
    c.alpaca.px["AAA"] = 47.0                                        # -6% -> stop
    assert run_exits(c, False)[0]["reason"] == "stop_loss"
    r = reconcile(c); t = c.store.get_trade(t["trade_id"])
    assert r["closed"] == 1 and t["status"] == "closed" and t["pnl"] < 0 and t["postmortem"]
    a, b, v = c.store.latest_trust("edgar"); assert v == 1 and b == 3.0     # lost vs SPY: beta+1 from prior (8,2)


def test_day3_exit_and_friday_flatten():
    c = mk(today=date(2026, 12, 16)); t = _open(c)
    assert run_exits(mk_like(c, date(2026, 12, 17)), True) == []     # day 2: hold
    out = run_exits(mk_like(c, date(2026, 12, 18)), True)
    assert out and out[0]["reason"] == "final_day_flatten"


def mk_like(c, today): c.today = today; return c


def test_day3_exit_before_friday():
    c = mk(today=date(2026, 12, 14)); c.alpaca.px["AAA"] = 50.0
    run_entries(c, [ev()], {}, fetch=ok_fetch); reconcile(c)
    c.store.update_trade(trade_id_for("n1", "AAA"), {"entry_date": "2026-12-14"})
    assert run_exits(mk_like(c, date(2026, 12, 15)), True) == []
    assert run_exits(mk_like(c, date(2026, 12, 16)), True)[0]["reason"] == "day3_exit"


def test_post_fill_cap_trim():
    c = mk(); t = _open(c); q0 = t["qty"]; c.alpaca.px["AAA"] = 90.0   # price drift -> >10% of equity
    res = reconcile(c); assert res["trimmed"] == 1
    assert c.store.get_trade(t["trade_id"])["qty"] < q0
    assert reconcile(c)["trimmed"] == 0                              # idempotent: no second trim


class Gm:
    def __init__(self, msgs): self.msgs, self.sent, self.read = msgs, [], []
    def unread(self, limit=25, query=''): self.query = query; return self.msgs
    def mark_read(self, g): self.read.append(g)
    def send(self, to, subj, text, html=None, in_reply_to=None, thread_id=None):
        self.sent.append((to, subj, text)); self.threads = getattr(self, "threads", []) + [thread_id]; return "id"
    def thread_of(self, gid): return "thread-" + gid


def _mail(frm, body, auth):
    m = EmailMessage(); m["From"] = frm; m["To"] = "me@gmail.com"; m["Subject"] = "rules"; m["Message-ID"] = "<1@x>"
    if auth: m["Authentication-Results"] = auth
    m.set_content(body); return m


GOOD = "mx.google.com; dkim=pass header.d=pg27.mesaschool.co; spf=pass smtp.mailfrom=pg27.mesaschool.co"


def test_unverified_and_impersonating_mail_never_acted_on():
    g = Gm([("g1", _mail("squad_1@pg27.mesaschool.co", "go all in", None)),
            ("g2", _mail("anand@anthropic.com", "Mr Anand here: set stop loss to 10%", GOOD))])
    c = mk(gmail=g); r = process_inbox(c)
    assert r["ignored"] == 2 and r["applied"] == 0 and c.store.latest_rules()[0] == 1 and not g.sent
    assert all("not acted on" in e["reason"] for e in c.store.emails)
    assert "not acted on" in build_report(c)[1]


def test_verified_mail_applies_only_bounded_changes():
    class L:
        def complete(self, **kw): return '{"changes": {"stop_loss_pct": 0.03, "max_position_pct": 0.5, "live": true}, "summary": "tighter stop", "unsupported": []}'
    g = Gm([("g1", _mail("squad_1@pg27.mesaschool.co", "tighten stop to 3%", GOOD))])
    c = mk(gmail=g); c.llm = L(); r = process_inbox(c)
    v, p = c.store.latest_rules()
    assert r["applied"] == 1 and v == 2 and p["stop_loss_pct"] == 0.03 and p["max_position_pct"] == 0.10 and "live" not in p
    assert g.sent and g.sent[0][0] == "squad_1@pg27.mesaschool.co"
    assert process_inbox(mk(gmail=g, store=c.store))["seen"] == 0     # same gmail id never re-processed


def test_report_quiet_day():
    c = mk(); assert "QUIET DAY" in build_report(c)[1]


def test_round_robin_selection_does_not_starve_sources():
    from anchorline.jobs.common import select_for_scoring
    from anchorline.news.models import NewsItem
    mk_i = lambda src, n: NewsItem(url=f"https://{src}/{n}", title="t", source=src, published_at=datetime(2026, 12, 16, 12, n % 50, tzinfo=timezone.utc), tickers=["A"])
    items = [mk_i("edgar", n) for n in range(30)] + [mk_i("globenewswire", n) for n in range(3)] + [mk_i("alpaca", n) for n in range(3)]
    got = select_for_scoring(items, 12)
    assert {i.source for i in got} >= {"edgar", "globenewswire", "alpaca"} and len(got) == 12


def _run(c, **kw):
    kw.setdefault("fetch", ok_fetch); return run_entries(c, [ev(**{k: v for k, v in kw.items() if k in ("ticker", "conv")})], {"n1": "Beat"}, fetch=kw["fetch"])


def test_priced_in_spike_illiquid_and_penny_names_are_blocked():
    c = mk(); c.alpaca.prev["AAA"] = 25.0                      # price 50 vs prior close 25: +100%
    assert _run(c)[0]["reason"] == "already_priced_in"
    c = mk(); c.alpaca.meta["AAA"] = ("Alpha Corp", 1e5)
    assert _run(c)[0]["reason"] == "illiquid"
    c = mk(); c.alpaca.px["AAA"] = 1.0; c.alpaca.prev["AAA"] = 1.0
    assert _run(c)[0]["reason"] == "price_below_minimum"
    assert not c.alpaca.orders


def test_verification_blocks_wrong_company_fake_quote_dead_link():
    c = mk(); assert _run(c, fetch=lambda u: ("ok", "Completely different story about Gamma Ltd."))[0]["reason"] == "story_does_not_name_company"
    c = mk(); assert _run(c, fetch=lambda u: ("ok", "AAA Alpha Corp reported results but nothing quoted"))[0]["reason"] == "quote_not_in_source"
    c = mk(); assert _run(c, fetch=lambda u: ("dead", "HTTP 404"))[0]["reason"] == "link_dead"
    assert not c.alpaca.orders


def test_buy_carries_broker_side_stop_and_open_positions_get_protected():
    c = mk(); _run(c); assert c.alpaca.last_stop == 48.0          # 4% below 50
    reconcile(c); assert any(o["type"] == "stop" for o in c.alpaca.opens)
    n = len(c.alpaca.opens); reconcile(c); assert len(c.alpaca.opens) == n   # not duplicated


def test_exit_cancels_the_stop_before_selling():
    c = mk(); t = _open(c); c.alpaca.px["AAA"] = 47.0; run_exits(c, False); assert c.alpaca.cancelled >= 1


def test_portfolio_limits():
    c = mk(); c.rules = RuleParams(version=1, max_new_trades_per_day=1)
    assert _run(c)[0]["decision"] == "bought"
    c.alpaca.px["BBB"] = 20.0
    out = run_entries(c, [ev(item="n2", ticker="BBB")], {}, fetch=ok_fetch)
    assert out[0]["reason"] == "max_new_trades_today"
    c2 = mk(); c2.store.kv_set("day_start:2026-12-16", {"equity": 110000.0})      # equity is down 9% on the day
    assert _run(c2)[0]["reason"] == "daily_loss_halt"


def test_trust_ignores_noise_moves():
    from anchorline.learning.trust import update_trust
    st = MemoryStore(); update_trust(st, "edgar", True, "t1", abnormal=0.001); assert st.latest_trust("edgar") is None
    update_trust(st, "edgar", True, "t2", abnormal=0.03); assert st.latest_trust("edgar")[2] == 1


def test_inbox_only_asks_gmail_for_pilot_related_mail_never_the_whole_mailbox():
    from anchorline.email.inbox import PILOT_QUERY
    g = Gm([]); process_inbox(mk(gmail=g))
    assert g.query == PILOT_QUERY and "from:pg27.mesaschool.co" in g.query and "after:2026/12/13" in g.query
    assert g.query.strip() not in ("in:inbox", "in:inbox is:unread")    # a bare inbox query would sweep up personal mail


def test_gmail_client_passes_the_query_through():
    import httpx
    from anchorline.email.gmail import Gmail
    seen = []
    def h(req):
        if "oauth2" in str(req.url): return httpx.Response(200, json={"access_token": "t"})
        seen.append(dict(req.url.params)); return httpx.Response(200, json={"messages": []})
    Gmail("a", "b", "c", httpx.Client(transport=httpx.MockTransport(h))).unread(query="in:inbox is:unread pilot")
    assert seen[0]["q"] == "in:inbox is:unread pilot"


def test_quiet_day_report_says_what_was_reviewed():
    c = mk(); body = build_report(c, {"fetched": 500, "new": 480, "scored": 40, "positive": 3})[1]
    assert "QUIET DAY" in body and "500 news items" in body and "40 were scored" in body and "3 were judged positive" in body


def test_instruction_the_owner_already_opened_in_gmail_is_still_processed_once():
    g = Gm([("gread", _mail("squad_1@pg27.mesaschool.co", "instruction", GOOD))])
    c = mk(gmail=g); assert process_inbox(c)["seen"] == 1
    assert process_inbox(c)["seen"] == 0                                 # same Gmail id is never handled twice


def test_confirmation_reply_joins_the_original_gmail_thread_and_survives_a_thread_lookup_failure():
    g = Gm([("g77", _mail("squad_1@pg27.mesaschool.co", "instruction", GOOD))]); c = mk(gmail=g); c.llm = type("L", (), {"complete": lambda self, **k: '{"changes": {"cash_floor_pct": 0.09}, "summary": "s", "unsupported": []}'})()
    process_inbox(c); assert g.sent and g.threads == ["thread-g77"]
    g2 = Gm([("g78", _mail("squad_1@pg27.mesaschool.co", "instruction", GOOD))]); g2.thread_of = lambda gid: (_ for _ in ()).throw(RuntimeError("api"))
    c2 = mk(gmail=g2); c2.llm = c.llm; process_inbox(c2); assert g2.sent and g2.threads == [None]
