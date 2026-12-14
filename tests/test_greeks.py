import pytest

import greeks as bs

S, K, T, R = 25950.0, 26300.0, 15 / 365, 0.065


@pytest.mark.parametrize("opt", ["CE", "PE"])
def test_implied_vol_round_trips(opt):
    price = bs.bs_price(opt, S, K, T, R, 0.18)
    assert bs.implied_vol(opt, price, S, K, T, R) == pytest.approx(0.18, abs=1e-4)


def test_put_call_parity():
    c = bs.bs_price("CE", S, K, T, R, 0.2)
    p = bs.bs_price("PE", S, K, T, R, 0.2)
    assert bs.implied_spot_from_parity(c, p, K, T, R) == pytest.approx(S, abs=0.01)


def test_put_delta_negative_call_delta_positive():
    assert bs.greeks("PE", S, K, T, R, 0.18)["delta"] < 0
    assert bs.greeks("CE", S, K, T, R, 0.18)["delta"] > 0


def test_long_option_theta_negative():
    assert bs.greeks("PE", S, K, T, R, 0.18)["theta"] < 0


def test_greeks_match_finite_difference():
    vol, h = 0.18, 1.0
    up = bs.bs_price("PE", S + h, K, T, R, vol)
    dn = bs.bs_price("PE", S - h, K, T, R, vol)
    assert bs.greeks("PE", S, K, T, R, vol)["delta"] == pytest.approx(
        (up - dn) / (2 * h), abs=1e-4
    )
    # central difference over a small step; theta is per calendar day
    dt = 0.01 / 365
    theta_fd = (
        bs.bs_price("PE", S, K, T - dt, R, vol) - bs.bs_price("PE", S, K, T + dt, R, vol)
    ) / (2 * dt) / 365
    assert bs.greeks("PE", S, K, T, R, vol)["theta"] == pytest.approx(theta_fd, abs=0.01)


def test_iv_none_below_intrinsic():
    assert bs.implied_vol("PE", 100.0, 25000.0, 26300.0, T, R) is None


def test_spot_for_price_inverts_pricing():
    target = bs.bs_price("PE", 25500.0, K, T, R, 0.2)
    assert bs.spot_for_price("PE", target, K, T, R, 0.2) == pytest.approx(25500.0, abs=0.5)
