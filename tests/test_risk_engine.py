from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

import risk_engine as re_

IST = ZoneInfo("Asia/Kolkata")
NOW = datetime(2026, 12, 14, 11, 0, tzinfo=IST)

POSITION = {
    "symbol": "NIFTY", "side": "LONG", "option_type": "PE", "strike": 26300,
    "expiry": "2026-12-29", "quantity": 260, "lot_size": 65,
    "average_price": 595.0, "reference_price": 475.0,
}
RISK = {"additional_warning": 15000, "additional_high_risk": 20000,
        "additional_maximum": 25000}


def ticks(pe_ltp, fresh=True, with_spot=None, ce_ltp=193.0):
    t = {
        "NIFTY29DEC2626300PE": {"ltp": pe_ltp, "fresh": fresh, "age_seconds": 1 if fresh else 99},
        "NIFTY29DEC2626300CE": {"ltp": ce_ltp, "fresh": fresh, "age_seconds": 1},
    }
    if with_spot:
        t["NIFTY 50 SPOT"] = {"ltp": with_spot, "fresh": True, "age_seconds": 1}
    return t


def run(pe_ltp, **kw):
    market = kw.pop("market", "MARKET_OPEN")
    return re_.evaluate(POSITION, RISK, ticks(pe_ltp, **kw), market, now=NOW)


def test_symbol_generation():
    assert re_.option_symbol(POSITION) == "NIFTY29DEC2626300PE"
    assert re_.opposite_symbol(POSITION) == "NIFTY29DEC2626300CE"


def test_pnl_math_long():
    r = run(475.0)
    assert r["metrics"]["pnl"] == pytest.approx((475 - 595) * 260)
    assert r["metrics"]["additional_loss"] == 0


@pytest.mark.parametrize("ltp,expected", [
    (475.0, re_.HOLD),
    (475 - 14000 / 260, re_.HOLD),
    (475 - 15000 / 260, re_.REVIEW),
    (475 - 20000 / 260, re_.EXIT_RECOMMENDED),
    (475 - 25000 / 260, re_.EXIT_NOW),
    (300.0, re_.EXIT_NOW),
])
def test_threshold_ladder(ltp, expected):
    r = run(ltp, with_spot=25950.0)
    assert r["action"] == expected, r["reasons"]


def test_profit_vs_reference_never_triggers():
    assert run(560.0, with_spot=25950.0)["action"] == re_.HOLD


def test_short_position_losses_when_premium_rises():
    short = {**POSITION, "side": "SHORT"}
    r = re_.evaluate(short, RISK, ticks(475 + 25000 / 260), "MARKET_OPEN", now=NOW)
    assert r["action"] == re_.EXIT_NOW
    r = re_.evaluate(short, RISK, ticks(300.0), "MARKET_OPEN", now=NOW)
    assert r["action"] == re_.HOLD


def test_stale_data_suppresses_signal_but_keeps_indicative():
    r = run(300.0, fresh=False)
    assert r["action"] == re_.NO_SIGNAL
    assert r["indicative_action"] == re_.EXIT_NOW


def test_market_closed_gives_no_signal():
    r = run(300.0, market="MARKET_CLOSED")
    assert r["action"] == re_.NO_SIGNAL


def test_missing_tick():
    r = re_.evaluate(POSITION, RISK, {}, "MARKET_OPEN", now=NOW)
    assert r["action"] == re_.NO_SIGNAL and r["data_issues"]


def test_spot_falls_back_to_parity():
    r = run(475.8, ce_ltp=193.05)
    assert r["metrics"]["spot_source"].startswith("put-call parity")
    assert r["metrics"]["spot"] == pytest.approx(25947, abs=15)
    assert r["metrics"]["delta"] < 0
    assert r["metrics"]["theta_per_day"] < 0


def test_live_spot_preferred_over_parity():
    r = run(475.8, with_spot=25950.0)
    assert r["metrics"]["spot_source"] == "live spot"


def test_breakeven_spot_is_below_current_spot_for_losing_long_put():
    r = run(475.8, with_spot=25950.0)
    assert r["metrics"]["breakeven_spot_today"] < r["metrics"]["spot"]
