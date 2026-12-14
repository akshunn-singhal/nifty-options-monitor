"""Black-Scholes pricing, implied volatility and Greeks for European
index options (NIFTY options are European, cash-settled).

All functions are pure and unit-tested. Time is in years, rates and
volatility are decimals (0.065 = 6.5%).
"""

from math import exp, log, sqrt

from scipy.optimize import brentq
from scipy.stats import norm

MIN_T = 1e-6  # avoid divide-by-zero at expiry


def _d1_d2(spot, strike, t, rate, vol):
    t = max(t, MIN_T)
    d1 = (log(spot / strike) + (rate + 0.5 * vol * vol) * t) / (vol * sqrt(t))
    return d1, d1 - vol * sqrt(t)


def bs_price(option_type, spot, strike, t, rate, vol):
    """Theoretical option price. option_type is 'CE' or 'PE'."""
    if t <= 0 or vol <= 0:
        return (
            max(spot - strike, 0.0) if option_type == "CE"
            else max(strike - spot, 0.0)
        )

    d1, d2 = _d1_d2(spot, strike, t, rate, vol)
    disc = exp(-rate * t)

    if option_type == "CE":
        return spot * norm.cdf(d1) - strike * disc * norm.cdf(d2)
    return strike * disc * norm.cdf(-d2) - spot * norm.cdf(-d1)


def implied_vol(option_type, price, spot, strike, t, rate):
    """Solve for implied volatility. Returns None if no solution exists
    (e.g. the quote is below intrinsic value or t has expired)."""
    if t <= 0 or price <= 0 or spot <= 0:
        return None

    low, high = 1e-4, 5.0
    try:
        f_low = bs_price(option_type, spot, strike, t, rate, low) - price
        f_high = bs_price(option_type, spot, strike, t, rate, high) - price
        if f_low * f_high > 0:
            return None
        return brentq(
            lambda v: bs_price(option_type, spot, strike, t, rate, v) - price,
            low, high, xtol=1e-6,
        )
    except (ValueError, ZeroDivisionError):
        return None


def greeks(option_type, spot, strike, t, rate, vol):
    """Per-unit Greeks.

    delta : change in option price per 1 point move in spot
    gamma : change in delta per 1 point move in spot
    theta : change in option price per calendar DAY (negative for longs)
    vega  : change in option price per 1 vol-point (1%) move in IV
    """
    d1, d2 = _d1_d2(spot, strike, t, rate, vol)
    t = max(t, MIN_T)
    disc = exp(-rate * t)
    pdf = norm.pdf(d1)

    gamma = pdf / (spot * vol * sqrt(t))
    vega = spot * pdf * sqrt(t) / 100.0

    decay = -spot * pdf * vol / (2 * sqrt(t))
    if option_type == "CE":
        delta = norm.cdf(d1)
        theta_year = decay - rate * strike * disc * norm.cdf(d2)
    else:
        delta = norm.cdf(d1) - 1.0
        theta_year = decay + rate * strike * disc * norm.cdf(-d2)

    return {
        "delta": delta,
        "gamma": gamma,
        "theta": theta_year / 365.0,
        "vega": vega,
    }


def implied_spot_from_parity(call_price, put_price, strike, t, rate):
    """Put-call parity: C - P = S - K*e^(-rT)  =>  S = C - P + K*e^(-rT).

    Used as a fallback when the live NIFTY spot tick is unavailable.
    """
    return call_price - put_price + strike * exp(-rate * max(t, 0.0))


def spot_for_price(option_type, target_price, strike, t, rate, vol,
                   lo=1.0, hi=100000.0):
    """Spot level at which the option would be worth `target_price`,
    holding vol and time constant. None if not reachable."""
    def f(s):
        return bs_price(option_type, s, strike, t, rate, vol) - target_price

    try:
        if f(lo) * f(hi) > 0:
            return None
        return brentq(f, lo, hi, xtol=0.01)
    except ValueError:
        return None
