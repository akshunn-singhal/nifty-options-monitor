
import json
import requests
from pathlib import Path
from decimal import Decimal

from config import DATA_DIR

# Angel One public instrument master
INSTRUMENT_URL = (
    "https://margincalculator.angelone.in/"
    "OpenAPI_File/files/OpenAPIScripMaster.json"
)

EXPIRY = "29DEC2026"
STRIKE = Decimal("26300")

MASTER_FILE = DATA_DIR / "instruments.json"


def normalize_strike(value):
    """Handle Angel One's strike representation."""
    raw = Decimal(str(value))

    # SmartAPI option strikes are commonly represented
    # in paise-like units (strike multiplied by 100).
    if raw > Decimal("100000"):
        raw /= Decimal("100")

    return raw


def download_instruments():
    print("Downloading Angel One instrument master...")

    response = requests.get(
        INSTRUMENT_URL,
        timeout=60,
        headers={"User-Agent": "NiftyOptionsMonitor/1.0"}
    )

    response.raise_for_status()

    instruments = response.json()

    if not isinstance(instruments, list):
        raise ValueError("Unexpected instrument-master format")

    MASTER_FILE.write_text(
        json.dumps(instruments),
        encoding="utf-8"
    )

    print(f"Downloaded {len(instruments):,} instruments.")
    print(f"Saved to: {MASTER_FILE}")

    return instruments


def find_contracts(instruments):
    matches = []

    for item in instruments:
        try:
            if item.get("exch_seg") != "NFO":
                continue

            if item.get("name") != "NIFTY":
                continue

            if item.get("instrumenttype") != "OPTIDX":
                continue

            if item.get("expiry") != EXPIRY:
                continue

            if normalize_strike(item.get("strike", 0)) != STRIKE:
                continue

            if item.get("symbol", "").endswith(("PE", "CE")):
                matches.append(item)

        except (ValueError, TypeError):
            continue

    return matches


def main():
    try:
        instruments = download_instruments()
        matches = find_contracts(instruments)

        if not matches:
            print("\nNo matching contracts found.")
            print("Check expiry format and instrument-master contents.")
            return

        print("\nMATCHING NIFTY CONTRACTS")
        print("-" * 65)

        for item in matches:
            print("Symbol       :", item.get("symbol"))
            print("Token        :", item.get("token"))
            print("Expiry       :", item.get("expiry"))
            print("Strike       :", item.get("strike"))
            print("Option type  :", item.get("symbol", "")[-2:])
            print("Lot size     :", item.get("lotsize"))
            print("-" * 65)

        pe = [
            item for item in matches
            if item.get("symbol", "").endswith("PE")
        ]

        ce = [
            item for item in matches
            if item.get("symbol", "").endswith("CE")
        ]

        if len(pe) == 1 and len(ce) == 1:
            selected = {
                "PE": pe[0],
                "CE": ce[0]
            }

            output_file = DATA_DIR / "selected_contracts.json"
            output_file.write_text(
                json.dumps(selected, indent=4),
                encoding="utf-8"
            )

            print("\nSUCCESS: Both contracts identified.")
            print("Saved to:", output_file)
        else:
            print("\nWARNING: Expected one PE and one CE.")
            print("Do not subscribe until the matches are verified.")

    except requests.RequestException as error:
        print("Download failed:", error)

    except Exception as error:
        print("Error:", error)


if __name__ == "__main__":
    main()
