"""Read-only database helpers for the API.

Uses backend.db.connection.connect() (env-configured). Never expose credentials.
"""

from __future__ import annotations

from datetime import date
from typing import Any

import psycopg

from backend.db.connection import connect
from backend.api.price_events import PriceEventsUnavailableError, apply_price_events, load_price_events


class DatabaseUnavailableError(RuntimeError):
    """Raised when the database cannot be reached or queried."""


class PriceEventsNotReadyError(RuntimeError):
    """Raised when additive price-event metadata is missing/empty."""


def _db_error(exc: Exception) -> DatabaseUnavailableError:
    # Intentionally omit exception details that could contain connection/credential info.
    return DatabaseUnavailableError("Database unavailable; check TimescaleDB/Postgres connection.")


def check_db() -> None:
    try:
        with connect() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1")
                cur.fetchone()
    except Exception as exc:  # noqa: BLE001 - must not leak connection details
        raise _db_error(exc) from None


def list_symbols() -> list[dict[str, Any]]:
    try:
        with connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT ticker, exchange, market, currency, name, instrument_type
                    FROM symbols
                    ORDER BY ticker, exchange
                    """
                )
                rows = cur.fetchall()
    except Exception as exc:  # noqa: BLE001
        raise _db_error(exc) from None
    return [
        {
            "ticker": row[0],
            "exchange": row[1],
            "market": row[2],
            "currency": row[3],
            "name": row[4],
            "instrument_type": row[5],
        }
        for row in rows
    ]


def get_symbol(ticker: str) -> dict[str, Any] | None:
    try:
        with connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT id, ticker, exchange, market, currency, name, instrument_type
                    FROM symbols
                    WHERE UPPER(ticker) = UPPER(%s)
                    ORDER BY ticker
                    LIMIT 1
                    """,
                    (ticker,),
                )
                row = cur.fetchone()
    except Exception as exc:  # noqa: BLE001
        raise _db_error(exc) from None
    if row is None:
        return None
    return {
        "id": int(row[0]),
        "ticker": row[1],
        "exchange": row[2],
        "market": row[3],
        "currency": row[4],
        "name": row[5],
        "instrument_type": row[6],
    }


def get_prices(
    symbol_id: int,
    start: date | None = None,
    end: date | None = None,
) -> list[dict[str, Any]]:
    clauses = ["symbol_id = %s"]
    params: list[Any] = [symbol_id]
    if start is not None:
        clauses.append("date >= %s")
        params.append(start)
    if end is not None:
        clauses.append("date <= %s")
        params.append(end)
    where = " AND ".join(clauses)
    query = f"""
        SELECT s.ticker, p.date, p.close, p.adj_close
        FROM daily_prices p
        JOIN symbols s ON s.id = p.symbol_id
        WHERE {where.replace('symbol_id', 'p.symbol_id').replace('date >=', 'p.date >=').replace('date <=', 'p.date <=')}
        ORDER BY p.date ASC
    """
    try:
        with connect() as conn:
            with conn.cursor() as cur:
                cur.execute(query, params)
                rows = cur.fetchall()
                ticker = rows[0][0] if rows else None
                if ticker is None:
                    cur.execute("SELECT ticker FROM symbols WHERE id = %s", (symbol_id,))
                    trow = cur.fetchone()
                    ticker = trow[0] if trow else ""
                events = load_price_events(conn)
    except PriceEventsUnavailableError as exc:
        raise PriceEventsNotReadyError(str(exc)) from None
    except Exception as exc:  # noqa: BLE001
        raise _db_error(exc) from None
    base = [
        {
            "date": row[1].isoformat() if hasattr(row[1], "isoformat") else str(row[1]),
            "close": float(row[2]),
            "adj_close": float(row[3]),
        }
        for row in rows
    ]
    applied = apply_price_events(str(ticker), base, events)
    return applied["prices"]


def get_recent_adj_closes(symbol_id: int, limit: int) -> list[dict[str, Any]]:
    """Return the most recent adjusted closes in ascending date order."""
    return get_recent_adjusted_close_series(symbol_id, limit)["prices"]


def get_recent_adjusted_close_series(symbol_id: int, limit: int) -> dict[str, Any]:
    """Return recent adjusted closes after read-time price events.

    Fetches extra history so skipped rows / excluded returns inside the trailing
    window do not reduce usable returns below the requested amount. The 252-return
    requirement is enforced by the caller; truly short histories still fail there.
    """
    # Buffer covers skipped rows and excluded return-end dates inside the window.
    fetch_limit = max(limit + 60, int(limit * 1.25))
    try:
        with connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT s.ticker, recent.date, recent.adj_close
                    FROM (
                        SELECT symbol_id, date, adj_close
                        FROM daily_prices
                        WHERE symbol_id = %s
                        ORDER BY date DESC
                        LIMIT %s
                    ) recent
                    JOIN symbols s ON s.id = recent.symbol_id
                    ORDER BY recent.date ASC
                    """,
                    (symbol_id, fetch_limit),
                )
                rows = cur.fetchall()
                ticker = rows[0][0] if rows else None
                if ticker is None:
                    cur.execute("SELECT ticker FROM symbols WHERE id = %s", (symbol_id,))
                    trow = cur.fetchone()
                    ticker = trow[0] if trow else ""
                events = load_price_events(conn)
    except PriceEventsUnavailableError as exc:
        raise PriceEventsNotReadyError(str(exc)) from None
    except Exception as exc:  # noqa: BLE001
        raise _db_error(exc) from None
    base = [
        {
            "date": row[1].isoformat() if hasattr(row[1], "isoformat") else str(row[1]),
            "adj_close": float(row[2]),
        }
        for row in rows
    ]
    applied = apply_price_events(str(ticker), base, events)
    prices_all = applied["prices"]
    excluded_all = set(applied.get("excluded_return_dates", []))

    # Select the most recent window that yields `limit-1` usable returns
    # (i.e. `limit` prices with excluded returns accounted for).
    needed_returns = max(0, limit - 1)
    chosen = prices_all
    if len(prices_all) > limit:
        # Walk left boundary backward until we have enough usable returns.
        chosen = prices_all[-limit:]
        start_idx = max(0, len(prices_all) - limit)
        # If exclusions removed returns in the trimmed tail, expand left.
        def usable_returns(window: list[dict[str, Any]]) -> int:
            if len(window) < 2:
                return 0
            n = len(window) - 1
            for i in range(len(window) - 1):
                if window[i + 1]["date"] in excluded_all:
                    n -= 1
            return n

        # Expand left until enough usable returns or no more data.
        while start_idx > 0 and usable_returns(prices_all[start_idx:]) < needed_returns:
            start_idx -= 1
        candidate = prices_all[start_idx:]
        # If still too many prices but enough usable returns, trim from left keeping enough.
        if len(candidate) > limit:
            # trim from left while keeping usable returns >= needed_returns
            left = 0
            # candidate is suffix starting at start_idx; try to make it exactly limit-ish
            # Prefer last `limit + excluded_count_in_tail` prices.
            extra = sum(1 for p in candidate if p["date"] in excluded_all)
            keep = min(len(candidate), limit + extra)
            candidate = candidate[-keep:]
        chosen = candidate

    window_dates = {p["date"] for p in chosen}
    excluded = [d for d in applied["excluded_return_dates"] if d in window_dates]
    warnings = list(applied["warnings"])
    # report only if truly insufficient after using full buffer
    usable = 0
    if len(chosen) >= 2:
        usable = (len(chosen) - 1) - sum(1 for i in range(len(chosen)-1) if chosen[i+1]["date"] in excluded_all)
    if usable < needed_returns:
        warnings.append(
            f"Only {usable} usable daily returns available after price-event adjustments (requested {needed_returns})."
        )
    # avoid duplicate warnings
    seen=set(); uniq=[]
    for w in warnings:
        if w not in seen: uniq.append(w); seen.add(w)
    return {
        "ticker": str(ticker),
        "prices": chosen,
        "warnings": uniq,
        "excluded_return_dates": excluded,
        "not_comparable_window": bool(applied["not_comparable_window"]),
    }
