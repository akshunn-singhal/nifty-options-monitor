
import json
from config import DATA_DIR

MASTER_FILE = DATA_DIR / "instruments.json"

def main():

    print("Searching Angel One instrument master...")

    with open(MASTER_FILE, "r", encoding="utf-8") as f:
        instruments = json.load(f)

    matches = []

    for item in instruments:

        if item.get("exch_seg") != "NSE":
            continue

        symbol = str(item.get("symbol", "")).upper()
        name = str(item.get("name", "")).upper()
        instrument_type = str(
            item.get("instrumenttype", "")
        ).upper()

        if (
            "NIFTY" in symbol
            or "NIFTY" in name
        ):
            if instrument_type in ("AMXIDX", ""):
                matches.append(item)

    if not matches:
        print("No NIFTY index candidates found.")
        return

    print("\nNIFTY INDEX CANDIDATES")
    print("-" * 60)

    for item in matches:
        print("Symbol:", item.get("symbol"))
        print("Name:", item.get("name"))
        print("Token:", item.get("token"))
        print("Exchange:", item.get("exch_seg"))
        print("Type:", item.get("instrumenttype"))
        print("-" * 60)

if __name__ == "__main__":
    main()
