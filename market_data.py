
import json
from datetime import datetime, time
from zoneinfo import ZoneInfo

from config import DATA_DIR

IST = ZoneInfo("Asia/Kolkata")
TICK_FILE = DATA_DIR / "live_ticks.json"

MAX_TICK_AGE = 15


def get_market_status():

    now = datetime.now(IST)

    if now.weekday() >= 5:
        return "MARKET_CLOSED"

    current_time = now.time()

    if current_time < time(9, 15):
        return "PRE_OPEN"

    if current_time <= time(15, 30):
        return "MARKET_OPEN"

    return "MARKET_CLOSED"


def get_live_data():

    if not TICK_FILE.exists():
        return None, "NO_DATA"

    try:
        data = json.loads(
            TICK_FILE.read_text(encoding="utf-8")
        )

        now = datetime.now(IST)
        validated = {}

        for symbol, tick in data.items():

            timestamp = datetime.fromisoformat(
                tick["exchange_time"]
            )

            age = (now - timestamp).total_seconds()

            validated[symbol] = {
                **tick,
                "age_seconds": round(age, 1),
                "fresh": 0 <= age <= MAX_TICK_AGE
            }

        return validated, "OK"

    except Exception as error:
        return None, str(error)


def main():

    market = get_market_status()

    print("Market status:", market)

    data, status = get_live_data()

    if not data:
        print("Data status:", status)
        return

    for symbol, tick in data.items():

        print("\n", symbol)
        print("Premium:", tick["ltp"])
        print("Tick age:", tick["age_seconds"], "seconds")
        print("Fresh:", tick["fresh"])

        if market != "MARKET_OPEN":
            print("WARNING: Regular derivatives market is not open.")

        elif not tick["fresh"]:
            print("WARNING: Stale quote. Do not use for decisions.")

        else:
            print("Quote passed basic freshness validation.")


if __name__ == "__main__":
    main()
