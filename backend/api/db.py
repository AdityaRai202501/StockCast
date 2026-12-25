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



def get_all_price_events() -> list[Any]:
    """Load additive price events using shared loader (fails if missing/empty)."""
    try:
        with connect() as conn:
            return load_price_events(conn)
    except PriceEventsUnavailableError as exc:
        raise PriceEventsNotReadyError(str(exc)) from None
    except Exception as exc:  # noqa: BLE001
        raise _db_error(exc) from None


def list_stock_symbols() -> list[dict[str, Any]]:
    try:
        with connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT id, ticker, exchange, currency, name, instrument_type
                    FROM symbols
                    WHERE instrument_type = 'stock'
                    ORDER BY ticker
                    """
                )
                rows = cur.fetchall()
    except Exception as exc:  # noqa: BLE001
        raise _db_error(exc) from None
    return [
        {"id": int(r[0]), "ticker": str(r[1]), "exchange": str(r[2]), "currency": str(r[3]), "name": r[4], "instrument_type": str(r[5])}
        for r in rows
    ]


def get_screener_metrics() -> list[dict[str, Any]]:
    try:
        with connect() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT to_regclass('public.screener_metrics')")
                exists = cur.fetchone()[0]
                if exists is None:
                    raise DatabaseUnavailableError(
                        "screener_metrics table is missing; run `python -m backend.db.migrate` and compute metrics"
                    )
                cur.execute(
                    """
                    SELECT ticker, exchange, currency, as_of_date, computed_at,
                           return_1m_pct, return_1m_start, return_1m_reason,
                           return_1y_pct, return_1y_start, return_1y_reason,
                           return_5y_pct, return_5y_start, return_5y_reason,
                           volatility_ann_pct, volatility_reason, volatility_note,
                           max_drawdown_1y_pct, max_drawdown_start, max_drawdown_reason,
                           beta_nifty50, beta_reason, beta_note,
                           var_95_20d_pct, cvar_95_20d_pct, var_95_20d, cvar_95_20d,
                           var_cvar_reason, var_cvar_note
                    FROM screener_metrics
                    ORDER BY ticker
                    """
                )
                rows = cur.fetchall()
    except DatabaseUnavailableError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise _db_error(exc) from None

    def iso(v: Any) -> str | None:
        return v.isoformat() if hasattr(v, "isoformat") else (str(v) if v is not None else None)

    out = []
    for r in rows:
        out.append(
            {
                "ticker": r[0],
                "exchange": r[1],
                "currency": r[2],
                "as_of_date": iso(r[3]),
                "computed_at": iso(r[4]),
                "return_1m": {"value": r[5], "start_date": iso(r[6]), "reason": r[7]},
                "return_1y": {"value": r[8], "start_date": iso(r[9]), "reason": r[10]},
                "return_5y": {"value": r[11], "start_date": iso(r[12]), "reason": r[13]},
                "volatility_ann": {"value": r[14], "reason": r[15], "note": r[16]},
                "max_drawdown_1y": {"value": r[17], "start_date": iso(r[18]), "reason": r[19]},
                "beta_nifty50": {"value": r[20], "reason": r[21], "note": r[22]},
                "var_cvar_95_20d_gbm": {
                    "var_pct": r[23],
                    "cvar_pct": r[24],
                    "var": r[25],
                    "cvar": r[26],
                    "reason": r[27],
                    "note": r[28],
                    "model": "gbm",
                    "days": 20,
                    "sims": 10000,
                    "seed": 42,
                    "mu": 0.0,
                },
            }
        )
    return out


def upsert_screener_metrics(rows: list[dict[str, Any]]) -> None:
    sql = """
        INSERT INTO screener_metrics (
            ticker, exchange, currency, as_of_date, computed_at,
            return_1m_pct, return_1m_start, return_1m_reason,
            return_1y_pct, return_1y_start, return_1y_reason,
            return_5y_pct, return_5y_start, return_5y_reason,
            volatility_ann_pct, volatility_reason, volatility_note,
            max_drawdown_1y_pct, max_drawdown_start, max_drawdown_reason,
            beta_nifty50, beta_reason, beta_note,
            var_95_20d_pct, cvar_95_20d_pct, var_95_20d, cvar_95_20d,
            var_cvar_reason, var_cvar_note
        ) VALUES (
            %(ticker)s, %(exchange)s, %(currency)s, %(as_of_date)s, NOW(),
            %(return_1m_pct)s, %(return_1m_start)s, %(return_1m_reason)s,
            %(return_1y_pct)s, %(return_1y_start)s, %(return_1y_reason)s,
            %(return_5y_pct)s, %(return_5y_start)s, %(return_5y_reason)s,
            %(volatility_ann_pct)s, %(volatility_reason)s, %(volatility_note)s,
            %(max_drawdown_1y_pct)s, %(max_drawdown_start)s, %(max_drawdown_reason)s,
            %(beta_nifty50)s, %(beta_reason)s, %(beta_note)s,
            %(var_95_20d_pct)s, %(cvar_95_20d_pct)s, %(var_95_20d)s, %(cvar_95_20d)s,
            %(var_cvar_reason)s, %(var_cvar_note)s
        )
        ON CONFLICT (ticker) DO UPDATE SET
            exchange = EXCLUDED.exchange,
            currency = EXCLUDED.currency,
            as_of_date = EXCLUDED.as_of_date,
            computed_at = NOW(),
            return_1m_pct = EXCLUDED.return_1m_pct,
            return_1m_start = EXCLUDED.return_1m_start,
            return_1m_reason = EXCLUDED.return_1m_reason,
            return_1y_pct = EXCLUDED.return_1y_pct,
            return_1y_start = EXCLUDED.return_1y_start,
            return_1y_reason = EXCLUDED.return_1y_reason,
            return_5y_pct = EXCLUDED.return_5y_pct,
            return_5y_start = EXCLUDED.return_5y_start,
            return_5y_reason = EXCLUDED.return_5y_reason,
            volatility_ann_pct = EXCLUDED.volatility_ann_pct,
            volatility_reason = EXCLUDED.volatility_reason,
            volatility_note = EXCLUDED.volatility_note,
            max_drawdown_1y_pct = EXCLUDED.max_drawdown_1y_pct,
            max_drawdown_start = EXCLUDED.max_drawdown_start,
            max_drawdown_reason = EXCLUDED.max_drawdown_reason,
            beta_nifty50 = EXCLUDED.beta_nifty50,
            beta_reason = EXCLUDED.beta_reason,
            beta_note = EXCLUDED.beta_note,
            var_95_20d_pct = EXCLUDED.var_95_20d_pct,
            cvar_95_20d_pct = EXCLUDED.cvar_95_20d_pct,
            var_95_20d = EXCLUDED.var_95_20d,
            cvar_95_20d = EXCLUDED.cvar_95_20d,
            var_cvar_reason = EXCLUDED.var_cvar_reason,
            var_cvar_note = EXCLUDED.var_cvar_note
    """
    try:
        with connect() as conn:
            with conn.cursor() as cur:
                cur.executemany(sql, rows)
            conn.commit()
    except Exception as exc:  # noqa: BLE001
        raise _db_error(exc) from None
