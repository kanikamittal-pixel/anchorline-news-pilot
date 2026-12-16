from datetime import date
import pytest
from anchorline.risk.gate import *
from anchorline.clock import exit_due, trading_days_held
from anchorline.config import assert_paper_only, LiveTradingRefused

R = RuleParams(version=1)
NEWS = dict(news_url="https://sec.gov/x", news_ts="2026-12-16T13:00Z", news_source="edgar")


def prop(**k):
    base = dict(ticker="AAPL", price=100.0, conviction=0.6, **NEWS)
    base.update(k)
    return Proposal(**base)


def test_sized_from_cash_within_5_to_8_pct():
    d = check_buy(prop(), Account(100_000, 100_000), {}, R)
    assert d.allowed and 5_000 <= d.notional <= 8_000


def test_ten_pct_cap_counts_existing_position():
    d = check_buy(prop(), Account(100_000, 100_000), {"AAPL": 9_950.0}, R)
    assert not d.allowed and d.reason == "position_cap"


def test_cap_trims_size_to_remaining_room():
    d = check_buy(prop(desired_pct=0.08), Account(100_000, 100_000), {"AAPL": 5_000.0}, R)
    assert d.allowed and d.notional <= 5_000


def test_rules_cannot_raise_cap_above_ten_pct():
    d = check_buy(prop(), Account(100_000, 100_000), {"AAPL": 10_500.0},
                  RuleParams(version=2, max_position_pct=0.5))
    assert not d.allowed


def test_cash_floor_uses_cash_not_buying_power():
    # equity 100k, cash 5.2k -> only 200 above the 5% floor -> below one share lot sizing
    d = check_buy(prop(), Account(100_000, 5_200), {}, R)
    assert not d.allowed
    d2 = check_buy(prop(), Account(100_000, 5_050), {}, R)
    assert not d2.allowed and d2.reason == "cash_floor"


def test_never_dips_below_cash_floor():
    d = check_buy(prop(desired_pct=0.08), Account(100_000, 12_000), {}, R)
    assert d.allowed and 12_000 - d.notional >= 5_000


@pytest.mark.parametrize("missing", ["news_url", "news_ts", "news_source"])
def test_no_news_no_trade(missing):
    d = check_buy(prop(**{missing: None}), Account(100_000, 100_000), {}, R)
    assert not d.allowed and d.reason == "no_news_link"


def test_below_conviction_skipped():
    assert check_buy(prop(conviction=0.1), Account(100_000, 100_000), {}, R).reason == "below_conviction"


def test_drawdown_halts_buys_at_exactly_5_pct():
    assert drawdown_halted(95_000, R) and not drawdown_halted(95_000.01, R)
    assert check_buy(prop(), Account(95_000, 95_000), {}, R).reason == "drawdown_halt"


def test_stop_loss_minus_4():
    assert stop_hit(100, 96.0, R) and not stop_hit(100, 96.01, R)


CAL = [date(2026, 12, d) for d in (14, 15, 16, 17, 18)]


def test_day3_exit():
    assert exit_due(date(2026, 12, 14), date(2026, 12, 15), CAL) is None
    assert exit_due(date(2026, 12, 14), date(2026, 12, 16), CAL) == "day3_exit"


def test_friday_18_dec_flattens_everything():
    assert date(2026, 12, 18).weekday() == 4
    assert exit_due(date(2026, 12, 18), date(2026, 12, 18), CAL) == "final_day_flatten"
    assert exit_due(date(2026, 12, 17), date(2026, 12, 18), CAL) == "final_day_flatten"


@pytest.mark.parametrize("url,key", [
    ("https://api.alpaca.markets", "PKabc"), ("https://paper-api.alpaca.markets", "AKabc"),
    ("https://paper-api.alpaca.markets.evil.com", "PKabc"), ("https://paper-api.alpaca.markets", ""),
])
def test_refuses_live(url, key):
    with pytest.raises(LiveTradingRefused):
        assert_paper_only(url, key)


def test_accepts_paper():
    assert_paper_only("https://paper-api.alpaca.markets/", "PKabc")


def test_accepts_v2_suffix_and_client_does_not_double_it():
    from anchorline.config import Settings
    from anchorline.broker.alpaca import Alpaca
    assert_paper_only("https://paper-api.alpaca.markets/v2", "PKabc")
    a = Alpaca(Settings("https://paper-api.alpaca.markets/v2", "PKabc", "s", False, "", ""))
    assert a.base == "https://paper-api.alpaca.markets"
    with pytest.raises(LiveTradingRefused):
        assert_paper_only("https://api.alpaca.markets/v2", "PKabc")
