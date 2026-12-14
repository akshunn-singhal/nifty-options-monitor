
import json
import time
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from pathlib import Path

import pyotp
from SmartApi import SmartConnect
from SmartApi.smartWebSocketV2 import SmartWebSocketV2

from config import (
    ANGEL_API_KEY,
    ANGEL_CLIENT_CODE,
    ANGEL_PIN,
    ANGEL_TOTP_SECRET,
    DATA_DIR,
    credentials_configured
)

CONTRACT_FILE = DATA_DIR / "selected_contracts.json"
OUTPUT_FILE = DATA_DIR / "live_ticks.json"

IST = ZoneInfo("Asia/Kolkata")

sws = None  # set in __main__, used by on_open

SYMBOLS = {
    "99926000": "NIFTY 50 SPOT",
    "64154": "NIFTY 26300 PE",
    "64153": "NIFTY 26300 CE"
}

def paise_to_rupees(value):
    return None if value is None else round(value / 100, 2)


def authenticate():

    if not credentials_configured():
        raise RuntimeError("Angel One credentials missing.")

    print("Authenticating with Angel One...")

    client = SmartConnect(api_key=ANGEL_API_KEY)

    otp = pyotp.TOTP(ANGEL_TOTP_SECRET).now()

    response = client.generateSession(
        ANGEL_CLIENT_CODE,
        ANGEL_PIN,
        otp
    )

    if not response or not response.get("status"):
        raise RuntimeError(
            response.get("message", "Authentication failed")
            if response else "Empty authentication response"
        )

    data = response["data"]

    jwt_token = data.get("jwtToken")
    feed_token = data.get("feedToken")

    if not jwt_token or not feed_token:
        raise RuntimeError("JWT or feed token missing.")

    print("Authentication successful.")

    return client, jwt_token, feed_token


def load_contracts():

    if not CONTRACT_FILE.exists():
        raise FileNotFoundError(
            "Run option_chain.py before starting live_feed.py"
        )

    contracts = json.loads(
        CONTRACT_FILE.read_text(encoding="utf-8")
    )

    for option in ("PE", "CE"):
        if not contracts.get(option):
            raise ValueError(f"Missing {option} contract")

    return contracts


def save_tick(tick):

    try:
        existing = {}

        if OUTPUT_FILE.exists():
            existing = json.loads(
                OUTPUT_FILE.read_text(encoding="utf-8")
            )

        existing[tick["symbol"]] = tick

        tmp = OUTPUT_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(existing, indent=2), encoding="utf-8")
        tmp.replace(OUTPUT_FILE)  # atomic: readers never see a half-written file

    except (OSError, ValueError) as error:
        print("Local tick storage warning:", error)


def on_data(wsapp, message):

    try:
        token = str(message.get("token", ""))

        symbol = SYMBOLS.get(token, token)

        # Angel One prices are represented in paise.
        ltp = message.get("last_traded_price", 0) / 100

        timestamp = message.get("exchange_timestamp")

        if timestamp:
            exchange_time = datetime.fromtimestamp(
                timestamp / 1000,
                tz=timezone.utc
            ).astimezone(IST).isoformat()
        else:
            exchange_time = datetime.now(IST).isoformat()

        tick = {
            "symbol": symbol,
            "token": token,
            "ltp": round(ltp, 2),
            "exchange_time": exchange_time,
            "volume": message.get("volume_trade_for_the_day"),
            "oi": message.get("open_interest"),
            "buy_quantity": message.get("total_buy_quantity"),
            "sell_quantity": message.get("total_sell_quantity"),
            "open": paise_to_rupees(message.get("open_price_of_the_day")),
            "high": paise_to_rupees(message.get("high_price_of_the_day")),
            "low": paise_to_rupees(message.get("low_price_of_the_day")),
            "close": paise_to_rupees(message.get("closed_price"))
        }

        save_tick(tick)

        print(
            f"{exchange_time} | "
            f"{symbol:16} | "
            f"LTP: ₹{ltp:.2f} | "
            f"OI: {tick['oi']} | "
            f"Volume: {tick['volume']}"
        )

    except Exception as error:
        print("Tick processing error:", error)


def on_open(wsapp):

    print("\nWebSocket connected successfully.")

    contracts = load_contracts()

    pe_token = str(contracts["PE"]["token"])
    ce_token = str(contracts["CE"]["token"])

    print("Subscribing to NIFTY spot and options...")

    sws.subscribe(
        "NIFTYMONITOR",
        3,
        [
            {
                "exchangeType": 1,
                "tokens": ["99926000"]
            },
            {
                "exchangeType": 2,
                "tokens": [pe_token, ce_token]
            }
        ]
    )

    print("Subscription request submitted.")
    print("Waiting for three instruments...")


def on_error(wsapp, error):

    print("WebSocket error:", error)


def on_close(wsapp):

    print("WebSocket connection closed.")


if __name__ == "__main__":

    try:
        client, jwt, feed = authenticate()

        contracts = load_contracts()

        # Use verified tokens, not manually invented tokens.
        SYMBOLS["64154"] = contracts["PE"]["symbol"]
        SYMBOLS["64153"] = contracts["CE"]["symbol"]

        sws = SmartWebSocketV2(
            jwt,
            ANGEL_API_KEY,
            ANGEL_CLIENT_CODE,
            feed,
            max_retry_attempt=2,
            retry_strategy=0,
            retry_delay=10
        )

        sws.on_open = on_open
        sws.on_data = on_data
        sws.on_error = on_error
        sws.on_close = on_close

        print("Starting live market connection...")
        sws.connect()

    except KeyboardInterrupt:
        print("\nStopping market feed...")

        try:
            sws.close_connection()
        except Exception:
            pass

    except Exception as error:
        print("CONNECTION FAILED:", error)
