"""Idempotent schema migrations for Stage 1 screener expansion."""

from __future__ import annotations

from .connection import connect


def ensure_stage1_schema() -> None:
    """Add symbols.instrument_type if missing; existing rows default to 'stock'."""
    with connect() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "ALTER TABLE symbols ADD COLUMN IF NOT EXISTS instrument_type "
                "TEXT NOT NULL DEFAULT 'stock'"
            )
            cur.execute(
                """
                DO $$
                BEGIN
                    IF NOT EXISTS (
                        SELECT 1 FROM pg_constraint
                        WHERE conname = 'symbols_instrument_type_check'
                    ) THEN
                        ALTER TABLE symbols
                            ADD CONSTRAINT symbols_instrument_type_check
                            CHECK (instrument_type IN ('stock', 'index'));
                    END IF;
                END
                $$;
                """
            )
        conn.commit()
    ensure_price_events_schema()


def ensure_price_events_schema() -> None:
    """Create additive price_events table. Never mutates daily_prices."""
    with connect() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS price_events (
                    id          BIGSERIAL PRIMARY KEY,
                    ticker      TEXT NOT NULL,
                    event_date  DATE NOT NULL,
                    type        TEXT NOT NULL,
                    factor      NUMERIC(18, 8),
                    action      TEXT NOT NULL,
                    source_url  TEXT,
                    note        TEXT,
                    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                    UNIQUE (ticker, event_date, type, action)
                )
                """
            )
        conn.commit()


def seed_default_price_events() -> None:
    """Idempotent seed for known Stage 1 data issues (additive metadata only)."""
    events = [
        # 2026-01-15 NSE CM holiday (Municipal Corporation Election - Maharashtra): skip row on read.
        ("*", "2026-01-15", "holiday_non_trading", None, "skip_row",
         "https://www.nseindia.com/resources/exchange-communication-holidays",
         "NSE CM holiday master: Municipal Corporation Election - Maharashtra (2026-01-15). Stored rows exist for 50 stocks; ^NSEI missing. Row excluded from read paths."),
        # TRENT bonus 1:2 adjustment mis-timed by provider (effective around 2026-01-01, actual ex/record 2026-06-04).
        ("TRENT.NS", "2026-01-01", "bonus_adjustment_timing", 1.5, "scale_before_date",
         "https://nsearchives.nseindia.in/corporate/TRENT_06052026163140_SE-intimation-revised_record_date_for_dividend.pdf",
         "NSE bhavcopy shows close 4279.00 (2025-12-31), 4297.40 (2026-01-01), 4409.60 (2026-01-02); stored adjusted series is deflated by 1.5 from 2026-01-01 onward. Read-time fix divides pre-2026-01-01 prices by 1.5 to keep a continuous series (S0 remains current adjusted scale)."),
        # Confirmed demergers: exclude return crossing the effective date from forecast/metric windows.
        ("RELIANCE.NS", "2023-07-20", "demerger", None, "not_comparable",
         "https://www.nseindia.com/get-quotes/equity?symbol=RELIANCE",
         "Jio Financial demerger effective 2023-07-20 (NSE corporate action). Exclude return crossing date for comparability; raw data unchanged."),
        ("ITC.NS", "2025-01-06", "demerger", None, "not_comparable",
         "https://www.nseindia.com/get-quotes/equity?symbol=ITC",
         "ITC Hotels demerger effective 2025-01-06 (NSE corporate action). Exclude return crossing date for comparability; raw data unchanged."),
        ("TMPV.NS", "2025-10-14", "demerger", None, "not_comparable",
         "https://www.nseindia.com/get-quotes/equity?symbol=TMPV",
         "Tata Motors PV/CV demerger effective 2025-10-14 (NSE corporate action). Exclude return crossing date for comparability; raw data unchanged."),
        ("HINDUNILVR.NS", "2025-12-05", "demerger", None, "not_comparable",
         "https://www.nseindia.com/get-quotes/equity?symbol=HINDUNILVR",
         "HUL/Kwality Wall's ice-cream demerger effective 2025-12-05 (NSE corporate action). Exclude return crossing date for comparability; raw data unchanged."),
    ]
    with connect() as conn:
        with conn.cursor() as cur:
            for ticker, event_date, type_, factor, action, source_url, note in events:
                cur.execute(
                    """
                    INSERT INTO price_events (ticker, event_date, type, factor, action, source_url, note)
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (ticker, event_date, type, action) DO UPDATE
                    SET factor = EXCLUDED.factor,
                        source_url = EXCLUDED.source_url,
                        note = EXCLUDED.note
                    """,
                    (ticker, event_date, type_, factor, action, source_url, note),
                )
        conn.commit()


def ensure_screener_metrics_schema() -> None:
    """Create additive Stage 2 screener_metrics table. Never mutates daily_prices."""
    with connect() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS screener_metrics (
                    ticker              TEXT PRIMARY KEY,
                    exchange            TEXT NOT NULL,
                    currency            TEXT NOT NULL,
                    as_of_date          DATE NOT NULL,
                    computed_at         TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                    return_1m_pct       DOUBLE PRECISION,
                    return_1m_start     DATE,
                    return_1m_reason    TEXT,
                    return_1y_pct       DOUBLE PRECISION,
                    return_1y_start     DATE,
                    return_1y_reason    TEXT,
                    return_5y_pct       DOUBLE PRECISION,
                    return_5y_start     DATE,
                    return_5y_reason    TEXT,
                    volatility_ann_pct  DOUBLE PRECISION,
                    volatility_reason   TEXT,
                    volatility_note     TEXT,
                    max_drawdown_1y_pct DOUBLE PRECISION,
                    max_drawdown_start  DATE,
                    max_drawdown_reason TEXT,
                    beta_nifty50        DOUBLE PRECISION,
                    beta_reason         TEXT,
                    beta_note           TEXT,
                    var_95_20d_pct      DOUBLE PRECISION,
                    cvar_95_20d_pct     DOUBLE PRECISION,
                    var_95_20d          DOUBLE PRECISION,
                    cvar_95_20d         DOUBLE PRECISION,
                    var_cvar_reason     TEXT,
                    var_cvar_note       TEXT
                )
                """
            )
        conn.commit()


if __name__ == "__main__":
    ensure_stage1_schema()
    ensure_price_events_schema()
    seed_default_price_events()
    ensure_screener_metrics_schema()
    print("Stage 1/2 schema ready")
