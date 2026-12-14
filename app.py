"""Streamlit dashboard: live P&L, Greeks and exit recommendation.

Run the feed in one terminal:      python live_feed.py
Run the dashboard in another:      streamlit run app.py
"""

import streamlit as st

import config
import risk_engine as engine
from market_data import get_live_data, get_market_status

st.set_page_config(page_title="Nifty Options Monitor", page_icon="📉", layout="wide")

BANNERS = {
    engine.HOLD: ("success", "HOLD", "Within your risk limits."),
    engine.REVIEW: ("warning", "REVIEW", "Warning threshold reached. Reassess the trade."),
    engine.EXIT_RECOMMENDED: ("error", "EXIT RECOMMENDED", "High-risk threshold reached."),
    engine.EXIT_NOW: ("error", "EXIT NOW", "Maximum additional loss reached."),
    engine.NO_SIGNAL: ("info", "NO SIGNAL", "Data is not reliable enough to act on."),
}


def inr(value, signed=False):
    if value is None:
        return "–"
    return f"{'+' if signed and value > 0 else ''}{'-' if value < 0 else ''}₹{abs(value):,.0f}"


def num(value, fmt="{:.2f}"):
    return "–" if value is None else fmt.format(value)


@st.fragment(run_every=config.MONITORING["refresh_seconds"])
def dashboard():
    pos = config.POSITION
    result = engine.evaluate_from_config()
    m = result["metrics"]

    st.title("Nifty Options Monitor")
    st.caption(
        f"{pos['side']} {pos['lots']} lots · {pos['symbol']} {pos['strike']} "
        f"{pos['option_type']} · expiry {pos['expiry']} · "
        f"avg ₹{pos['average_price']:.2f} · qty {pos['quantity']}   |   "
        f"Market: {get_market_status()} · updated {result['time'][11:19]} IST"
    )

    kind, title, subtitle = BANNERS[result["action"]]
    getattr(st, kind)(f"### {title}\n{subtitle}")

    if result["action"] == engine.NO_SIGNAL and result["indicative_action"]:
        st.caption(f"Last computed view (not actionable): {result['indicative_action']}")

    for issue in result["data_issues"]:
        st.warning(issue)

    if not m:
        return

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Option LTP", f"₹{m['ltp']:.2f}")
    c2.metric("P&L vs average", inr(m["pnl"], signed=True))
    c3.metric("Additional loss since reference", inr(m["additional_loss"]))
    c4.metric(
        "NIFTY spot",
        num(m.get("spot"), "{:,.0f}"),
        help=f"Source: {m.get('spot_source') or 'unavailable'}",
    )

    limit = config.RISK["additional_maximum"]
    st.progress(
        min(m["additional_loss"] / limit, 1.0),
        text=(
            f"Risk used: {inr(m['additional_loss'])} of {inr(limit)}  "
            f"(warning {inr(config.RISK['additional_warning'])} · "
            f"high {inr(config.RISK['additional_high_risk'])})"
        ),
    )

    g1, g2, g3, g4, g5 = st.columns(5)
    g1.metric("Implied vol", num(m.get("iv") and m["iv"] * 100, "{:.1f}%"))
    g2.metric("Delta (per unit)", num(m.get("delta"), "{:.3f}"))
    g3.metric("Theta / day (position)", inr(m.get("theta_per_day"), signed=True))
    g4.metric("Days to expiry", num(m.get("days_to_expiry"), "{:.1f}"))
    g5.metric(
        "Spot needed to break even today",
        num(m.get("breakeven_spot_today"), "{:,.0f}"),
        delta=num(m.get("move_to_breakeven"), "{:+,.0f} pts"),
        delta_color="off",
        help="Spot level where the option is worth your average price, "
             "holding IV and time constant.",
    )

    st.subheader("Why")
    for reason in result["reasons"]:
        st.write("•", reason)
    for flag in result["flags"]:
        st.write("⚠️", flag)

    with st.expander("Raw ticks"):
        ticks, status = get_live_data()
        st.json(ticks or {"status": status})

    st.caption(
        "Rule-based decision aid using Black-Scholes estimates. "
        "Not investment advice. Always confirm prices on your broker terminal."
    )


dashboard()
