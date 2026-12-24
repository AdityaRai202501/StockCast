"""Historical data fetcher for the web/backend pipeline.

The data provider is swappable via the PriceSource interface so yfinance can
be replaced later with a paid/licensed source without changing callers.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from .sources.base import PriceSource
from .sources.yfinance_source import YFinanceSource

PRICES_FILE = "prices.csv"


def _normalize_price_frame(df: pd.DataFrame) -> pd.DataFrame:
    """Validate/normalize a provider DataFrame into Close/Adj Close columns."""
    if df is None or df.empty:
        raise ValueError("No data returned. Check the symbol name / date range.")

    # Some providers may return MultiIndex columns.
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)

    if "Close" not in df.columns:
        raise ValueError("Downloaded data does not contain a Close column.")

    price_df = df[["Close"]].copy()
    if "Adj Close" in df.columns:
        price_df["Adj Close"] = df["Adj Close"]
    else:
        # Paid/provider sources without an adjusted series can still be used;
        # we treat raw close as adjusted and make that explicit in metadata.
        price_df["Adj Close"] = price_df["Close"]

    price_df = price_df.dropna()
    if price_df.empty:
        raise ValueError("No close prices in the requested date range.")

    # Ensure index is datetime-like and sorted for stable return calculations.
    if not isinstance(price_df.index, pd.DatetimeIndex):
        price_df.index = pd.to_datetime(price_df.index)
    price_df = price_df.sort_index()

    return price_df


def fetch_history(
    symbol: str,
    start_date: str,
    end_date: str,
    prices_file: str = PRICES_FILE,
    source: PriceSource | None = None,
):
    """Download prices, compute drift/volatility and save a CSV.

    CSV columns are Date, Close, Adj Close (the C++ CLI only reads the second
    column, so it continues to work with the older Date,Close format).

    Args:
        symbol: Ticker symbol understood by the selected source.
        start_date: Start date (YYYY-MM-DD).
        end_date: End date (YYYY-MM-DD).
        prices_file: Output CSV path.
        source: Price data provider. Defaults to YFinanceSource().

    Returns:
        A JSON-serialisable dict with dates, closes, adj_closes and statistics.
    """
    provider = source or YFinanceSource()
    df = _normalize_price_frame(provider.fetch_close_prices(symbol, start_date, end_date))

    log_returns = np.log(df["Adj Close"] / df["Adj Close"].shift(1)).dropna()
    if log_returns.empty:
        raise ValueError("Need at least two prices to compute returns.")

    mu = log_returns.mean()
    sigma = log_returns.std()
    s0 = float(df["Close"].iloc[-1])

    Path(prices_file).parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(prices_file, header=True)

    return {
        "symbol": symbol,
        "source": getattr(provider, "name", provider.__class__.__name__),
        "start_date": start_date,
        "end_date": end_date,
        "dates": [d.strftime("%Y-%m-%d") for d in df.index],
        "closes": [float(v) for v in df["Close"]],
        "adj_closes": [float(v) for v in df["Adj Close"]],
        "stats": {
            "trading_days": len(df),
            "start_price": float(df["Close"].iloc[0]),
            "end_price": s0,
            "daily_volatility": float(sigma * 100),
            "annual_volatility": float(sigma * np.sqrt(252) * 100),
            "daily_mean_return": float(mu * 100),
            "S0": s0,
            "mu": float(mu),
            "sigma": float(sigma),
        },
    }
