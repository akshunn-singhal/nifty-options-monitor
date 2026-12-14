# Nifty Options Monitor

Live monitor for a NIFTY option position (Angel One SmartAPI feed) that shows
P&L, Greeks and a rule-based **hold / review / exit** recommendation.

> Decision aid only. Black-Scholes estimates and fixed loss thresholds, not
> investment advice. Always confirm on your broker terminal.

## How it works

```
Angel One WebSocket ──► live_feed.py ──► data/live_ticks.json
                                              │
          config.py (position, risk) ──► risk_engine.py ◄── greeks.py
                                              │
                                           app.py (Streamlit)
```

| File | Role |
|------|------|
| `option_chain.py` | Downloads the instrument master, finds your PE/CE tokens |
| `live_feed.py` | Streams spot + option ticks to `data/live_ticks.json` |
| `market_data.py` | Market hours + tick freshness validation |
| `greeks.py` | Black-Scholes price, implied vol, delta/gamma/theta/vega |
| `risk_engine.py` | P&L, risk ladder, exit recommendation with reasons |
| `app.py` | Streamlit dashboard (auto-refreshes) |

## Setup

```bash
pip install -r requirements.txt
cp .env.example .env     # fill in ANGEL_API_KEY, ANGEL_CLIENT_CODE, ANGEL_PIN, ANGEL_TOTP_SECRET
python option_chain.py   # once per expiry/strike: writes data/selected_contracts.json
python live_feed.py      # terminal 1: keep running during market hours
streamlit run app.py     # terminal 2
python -m pytest         # run tests
```

## Configuring your position and risk (`config.py`)

- `POSITION["side"]` is `LONG` or `SHORT`.
- `RISK` thresholds are **additional loss in ₹ beyond `reference_price`**
  (the premium when you started monitoring), not total loss versus average.

| Additional loss | Action |
|-----------------|--------|
| below `additional_warning` | HOLD |
| ≥ `additional_warning` | REVIEW |
| ≥ `additional_high_risk` | EXIT_RECOMMENDED |
| ≥ `additional_maximum` | EXIT_NOW |

If data is stale, the option quote is missing, or the market is closed, the
action is **NO_SIGNAL**; the last computed view is shown as non-actionable.
Time-decay and days-to-expiry flags are informational, and can nudge HOLD up
to REVIEW for a losing long position.

Spot comes from the live NIFTY tick; if unavailable it is inferred from
put-call parity using the CE and PE quotes.
