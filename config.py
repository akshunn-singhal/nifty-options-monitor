
import os
from pathlib import Path
from dotenv import load_dotenv

# Project directory
BASE_DIR = Path(__file__).resolve().parent

# Load local credentials
load_dotenv(BASE_DIR / ".env")

# Angel One credentials
ANGEL_API_KEY = os.getenv("ANGEL_API_KEY", "")
ANGEL_CLIENT_CODE = os.getenv("ANGEL_CLIENT_CODE", "")
ANGEL_PIN = os.getenv("ANGEL_PIN", "")
ANGEL_TOTP_SECRET = os.getenv("ANGEL_TOTP_SECRET", "")

# Broker connection status
def credentials_configured():
    return all([
        ANGEL_API_KEY,
        ANGEL_CLIENT_CODE,
        ANGEL_PIN,
        ANGEL_TOTP_SECRET
    ])

# Your existing Zerodha position
POSITION = {
    "symbol": "NIFTY",
    "side": "LONG",          # LONG = bought the option, SHORT = sold it
    "option_type": "PE",
    "strike": 26300,
    "expiry": "2026-12-29",
    "lots": 4,
    "lot_size": 65,
    "quantity": 260,
    "average_price": 595.0,
    "reference_price": 475.0
}

# Risk management
RISK = {
    "additional_warning": 15000,
    "additional_high_risk": 20000,
    "additional_maximum": 25000
}

# Pricing model inputs
MODEL = {
    "risk_free_rate": 0.065,     # approx. Indian 91-day T-bill / repo
    "expiry_time": "15:30"       # NIFTY expiry settles at market close (IST)
}

# Exit-signal tuning (all optional, sensible defaults live in risk_engine.py)
SIGNALS = {
    "max_tick_age_seconds": 15,
    "theta_burn_warning_pct": 2.5,   # flag if time decay > 2.5% of premium/day
    "low_dte_warning_days": 5        # flag when expiry is close
}

# Monitoring configuration
MONITORING = {
    "refresh_seconds": 5,
    "market_open": "09:15",
    "market_close": "15:30",
    "timezone": "Asia/Kolkata"
}

# Local database
DATA_DIR = BASE_DIR / "data"
LOG_DIR = BASE_DIR / "logs"

DATA_DIR.mkdir(exist_ok=True)
LOG_DIR.mkdir(exist_ok=True)

DATABASE_PATH = DATA_DIR / "market.db"
