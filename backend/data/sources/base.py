"""Price data source interface.

Implement this interface to plug in a different market data provider
(e.g. a paid/licensed source) without changing the rest of the pipeline.
"""

from __future__ import annotations

from typing import Protocol

import pandas as pd


class PriceSource(Protocol):
    """A source that can return historical daily prices for a symbol."""

    name: str

    def fetch_close_prices(self, symbol: str, start_date: str, end_date: str) -> pd.DataFrame:
        """Fetch historical prices for a symbol.

        Args:
            symbol: Provider-specific ticker symbol (e.g. "RELIANCE.NS", "AAPL").
            start_date: Inclusive start date as YYYY-MM-DD.
            end_date: Exclusive/end date as YYYY-MM-DD (provider semantics may vary).

        Returns:
            A pandas DataFrame indexed by date with at least a ``Close`` column.
            If the provider supports corporate-action-adjusted prices, also
            include an ``Adj Close`` column.

        Raises:
            ValueError: If no usable price data is available.
        """
        ...
