# Project context: Indian and US stock analysis and simulation platform

Read this before suggesting or changing anything.

## Goal
A portfolio project that could later become a product. It analyses Indian (NSE/BSE) and US (NYSE/Nasdaq) stocks over chosen intervals and shows simulated price ranges, with how accurate those ranges were in the past. Screener.in is a reference point.

## How to work with me
- Discuss the approach first. Do not write code unless I ask.
- Ask before assuming what is already built.

## Time
Two weeks of full-time work from about 21 December 2026, then 4–5 hours a week.

## Environment and tools
- CachyOS, local development.
- TimescaleDB runs in Docker Compose (`timescale/timescaledb:2.32.3-pg17`, database `stocks`, password in `.env`). Keep the version tag pinned.
- Frontend design: Penpot.
- Git: keep `.env`, data and build files out of commits.

## Language rule
- Simulation models (GBM, GARCH, Merton, Heston) must be in C++ or Rust, never Python. The existing engine is C++.
- Statistical models and tools may be in Python. Python also handles data and the API.

## Markets
| Item | India | US |
|---|---|---|
| Exchanges | NSE, BSE | NYSE, Nasdaq |
| Currency | INR | USD |
| Beta benchmark | Nifty 50 | S&P 500 |
| Filings | Exchange announcements, annual reports | SEC EDGAR |

Each market needs its own trading calendar, time zone and risk-free rate. Check data terms for each source. Build India first, with market as a setting, then add US.

## Architecture (planned; verify what runs today)
```mermaid
flowchart LR
  S[Price data source<br/>behind a swappable interface] --> P[Python data pipeline]
  P --> DB[(TimescaleDB)]
  DB --> API[FastAPI backend]
  API -->|subprocess| MC[C++ Monte Carlo engine]
  MC --> API
  API --> UI[Web dashboard, Chart.js]
  F[Filings and news, later] -.-> API
```

## Models
Monte Carlo is the engine; these are the price models run inside it.

```mermaid
flowchart LR
  E[Monte Carlo engine] --> G[1. GBM baseline]
  E --> H[2. GARCH 1,1]
  E --> M[3. Merton jumps, if time]
  E --> N[4. Heston, after break]
  G & H & M & N --> B[Backtest and compare]
```

Drift must be an input: risk-free for option pricing; estimated or zero for short-horizon real-world forecasts.

**Model decision (2026-12-22):** GBM is the default model and benchmark. GARCH(1,1) is optional and not adopted; neither full nor variance-target QMLE improved on GBM under the pre-fixed criterion.

## Statistics
Kupiec POF test implemented for the 90% band and lower tail on non-overlapping windows in `scripts/backtest_gbm.py` and `scripts/backtest_garch.py`; VaR, CVaR and beta against the market's benchmark not started. Later: event study. Any return-prediction model must beat a "no change" baseline on unseen data.

## Two-week plan
| Days | Work | Done when |
|---|---|---|
| 1–3 | Data for about 10 Indian stocks | Stored in TimescaleDB; splits, bonuses and gaps handled; reruns add no duplicates |
| 4–5 | GBM | Drift is an input, checked against formulas, backtested |
| 6–8 | FastAPI bridge and basic chart page | One stock works end to end |
| 9–11 | GARCH in C++, VaR, CVaR | Compared with GBM on the same backtest |
| 12–14 | Dashboard, deploy, README | Results written up, bugs fixed |

Stretch: Merton, US stocks, company profiles. Beta test if days 9–11 go well.

## Next steps
1. Keep GBM as the default model and benchmark; GARCH(1,1) remains optional and is not adopted.
2. Build the FastAPI bridge and basic chart page.

## Data checks (10 NSE stocks)
- Verified range: 2021-12-01 to 2026-11-30, 1,235 distinct trading dates; 10 stocks x 1,235 = 12,350 rows; all 10 stocks share the same date set. End date is before today; treat as a fixed backtest set or refresh later.
- Duplicates on `(symbol_id, date)`: 0.
- Dates present for some stocks but missing for others: 0.
- `adj_close < close` rows per stock: 1,108 to 1,217 (all 10 stocks above 0).
- One-day `adj_close` moves over 15%: 0.
- ITC.NS around demerger: 2025-01-06 close 442.649994, adj_close 407.989349; close and adjusted series are distinct.
- Adjusted-price fix verified: fetched with `auto_adjust=False`, stored close and adjusted close separately, ingest uses `ON CONFLICT DO UPDATE`; second full pass left row count unchanged at 12,350.
- Date breaks over 3 days: 28, consistent with holidays on spot review, not each verified.
- 20 January 2024 special Saturday session appears to be missing (verify against NSE).
- ITC hotel demerger: about 4.5% drop on 2025-01-06; part demerger, part market. Not separately adjusted.

## Later
US stocks, about 50 stocks, Merton and Heston, company profiles (with source and date), news and announcements, watchlist, stock comparison.

## Rules
- Show ranges and assumptions, never buy/sell calls or price targets.
- Do not let an AI fill company facts from memory.
- Check data licensing and SEBI and SEC rules before any public launch.

## Current status (fill in)
| Part | Works / partial / not started |
|---|---|
| Database | Working: TimescaleDB running in Docker; `symbols` and `daily_prices` confirmed; `daily_prices` is a hypertable with unique `(symbol_id, date)` |
| Data pipeline | Working and verified for batch ingest: `backend/config/nse_stocks.json` + `scripts/ingest_nse.py`, swappable `PriceSource`; 10 NSE stocks, five years, 12,350 rows; raw close + adjusted close verified distinct where applicable; `ON CONFLICT DO UPDATE`; reruns leave row count unchanged at 12,350 and add no duplicates |
| GBM | Working: C++ engine in `engine/src/simulate_cli.cpp` with explicit annualized `mu` and `sigma`, 252 trading days/year, deterministic `--seed`, and `--final-only`; `scripts/verify_gbm.py` passes all 10 formula/determinism/path checks; `scripts/backtest_gbm.py` runs the 10-stock walk-forward backtest with yearly coverage and Kupiec POF tests. Results are in `RESULTS.md`. Calibrated range simulator only: overall median MAPE does not beat the no-change baseline; not API-integrated |
| Statistics | Partial — Kupiec POF test implemented for the 90% band and lower tail on non-overlapping windows; VaR, CVaR and beta not started |
| GARCH | Optional, not adopted (decision 2026-12-22): C++ GARCH(1,1) engine in `engine/src/garch_cli.cpp` (Gaussian errors, daily `h`/`v0`, GBM-consistent drift) and Python Gaussian QMLE in `scripts/garch_estimation.py` (full and variance-target); `scripts/verify_garch.py` passes all 34 checks including 20,000-point QMLE recovery; `scripts/backtest_garch.py` runs both estimators on the same 1,930 origins/horizon/seeds as GBM. Under the pre-fixed criterion neither beat GBM: 90% coverage 89.27% (full) and 89.12% (VT) vs GBM 90.21%, while pooled interval scores were 26.7007% and 26.6415% vs GBM 26.6235% (both higher). 2026 coverage reported separately: 83.41% full, 82.20% VT (GBM 83.41%). Results in `GARCH_RESULTS.md`; retained for reference only |
| Merton | Not started |
| Heston | Not started |
| FastAPI bridge | Not started (old Flask prototype exists in source repo, not copied here) |
| Dashboard | Not started |
