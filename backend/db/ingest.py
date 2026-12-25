"""Idempotent ingest of fetched price data into TimescaleDB."""

from __future__ import annotations

from decimal import Decimal

from psycopg import Connection

from .connection import connect


def upsert_symbol(
    conn: Connection,
    ticker: str,
    exchange: str,
    market: str,
    currency: str,
    name: str | None = None,
    instrument_type: str = "stock",
) -> int:
    """Insert or update a symbol and return its database id."""
    if instrument_type not in ("stock", "index"):
        raise ValueError(f"Unsupported instrument_type: {instrument_type}")
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO symbols (ticker, exchange, market, currency, name, instrument_type)
            VALUES (%s, %s, %s, %s, %s, %s)
            ON CONFLICT (ticker, exchange) DO UPDATE
            SET market = EXCLUDED.market,
                currency = EXCLUDED.currency,
                name = COALESCE(EXCLUDED.name, symbols.name),
                instrument_type = EXCLUDED.instrument_type
            RETURNING id
            """,
            (ticker, exchange, market, currency, name, instrument_type),
        )
        return int(cur.fetchone()[0])


def insert_daily_prices(
    conn: Connection,
    symbol_id: int,
    dates: list[str],
    closes: list[float],
    adj_closes: list[float],
    source: str,
) -> int:
    """Insert price rows; existing (symbol_id, date) rows are refreshed.

    Returns the number of rows affected by the statement.
    """
    if not (len(dates) == len(closes) == len(adj_closes)):
        raise ValueError("dates, closes and adj_closes must have equal length")

    rows = [
        (symbol_id, date, Decimal(str(close)), Decimal(str(adj_close)), source)
        for date, close, adj_close in zip(dates, closes, adj_closes)
    ]

    with conn.cursor() as cur:
        cur.executemany(
            """
            INSERT INTO daily_prices (symbol_id, date, close, adj_close, source)
            VALUES (%s, %s, %s, %s, %s)
            ON CONFLICT (symbol_id, date) DO UPDATE
            SET close = EXCLUDED.close,
                adj_close = EXCLUDED.adj_close,
                source = EXCLUDED.source,
                fetched_at = NOW()
            """,
            rows,
        )
        return int(cur.rowcount)


def count_daily_prices(conn: Connection, symbol_id: int) -> int:
    """Count stored price rows for a symbol."""
    with conn.cursor() as cur:
        cur.execute("SELECT COUNT(*) FROM daily_prices WHERE symbol_id = %s", (symbol_id,))
        return int(cur.fetchone()[0])


def existing_tickers() -> set[str]:
    """Return tickers already registered in the symbols table."""
    with connect() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT ticker FROM symbols")
            return {str(row[0]) for row in cur.fetchall()}


def ingest_fetch_result(
    result: dict,
    *,
    exchange: str,
    market: str,
    currency: str,
    name: str | None = None,
    instrument_type: str = "stock",
) -> dict:
    """Ingest a result dict from fetch_history() into the database."""
    dates = result["dates"]
    closes = result["closes"]
    adj_closes = result["adj_closes"]

    with connect() as conn:
        symbol_id = upsert_symbol(
            conn,
            ticker=result["symbol"],
            exchange=exchange,
            market=market,
            currency=currency,
            name=name,
            instrument_type=instrument_type,
        )
        inserted = insert_daily_prices(
            conn,
            symbol_id=symbol_id,
            dates=dates,
            closes=closes,
            adj_closes=adj_closes,
            source=result.get("source", "unknown"),
        )
        total = count_daily_prices(conn, symbol_id)

    return {
        "symbol": result["symbol"],
        "symbol_id": symbol_id,
        "inserted": inserted,
        "total_rows": total,
    }
