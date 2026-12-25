"""Fetch configured NSE symbols and ingest them into TimescaleDB.

The config uses an inclusive end date. yfinance treats its end date as
exclusive, so this script adds one day when calling the price source.

Configs may use either a legacy `symbols` list of ticker strings or an
`instruments` list of objects with `ticker`, `instrument_type` and `name`.
`protected_tickers` are never fetched, and `skip_existing` skips tickers
already present in the database so reruns are safe and idempotent.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import date, timedelta
from pathlib import Path

from dotenv import load_dotenv

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from backend.data.fetch_data import fetch_history
from backend.data.sources.yfinance_source import YFinanceSource
from backend.db.ingest import existing_tickers, ingest_fetch_result
from backend.db.migrate import ensure_stage1_schema

load_dotenv()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--config",
        default="backend/config/nse_stocks.json",
        help="Path to the NSE stock config JSON file.",
    )
    return parser.parse_args()


def exclusive_end_date(end_date_inclusive: str) -> str:
    """Convert an inclusive YYYY-MM-DD end date to an exclusive one."""
    end = date.fromisoformat(end_date_inclusive)
    return (end + timedelta(days=1)).isoformat()


def csv_stem(ticker: str) -> str:
    """Build a filesystem-safe stem for a ticker's cached CSV."""
    return re.sub(r"[^A-Za-z0-9]+", "_", ticker).strip("_")


def instruments_from_config(config: dict) -> list[dict]:
    """Return normalized instrument entries from either config format."""
    if "instruments" in config:
        return [
            {
                "ticker": entry["ticker"],
                "name": entry.get("name"),
                "instrument_type": entry.get("instrument_type", "stock"),
            }
            for entry in config["instruments"]
        ]
    return [
        {"ticker": ticker, "name": None, "instrument_type": "stock"}
        for ticker in config["symbols"]
    ]


def main() -> int:
    args = parse_args()
    config_path = Path(args.config)
    config = json.loads(config_path.read_text())

    start_date = config["start_date"]
    end_date_inclusive = config["end_date"]
    provider_end_date = exclusive_end_date(end_date_inclusive)

    exchange = config["exchange"]
    market = config["market"]
    currency = config["currency"]
    protected = {t.upper() for t in config.get("protected_tickers", [])}
    skip_existing = bool(config.get("skip_existing", False))
    instruments = instruments_from_config(config)

    if skip_existing:
        ensure_stage1_schema()
        already_stored = existing_tickers()
    else:
        already_stored = set()

    results = []
    skipped_protected = []
    skipped_existing = []
    for item in instruments:
        ticker = item["ticker"]
        if ticker.upper() in protected:
            skipped_protected.append(ticker)
            continue
        if skip_existing and ticker.upper() in already_stored:
            skipped_existing.append(ticker)
            continue

        prices_file = Path("data") / f"{csv_stem(ticker)}_{start_date}_{end_date_inclusive}.csv"
        try:
            result = fetch_history(
                ticker,
                start_date,
                provider_end_date,
                prices_file=str(prices_file),
                source=YFinanceSource(),
            )
            summary = ingest_fetch_result(
                result,
                exchange=exchange,
                market=market,
                currency=currency,
                name=item["name"],
                instrument_type=item["instrument_type"],
            )
            summary["ok"] = True
            summary["instrument_type"] = item["instrument_type"]
            summary["trading_days_fetched"] = result["stats"]["trading_days"]
        except Exception as exc:
            summary = {
                "ok": False,
                "symbol": ticker,
                "instrument_type": item["instrument_type"],
                "error": f"{type(exc).__name__}: {exc}",
            }
        results.append(summary)

    print(
        json.dumps(
            {
                "exchange": exchange,
                "start_date": start_date,
                "end_date_inclusive": end_date_inclusive,
                "provider_end_date": provider_end_date,
                "succeeded": sum(1 for r in results if r["ok"]),
                "failed": sum(1 for r in results if not r["ok"]),
                "skipped_protected": skipped_protected,
                "skipped_existing": skipped_existing,
                "results": results,
            },
            indent=2,
        )
    )
    return 1 if any(not r["ok"] for r in results) else 0


if __name__ == "__main__":
    raise SystemExit(main())
