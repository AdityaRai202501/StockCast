"""Fetch one symbol and ingest it into TimescaleDB (idempotent)."""

from __future__ import annotations

import argparse
import json
import os
import sys

from dotenv import load_dotenv

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from backend.data.fetch_data import fetch_history
from backend.data.sources.yfinance_source import YFinanceSource
from backend.db.ingest import ingest_fetch_result

load_dotenv()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("symbol", help='Provider ticker, e.g. "RELIANCE.NS"')
    parser.add_argument("start", help="Start date YYYY-MM-DD")
    parser.add_argument("end", help="End date YYYY-MM-DD")
    parser.add_argument("--exchange", default=os.getenv("DEFAULT_EXCHANGE", "NSE"))
    parser.add_argument("--market", default=os.getenv("DEFAULT_MARKET", "IN"), choices=["IN", "US"])
    parser.add_argument("--currency", default=os.getenv("DEFAULT_CURRENCY", "INR"), choices=["INR", "USD"])
    parser.add_argument("--name", default=None)
    parser.add_argument("--prices-file", default=None)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    prices_file = args.prices_file or os.path.join(
        "data", f"{args.symbol.replace('.', '_')}_{args.start}_{args.end}.csv"
    )

    result = fetch_history(
        args.symbol,
        args.start,
        args.end,
        prices_file=prices_file,
        source=YFinanceSource(),
    )
    summary = ingest_fetch_result(
        result,
        exchange=args.exchange,
        market=args.market,
        currency=args.currency,
        name=args.name,
    )
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
