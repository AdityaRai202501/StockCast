"""YFinance-backed price source (swappable implementation)."""

from __future__ import annotations

import pandas as pd
import yfinance as yf

from .base import PriceSource


class YFinanceSource:
    """Fetch historical close prices using yfinance."""

    name = "yfinance"

    def fetch_close_prices(self, symbol: str, start_date: str, end_date: str) -> pd.DataFrame:
        df = yf.download(
            symbol,
            start=start_date,
            end=end_date,
            progress=False,
            threads=False,
            auto_adjust=False,
        )

        if df is None or df.empty:
            raise ValueError("No data returned. Check the symbol name / date range.")

        # yfinance may return MultiIndex columns (e.g. ("Close", "RELIANCE.NS"))
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)

        if "Close" not in df.columns:
            raise ValueError("Downloaded data does not contain a Close column.")

        cols = ["Close"]
        if "Adj Close" in df.columns:
            cols.append("Adj Close")

        df = df[cols].dropna()
        if df.empty:
            raise ValueError("No close prices in the requested date range.")

        return df
