"""Read-only database helpers for the API.

Uses backend.db.connection.connect() (env-configured). Never expose credentials.
"""

from __future__ import annotations

from datetime import date
from typing import Any

import psycopg

from backend.db.connection import connect


class DatabaseUnavailableError(RuntimeError):
    """Raised when the database cannot be reached or queried."""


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
                    SELECT ticker, exchange, market, currency, name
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
        }
        for row in rows
    ]


def get_symbol(ticker: str) -> dict[str, Any] | None:
    try:
        with connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT id, ticker, exchange, market, currency, name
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
        SELECT date, close, adj_close
        FROM daily_prices
        WHERE {where}
        ORDER BY date ASC
    """
    try:
        with connect() as conn:
            with conn.cursor() as cur:
                cur.execute(query, params)
                rows = cur.fetchall()
    except Exception as exc:  # noqa: BLE001
        raise _db_error(exc) from None
    return [
        {
            "date": row[0].isoformat() if hasattr(row[0], "isoformat") else str(row[0]),
            "close": float(row[1]),
            "adj_close": float(row[2]),
        }
        for row in rows
    ]


def get_recent_adj_closes(symbol_id: int, limit: int) -> list[dict[str, Any]]:
    """Return the most recent adjusted closes in ascending date order."""
    try:
        with connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT date, adj_close
                    FROM (
                        SELECT date, adj_close
                        FROM daily_prices
                        WHERE symbol_id = %s
                        ORDER BY date DESC
                        LIMIT %s
                    ) recent
                    ORDER BY date ASC
                    """,
                    (symbol_id, limit),
                )
                rows = cur.fetchall()
    except Exception as exc:  # noqa: BLE001
        raise _db_error(exc) from None
    return [
        {
            "date": row[0].isoformat() if hasattr(row[0], "isoformat") else str(row[0]),
            "adj_close": float(row[1]),
        }
        for row in rows
    ]
