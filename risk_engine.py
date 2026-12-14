"""Turns live ticks + your position into an exit recommendation.

The logic is deliberately rule-based and transparent: every action comes
with the reasons that triggered it. This is a decision aid, not advice.

Loss thresholds in config.RISK are measured as ADDITIONAL loss, in rupees,
beyond the position's reference price (the premium when monitoring began):

    additional_loss = max(0, (reference - ltp)) * quantity     # LONG
    additional_loss = max(0, (ltp - reference)) * quantity     # SHORT
"""

import json
from datetime import datetime
from zoneinfo import ZoneInfo

import greeks as bs

IST = ZoneInfo("Asia/Kolkata")

# Ordered from least to most severe.
HOLD = "HOLD"
REVIEW = "REVIEW"
EXIT_RECOMMENDED = "EXIT_RECOMMENDED"
EXIT_NOW = "EXIT_NOW"
NO_SIGNAL = "NO_SIGNAL"  # data not trustworthy; no decision should be taken

SPOT_SYMBOL = "NIFTY 50 SPOT"

DEFAULT_SIGNALS = {
    "max_tick_age_seconds": 15,
    "theta_burn_warning_pct": 2.5,
    "low_dte_warning_days": 5,
}


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------

def option_symbol(position):
    """Angel One trading symbol, e.g. NIFTY29DEC2626300PE."""
    expiry = datetime.strptime(position["expiry"], "%Y-%m-%d")
    return (
        f"{position['symbol']}{expiry:%d%b%y}"
        f"{int(position['strike'])}{position['option_type']}"
    ).upper()


def opposite_symbol(position):
    other = "CE" if position["option_type"] == "PE" else "PE"
    return option_symbol({**position, "option_type": other})


def years_to_expiry(position, now, expiry_time="15:30"):
    hh, mm = (int(x) for x in expiry_time.split(":"))
    expiry = datetime.strptime(position["expiry"], "%Y-%m-%d").replace(
        hour=hh, minute=mm, tzinfo=IST
    )
    seconds = (expiry - now).total_seconds()
    return max(seconds, 0.0) / (365.0 * 24 * 3600)


def _side_sign(position):
    return -1 if str(position.get("side", "LONG")).upper() == "SHORT" else 1


def _classify_loss(additional_loss, risk):
    if additional_loss >= risk["additional_maximum"]:
        return EXIT_NOW
    if additional_loss >= risk["additional_high_risk"]:
        return EXIT_RECOMMENDED
    if additional_loss >= risk["additional_warning"]:
        return REVIEW
    return HOLD


# --------------------------------------------------------------------------
# main entry point
# --------------------------------------------------------------------------

def evaluate(position, risk, ticks, market_status, now=None,
             rate=0.065, expiry_time="15:30", signals=None):
    """Return a dict describing P&L, Greeks, data quality and the action.

    ticks: {symbol: tick} as produced by market_data.get_live_data()
           (each tick has ltp, age_seconds and fresh).
    """
    now = now or datetime.now(IST)
    cfg = {**DEFAULT_SIGNALS, **(signals or {})}

    sign = _side_sign(position)
    qty = position["quantity"]
    strike = float(position["strike"])
    opt_type = position["option_type"]

    result = {
        "time": now.isoformat(timespec="seconds"),
        "action": NO_SIGNAL,
        "indicative_action": None,
        "reasons": [],
        "flags": [],
        "data_issues": [],
        "metrics": {},
    }

    # ---- data quality ----------------------------------------------------
    tick = (ticks or {}).get(option_symbol(position))
    if tick is None:
        result["data_issues"].append(
            f"No tick for {option_symbol(position)}. Is live_feed.py running?"
        )
        return result

    if market_status != "MARKET_OPEN":
        result["data_issues"].append(f"Market status: {market_status}")
    if not tick.get("fresh"):
        result["data_issues"].append(
            f"Option quote is stale ({tick.get('age_seconds')}s old)."
        )

    ltp = float(tick["ltp"])

    # ---- P&L -------------------------------------------------------------
    pnl = sign * (ltp - position["average_price"]) * qty
    pnl_vs_ref = sign * (ltp - position["reference_price"]) * qty
    additional_loss = round(max(0.0, -pnl_vs_ref), 2)

    metrics = {
        "ltp": ltp,
        "pnl": pnl,
        "pnl_since_reference": pnl_vs_ref,
        "additional_loss": additional_loss,
        "invested": position["average_price"] * qty,
    }

    # ---- spot: live tick, else put-call parity ---------------------------
    t = years_to_expiry(position, now, expiry_time)
    metrics["days_to_expiry"] = t * 365.0

    spot, spot_source = None, None
    spot_tick = (ticks or {}).get(SPOT_SYMBOL)
    if spot_tick and spot_tick.get("fresh"):
        spot, spot_source = float(spot_tick["ltp"]), "live spot"
    else:
        other = (ticks or {}).get(opposite_symbol(position))
        if other and other.get("fresh") and tick.get("fresh") and t > 0:
            call = ltp if opt_type == "CE" else float(other["ltp"])
            put = ltp if opt_type == "PE" else float(other["ltp"])
            spot = bs.implied_spot_from_parity(call, put, strike, t, rate)
            spot_source = "put-call parity (no live spot tick)"

    metrics["spot"], metrics["spot_source"] = spot, spot_source

    # ---- Greeks ----------------------------------------------------------
    if spot and t > 0:
        iv = bs.implied_vol(opt_type, ltp, spot, strike, t, rate)
        if iv:
            g = bs.greeks(opt_type, spot, strike, t, rate, iv)
            g = {k: float(v) for k, v in g.items()}
            metrics.update({
                "iv": iv,
                "delta": g["delta"],
                "gamma": g["gamma"],
                "theta_per_unit": g["theta"],
                "vega_per_unit": g["vega"],
                # position-level (signed for long/short)
                "position_delta": sign * g["delta"] * qty,
                "theta_per_day": sign * g["theta"] * qty,
                "vega_per_point": sign * g["vega"] * qty,
                "theta_burn_pct": abs(g["theta"]) / ltp * 100 if ltp else 0,
                "intrinsic": max(strike - spot, 0.0) if opt_type == "PE"
                else max(spot - strike, 0.0),
            })
            metrics["time_value"] = ltp - metrics["intrinsic"]

            # Where does spot need to be for the premium to get back to cost
            # (same IV, same time)?  Useful for a realistic recovery check.
            target = bs.spot_for_price(
                opt_type, position["average_price"], strike, t, rate, iv
            )
            if target:
                metrics["breakeven_spot_today"] = target
                metrics["move_to_breakeven"] = target - spot
        else:
            result["data_issues"].append(
                "Could not solve implied volatility (quote below intrinsic?)."
            )

    result["metrics"] = metrics

    # ---- decision --------------------------------------------------------
    action = _classify_loss(additional_loss, risk)
    reasons = []

    if action != HOLD:
        reasons.append(
            f"Additional loss since reference is ₹{additional_loss:,.0f} "
            f"(thresholds: review ₹{risk['additional_warning']:,}, "
            f"exit-recommended ₹{risk['additional_high_risk']:,}, "
            f"exit-now ₹{risk['additional_maximum']:,})."
        )
    else:
        headroom = risk["additional_warning"] - additional_loss
        reasons.append(
            f"Additional loss ₹{additional_loss:,.0f}; "
            f"₹{headroom:,.0f} headroom before the review threshold."
        )

    flags = []
    if metrics.get("theta_burn_pct", 0) >= cfg["theta_burn_warning_pct"]:
        flags.append(
            f"Time decay is {metrics['theta_burn_pct']:.1f}% of premium per day "
            f"(≈ ₹{abs(metrics['theta_per_day']):,.0f}/day on the position)."
        )
    if 0 < metrics["days_to_expiry"] <= cfg["low_dte_warning_days"]:
        flags.append(
            f"Only {metrics['days_to_expiry']:.1f} days to expiry; "
            "decay and gamma risk both accelerate."
        )
    if t <= 0:
        flags.append("Contract has expired.")

    # A long option bleeding theta while still under water deserves a nudge.
    if (action == HOLD and sign == 1 and flags and pnl < 0
            and additional_loss >= 0.5 * risk["additional_warning"]):
        action = REVIEW
        reasons.append(
            "Loss is past half of the review threshold while time decay is "
            "also running against the position."
        )

    result["reasons"] = reasons
    result["flags"] = flags
    result["indicative_action"] = action

    # Only publish a real action when data can be trusted.
    result["action"] = action if not result["data_issues"] else NO_SIGNAL
    if result["action"] == NO_SIGNAL:
        result["reasons"].insert(
            0, "Data is not reliable enough for a live decision; "
               f"last computed view is {action}."
        )
    return result


def evaluate_from_config(now=None):
    """Convenience wrapper that reads config + live tick file."""
    import config
    from market_data import get_live_data, get_market_status

    ticks, status = get_live_data()
    out = evaluate(
        config.POSITION,
        config.RISK,
        ticks or {},
        get_market_status(),
        now=now,
        rate=config.MODEL["risk_free_rate"],
        expiry_time=config.MODEL["expiry_time"],
        signals=getattr(config, "SIGNALS", None),
    )
    if ticks is None:
        out["data_issues"].insert(0, f"Tick file problem: {status}")
        out["action"] = NO_SIGNAL
    return out


if __name__ == "__main__":
    print(json.dumps(evaluate_from_config(), indent=2, default=str))
