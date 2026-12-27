# StockCast

Local quantitative research dashboard for historical adjusted-close prices and model-based simulated price ranges. It stores daily prices in TimescaleDB, runs Monte Carlo simulations in C++, and displays the resulting percentile bands with their assumptions and historical backtest performance through a plain-JavaScript Chart.js dashboard with **Stock**, **Screener** (50-stock risk map + full metrics table) and **Method** views. GBM is the default benchmark; GARCH(1,1) and Merton jump-diffusion are optional and were not adopted. **Statistical simulation tool, not investment advice.**

![StockCast Weather Forecast dashboard](docs/images/dashboard.png)

## Key results (from `RESULTS.md` and `GARCH_RESULTS.md`; original run 2026-12-22, VaR/CVaR added 2026-12-24)

10 NSE stocks, `adj_close`, 1,930 walk-forward origins (2021-12-01 to 2026-11-30), 20-trading-day horizon, 5-day origin step, 10,000 simulations per origin, zero drift, trailing 252-day window (no lookahead):

| Metric | GBM (default) | GARCH full QMLE | GARCH variance-target QMLE |
|---|---:|---:|---:|
| 90% band coverage | 90.2073% | 89.2746% | 89.1192% |
| 2026 partial-year 90% coverage (410 origins) | 83.4146% | 83.4146% | 82.1951% |
| Mean 90% interval score (% of S0, lower is better) | 26.6235% | 26.7007% | 26.6415% |
| Median MAPE vs no-change baseline | 4.7336% vs 4.7264% (**does not beat baseline**) | 4.7345% vs 4.7264% (**does not beat**) | 4.7340% vs 4.7264% (**does not beat**) |

Weak results and caveats shown explicitly:
- **No return-prediction edge:** the zero-drift median does not beat the no-change baseline on overall MAPE for GBM or either GARCH estimator (GBM beats baseline on 4/10 stocks, each GARCH estimator on 3/10).
- **GARCH was not adopted:** under the fixed criterion (interval score lower than GBM's 26.6235% *and* 90% coverage within 2 points of 90%), both estimators failed on interval score (+0.0772 and +0.0180 percentage points of S0). It remains optional reference/API work only.
- **2026 was weaker:** partial-year 90% coverage is 83.4146% (GBM), 83.4146% (full), 82.1951% (VT); reported separately and not used for tuning.
- **Merton jump-diffusion (optional, not adopted, 2026-12-25):** verified 45/45 (`scripts/verify_merton.py`), backtested on 920 aligned origins (`2024-12-24` to `2026-10-27`) vs re-scored GBM (`MERTON_RESULTS.md`). Passed 1/3 pre-fixed criteria (breach-day CVaR gap `1.0971%` vs `1.7573%`, unpaired 59 vs 52 breaches), failed 90% coverage (`87.8261%`, outside ±2 pp) and interval score (`29.0652%` vs `28.8617%`); 814/920 MLE fits hit the `lambda = 50.0` upper bound. Not integrated into the current API or dashboard (Method block 03 documents the comparison); GBM remains default.
- Kupiec POF details (including GBM's two zero-breach lower-tail failures) and boundary-fit diagnostics are in `RESULTS.md`, `GARCH_RESULTS.md`, and `MERTON_RESULTS.md`.

### Tail-risk estimates (95%, added 2026-12-24)

The GBM and GARCH C++ engines output 95% VaR (`S0 - p05`) and 95% CVaR (`S0 - mean of the worst 5% of simulated terminal prices`); `/forecast` and the dashboard show them as model estimates (positive = estimated loss relative to `S0`; not a maximum possible loss). On the same origins, seeds and inputs:

- **VaR breaches (actual < simulated p05, nominal 5%):** GBM 72/1,930 = 3.7306% (pooled non-overlapping Kupiec 18/490, p 0.158185); GARCH full QMLE 83/1,930 = 4.3005% (23/490, p 0.753518); GARCH variance-target QMLE 85/1,930 = 4.4041% (23/490, p 0.753518).
- **Descriptive CVaR on VaR breach days (no pass/fail test):** mean realised loss vs mean predicted CVaR was 12.4537% vs 11.0677% of S0 for GBM, 11.9267% vs 10.8822% for GARCH full, and 12.0531% vs 11.1881% for GARCH variance-target.
- **Verification:** GBM suite 15/15 checks (adds closed-form CVaR), GARCH suite 42/42 checks (adds constant-variance match/closed form and `CVaR >= VaR`); existing same-seed outputs are unchanged. Full appended sections: `RESULTS.md` Section 5 and `GARCH_RESULTS.md` Section 6.

## Architecture

```mermaid
flowchart LR
  Y[Yahoo Finance via yfinance] --> P[Python data pipeline]
  P --> DB[(TimescaleDB)]
  DB --> API[FastAPI backend]
  API -->|subprocess| E[C++ Monte Carlo engines<br/>GBM default, GARCH optional]
  E --> API
  API --> UI[Plain JS dashboard + Chart.js]
```

Python is used for data, statistics and the API; simulation runs only in the C++ engines (`engine/src/simulate_cli.cpp`, `engine/src/garch_cli.cpp`). The API serves both JSON and the dashboard (`/` and `/static` from `frontend/` only) with no CSV fallback.

The dashboard uses the dark **Weather Forecast** direction (`#020305` canvas, `#FF4E1B` accent, `#EDF0F5` text; transparent layout; self-hosted Playfair Display, Lato and IBM Plex Mono) with three views: **Stock** (ticker controls, outlook, four summary metric tiles, one combined history + forecast fan chart, backtest reliability and assumptions), **Screener** (50-stock risk map with shared-scale VaR bars and CVaR ticks, plus a full sortable metrics table and filters), and **Method** (two-column backtest/GARCH/Merton/limitations grid at ≥1200 px). Motion is restrained and respects `prefers-reduced-motion`: chart plot-area reveal, ticker-change value fade, and expand-in-place `<details>` controls. See `DESIGN_GUIDELINES.md` and `docs/frontend-design.md`.

## Setup from a fresh clone

Prerequisites: Python 3, a C++17 compiler (`g++`), and Docker with Docker Compose. Linux users may need to prefix the Docker commands below with `sudo`.

```bash
git clone <repository-url> && cd StockCast

# 1. Virtual environment and pinned dependencies
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 2. Create .env and set POSTGRES_PASSWORD
cp .env.example .env
# edit .env to replace change-me with your database password

# 3. Start TimescaleDB 2.32.3-pg17 on 127.0.0.1:5432
docker compose up -d

# 4. Apply the schema (idempotent)
docker compose exec -T db psql -U postgres -d stocks < db/schema.sql

# 5. Apply additive migrations / seed price-event metadata (idempotent)
.venv/bin/python -m backend.db.migrate

# 6. Ingest 5 years of history for the 10 configured NSE stocks
.venv/bin/python scripts/ingest_nse.py --config backend/config/nse_stocks_backfill_2021_2024.json
.venv/bin/python scripts/ingest_nse.py

# 7. (Optional, for the 50-stock screener) Ingest Stage 1 and compute screener metrics
.venv/bin/python scripts/ingest_nse.py --config backend/config/nifty50_screener.json
.venv/bin/python scripts/compute_screener_metrics.py

# 8. Run the API and dashboard (engines build at startup)
.venv/bin/python -m uvicorn backend.api.app:app --host 127.0.0.1 --port 8000
# Open http://127.0.0.1:8000

# 9. Tests
.venv/bin/python -m pytest -q
```

What to expect: step 5 fetches from Yahoo Finance via `yfinance` (internet required) and caches CSVs in `data/`; running both configs yields 10 stocks × 1,235 trading days = 12,350 rows covering `2021-12-01` to `2026-11-30`. Re-running ingest updates in place (`ON CONFLICT DO UPDATE`) without duplicates. Pytest has 41 tests: with the local database available, 41 passed, 1 warning (upstream Starlette deprecation); the live-DB smoke test skips if the database is unreachable or empty.

Stage 1 screener expansion (50 official Nifty 50 constituents + `^NSEI` index): source URL, retrieval date, SHA-256 and full per-symbol data-quality report are in `backend/config/nifty50_screener.json` and `STAGE1_DATA_REPORT.md`. Ingest with `.venv/bin/python scripts/ingest_nse.py --config backend/config/nifty50_screener.json`; the original 10 stocks are protected and never re-fetched. Both backtest scripts default to the fixed 10-stock `backend/config/backtest_universe_nse10.json` and never pick up expansion symbols. The idempotent `scripts/compute_screener_metrics.py` populates `screener_metrics` for the Stock summary tiles and the Screener risk map/full table; unavailable metrics stay "Not available" with reasons rather than partial numbers.

Optional verification and backtest reproducers: `.venv/bin/python scripts/verify_gbm.py`, `scripts/verify_garch.py`, `scripts/backtest_gbm.py`, `scripts/backtest_garch.py`.

## Data, limitations and disclaimer

- **Source:** Yahoo Finance daily Close and Adj Close via `yfinance` (`backend/data/sources/yfinance_source.py`), 10 NSE equities (RELIANCE.NS, TCS.NS, INFY.NS, ITC.NS, TATASTEEL.NS, HDFCBANK.NS, ICICIBANK.NS, MARUTI.NS, SUNPHARMA.NS, BHARTIARTL.NS), `2021-12-01` to `2026-11-30`, plus Stage 1 Nifty 50 expansion (50 constituents + `^NSEI` index, 62,557 total rows). Both raw close and adjusted close are stored; `adj_close` is used for returns and charts. The schema supports IN/USD, but no US data has been ingested and there is no market selector yet.
- **Limitations:** outputs are simulated distributions from historical volatility (GBM) or Gaussian QMLE GARCH(1,1), starting from the last available stored price — not live quotes. Backtests use zero drift, Gaussian innovations, a single 10-stock correlated universe, and a partial 2026 sample; the median does not beat the no-change baseline; GARCH did not improve on GBM; Merton was not adopted. 95% VaR and 95% CVaR are model estimates over the selected horizon (positive = estimated loss), not maximum losses; CVaR backtest comparisons on breach days are descriptive only. Screener beta is computed against `^NSEI` on trailing 252 aligned log returns, and returns/drawdown are left unavailable across demergers. A simulated range is not a bound or a maximum loss.
- Statistical simulation tool, not investment advice.

## Docs

- `PROJECT_CONTEXT.md` — goals, constraints, model decisions, current status and next steps.
- `DESIGN_GUIDELINES.md` — single source of truth for the Weather Forecast dark frontend direction.
- `docs/frontend-design.md` — implemented dashboard design and behavior.
- `RESULTS.md` — GBM verification and walk-forward backtest results.
- `GARCH_RESULTS.md` — GARCH(1,1) comparison and adoption decision.
- `MERTON_RESULTS.md` — Merton jump-diffusion verification, paired backtest vs GBM, and decision.
