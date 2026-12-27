# Merton Jump-Diffusion Engine Results

Run date: **2026-12-25**  
Engine: C++ Merton jump-diffusion in `engine/src/merton_cli.cpp`  
Estimator: Python bounded multi-start Gaussian-Poisson mixture MLE in `scripts/merton_estimation.py`  
Test drivers: `scripts/verify_merton.py`, `scripts/backtest_merton.py`

This file records the Merton jump-diffusion verification suite and the
paired walk-forward backtest comparison against re-scored GBM on identical dates.
The Merton engine (`engine/src/merton_cli.cpp`), estimator (`scripts/merton_estimation.py`),
verification (`scripts/verify_merton.py`), and backtest (`scripts/backtest_merton.py`)
are new additions; the underlying GBM backtest results in `RESULTS.md` and the
GARCH comparison in `GARCH_RESULTS.md` are completely unchanged, as are
`scripts/backtest_gbm.py`. API and dashboard code that previously had Merton
integration has been removed; the C++ engine, Python estimator, verification tests,
and backtest results are standalone additions.

## Model under test

Continuous-time jump-diffusion with daily discretization (`dt = 1/252`):

```text
dS/S = (mu - lambda*kappa) dt + sigma dW + (exp(J) - 1) dN
kappa = exp(mu_j + 0.5*sigma_j^2) - 1
r_t   = ln(S_{t+1} / S_t)
      = (mu - lambda*kappa - 0.5*sigma^2)*dt + sigma*sqrt(dt)*Z + sum_{i=1}^{K_t} J_i

Z ~ N(0, 1),   K_t ~ Poisson(lambda*dt),   J_i ~ N(mu_j, sigma_j^2)
```

Conventions:

- `mu`: annualized expected arithmetic-return drift (explicit input; `0.0` in
  the backtest). With the jump compensator `kappa`, `E[S_T] = S0 * exp(mu * T)`,
  so with `mu = 0` the expected terminal price remains `S0`.
- `sigma`: annualized diffusive volatility (`>= 0`).
- `lambda`: annualized jump intensity in expected jumps per year (`>= 0`).
- `mu_j`, `sigma_j`: mean and standard deviation of each log-jump (`sigma_j >= 0`).
- **Exact GBM reduction:** when `lambda == 0`, Poisson/jump draws are skipped
  so the RNG stream matches `simulate_cli` identically for the same seed.
- **Output schema:** identical `summary` fields to `simulate_cli` (`mean`,
  `median`, `p05`, `p25`, `p50`, `p75`, `p95`, `worst`, `best`,
  `expected_gain`, `profit_probability`, `var_95`, `cvar_95`,
  `var_95_pct_of_s0`, `cvar_95_pct_of_s0`), plus optional `forecast` paths
  (omitted under `--final-only`).
- **Tail-risk definitions:** `var_95 = S0 - p05` and
  `cvar_95 = S0 - mean(worst 5% of simulated terminal prices)`. Positive values
  represent estimated losses relative to `S0`; these are model estimates, not
  maximum possible losses.

---

## 1. Engine and estimator verification

Command:

```bash
.venv/bin/python scripts/verify_merton.py
```

Result: **45/45 checks passed.**

| Group | Checks | Result |
|---|---:|---|
| Exact `summary` key parity & bit-for-bit match with GBM at `lambda = 0` | 13 | All pass (`abs_error = 0.0`) |
| Jump moments, analytical Poisson-mixture CDF quantiles, tail-risk definitions (`mu = 0.08`) | 11 | All pass |
| Zero-drift compensator (`E[S_T] = S0` with asymmetric negative jumps, 1y & 20d) & variance formulas | 7 | All pass |
| Determinism (`same_seed_identical`) and path consistency | 3 | All pass |
| Invalid CLI inputs rejected (`lambda < 0`, `sigma_j < 0`, `sigma < 0`, `s0 = 0`) | 4 | All pass |
| Boundary fit accepted and flagged on pure Gaussian sample | 2 | All pass |
| Long synthetic MLE recovery (20,000 daily points) | 5 | All pass |

### Selected closed-form checks (200,000 sims, `S0 = 100`)

| Check | Parameters | Actual | Expected | Abs error | Tolerance | Result |
|---|---|---:|---:|---:|---:|---|
| `lambda0_matches_gbm_mean` | `mu=0.08, sigma=0.25, lambda=0, 252d, seed=12345` | 108.33361828 | 108.33361828 | 0.00000000 | 1e-06 | Pass |
| `lambda0_matches_gbm_var_95` | same | 30.39675543 | 30.39675543 | 0.00000000 | 1e-06 | Pass |
| `lambda0_matches_gbm_cvar_95` | same | 37.05001198 | 37.05001198 | 0.00000000 | 1e-06 | Pass |
| `jump_mean_matches_formula` | `mu=0.08, sigma=0.18, lambda=12, mu_j=-0.04, sigma_j=0.06, 252d` | 108.31705376 | 108.32870677 | 0.01165301 | 0.29621849 | Pass |
| `jump_p05_matches_mixture_cdf` | same | 61.19097374 | 61.26330286 | 0.07232912 | 0.91894954 | Pass |
| `jump_p25_matches_mixture_cdf` | same | 84.66059584 | 84.60456583 | 0.05603001 | 1.26906849 | Pass |
| `jump_p50_matches_mixture_cdf` | same | 104.56555984 | 104.50590316 | 0.05965668 | 1.56758855 | Pass |
| `jump_p75_matches_mixture_cdf` | same | 127.69351953 | 127.84206078 | 0.14854125 | 1.91763091 | Pass |
| `jump_p95_matches_mixture_cdf` | same | 168.44762232 | 168.39576689 | 0.05185543 | 2.52593650 | Pass |
| `jump_profit_prob_matches_mixture_cdf` | same | 55.7645% | 55.7023% | 0.0622 | 0.6 | Pass |
| `zero_drift_jumps_mean_is_s0` | `mu=0, sigma=0.18, lambda=15, mu_j=-0.06, sigma_j=0.05, 252d` | 100.02468787 | 100.00000000 | 0.02468787 | 0.31169838 | Pass |
| `formula_log_ret_mean_20d` | `mu=0, sigma=0.18, lambda=12, mu_j=-0.04, sigma_j=0.06, 20d` | -0.00393437 | -0.00368611 | 0.00024826 | 0.00077583 | Pass |
| `formula_log_ret_var_20d` | same | 0.00753041 | 0.00752381 | 0.00000660 | 0.00037619 | Pass |
| `formula_price_var_20d` | same | 71.09477638 | 71.16568675 | 0.07091037 | 3.55828434 | Pass |
| `engine_20d_mean_is_s0` | same (`merton_cli`, 200k sims) | 99.99095482 | 100.00000000 | 0.00904518 | 0.07545366 | Pass |
| `engine_20d_p05_matches_cdf` | same | 84.96210071 | 85.01006493 | 0.04796422 | 0.85010065 | Pass |
| `engine_20d_p95_matches_cdf` | same | 112.64169130 | 112.64356823 | 0.00187693 | 1.12643568 | Pass |

### Boundary fit check (pure Gaussian sample, 20,000 points, `sigma = 0.20`, no jumps)

The estimator remained valid and flagged `sigma_j_boundary = true` (`sigma = 0.198557`, `lambda = 9.829004`, `mu_j = 0.004233`, `sigma_j = 0.005000`, `any_boundary = true`).

### Synthetic MLE recovery (20,000 daily points, `mu = 0.0`, seed `20261225`)

| Parameter | True | Estimated | Abs error | Tolerance | Result |
|---|---:|---:|---:|---:|---|
| `sigma` | 0.1500 | 0.150021 | 0.000021 | 0.015 | Pass |
| `lambda` | 12.0000 | 13.257787 | 1.257787 | 3.000 | Pass |
| `mu_j` | -0.0400 | -0.037851 | 0.002149 | 0.015 | Pass |
| `sigma_j` | 0.0600 | 0.059627 | 0.000373 | 0.015 | Pass |
| `total_vol_annual` | 0.291376 | 0.297720 | 0.006344 | 0.020 | Pass |

Failed starts: `0`. Boundary hits: none (`any_boundary = false`).

---

## 2. MLE estimation method

Gaussian-Poisson mixture daily log-likelihood truncated at `K_max = 15` (with
`lambda <= 50`, `lambda * dt <= 0.1984`, tail mass `P(K > 15) < 1e-21`),
evaluated via `scipy.special.logsumexp`. Optimized with bounded multi-start
`L-BFGS-B` (3 deterministic starts, highest valid log-likelihood retained;
`maxiter=1000`, `ftol=1e-10`, `gtol=1e-7`, `maxls=50`), holding `mu` fixed at
`0.0`.

| Parameter | Bounds | Boundary flag threshold |
|---|---|---|
| `sigma` | `[0.01, 2.0]` | `<= 0.011` or `>= 1.99` |
| `lambda` | `[0.0, 50.0]` | `<= 0.001` or `>= 49.9` |
| `mu_j` | `[-0.20, 0.20]` | `|mu_j| >= 0.199` |
| `sigma_j` | `[0.005, 0.30]` | `<= 0.006` or `>= 0.299` |

---

## 3. Walk-forward backtest: Merton vs re-scored GBM

Command:

```bash
.venv/bin/python scripts/backtest_merton.py
```

### Setup

| Item | Value |
|---|---|
| Universe | Original 10 NSE stocks (`backend/config/backtest_universe_nse10.json`) |
| Price field / source | `adj_close` from TimescaleDB (raw, matching `RESULTS.md`) |
| Origin grid | Original GBM grid (`252, 257, ...`) restricted to `origin_index >= 756` |
| Origin date range | `2024-12-24` to `2026-10-27` (last target `2026-11-26`) |
| Origins per stock / total | `92` / `920` (exact same dates for both models) |
| Non-overlapping windows | Every 4th origin (`origins[::4]`): `23` per stock / `230` pooled |
| Horizon / step / sims / drift | `20` trading days / `5` days / `10,000` sims / `mu = 0.0` |
| Merton estimation window | Trailing `756` daily log returns (no lookahead) |
| Re-scored GBM window | Trailing `252` daily log returns (existing `RESULTS.md` definition) |
| Seeds | `(symbol_index + 1) * 100_000 + origin_index` (identical for both models) |

Alignment check: re-scored GBM's 2025 and 2026 yearly metrics reproduced
`RESULTS.md` exactly (`2025`: 500 origins, 94.0000% / 58.0000% / 20.0234%;
`2026`: 410 origins, 83.4146% / 46.0976% / 20.1709%).

### Fixed pre-registered success criterion

> Merton is better than GBM **only if all three hold** (no post-hoc tuning):
> 1. Pooled 90% coverage is within **2 percentage points** of 90% (`88.0%` to `92.0%`).
> 2. Pooled mean 90% interval score (`% of S0`) is strictly **lower** than re-scored GBM on the same dates.
> 3. Pooled absolute realised-vs-predicted CVaR gap (`|mean_realised_loss_pct_of_s0 - mean_predicted_cvar_pct_of_s0|`) on VaR breach days is strictly **smaller** than re-scored GBM on the same dates.

| Criterion | Merton | Re-scored GBM | Threshold / comparison | Result |
|---|---:|---:|---|---|
| 1. 90% coverage within 2 pp of 90% | 87.8261% | 89.2391% | `-2.1739` pp from 90% (outside ±2 pp) | **Fail** |
| 2. Pooled mean 90% interval score (% of S0) | 29.0652% | 28.8617% | `+0.2035` pp higher than GBM | **Fail** |
| 3. Pooled CVaR abs gap (% of S0, breach days) | 1.0971% (59 breaches) | 1.7573% (52 breaches) | `-0.6602` pp smaller than GBM | **Pass** |
| **Overall: beats GBM by fixed criterion?** | — | — | Requires all 3 | **No** |

### Overall comparison (920 aligned origins)

| Metric | Re-scored GBM (252d) | Merton (756d MLE) |
|---|---:|---:|
| Total origins | 920 | 920 |
| Below p05 (VaR breaches, nominal 5%) | 52 (5.6522%) | 59 (6.4130%) |
| Above p95 (nominal 5%) | 47 (5.1087%) | 53 (5.7609%) |
| 90% band coverage | 89.2391% | 87.8261% |
| 50% band coverage | 52.5000% | 51.9565% |
| Mean 90% interval width (% of S0) | 20.0976% | 19.6184% |
| Mean 90% interval score (% of S0) | 28.8617% | 29.0652% |
| Median MAPE | 4.9935% | 4.9885% |
| No-change MAPE | 4.9982% | 4.9982% |
| Median relative RMSE | 6.6340% | 6.6263% |
| No-change relative RMSE | 6.6461% | 6.6461% |
| Beats no-change MAPE on this subset? | Yes (5/10 stocks) | Yes (5/10 stocks) |

Note on MAPE: on this shorter 2024–2026 sub-period both zero-drift models edged
the no-change baseline by `< 0.01` pp (`4.9885%` and `4.9935%` vs `4.9982%`). On
the full 1,930-origin period in `RESULTS.md`, GBM did not beat the no-change
baseline (`4.7336%` vs `4.7264%`).

### Estimation diagnostics and boundary fits (920 fits, 2,760 starts)

All 920 fits succeeded with **0 failed optimizer starts**. However,
**814 of 920 fits (88.4783%) hit the upper `lambda` bound (`50.0`)**, with
small jump sizes (`sigma_j` median `0.0193`, near-zero `mu_j` median
`-0.000019`): on 756-day NSE daily returns, the MLE consistently placed jumps
at the upper intensity limit to absorb mild excess kurtosis rather than
identifying rare large jumps.

| Boundary flag | Lower bound hits | Upper bound hits | Total |
|---|---:|---:|---:|
| `sigma` (`<= 0.011` / `>= 1.99`) | 0 | 0 | 0 |
| `lambda` (`<= 0.001` / `>= 49.9`) | 0 | 814 | 814 |
| `mu_j` (`<= -0.199` / `>= 0.199`) | 0 | 0 | 0 |
| `sigma_j` (`<= 0.006` / `>= 0.299`) | 0 | 0 | 0 |
| `any_boundary` | — | — | **814 (88.4783%)** |

Parameter ranges across the 920 windows:

| Parameter | Min | Median | Max |
|---|---:|---:|---:|
| `sigma` (annualized diffusive) | 0.125933 | 0.152039 | 0.204007 |
| `lambda` (jumps/year) | 21.295035 | 50.000000 | 50.000000 |
| `mu_j` (mean log-jump) | -0.005114 | -0.000019 | 0.004523 |
| `sigma_j` (log-jump std dev) | 0.014749 | 0.019265 | 0.033402 |
| `kappa` (compensator) | -0.004784 | 0.000179 | 0.004722 |
| `total_vol_annual` | 0.171296 | 0.202780 | 0.311329 |
| `sample_vol_annual` (756d) | 0.172740 | 0.203889 | 0.314254 |

No bounds were adjusted after viewing these results.

### Per-stock results (92 origins per stock)

#### Merton (756d MLE)

| Stock | Below p05 | Above p95 | 90% cov | 50% cov | Width (% S0) | Interval score (% S0) | Median MAPE | No-change MAPE | Beats? |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| RELIANCE.NS | 3 (3.26%) | 8 (8.70%) | 88.0435% | 59.7826% | 19.3088% | 27.0185% | 4.4282% | 4.4463% | Yes |
| TCS.NS | 12 (13.04%) | 7 (7.61%) | 79.3478% | 39.1304% | 19.3689% | 37.9435% | 6.2867% | 6.3474% | Yes |
| INFY.NS | 11 (11.96%) | 4 (4.35%) | 83.6957% | 46.7391% | 22.6835% | 34.7588% | 6.6680% | 6.7041% | Yes |
| ITC.NS | 8 (8.70%) | 3 (3.26%) | 88.0435% | 64.1304% | 16.9705% | 29.4198% | 3.9045% | 3.9493% | Yes |
| TATASTEEL.NS | 0 (0.00%) | 5 (5.43%) | 94.5652% | 52.1739% | 26.1775% | 27.7653% | 5.6086% | 5.5950% | No |
| HDFCBANK.NS | 6 (6.52%) | 4 (4.35%) | 89.1304% | 55.4348% | 18.2347% | 28.4219% | 4.4197% | 4.4012% | No |
| ICICIBANK.NS | 4 (4.35%) | 5 (5.43%) | 90.2174% | 54.3478% | 17.1127% | 24.4289% | 4.0863% | 4.0811% | No |
| MARUTI.NS | 10 (10.87%) | 8 (8.70%) | 80.4348% | 41.3043% | 19.3971% | 37.3788% | 6.0919% | 6.0792% | No |
| SUNPHARMA.NS | 2 (2.17%) | 3 (3.26%) | 94.5652% | 44.5652% | 17.6787% | 19.4498% | 4.4054% | 4.4289% | Yes |
| BHARTIARTL.NS | 3 (3.26%) | 6 (6.52%) | 90.2174% | 61.9565% | 19.2521% | 24.0669% | 3.9855% | 3.9496% | No |

#### Re-scored GBM (252d trailing vol, same 92 origins per stock)

| Stock | Below p05 | Above p95 | 90% cov | 50% cov | Width (% S0) | Interval score (% S0) | Median MAPE | No-change MAPE | Beats? |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| RELIANCE.NS | 3 (3.26%) | 6 (6.52%) | 90.2174% | 59.7826% | 19.4212% | 27.1455% | 4.4287% | 4.4463% | Yes |
| TCS.NS | 10 (10.87%) | 6 (6.52%) | 82.6087% | 39.1304% | 20.7865% | 35.8305% | 6.2932% | 6.3474% | Yes |
| INFY.NS | 9 (9.78%) | 4 (4.35%) | 85.8696% | 46.7391% | 23.9545% | 34.5877% | 6.6728% | 6.7041% | Yes |
| ITC.NS | 7 (7.61%) | 2 (2.17%) | 90.2174% | 65.2174% | 17.1756% | 28.8854% | 3.9110% | 3.9493% | Yes |
| TATASTEEL.NS | 0 (0.00%) | 5 (5.43%) | 94.5652% | 51.0870% | 26.2620% | 27.7365% | 5.6133% | 5.5950% | No |
| HDFCBANK.NS | 8 (8.70%) | 4 (4.35%) | 86.9565% | 55.4348% | 17.5948% | 28.4371% | 4.4099% | 4.4012% | No |
| ICICIBANK.NS | 4 (4.35%) | 5 (5.43%) | 90.2174% | 54.3478% | 17.2125% | 24.6404% | 4.0944% | 4.0811% | No |
| MARUTI.NS | 7 (7.61%) | 7 (7.61%) | 84.7826% | 46.7391% | 20.5752% | 36.9785% | 6.0861% | 6.0792% | No |
| SUNPHARMA.NS | 1 (1.09%) | 3 (3.26%) | 95.6522% | 46.7391% | 18.4227% | 20.0401% | 4.4190% | 4.4289% | Yes |
| BHARTIARTL.NS | 3 (3.26%) | 5 (5.43%) | 91.3043% | 59.7826% | 19.5715% | 24.3352% | 4.0061% | 3.9496% | No |

### Coverage by origin year (2026 reported separately)

| Year | Origins | Merton 90% | GBM 90% | Merton 50% | GBM 50% | Merton width | GBM width | Flag |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| 2024 | 10 | 90.0000% | 90.0000% | 40.0000% | 40.0000% | 20.7545% | 20.8043% | Very few origins (1/stock) |
| 2025 | 500 | 93.0000% | 94.0000% | 57.2000% | 58.0000% | 19.6094% | 20.0234% | — |
| 2026 | 410 | 81.4634% | 83.4146% | 45.8537% | 46.0976% | 19.6017% | 20.1709% | Partial year (not used for tuning) |

### Kupiec POF (non-overlapping, 23 windows/stock, 230 pooled)

| Model | Test | Expected | Failures / n | Observed | LR stat | p-value | Result at 5% |
|---|---|---:|---:|---:|---:|---:|---|
| Merton | 90% band | 10% | 24 / 230 | 10.4348% | 0.047700 | 0.827115 | Pass |
| Merton | Lower tail (`p05`) | 5% | 11 / 230 | 4.7826% | 0.023205 | 0.878926 | Pass |
| Re-scored GBM | 90% band | 10% | 20 / 230 | 8.6957% | 0.452792 | 0.501012 | Pass |
| Re-scored GBM | Lower tail (`p05`) | 5% | 9 / 230 | 3.9130% | 0.616291 | 0.432429 | Pass |

Per-stock: both Merton and re-scored GBM passed 19/20 per-stock tests; both
failed the `90% band` test on `ICICIBANK.NS` (`0/23` failures, LR `4.846584`,
p `0.027701`, zero-failure two-sided rejection). Pooled p-values assume
independence across correlated stocks and should be read with caution.

### VaR breach & CVaR comparison (pooled over VaR breach days)

| Metric | Re-scored GBM | Merton |
|---|---:|---:|
| Breach count (`actual < p05`) | 52 (5.6522%) | 59 (6.4130%) |
| Mean realised loss on breach days (% of S0) | 12.7067% | 12.4747% |
| Mean predicted CVaR on breach days (% of S0) | 10.9494% | 11.3776% |
| Signed gap (realised − predicted, % of S0) | +1.7573% | +1.0971% |
| **Absolute gap (% of S0, criterion 3)** | **1.7573%** | **1.0971%** |
| Mean realised loss (INR) | 441.8131 | 471.9554 |
| Mean predicted CVaR (INR) | 390.0174 | 438.0495 |
| Signed / abs gap (INR) | +51.7957 / 51.7957 | +33.9059 / 33.9059 |

Caveat: each model's CVaR average is computed on **its own** VaR breach days
(59 for Merton vs 52 for GBM). Because Merton produced narrower 90% intervals
and more breaches (particularly on `TCS.NS`, `INFY.NS`, and `MARUTI.NS`), the
smaller breach-day CVaR gap reflects both slightly heavier tail predictions
(`11.38%` vs `10.95%`) and a larger/different breach set.

---

## 4. Findings and status

- **Verification:** 45/45 checks passed, including exact bit-for-bit reduction
  to GBM at `lambda = 0`, closed-form Poisson-mixture quantiles, zero-drift
  compensator (`E[S_T] = S0`), variance formulas, determinism, boundary-fit
  handling, and 20,000-point synthetic MLE recovery.
- **Pre-fixed evaluation verdict:** **Merton did not beat GBM** (passed 1/3
  conditions: smaller CVaR gap; failed 2/3: 90% coverage `87.8261%` outside
  `88%–92%`, and interval score `29.0652%` vs GBM's `28.8617%`).
- **Why it fell short on this sample:** 88.5% of MLE fits pinned `lambda` to
  the `50.0` upper bound with tiny jump sizes (`sigma_j` ~1.9%), while the
  longer 756-day trailing window produced narrower bands (`19.62%` vs `20.10%`)
  that reacted more slowly to elevated 2025–2026 volatility in `TCS.NS`,
  `INFY.NS`, and `MARUTI.NS`.
- **Price-source provenance note:** `scripts/backtest_merton.py` now records both `prices_source_requested` and the resolved `prices_source_used` (`"db"` vs `"csv"`) via `load_prices_auto_with_source()` in `scripts/backtest_garch.py`. The 2026-12-25 backtest run emitted no CSV-fallback warning while TimescaleDB held all 62,557 `daily_prices` rows and matched `RESULTS.md` exactly on 2025/2026 GBM metrics.
- **Decision (2026-12-25, current status 2026-12-27):** Keep **GBM as the default benchmark**; Merton is **not adopted** as an upgrade. Merton API/dashboard integration was removed and is not present in the current `backend/api/app.py` or `frontend/index.html` (`model=merton` is not supported); the C++ engine, Python estimator, verification suite, backtest and this comparison remain standalone additions documented in Method block 03.
