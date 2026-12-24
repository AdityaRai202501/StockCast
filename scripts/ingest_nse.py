"""Fetch configured NSE symbols and ingest them into TimescaleDB.

The config uses an inclusive end date. yfinance treats its end date as
exclusive, so this script adds one day when calling the price source.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import date, timedelta
from pathlib import Path

from dotenv import load_dotenv

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from backend.data.fetch_data import fetch_history
from backend.data.sources.yfinance_source import YFinanceSource
from backend.db.ingest import ingest_fetch_result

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
    symbols = config["symbols"]

    results = []
    for ticker in symbols:
        prices_file = Path("data") / f"{ticker.replace('.', '_')}_{start_date}_{end_date_inclusive}.csv"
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
                name=None,
            )
            summary["ok"] = True
            summary["trading_days_fetched"] = result["stats"]["trading_days"]
        except Exception as exc:
            summary = {
                "ok": False,
                "symbol": ticker,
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
                "results": results,
            },
            indent=2,
        )
    )
    return 1 if any(not r["ok"] for r in results) else 0


if __name__ == "__main__":
    raise SystemExit(main())
