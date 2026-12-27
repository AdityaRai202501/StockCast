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
- Frontend design: Penpot (template in file `New File 2`); approved visual direction is the dark Weather Forecast design documented in `DESIGN_GUIDELINES.md`.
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

## Architecture (current implementation)
```mermaid
flowchart LR
  S[Price data source<br/>behind a swappable interface] --> P[Python data pipeline]
  P --> DB[(TimescaleDB)]
  DB --> API[FastAPI backend]
  API -->|subprocess| MC[C++ Monte Carlo engines<br/>GBM default, GARCH optional]
  MC --> API
  API --> UI[Plain JS dashboard, Chart.js]
  F[Filings and news, later] -.-> API
```

The FastAPI backend serves both the JSON API and the dashboard (`/` and `/static` from `frontend/` only). Simulation is performed exclusively by the C++ engines; Python computes volatility/GARCH parameters, serves stored prices, and calls the engine binaries via an argument-list subprocess.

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

- **Model decision (2026-12-22):** GBM is the default model and benchmark. GARCH(1,1) is optional and not adopted; neither full nor variance-target QMLE improved on GBM under the pre-fixed criterion.
- **Model decision (2026-12-25):** Merton jump-diffusion is optional and not adopted; on the 920 aligned origins (`2024-12-24` to `2026-10-27`) it failed 2 of 3 pre-fixed criteria (90% coverage `87.8261%`, interval score `29.0652%` vs GBM `28.8617%`), passing only the unpaired breach-day CVaR gap (`1.0971%` vs `1.7573%`). See `MERTON_RESULTS.md`.

## Statistics
Kupiec POF test implemented for the 90% band and lower tail on non-overlapping windows in `scripts/backtest_gbm.py` and `scripts/backtest_garch.py`. 95% VaR (`S0 - p05`) and 95% CVaR (`S0 - mean of worst 5% of simulated terminal prices`) are emitted by all three C++ engines, verified against closed forms/reduction (`CVaR >= VaR`), backtested on the same origins/seeds (VaR breach rates + Kupiec; descriptive CVaR on breach days), returned by `/forecast` for `model=gbm` and `model=garch`, and shown in the dashboard as model estimates, not maximum losses. Beta against `^NSEI` (trailing 252 aligned log returns) is implemented in `backend/metrics/screener.py` and exposed via `/screener`, along with calendar returns, 1Y max drawdown and 20d 95% VaR/CVaR for the 50-stock universe. Later: event study. Any return-prediction model must beat a "no change" baseline on unseen data.

## Two-week plan
| Days | Work | Done when |
|---|---|---|
| 1–3 | Data for about 10 Indian stocks | Stored in TimescaleDB; splits, bonuses and gaps handled; reruns add no duplicates |
| 4–5 | GBM | Drift is an input, checked against formulas, backtested |
| 6–8 | FastAPI bridge and basic chart page | One stock works end to end |
| 9–11 | GARCH in C++, VaR, CVaR | Compared with GBM on the same backtest |
| 12–14 | Dashboard, deploy, README | Results written up, bugs fixed |

Stretch: Merton, US stocks, company profiles. Beta test if days 9–11 go well.

## Run locally (2026-12-27)
```bash
docker compose up -d                         # TimescaleDB on 127.0.0.1:5432 (password from .env)
.venv/bin/python -m uvicorn backend.api.app:app --host 127.0.0.1 --port 8000
# Open http://127.0.0.1:8000
.venv/bin/python -m pytest -q               # 41 tests (live-DB smoke tests skip if DB is down)
```
Pinned dependencies are in `requirements.txt`. Engines are built at API startup (`initialize_engines`), so a C++ compiler must be available. Nothing in the API falls back to CSV files, and no password or connection URL is logged or returned.

## Next steps
1. Keep GBM as the default model and benchmark; GARCH(1,1) remains optional and is not adopted. Do not retune or rerun the existing backtests for further dashboard changes (the 2026-12-24 rerun was only to add VaR/CVaR metrics; existing figures are preserved).
2. Review the current local FastAPI + Weather Forecast dashboard work on `main` (local commits through `ce11205`; this documentation update is uncommitted) before any further commits.
3. Future work only after discussion: market/exchange selector, US market data, company profiles/filings summaries, event study, Heston.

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
US stocks, more indices/universes, Heston, company profiles (with source and date), news and announcements, watchlist, stock comparison.

## Rules
- Show ranges and assumptions, never buy/sell calls or price targets.
- Do not let an AI fill company facts from memory.
- Check data licensing and SEBI and SEC rules before any public launch.

## Current status (2026-12-27)
| Part | Works / partial / not started |
|---|---|
| Database | Working: TimescaleDB running in Docker (`timescale/timescaledb:2.32.3-pg17`); `symbols` and `daily_prices` confirmed; `daily_prices` is a hypertable with unique `(symbol_id, date)` |
| Data pipeline | Working and verified for batch ingest: `backend/config/nse_stocks.json` + `scripts/ingest_nse.py`, swappable `PriceSource`; 10 NSE stocks, five years, 12,350 rows; raw close + adjusted close verified distinct where applicable; `ON CONFLICT DO UPDATE`; reruns leave row count unchanged at 12,350 and add no duplicates. Stage 1 screener expansion: official Nifty 50 CSV snapshot + `backend/config/nifty50_screener.json` (50 stocks + `^NSEI` index), `symbols.instrument_type`, protected original 10 untouched, 62,557 rows total, no duplicates; see `STAGE1_DATA_REPORT.md` |
| GBM | Working: C++ engine in `engine/src/simulate_cli.cpp` with explicit annualized `mu` and `sigma`, 252 trading days/year, deterministic `--seed`, `--final-only`, and additive 95% `var_95`/`cvar_95` (plus `% of S0`) summary fields; `scripts/verify_gbm.py` passes all 15 formula/determinism/tail-risk checks (including closed-form CVaR); `scripts/backtest_gbm.py` runs the 10-stock walk-forward backtest with yearly coverage, Kupiec POF, VaR breach rate + Kupiec and descriptive CVaR on breach days. Results are in `RESULTS.md` Section 5 (72/1,930 = 3.7306% VaR breaches; pooled non-overlapping Kupiec 18/490, p 0.158185). Calibrated range simulator only: overall median MAPE does not beat the no-change baseline |
| Statistics | Working — Kupiec POF test implemented for the 90% band and lower tail on non-overlapping windows; 95% VaR/CVaR emitted/verified/backtested (VaR breaches and descriptive breach-day CVaR); beta vs `^NSEI` and other screener metrics computed in `backend/metrics/screener.py` and exposed by `/screener` |
| GARCH | Optional, not adopted (decision 2026-12-22): C++ GARCH(1,1) engine in `engine/src/garch_cli.cpp` (Gaussian errors, daily `h`/`v0`, GBM-consistent drift) and Python Gaussian QMLE in `scripts/garch_estimation.py` (full and variance-target); both engines emit additive 95% VaR/CVaR fields; `scripts/verify_garch.py` passes all 42 checks including 20,000-point QMLE recovery, constant-variance reduction to GBM/closed form and `CVaR >= VaR`; `scripts/backtest_garch.py` runs both estimators on the same 1,930 origins/horizon/seeds as GBM, with Kupiec and VaR/CVaR metrics. Under the pre-fixed criterion neither beat GBM: 90% coverage 89.27% (full) and 89.12% (VT) vs GBM 90.21%. VaR breaches: full 83/1,930 (4.3005%), VT 85/1,930 (4.4041%); both pooled non-overlapping Kupiec p 0.753518 and all 20 per-stock tests pass. 2026 coverage reported separately: 83.41% full, 82.20% VT (GBM 83.41%). Results in `GARCH_RESULTS.md` Sections 3–4 and appended Section 6 (2026-12-24); retained for reference only. API/dashboard can run GARCH on demand, but GBM remains default |
| Merton | Optional, not adopted (decision 2026-12-25): C++ engine in `engine/src/merton_cli.cpp` (jump compensator `kappa`, exact GBM reduction at `lambda=0`, same output fields including 95% VaR/CVaR) and Python bounded Gaussian-Poisson mixture MLE on trailing 756 returns (`scripts/merton_estimation.py`). `scripts/verify_merton.py` passes 45/45 checks. Backtest on 920 aligned origins (`2024-12-24` to `2026-10-27`) vs re-scored GBM (`MERTON_RESULTS.md`): failed 2/3 pre-fixed criteria (coverage `87.8261%`, interval score `29.0652%` vs `28.8617%`), passed CVaR gap (`1.0971%` vs `1.7573%`, unpaired 59 vs 52 breach days); 814/920 fits pinned `lambda` at upper bound `50.0`. Not integrated into the current API or dashboard (`model=merton` is not supported); Method block 03 records the standalone comparison (GBM remains default) |
| Heston | Not started |
| FastAPI bridge | Working (local): FastAPI serves `/health`, `/symbols`, `/prices/{ticker}`, `/forecast/{ticker}`, `/screener` and the frontend (`/`, `/static` from `frontend/` only). DB-backed with no CSV fallback, `.env` config, no credential/URL leakage, localhost-only CORS, startup build of both C++ engines (`simulate_cli` and `garch_cli`), arg-list subprocess with 30 s timeout and max 2 concurrent runs. `/health` returns 503 when DB is down. Forecast supports `model=gbm` (default) and `model=garch` (optional), rejects unknown tickers and <253 prices, validates `days 1-60`, `sims 1000-50000`, `mu -1..1`, and includes `last_data_date`/`data_age_days`, tail-risk fields (`var_95`, `cvar_95`, `% of S0`) and assumption notes stating model estimates are not a maximum possible loss. GARCH responses include `assumptions.garch_near_gbm_note` when `alpha + beta < GARCH_NEAR_GBM_PERSISTENCE_THRESHOLD` (0.01, one named constant in `backend/api/app.py`). `/symbols` exposes `instrument_type` and `/forecast` rejects indices with 400. Pydantic response models; 19 tests in `tests/test_api.py` (41 total across API, ingest, price events, screener metrics and Stage 1 config), including dedicated GARCH `/forecast`, near-GBM note threshold, GBM/GARCH routing-and-parameter isolation, `/symbols` instrument type, index-forecast rejection and `/screener` tests (`.venv/bin/python -m pytest -q` → 41 passed, 1 upstream Starlette deprecation warning with local DB up) |
| Dashboard | Working (local, Weather Forecast): plain HTML/CSS/JS only (no React/bundler/npm build) + locally vendored Chart.js 4.6.3 and self-hosted Playfair Display v40 / Lato v25 / IBM Plex Mono v23 with licences/versions (`frontend/vendor/fonts/FONTS_VERSION.txt`). Three views (`#stock`, `#screener`, `#method`): Stock top in two equal columns, one combined history + forecast fan chart (`1M/6M/1Y/5Y`, `5/10/20/30` days, GBM default / GARCH optional), four summary metric tiles, backtest reliability and assumptions, plus external NSE links; Screener with 50-stock risk map (shared CVaR scale, one VaR bar + thin CVaR tick per row, default VaR desc, sortable headers) and full metrics table with filters and unavailable-reason notes; Method two-column grid at ≥1200 px (stacked below) preserving all published figures. Chart.js animation is off; motion is a plot-area reveal from an off-screen full-canvas snapshot (800 ms history / 700 ms forecast), ticker-change value fade (120 ms out / 250 ms in, 50 ms figure stagger, ≤4 px rise), and ~250 ms expand-in-place `<details>` animation — all disabled under `prefers-reduced-motion`. No chart is rendered and no ticker is auto-selected on initial load; loading/error/empty states (404/422/503/network), `AbortController` + request-ID + `stockTransitionToken` stale-response protection, fixed-seed note, data-age warning, API-provided currency, exact disclaimer and static backtest context are preserved. Summary/outlook show 95% VaR/CVaR as model estimates (`<currency> <amount> (<pct>% of S0)`, positive = estimated loss, not a maximum loss) and a short near-GBM note for GARCH fits with `alpha + beta < 0.01`, rendered via `textContent`. Indices are excluded from the ticker dropdown; no buy/sell/target language or red/green good-bad colouring; no `innerHTML` for API data; cache-busting `?v=9` on static assets |
| Design docs | `DESIGN_GUIDELINES.md` is the single source of truth for the implemented dark Weather Forecast visual/UX direction; `docs/frontend-design.md` documents the implemented dashboard behavior (`docs/images/dashboard.png` is the current screenshot); Penpot template lives in Penpot file `New File 2`, not as repo code |
