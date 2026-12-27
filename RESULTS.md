# GBM Engine Results

Run date: **2026-12-22**  
Engine: C++ GBM in `engine/src/simulate_cli.cpp`  
Test drivers: `scripts/verify_gbm.py`, `scripts/backtest_gbm.py`

This file records the formula verification test cases and the walk-forward
backtest run for the GBM engine. No buy/sell calls or price targets are implied.

## Model under test

Geometric Brownian Motion:

```
dS/S = mu dt + sigma dW
S(t + dt) = S(t) * exp((mu - 0.5*sigma^2)*dt + sigma*sqrt(dt)*Z)
```

Update note (2026-12-24, dashboard status refreshed 2026-12-27): the local FastAPI bridge and Weather Forecast dashboard are now working end to end. The dashboard exposes an optional GARCH(1,1) forecast (`model=garch`) for on-demand simulation, but GBM remains the default/benchmark. Dashboard work (including hidden-by-default charts, chart plot reveal, ticker-change value fade and expand-in-place details) did not retune or rerun any engine or backtest; the figures below are unchanged from the GBM walk-forward run on 2026-12-22. See `PROJECT_CONTEXT.md` and `docs/frontend-design.md` for the current application state.

Conventions:

- `mu`: annualized expected return / drift, explicit input
- `sigma`: annualized volatility, explicit input
- `dt = 1 / 252` (252 trading days per year)
- `Z ~ N(0, 1)`
- `--seed` makes simulation output deterministic

---

## 1. Formula verification test cases

Command:

```bash
.venv/bin/python scripts/verify_gbm.py
```

The suite compares engine output against closed-form GBM expectations. All 10
test cases passed.

### Main formula case

Parameters: `S0=100`, `mu=0.08`, `sigma=0.25`, `days=252` (T=1 year),
`sims=200000`, `seed=12345`.

| Test case | What it verifies | Actual | Expected | Abs error | Tolerance | Result |
|---|---|---:|---:|---:|---:|---|
| `mean` | Sample mean vs `S0 * exp(mu*T)` | 108.33361828 | 108.32870676749586 | 0.00491151 | 0.24606495 | Pass |
| `median` | Sample median vs `S0 * exp((mu - 0.5*sigma^2)*T)` | 105.02088428 | 104.99578284689943 | 0.02510143 | 0.5 | Pass |
| `p05` | 5th percentile vs lognormal closed form | 69.60324457 | 69.59597806513659 | 0.00726650 | 1.0 | Pass |
| `p95` | 95th percentile vs lognormal closed form | 158.50789818 | 158.40160196204897 | 0.10629622 | 1.5 | Pass |
| `profit_probability_pct` | `P(S_T > S0)` vs closed-form probability | 57.7085 | 57.73035261893451 | 0.02185262 | 0.6 | Pass |

### Zero-drift case

Parameters: `S0=100`, `mu=0`, `sigma=0.25`, `days=252`, `sims=100000`,
`seed=67890`.

| Test case | What it verifies | Actual | Expected | Abs error | Tolerance | Result |
|---|---|---:|---:|---:|---:|---|
| `zero_drift_mean` | With zero drift, expected terminal mean is `S0` | 99.99521143 | 100.0 | 0.00478857 | 0.32123377 | Pass |
| `zero_drift_median` | With zero drift, median is `S0 * exp(-0.5*sigma^2*T)` | 96.87922225 | 96.92332344763442 | 0.04410120 | 0.8 | Pass |

### Reproducibility and path-output cases

Parameters for determinism: `S0=100`, `mu=0`, `sigma=0.2`, `days=20`,
`sims=5000`, `seed=7`.  
Parameters for path check: `S0=100`, `mu=0.05`, `sigma=0.2`, `days=20`,
`sims=5000`, `seed=99`.

| Test case | What it verifies | Actual | Expected | Result |
|---|---|---|---|---|
| `same_seed_identical` | Same seed produces identical JSON output | `true` | `true` | Pass |
| `path_terminal_p50_matches_summary` | Final path `p50` equals terminal summary median | 100.11847318 | 100.11847318 | Pass |
| `path_days_span_0_to_days` | Forecast path spans day `0` through horizon `20` | `[0, 20]` | `[0, 20]` | Pass |

---

## 2. Walk-forward backtest test run

Command:

```bash
.venv/bin/python scripts/backtest_gbm.py
```

### Setup

| Item | Value |
|---|---|
| Universe | 10 configured NSE stocks |
| Price field | `adj_close` from TimescaleDB |
| Data range | `2021-12-01` to `2026-11-30` |
| Model drift | `0.0` annualized |
| Volatility input | Trailing 252 daily log returns, sample stdev, annualized with `sqrt(252)` |
| Lookahead | None; volatility uses only data up to each origin |
| Horizon | `20` trading days |
| Origin step | Every `5` trading days |
| Origins per stock | `193` |
| Total origins | `1,930` |
| Simulations per origin | `10,000` |
| Seed | Deterministic per stock/origin |
| Engine | C++ `engine/build/simulate_cli` |

Evaluation definitions:

- **90% coverage:** actual terminal price falls within simulated `p05` to `p95`
- **Below p05:** actual terminal price falls strictly below simulated `p05`
  (nominal expected frequency: 5%)
- **Above p95:** actual terminal price is strictly above simulated `p95`
  (nominal expected frequency: 5%)
- **50% coverage:** actual falls within `p25` to `p75`
- **Median MAPE:** mean absolute percentage error of median forecast vs actual
- **No-change baseline:** forecast terminal price equals origin price `S0`
- **Interval score:** 90% interval score (`alpha=0.10`), normalized by `S0`

### Overall result

| Metric | Value |
|---|---:|
| Total origins | 1,930 |
| Below p05 | 72 (3.7306%) |
| Above p95 | 117 (6.0622%) |
| 90% band coverage | 90.2073% |
| 50% band coverage | 51.4508% |
| Mean 90% interval width (% of S0) | 19.7718% |
| Mean interval score (% of S0) | 26.6235% |
| Median MAPE | 4.7336% |
| No-change MAPE | 4.7264% |
| Median relative RMSE | 6.1183% |
| No-change relative RMSE | 6.1177% |
| Median beats no-change on MAPE? | **No** |

### Per-stock result

| Stock | Origins | Below p05 | Above p95 | 90% coverage | 50% coverage | Mean 90% width (% S0) | Interval score (% S0) | Median MAPE | No-change MAPE | Beats baseline? |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| RELIANCE.NS | 193 | 4 (2.0725%) | 10 (5.1813%) | 92.7461% | 55.9585% | 19.4869% | 24.2306% | 4.3030% | 4.3185% | Yes |
| TCS.NS | 193 | 11 (5.6995%) | 12 (6.2176%) | 88.0829% | 44.0415% | 19.5987% | 28.0599% | 5.2192% | 5.2402% | Yes |
| INFY.NS | 193 | 13 (6.7358%) | 8 (4.1451%) | 89.1192% | 47.1503% | 23.2197% | 30.7462% | 6.0420% | 6.0430% | Yes |
| ITC.NS | 193 | 11 (5.6995%) | 10 (5.1813%) | 89.1192% | 56.9948% | 17.2073% | 27.1192% | 4.0721% | 4.0821% | Yes |
| TATASTEEL.NS | 193 | 1 (0.5181%) | 7 (3.6269%) | 95.8549% | 50.2591% | 26.3968% | 27.9757% | 5.7117% | 5.6952% | No |
| HDFCBANK.NS | 193 | 13 (6.7358%) | 11 (5.6995%) | 87.5648% | 53.8860% | 18.2799% | 27.6446% | 4.4901% | 4.4670% | No |
| ICICIBANK.NS | 193 | 4 (2.0725%) | 12 (6.2176%) | 91.7098% | 55.9585% | 17.1988% | 21.9993% | 3.8396% | 3.8301% | No |
| MARUTI.NS | 193 | 10 (5.1813%) | 15 (7.7720%) | 87.0466% | 53.8860% | 19.6591% | 31.0572% | 4.9931% | 4.9867% | No |
| SUNPHARMA.NS | 193 | 2 (1.0363%) | 17 (8.8083%) | 90.1554% | 44.0415% | 17.6382% | 22.9548% | 4.4676% | 4.4541% | No |
| BHARTIARTL.NS | 193 | 3 (1.5544%) | 15 (7.7720%) | 90.6736% | 52.3316% | 19.0333% | 24.4479% | 4.1978% | 4.1470% | No |

---

## 3. Coverage by forecast-origin year

Forecast origins are grouped by the calendar year of the origin date
(`origin_date`). Every stock has the same origin dates. A year is flagged
as **very few origins** when it has fewer than 20 origins per stock or
fewer than 200 pooled origins. 2026 is a partial year (last origin
`2026-10-27`, targets through `2026-11-30`) with 41 origins per stock and is
not flagged as sparse.

### Overall by origin year

| Origin year | Origins | Min origins per stock | 90% coverage | 50% coverage | Mean 90% width (% S0) | Flag |
|---|---:|---:|---:|---:|---:|---|
| 2022 | 40 | 4 | 100.0000% | 67.5000% | 24.2424% | Very few origins |
| 2023 | 490 | 49 | 92.8571% | 52.2449% | 19.6995% | — |
| 2024 | 490 | 49 | 88.5714% | 47.1429% | 18.8886% | — |
| 2025 | 500 | 50 | 94.0000% | 58.0000% | 20.0234% | — |
| 2026 | 410 | 41 | 83.4146% | 46.0976% | 20.1709% | Partial year (not sparse) |

### Per-stock by origin year

| Stock | Origin year | Origins | 90% coverage | 50% coverage | Mean 90% width (% S0) | Flag |
|---|---|---:|---:|---:|---:|---|
| RELIANCE.NS | 2022 | 4 | 100.0000% | 75.0000% | 24.7205% | Very few origins |
| RELIANCE.NS | 2023 | 49 | 97.9592% | 44.8980% | 19.9993% | — |
| RELIANCE.NS | 2024 | 49 | 91.8367% | 57.1429% | 18.7026% | — |
| RELIANCE.NS | 2025 | 50 | 92.0000% | 54.0000% | 19.9345% | — |
| RELIANCE.NS | 2026 | 41 | 87.8049% | 68.2927% | 18.7553% | — |
| TCS.NS | 2022 | 4 | 100.0000% | 50.0000% | 21.5394% | Very few origins |
| TCS.NS | 2023 | 49 | 93.8776% | 55.1020% | 18.5554% | — |
| TCS.NS | 2024 | 49 | 91.8367% | 42.8571% | 18.2599% | — |
| TCS.NS | 2025 | 50 | 92.0000% | 50.0000% | 19.4035% | — |
| TCS.NS | 2026 | 41 | 70.7317% | 24.3902% | 22.4944% | — |
| INFY.NS | 2022 | 4 | 100.0000% | 50.0000% | 25.6665% | Very few origins |
| INFY.NS | 2023 | 49 | 95.9184% | 46.9388% | 23.3716% | — |
| INFY.NS | 2024 | 49 | 87.7551% | 48.9796% | 21.4490% | — |
| INFY.NS | 2025 | 50 | 92.0000% | 56.0000% | 22.7584% | — |
| INFY.NS | 2026 | 41 | 78.0488% | 34.1463% | 25.4781% | — |
| ITC.NS | 2022 | 4 | 100.0000% | 100.0000% | 19.4976% | Very few origins |
| ITC.NS | 2023 | 49 | 85.7143% | 40.8163% | 17.4861% | — |
| ITC.NS | 2024 | 49 | 89.7959% | 53.0612% | 16.8041% | — |
| ITC.NS | 2025 | 50 | 90.0000% | 70.0000% | 16.4303% | — |
| ITC.NS | 2026 | 41 | 90.2439% | 60.9756% | 18.0799% | — |
| TATASTEEL.NS | 2022 | 4 | 100.0000% | 50.0000% | 36.5460% | Very few origins |
| TATASTEEL.NS | 2023 | 49 | 100.0000% | 59.1837% | 27.7222% | — |
| TATASTEEL.NS | 2024 | 49 | 93.8776% | 38.7755% | 24.5325% | — |
| TATASTEEL.NS | 2025 | 50 | 92.0000% | 48.0000% | 27.0124% | — |
| TATASTEEL.NS | 2026 | 41 | 97.5610% | 56.0976% | 25.2998% | — |
| HDFCBANK.NS | 2022 | 4 | 100.0000% | 100.0000% | 23.9047% | Very few origins |
| HDFCBANK.NS | 2023 | 49 | 89.7959% | 53.0612% | 18.5422% | — |
| HDFCBANK.NS | 2024 | 49 | 85.7143% | 46.9388% | 18.8891% | — |
| HDFCBANK.NS | 2025 | 50 | 98.0000% | 68.0000% | 17.6350% | — |
| HDFCBANK.NS | 2026 | 41 | 73.1707% | 41.4634% | 17.4758% | — |
| ICICIBANK.NS | 2022 | 4 | 100.0000% | 50.0000% | 21.4292% | Very few origins |
| ICICIBANK.NS | 2023 | 49 | 91.8367% | 61.2245% | 17.1162% | — |
| ICICIBANK.NS | 2024 | 49 | 93.8776% | 53.0612% | 16.9569% | — |
| ICICIBANK.NS | 2025 | 50 | 98.0000% | 68.0000% | 17.4948% | — |
| ICICIBANK.NS | 2026 | 41 | 80.4878% | 39.0244% | 16.8129% | — |
| MARUTI.NS | 2022 | 4 | 100.0000% | 100.0000% | 25.9946% | Very few origins |
| MARUTI.NS | 2023 | 49 | 91.8367% | 65.3061% | 18.9175% | — |
| MARUTI.NS | 2024 | 49 | 83.6735% | 51.0204% | 18.1914% | — |
| MARUTI.NS | 2025 | 50 | 90.0000% | 50.0000% | 20.3415% | — |
| MARUTI.NS | 2026 | 41 | 80.4878% | 43.9024% | 20.8489% | — |
| SUNPHARMA.NS | 2022 | 4 | 100.0000% | 75.0000% | 21.3734% | Very few origins |
| SUNPHARMA.NS | 2023 | 49 | 87.7551% | 44.8980% | 16.9219% | — |
| SUNPHARMA.NS | 2024 | 49 | 81.6327% | 36.7347% | 16.5679% | — |
| SUNPHARMA.NS | 2025 | 50 | 98.0000% | 50.0000% | 18.6545% | — |
| SUNPHARMA.NS | 2026 | 41 | 92.6829% | 41.4634% | 18.1695% | — |
| BHARTIARTL.NS | 2022 | 4 | 100.0000% | 25.0000% | 21.7516% | Very few origins |
| BHARTIARTL.NS | 2023 | 49 | 93.8776% | 51.0204% | 18.3624% | — |
| BHARTIARTL.NS | 2024 | 49 | 85.7143% | 42.8571% | 18.5331% | — |
| BHARTIARTL.NS | 2025 | 50 | 98.0000% | 66.0000% | 20.5692% | — |
| BHARTIARTL.NS | 2026 | 41 | 82.9268% | 51.2195% | 18.2947% | — |

---

## 4. Kupiec proportion-of-failures test (non-overlapping windows)

To avoid overlapping 20-day forecast windows, the test uses every 4th origin
per stock (`origins[::4]`). With a 5-trading-day origin step, this gives
windows spaced 20 trading days apart, matching the horizon:

- 49 non-overlapping windows per stock
- 490 non-overlapping windows pooled

Test definitions:

- **90% band:** failure = actual terminal price outside simulated `p05` to `p95`; expected failure rate `p = 0.10`
- **Lower tail:** failure = actual terminal price strictly below simulated `p05`; expected failure rate `p = 0.05`

Kupiec POF likelihood-ratio statistic:

```text
LR = -2 * ln( ((1-p)^(n-x) * p^x) / ((1-x/n)^(n-x) * (x/n)^x) )
```

where `n` is the sample size and `x` is the number of failures.
Zero-failure handling (`0 * ln 0` terms avoided):

- `x = 0`: `LR = -2 * n * ln(1 - p)`
- `x = n`: `LR = -2 * n * ln(p)`

The p-value is the chi-square survival function with 1 degree of freedom.
Pass/fail is at the 5% level.

### Pooled result

| Test | Expected rate | Sample size | Failures | Observed rate | LR statistic | p-value | Result at 5% |
|---|---:|---:|---:|---:|---:|---:|---|
| 90% band (outside p05 to p95) | 10% | 490 | 52 | 10.6122% | 0.200490 | 0.654325 | Pass |
| Lower tail (below p05) | 5% | 490 | 18 | 3.6735% | 1.991494 | 0.158185 | Pass |

### Per-stock result

| Stock | Test | Sample size | Failures | Observed rate | LR statistic | p-value | Result at 5% |
|---|---|---:|---:|---:|---:|---:|---|
| RELIANCE.NS | 90% band | 49 | 5 | 10.2041% | 0.002254 | 0.962134 | Pass |
| RELIANCE.NS | Lower tail | 49 | 2 | 4.0816% | 0.092573 | 0.760931 | Pass |
| TCS.NS | 90% band | 49 | 6 | 12.2449% | 0.257960 | 0.611525 | Pass |
| TCS.NS | Lower tail | 49 | 2 | 4.0816% | 0.092573 | 0.760931 | Pass |
| INFY.NS | 90% band | 49 | 6 | 12.2449% | 0.257960 | 0.611525 | Pass |
| INFY.NS | Lower tail | 49 | 3 | 6.1224% | 0.121670 | 0.727231 | Pass |
| ITC.NS | 90% band | 49 | 6 | 12.2449% | 0.257960 | 0.611525 | Pass |
| ITC.NS | Lower tail | 49 | 3 | 6.1224% | 0.121670 | 0.727231 | Pass |
| TATASTEEL.NS | 90% band | 49 | 2 | 4.0816% | 2.402303 | 0.121157 | Pass |
| TATASTEEL.NS | Lower tail | 49 | 0 | 0.0000% | 5.026743 | 0.024959 | Fail (zero failures) |
| HDFCBANK.NS | 90% band | 49 | 7 | 14.2857% | 0.895075 | 0.344106 | Pass |
| HDFCBANK.NS | Lower tail | 49 | 4 | 8.1633% | 0.873844 | 0.349893 | Pass |
| ICICIBANK.NS | 90% band | 49 | 4 | 8.1633% | 0.194717 | 0.659019 | Pass |
| ICICIBANK.NS | Lower tail | 49 | 1 | 2.0408% | 1.152529 | 0.283020 | Pass |
| MARUTI.NS | 90% band | 49 | 6 | 12.2449% | 0.257960 | 0.611525 | Pass |
| MARUTI.NS | Lower tail | 49 | 2 | 4.0816% | 0.092573 | 0.760931 | Pass |
| SUNPHARMA.NS | 90% band | 49 | 6 | 12.2449% | 0.257960 | 0.611525 | Pass |
| SUNPHARMA.NS | Lower tail | 49 | 1 | 2.0408% | 1.152529 | 0.283020 | Pass |
| BHARTIARTL.NS | 90% band | 49 | 4 | 8.1633% | 0.194717 | 0.659019 | Pass |
| BHARTIARTL.NS | Lower tail | 49 | 0 | 0.0000% | 5.026743 | 0.024959 | Fail (zero failures) |

Notes:

- A "pass" means no evidence against the model at the 5% level; it is not proof that the model is right.
- The pooled test assumes the 490 non-overlapping windows are independent. Stocks are correlated, and windows from different stocks cover the same calendar periods, so read its p-value with caution.
- Per-stock tests avoid overlapping windows in time but still assume independent failures and a stable failure rate; volatility clustering or regime changes can violate this.
- TATASTEEL.NS and BHARTIARTL.NS have zero lower-tail failures (`0/49`). Because the Kupiec test is two-sided, zero failures is significantly *fewer* than the expected 5% and fails the test; there is no math error.
- If all null hypotheses were true and the tests independent, about one false rejection would be expected at the 5% level across the 22 tests (10 stocks x 2 plus 2 pooled).

## Findings

- All 10 closed-form formula checks passed, including mean, median, tails,
  profit probability, zero drift, determinism, and path consistency.
- Range calibration is close to nominal: 90% band coverage is 90.21% and 50%
  band coverage is 51.45%.
- Tail frequencies across 1,930 origins: **72 (3.73%) below p05** and
  **117 (6.06%) above p95**. The upper-tail breach is more frequent than the
  lower-tail breach; nominal expectation is 5% on each side.
- Per-stock lower-tail breaches range from 0.52% to 6.74%; upper-tail breaches
  range from 3.63% to 8.81%.
- The zero-drift GBM median does **not** beat the no-change baseline on overall
  point-forecast MAPE (4.7336% vs 4.7264%). It beats the baseline on 4 of 10
  stocks and does not on 6 of 10.
- Therefore this GBM run is useful as a calibrated range-simulation baseline,
  but it should not be claimed as a return-prediction edge.
- Existing overall and per-stock backtest results were unchanged on the
  extended rerun.
- By forecast-origin year, 2022 has only 4 origins per stock (40 pooled) and is
  flagged as very few origins; its 100% coverage is not informative. Among
  non-flagged years, pooled 90% coverage ranges from 83.41% (2026, partial
  year) to 94.00% (2025), and 50% coverage ranges from 46.10% (2026, partial
  year) to 58.00% (2025).
- Kupiec POF (non-overlapping, 49 windows per stock): all 10 stocks pass the
  90% band test at 5%, and the pooled test passes (52/490 = 10.61%,
  LR 0.2005, p 0.6543). The pooled lower-tail test passes (18/490 = 3.67%,
  LR 1.9915, p 0.1582). TATASTEEL.NS and BHARTIARTL.NS fail the lower-tail test
  with zero breaches in 49 windows (LR 5.0267, p 0.0250), which is
  significantly fewer than the expected 5%; all other stocks pass.
- A Kupiec pass means no evidence against the model at the 5% level, not proof
  the model is right. The pooled p-value assumes independence, but stocks are
  correlated, so read it with caution.

---

## 5. VaR and CVaR (95%) verification and backtest (added 2026-12-24)

This section records the additive 95% Value-at-Risk (VaR) and Conditional
Value-at-Risk (CVaR) outputs. The engine RNG, simulation paths, existing
summary fields and the walk-forward origins/seeds were not changed; the
existing metrics in Sections 1–4 reproduced exactly. VaR/CVaR are model
estimates, not a maximum possible loss or investment advice.

Definitions (positive values indicate an estimated loss relative to `S0`):

- **95% VaR:** `S0 - p05`, where `p05` is the simulated 5th percentile of
  terminal prices.
- **95% CVaR:** `S0 - mean(worst 5% of simulated terminal prices)`, using
  `k = max(1, round(0.05 * sims))` lowest sorted terminal prices (500 of
  10,000 in this backtest). By construction `CVaR >= VaR`.

### Verification additions

`scripts/verify_gbm.py` now runs **15 checks; all pass** (the 10 existing
formula/determinism/path checks plus 5 VaR/CVaR checks). On the main
closed-form case (`S0=100`, `mu=0.08`, `sigma=0.25`, 252 days, 200,000 sims,
seed `12345`):

| Check | Actual | Expected | Abs error | Tolerance | Result |
|---|---:|---:|---:|---:|---|
| `var_95` (`S0 - p05`) | 30.39675543 | 30.39675543 | 0.00000000 | 1e-06 | Pass |
| `var_95_pct_of_s0` | 30.39675543% | 30.39675543% | 0.00000000 | 1e-06 | Pass |
| `cvar_95_pct_of_s0` | 37.05001198% | 37.05001198% | 0.00000000 | 1e-06 | Pass |
| `cvar_95_tail_average_closed_form` | 62.94998802 | 62.94510049 | 0.00488753 | 0.75 | Pass |
| `cvar_ge_var` (CVaR 37.05001198 >= VaR 30.39675543) | `true` | `true` | — | — | Pass |

The closed-form expected tail average is
`S0 * exp(mu*T) * N(-1.6449 - sigma*sqrt(T)) / 0.05`; the simulated tail
average matches within simulation noise. Existing same-seed outputs (`mean`,
`median`, `p05`, `p95`, `profit_probability`) reproduce their previous
values.

### VaR breach backtest

A VaR breach is `(S0 - actual) > var_95`, equivalent to the existing
`actual < p05` lower-tail condition.

| Metric | Value |
|---|---:|
| Origins | 1,930 |
| VaR breaches (actual < p05) | 72 (3.7306%) |
| Pooled Kupiec lower-tail windows (non-overlapping) | 490 |
| Pooled Kupiec failures / observed rate | 18 / 3.6735% (expected 5%) |
| Pooled Kupiec LR statistic | 1.991494 |
| Pooled Kupiec p-value (5% level) | 0.158185 (Pass) |

Per-stock VaR breaches and descriptive CVaR comparison on breach days:

| Stock | VaR breaches | Kupiec 49-window lower tail | Mean realised loss on breach days (% S0) | Mean predicted CVaR on breach days (% S0) |
|---|---:|---|---:|---:|
| RELIANCE.NS | 4 (2.0725%) | 2/49, LR 0.092573, p 0.760931, Pass | 11.3533% | 10.9380% |
| TCS.NS | 11 (5.6995%) | 2/49, LR 0.092573, p 0.760931, Pass | 12.7988% | 11.2993% |
| INFY.NS | 13 (6.7358%) | 3/49, LR 0.121670, p 0.727231, Pass | 14.6777% | 13.5064% |
| ITC.NS | 11 (5.6995%) | 3/49, LR 0.121670, p 0.727231, Pass | 12.5399% | 9.5494% |
| TATASTEEL.NS | 1 (0.5181%) | 0/49, LR 5.026743, p 0.024959, Fail (zero failures) | 12.5097% | 15.1742% |
| HDFCBANK.NS | 13 (6.7358%) | 4/49, LR 0.873844, p 0.349893, Pass | 11.8199% | 9.5468% |
| ICICIBANK.NS | 4 (2.0725%) | 1/49, LR 1.152529, p 0.283020, Pass | 9.8299% | 9.5498% |
| MARUTI.NS | 10 (5.1813%) | 2/49, LR 0.092573, p 0.760931, Pass | 12.8940% | 11.7212% |
| SUNPHARMA.NS | 2 (1.0363%) | 1/49, LR 1.152529, p 0.283020, Pass | 9.1634% | 10.4834% |
| BHARTIARTL.NS | 3 (1.5544%) | 0/49, LR 5.026743, p 0.024959, Fail (zero failures) | 9.6535% | 10.8486% |

Descriptive CVaR comparison, pooled over the 72 VaR breach days:

| Metric | Value |
|---|---:|
| Breach days (descriptive only; no pass/fail test) | 72 |
| Mean realised loss `S0 - actual` on breach days | INR 413.9297 (12.4537% of S0) |
| Mean predicted `cvar_95` on those breach days | INR 373.8478 (11.0677% of S0) |

Price-unit averages are in INR for this NSE-only universe. The CVaR
comparison is descriptive and conditional on VaR breach days; it is not a
maximum possible loss and does not change the fixed evaluation criterion or
the GBM benchmark decision.

## Data quality notes (Stage 1 investigation; no backtest figures changed)

- 2026-01-15 (NSE CM holiday: Municipal Corporation Election - Maharashtra) is present as a stored row for 50/50 stock symbols and missing for `^NSEI` in the raw ingested dataset. Raw DB/CSV rows were **not** changed. Read paths (screener/prices/forecast/VaR/CVaR) exclude this row via additive `price_events` metadata; published backtest results above remain unchanged because backtests read raw data.
- 2025-02-01 (Saturday Union Budget special trading session) and 2025-10-21 (Diwali Muhurat trading session; CM holiday-master lists Diwali Laxmi Pujan) were confirmed by NSE bhavcopy availability (`sec_bhavdata_full_01022025.csv`, `sec_bhavdata_full_21102025.csv`) and kept.
