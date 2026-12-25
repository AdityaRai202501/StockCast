 -- StockCast database schema (TimescaleDB / PostgreSQL 17).
--
-- Design:
--   - symbols is a dimension/lookup table for tickers per exchange.
--   - daily_prices is a TimescaleDB hypertable on `date`.
--   - (symbol_id, date) is a composite primary key so reruns do not duplicate rows.
--     TimescaleDB requires unique/primary keys on a hypertable to include the
--     partitioning column (`date`).
--   - Prices are NUMERIC for exact decimal storage.
--
-- NOTE: If an earlier version of daily_prices already exists (with an `id`
-- primary key), drop it before running this file:
--   DROP TABLE IF EXISTS daily_prices;

CREATE TABLE IF NOT EXISTS symbols (
    id          BIGSERIAL PRIMARY KEY,
    ticker      TEXT NOT NULL,
    exchange    TEXT NOT NULL,
    market      TEXT NOT NULL CHECK (market IN ('IN', 'US')),
    currency    TEXT NOT NULL CHECK (currency IN ('INR', 'USD')),
    name        TEXT,
    instrument_type TEXT NOT NULL DEFAULT 'stock' CHECK (instrument_type IN ('stock', 'index')),
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (ticker, exchange)
);

-- Idempotent upgrade for databases created before instrument_type existed.
ALTER TABLE symbols ADD COLUMN IF NOT EXISTS instrument_type TEXT NOT NULL DEFAULT 'stock';
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'symbols_instrument_type_check'
    ) THEN
        ALTER TABLE symbols
            ADD CONSTRAINT symbols_instrument_type_check
            CHECK (instrument_type IN ('stock', 'index'));
    END IF;
END
$$;

CREATE TABLE IF NOT EXISTS daily_prices (
    symbol_id   BIGINT NOT NULL REFERENCES symbols(id) ON DELETE CASCADE,
    date        DATE NOT NULL,
    close       NUMERIC(18, 6) NOT NULL CHECK (close > 0),
    adj_close   NUMERIC(18, 6) NOT NULL CHECK (adj_close > 0),
    volume      BIGINT,
    source      TEXT,
    fetched_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (symbol_id, date)
);

-- Convert to a hypertable. Safe to run more than once using the catalog check.
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM timescaledb_information.hypertables
        WHERE hypertable_name = 'daily_prices'
    ) THEN
        PERFORM create_hypertable(
            'daily_prices',
            'date',
            if_not_exists => TRUE,
            migrate_data => TRUE
        );
    END IF;
END
$$;

-- Additional index for "latest prices per symbol" queries.
-- The composite primary key already covers (symbol_id, date), but this makes
-- the descending date order explicit for that access pattern.
CREATE INDEX IF NOT EXISTS daily_prices_symbol_date_idx
    ON daily_prices (symbol_id, date DESC);

-- Additive read-time data quality/corporate-action events.
-- Never used to mutate daily_prices; backtests read raw data.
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
);

-- Stage 2 screener: computed per-stock metrics with as-of date.
-- Safe to rerun (upsert by ticker); never modifies daily_prices or backtests.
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
);
