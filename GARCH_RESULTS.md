# GARCH(1,1) Engine Results

Run date: **2026-12-22**  
Engine: C++ GARCH(1,1) in `engine/src/garch_cli.cpp`  
Estimator: Python Gaussian QMLE in `scripts/garch_estimation.py`  
Test drivers: `scripts/verify_garch.py`, `scripts/backtest_garch.py`

This file records the GARCH(1,1) formula verification, the QMLE checks,
and the walk-forward backtest comparison against GBM. No buy/sell calls or
price targets are implied; the outputs are simulated ranges and summary
statistics only.

## Model under test

Daily log-return and conditional-variance recursion (`dt = 1/252`):

```text
r_t       = ln(S_{t+1} / S_t) = mu*dt - 0.5*h_t + sqrt(h_t)*z_t,  z_t ~ N(0, 1)
h_{t+1}   = omega + alpha*eps_t^2 + beta*h_t
eps_t     = sqrt(h_t)*z_t = r_t - mu*dt + 0.5*h_t
```

Conventions:

- `mu`: annualized expected arithmetic-return drift, same convention as GBM:
  `E[S_{t+1} | F_t] = S_t * exp(mu*dt)`
- `omega`: daily variance intercept
- `alpha`, `beta`: GARCH(1,1) coefficients; valid region is
  `omega > 0`, `alpha >= 0`, `beta >= 0`, `alpha + beta < 1`
- `h_t`: daily conditional variance (not annualized)
- `--v0`: daily conditional variance used for the first simulated forecast day
  (not annualized)
- Unconditional daily variance: `omega / (1 - alpha - beta)`
- Annualized volatility from `v0`: `sqrt(252 * v0)`
- Innovations: Gaussian

Constant-variance reduction to GBM: setting `omega = h`, `alpha = beta = 0`,
`v0 = h` with `sigma = sqrt(252 * h)` gives
`r_t = (mu - 0.5*sigma^2)*dt + sigma*sqrt(dt)*z_t`, i.e. the GBM engine's
formula. This is verified below.

The estimation residual is defined from the same simulation mean:

```text
eps_t = r_t - mu*dt + 0.5*h_t
```

so the QMLE likelihood and the simulation recursion use the same `eps_t`
(including the `-0.5*h_t` drift correction).

---

## 1. Formula and estimator verification

Command:

```bash
.venv/bin/python scripts/verify_garch.py
```

The suite runs **34 checks; all pass**. Check groups:

| Group | Checks |
|---|---:|
| Constant-variance reduction to GBM closed form | 5 |
| Zero-drift behavior | 2 |
| One-day horizon: `v0` is the first-day daily variance | 4 |
| Multi-step expected price under stochastic variance | 1 |
| Determinism and path-output consistency | 3 |
| Invalid inputs rejected | 4 |
| Boundary fits accepted and counted | 3 |
| Synthetic Gaussian QMLE recovery (20,000 points, both methods) | 12 |

### Constant-variance reduction to GBM

Parameters: `S0=100`, `mu=0.08`, `sigma=0.25` (so `h = sigma^2/252`),
`omega=h`, `alpha=0`, `beta=0`, `v0=h`, `days=252` (T = 1 year),
`sims=200000`, `seed=12345`.

| Test case | What it verifies | Actual | Expected | Abs error | Tolerance | Result |
|---|---|---:|---:|---:|---:|---|
| `constant_variance_mean` | Sample mean vs `S0 * exp(mu*T)` | 108.33361828 | 108.32870676749586 | 0.00491151 | 0.24606495 | Pass |
| `constant_variance_median` | Sample median vs `S0 * exp((mu - 0.5*sigma^2)*T)` | 105.02088428 | 104.99578284689943 | 0.02510143 | 0.5 | Pass |
| `constant_variance_p05` | 5th percentile vs lognormal closed form | 69.60324457 | 69.59597806513659 | 0.00726650 | 1.0 | Pass |
| `constant_variance_p95` | 95th percentile vs lognormal closed form | 158.50789818 | 158.40160196204897 | 0.10629622 | 1.5 | Pass |
| `constant_variance_profit_probability_pct` | `P(S_T > S0)` vs closed form | 57.7085 | 57.73035261893451 | 0.02185262 | 0.6 | Pass |

### Zero-drift and multi-step expected price

Zero-drift parameters: `S0=100`, `mu=0`, constant variance as above,
`days=252`, `sims=100000`, `seed=67890`.

| Test case | What it verifies | Actual | Expected | Abs error | Tolerance | Result |
|---|---|---:|---:|---:|---:|---|
| `zero_drift_mean` | With zero drift, expected terminal mean is `S0` | 99.99521143 | 100.0 | 0.00478857 | 0.32123377 | Pass |
| `zero_drift_median` | With zero drift, median is `S0 * exp(-0.5*sigma^2*T)` | 96.87922225 | 96.92332344763442 | 0.04410120 | 0.8 | Pass |

Multi-step stochastic-variance parameters: `S0=100`, `mu=0.08`,
`omega=5e-6`, `alpha=0.08`, `beta=0.90`, `v0=0.0004`, `days=20`,
`sims=200000`, `seed=555`.

| Test case | What it verifies | Actual | Expected | Abs error | Tolerance | Result |
|---|---|---:|---:|---:|---:|---|
| `garch_expected_price` | `E[S_T] = S0 * exp(mu*T)` with stochastic variance | 100.62255569 | 100.63694052862837 | 0.01438484 | 0.5 | Pass |

### One-day horizon: `v0` is daily variance

Parameters: `S0=100`, `mu=0`, `v0=0.0004` (daily variance),
`days=1`, `sims=200000`, `seed=24680`. `omega`, `alpha`, `beta` only affect
day 2 onward (`omega=1e-6`, `alpha=0.05`, `beta=0.90` here).

| Test case | What it verifies | Actual | Expected | Abs error | Tolerance | Result |
|---|---|---:|---:|---:|---:|---|
| `one_day_v0_median` | One-day median uses `v0` as daily variance | 99.98358414 | 99.98000199986667 | 0.00358214 | 0.1 | Pass |
| `one_day_v0_p05` | One-day 5th percentile | 96.73499408 | 96.74446427228919 | 0.00947019 | 0.2 | Pass |
| `one_day_v0_p95` | One-day 95th percentile | 103.33242819 | 103.3237495817787 | 0.00867861 | 0.2 | Pass |
| `one_day_v0_profit_probability_pct` | One-day `P(S_1 > S0)` | 49.664 | 49.60106436853684 | 0.06293563 | 0.5 | Pass |

### Determinism, path output and invalid inputs

Determinism parameters: `S0=100`, `mu=0`, `omega=5e-6`, `alpha=0.08`,
`beta=0.90`, `v0=0.0004`, `days=20`, `sims=5000`, `seed=7`.  
Path parameters: `S0=100`, `mu=0.05`, `omega=5e-6`, `alpha=0.08`,
`beta=0.90`, `v0=0.0003`, `days=20`, `sims=5000`, `seed=99`.

| Test case | What it verifies | Actual | Expected | Result |
|---|---|---|---|---|
| `same_seed_identical` | Same seed produces identical JSON output | `true` | `true` | Pass |
| `path_terminal_p50_matches_summary` | Final path `p50` equals terminal summary median | 99.9167151 | 99.9167151 | Pass |
| `path_days_span_0_to_days` | Forecast path spans day `0` through horizon `20` | `[0, 20]` | `[0, 20]` | Pass |
| `invalid_persistence` | `alpha + beta >= 1` rejected | exit code 1 | non-zero | Pass |
| `invalid_negative_alpha` | Negative `alpha` rejected | exit code 1 | non-zero | Pass |
| `invalid_omega` | Zero `omega` rejected | exit code 1 | non-zero | Pass |
| `invalid_v0` | Zero `v0` rejected | exit code 1 | non-zero | Pass |

### Boundary fits

A constant-variance Gaussian sample (20,000 points, daily variance
`0.00025`) fitted with variance targeting produces
`alpha = 2.06076039e-09`, `beta = 4.53912682e-05`. Both are below the
boundary threshold `1e-4`, so the fit is flagged as a boundary fit, remains
valid (`omega > 0`, `alpha >= 0`, `beta >= 0`, `alpha + beta < 1`,
`v0 > 0`), and is counted instead of rejected.

| Test case | Actual | Expected | Result |
|---|---|---|---|
| `boundary_fit_accepted` (`any_boundary`) | `true` | `true` | Pass |
| `boundary_fit_valid_alpha_beta` | `[2.0607603860752e-09, 4.539126815517808e-05]` | non-negative, sum < 1 | Pass |
| `boundary_fit_valid_v0` | 0.00024901856477439397 | `> 0` | Pass |

---

## 2. Estimation methods

Both estimators use only the trailing 252 daily log returns ending at each
origin (no lookahead) and Gaussian QMLE:

```text
NLL(omega, alpha, beta) =
  0.5 * sum_{t=1..252} [ ln(2*pi) + ln(h_t) + eps_t^2 / h_t ]
eps_t = r_t - mu*dt + 0.5*h_t
h_1   = sample variance of the 252-window returns (ddof=1)
h_{t+1} = omega + alpha*eps_t^2 + beta*h_t
```

The filtered value `h_253` after the estimation window is the first forecast
day's conditional variance and is passed to the engine as `--v0`. `h_t` and
`--v0` are daily variances.

| Method | Free parameters | Constraint | Derived parameter |
|---|---|---|---|
| `full` | `omega`, `alpha`, `beta` (via unconstrained transform) | stationarity, `alpha+beta < 1` | none |
| `variance_target` | `alpha`, `beta` (via persistence and alpha share) | `alpha+beta < 1` | `omega = sample_variance * (1 - alpha - beta)` |

Implementation details:

- Optimizer: SciPy `L-BFGS-B` on an unconstrained transform (log for variance,
  logit for persistence and alpha share), with maximum persistence `0.9999`.
- Two deterministic starting values (persistence, alpha share):
  `(0.95, 0.05)` and `(0.80, 0.10)`. The valid start with the highest
  log-likelihood is kept.
- Optimizer settings: `maxiter=1000`, `ftol=1e-9`, `gtol=1e-6`, `maxls=50`.
  The line-search tolerance was set to `1e-9` after a near-optimal
  variance-target window terminated with an `ABNORMAL` line-search message at
  `1e-12`; this is a numerical convergence setting, not a model choice.
- Individual failed starts are counted (`n_starts_failed`). A window stops the
  backtest only when no start yields a valid fit (optimizer error) or returned
  parameters are invalid.
- Boundary flags are reported, not rejected: `alpha <= 1e-4`,
  `beta <= 1e-4`, or `persistence >= 0.999`.

### Synthetic QMLE recovery

DGP: 20,000 daily points, `mu=0`, `omega=4.96e-6`, `alpha=0.08`, `beta=0.90`,
persistence `0.98`, unconditional daily variance `0.000248`, Gaussian
innovations, seed `20261222`.

| Parameter | True | Full QMLE | Abs error | Variance-target QMLE | Abs error | Tolerance |
|---|---:|---:|---:|---:|---:|---:|
| `alpha` | 0.08 | 0.08305752 | 0.00305752 | 0.08246130 | 0.00246130 | 0.02 |
| `beta` | 0.90 | 0.89752144 | 0.00247856 | 0.89757816 | 0.00242184 | 0.02 |
| persistence | 0.98 | 0.98057895 | 0.00057895 | 0.98003946 | 0.00003946 | 0.02 |
| `omega` | 4.96e-06 | 4.85561412e-06 | 1.04385876e-07 | 4.88782411e-06 | 7.21758883e-08 | 1.24e-06 |
| unconditional variance | 0.000248 | 0.000250018114 | 2.01811424e-06 | 0.000244874322 | 3.12567839e-06 | 2.48e-05 |

Both estimators also returned a finite positive `v0`. All 12 recovery checks
pass.

---

## 3. Walk-forward GARCH backtest

## 3. Walk-forward GARCH backtest

Command:

```bash
.venv/bin/python scripts/backtest_garch.py
```

### Setup

| Item | Value |
|---|---|
| Universe | 10 configured NSE stocks |
| Price field | `adj_close` |
| Data range | `2021-12-01` to `2026-11-30` |
| Price source | Local CSV files (same 1,235 rows per stock ingested into DB; DB unavailable during run) |
| Model drift | `0.0` annualized |
| Estimation window | Trailing 252 daily log returns, no lookahead |
| Estimators compared | Full Gaussian QMLE and variance-target Gaussian QMLE on identical origins |
| Horizon | `20` trading days |
| Origin step | Every `5` trading days |
| Origins per stock | `193` |
| Total origins | `1,930` (`1,930` fits per estimator) |
| Simulations per origin | `10,000` |
| Seed | `(symbol_index + 1) * 100_000 + origin_index`, same as GBM |
| Engine | C++ `engine/build/garch_cli` |
| Initial variance `v0` | Filtered `h_253` from the 252-day estimation window (daily variance) |

Data-source check: the database container was unavailable, so the backtest used
the local CSV files that were originally ingested. Re-running the GBM backtest
from these same CSVs reproduced the `RESULTS.md` baseline exactly (1,930
origins, 90.2073% coverage, 26.6235% interval score), so the comparison is
against unchanged GBM results.

Evaluation definitions are the same as in `RESULTS.md`:

- **90% coverage:** actual terminal price falls within simulated `p05` to `p95`
- **Below p05 / above p95:** counts outside each tail (nominal 5% each)
- **50% coverage:** actual falls within simulated `p25` to `p75`
- **Median MAPE:** mean absolute percentage error of the median forecast
- **No-change baseline:** forecast terminal price equals origin price `S0`
- **Interval score:** 90% interval score (`alpha=0.10`), normalized by `S0`

### Fixed success criterion

Set before running this backtest and not tuned on the results:

> GARCH is better than GBM only if **both**:
> 1. pooled mean 90% interval score is lower than GBM's **26.6235% of S0**, and
> 2. pooled 90% coverage is within **2 percentage points** of 90% (88% to 92%).

2026 coverage is reported separately below and was not used for tuning.

### Estimation diagnostics

All 1,930 windows produced valid fits for both estimators (3,860 fits total).
No optimizer start failed. Boundary fits are kept and counted; a single fit
can trigger more than one boundary flag, so individual flags do not sum to
`any_boundary`.

| Diagnostic | Full QMLE | Variance-target QMLE |
|---|---:|---:|
| Fits | 1,930 | 1,930 |
| Failed starts (of 2 per fit) | 0 | 0 |
| `alpha` boundary (`<= 1e-4`) | 106 | 70 |
| `beta` boundary (`<= 1e-4`) | 363 | 392 |
| Persistence boundary (`>= 0.999`) | 65 | 6 |
| Any boundary | 495 (25.6477%) | 459 (23.7824%) |

Parameter ranges across the 1,930 windows (median, with min to max in
parentheses):

| Parameter | Full QMLE | Variance-target QMLE |
|---|---:|---:|
| `omega` (daily variance) | 6.023146885e-05 (1.319331132e-09 to 0.0002737932092) | 7.000342140e-05 (1.681155412e-08 to 0.0002680524839) |
| `alpha` | 0.08465197173 (2.060760386e-09 to 0.8086645951) | 0.08471088374 (2.060760386e-09 to 0.5425607875) |
| `beta` | 0.5544891425 (9.250269974e-07 to 0.9998092154) | 0.4851586787 (8.184144598e-07 to 0.9790975057) |
| Persistence (`alpha + beta`) | 0.7071762127 (4.539332892e-05 to 0.9998546067) | 0.6073233373 (4.539332892e-05 to 0.9998546067) |
| Unconditional daily variance | 0.0001661165433 (1.855084970e-06 to 0.0106100255) | 0.0001684147391 (8.737059502e-05 to 0.0006365630874) |
| Forecast `v0` (daily variance) | 0.0001597467531 (4.109550179e-05 to 0.00320762535) | 0.0001602651268 (4.251725868e-05 to 0.002780931176) |

`omega`, `h_t`, and `v0` are daily variances, not annualized.

### Overall result

| Metric | GBM baseline | GARCH full QMLE | GARCH variance-target QMLE |
|---|---:|---:|---:|
| Total origins | 1,930 | 1,930 | 1,930 |
| Below p05 | 72 (3.7306%) | 83 (4.3005%) | 85 (4.4041%) |
| Above p95 | 117 (6.0622%) | 124 (6.4249%) | 125 (6.4767%) |
| 90% band coverage | 90.2073% | 89.2746% | 89.1192% |
| 50% band coverage | 51.4508% | 49.9482% | 50.1036% |
| Mean 90% interval width (% of S0) | 19.7718% | 19.6680% | 19.5155% |
| Mean 90% interval score (% of S0) | 26.6235% | 26.7007% | 26.6415% |
| Median MAPE | 4.7336% | 4.7345% | 4.7340% |
| No-change MAPE | 4.7264% | 4.7264% | 4.7264% |
| Median relative RMSE | 6.1183% | 6.1197% | 6.1186% |
| No-change relative RMSE | 6.1177% | 6.1177% | 6.1177% |
| Median beats no-change on MAPE? | No | No | No |
| Interval score lower than GBM? | — | No (+0.0772 points of S0) | No (+0.0180 points of S0) |
| 90% coverage within 2 points of 90%? | — | Yes (-0.7254 points) | Yes (-0.8808 points) |
| **Better than GBM by fixed criterion?** | — | **No** | **No** |

Both GARCH estimators are close to nominal pooled coverage and pass that
leg of the rule, but both have a slightly **higher** pooled interval score
than GBM, so neither is better than GBM under the pre-fixed criterion.

### Per-stock result: full QMLE

| Stock | Origins | Below p05 | Above p95 | 90% coverage | 50% coverage | Mean 90% width (% S0) | Interval score (% S0) | Median MAPE | No-change MAPE | Beats baseline? |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| RELIANCE.NS | 193 | 8 (4.1451%) | 13 (6.7358%) | 89.1192% | 54.4041% | 18.7913% | 23.9941% | 4.3080% | 4.3185% | Yes |
| TCS.NS | 193 | 11 (5.6995%) | 13 (6.7358%) | 87.5648% | 41.9689% | 19.6536% | 27.9246% | 5.2083% | 5.2402% | Yes |
| INFY.NS | 193 | 14 (7.2539%) | 7 (3.6269%) | 89.1192% | 47.6684% | 24.2131% | 32.0337% | 6.0485% | 6.0430% | No |
| ITC.NS | 193 | 10 (5.1813%) | 11 (5.6995%) | 89.1192% | 56.4767% | 17.3113% | 27.1726% | 4.0718% | 4.0821% | Yes |
| TATASTEEL.NS | 193 | 2 (1.0363%) | 6 (3.1088%) | 95.8549% | 47.1503% | 26.0673% | 27.6625% | 5.7181% | 5.6952% | No |
| HDFCBANK.NS | 193 | 13 (6.7358%) | 11 (5.6995%) | 87.5648% | 51.8135% | 18.1681% | 27.6048% | 4.4888% | 4.4670% | No |
| ICICIBANK.NS | 193 | 4 (2.0725%) | 14 (7.2539%) | 90.6736% | 52.8497% | 16.8296% | 22.0641% | 3.8425% | 3.8301% | No |
| MARUTI.NS | 193 | 12 (6.2176%) | 18 (9.3264%) | 84.4560% | 51.8135% | 19.1108% | 31.2954% | 4.9875% | 4.9867% | No |
| SUNPHARMA.NS | 193 | 5 (2.5907%) | 17 (8.8083%) | 88.6010% | 42.4870% | 17.4643% | 22.7010% | 4.4689% | 4.4541% | No |
| BHARTIARTL.NS | 193 | 4 (2.0725%) | 14 (7.2539%) | 90.6736% | 52.8497% | 19.0709% | 24.5548% | 4.2031% | 4.1470% | No |

### Per-stock result: variance-target QMLE

| Stock | Origins | Below p05 | Above p95 | 90% coverage | 50% coverage | Mean 90% width (% S0) | Interval score (% S0) | Median MAPE | No-change MAPE | Beats baseline? |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| RELIANCE.NS | 193 | 6 (3.1088%) | 13 (6.7358%) | 90.1554% | 55.4404% | 18.9669% | 24.0744% | 4.3086% | 4.3185% | Yes |
| TCS.NS | 193 | 12 (6.2176%) | 13 (6.7358%) | 87.0466% | 43.0052% | 19.6070% | 27.9587% | 5.2108% | 5.2402% | Yes |
| INFY.NS | 193 | 17 (8.8083%) | 8 (4.1451%) | 87.0466% | 46.1140% | 23.0571% | 31.3736% | 6.0433% | 6.0430% | No |
| ITC.NS | 193 | 11 (5.6995%) | 11 (5.6995%) | 88.6010% | 56.4767% | 17.0713% | 27.2831% | 4.0724% | 4.0821% | Yes |
| TATASTEEL.NS | 193 | 2 (1.0363%) | 5 (2.5907%) | 96.3731% | 46.1140% | 26.0261% | 27.4947% | 5.7174% | 5.6952% | No |
| HDFCBANK.NS | 193 | 13 (6.7358%) | 12 (6.2176%) | 87.0466% | 51.2953% | 17.8598% | 27.6657% | 4.4870% | 4.4670% | No |
| ICICIBANK.NS | 193 | 4 (2.0725%) | 14 (7.2539%) | 90.6736% | 53.8860% | 16.9326% | 22.0641% | 3.8420% | 3.8301% | No |
| MARUTI.NS | 193 | 12 (6.2176%) | 18 (9.3264%) | 84.4560% | 52.3316% | 19.1280% | 31.2545% | 4.9898% | 4.9867% | No |
| SUNPHARMA.NS | 193 | 4 (2.0725%) | 17 (8.8083%) | 89.1192% | 43.5233% | 17.4463% | 22.6744% | 4.4683% | 4.4541% | No |
| BHARTIARTL.NS | 193 | 4 (2.0725%) | 14 (7.2539%) | 90.6736% | 52.8497% | 19.0603% | 24.5720% | 4.2004% | 4.1470% | No |

Both estimators beat the no-change MAPE on 3 of 10 stocks
(RELIANCE.NS, TCS.NS, ITC.NS); GBM beat it on 4 of 10 (adding INFY.NS).

### Coverage by forecast-origin year

Origins grouped by the calendar year of `origin_date`. 2022 has 4 origins per
stock (40 pooled) and is flagged as very few origins; 2026 is a partial year
(41 origins per stock, 410 pooled) and is reported separately below.

| Origin year | Origins | Min per stock | GBM 90% | Full 90% | VT 90% | GBM 50% | Full 50% | VT 50% | Flag |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 2022 | 40 | 4 | 100.0000% | 100.0000% | 100.0000% | 67.5000% | 55.0000% | 55.0000% | Very few origins |
| 2023 | 490 | 49 | 92.8571% | 90.0000% | 90.8163% | 52.2449% | 47.3469% | 49.1837% | — |
| 2024 | 490 | 49 | 88.5714% | 88.5714% | 87.9592% | 47.1429% | 48.1633% | 47.3469% | — |
| 2025 | 500 | 50 | 94.0000% | 93.2000% | 93.4000% | 58.0000% | 57.4000% | 57.2000% | — |
| 2026 | 410 | 41 | 83.4146% | 83.4146% | 82.1951% | 46.0976% | 45.6098% | 45.3659% | Partial year |

Mean 90% interval width by origin year (% of S0):

| Origin year | GBM | Full QMLE | Variance-target QMLE |
|---|---:|---:|---:|
| 2022 | 24.2424% | 22.7609% | 22.8393% |
| 2023 | 19.6995% | 18.3138% | 18.6658% |
| 2024 | 18.8886% | 19.7943% | 19.1143% |
| 2025 | 20.0234% | 19.6682% | 19.6483% |
| 2026 | 20.1709% | 20.8336% | 20.5243% |

### 2026 coverage reported separately

2026 is a partial year (last origin `2026-10-27`, targets through
`2026-11-30`; 41 origins per stock, 410 pooled). These numbers were not used
to choose parameters or estimators.

| Model | Origins | 90% coverage | 50% coverage | Mean 90% width (% S0) |
|---|---:|---:|---:|---:|
| GBM baseline | 410 | 83.4146% | 46.0976% | 20.1709% |
| GARCH full QMLE | 410 | 83.4146% | 45.6098% | 20.8336% |
| GARCH variance-target QMLE | 410 | 82.1951% | 45.3659% | 20.5243% |

Per-stock 2026 90% coverage (41 origins per stock):

| Stock | GBM | Full QMLE | Variance-target QMLE |
|---|---:|---:|---:|
| RELIANCE.NS | 87.8049% | 82.9268% | 80.4878% |
| TCS.NS | 70.7317% | 73.1707% | 70.7317% |
| INFY.NS | 78.0488% | 82.9268% | 78.0488% |
| ITC.NS | 90.2439% | 92.6829% | 90.2439% |
| TATASTEEL.NS | 97.5610% | 97.5610% | 97.5610% |
| HDFCBANK.NS | 73.1707% | 75.6098% | 75.6098% |
| ICICIBANK.NS | 80.4878% | 80.4878% | 80.4878% |
| MARUTI.NS | 80.4878% | 75.6098% | 75.6098% |
| SUNPHARMA.NS | 92.6829% | 90.2439% | 90.2439% |
| BHARTIARTL.NS | 82.9268% | 82.9268% | 82.9268% |

### Kupiec POF test (non-overlapping windows)

Same non-overlapping rule as GBM: every 4th origin per stock
(`origins[::4]`), giving 49 windows per stock and 490 pooled windows. Expected
failure rates are 10% for the 90% band and 5% for the lower tail (`p05`).

| Model | Test | Expected | Windows | Failures | Observed | LR statistic | p-value | Result at 5% |
|---|---|---:|---:|---:|---:|---:|---:|---|
| GBM baseline | 90% band | 10% | 490 | 52 | 10.6122% | 0.200490 | 0.654325 | Pass |
| GBM baseline | Lower tail | 5% | 490 | 18 | 3.6735% | 1.991494 | 0.158185 | Pass |
| GARCH full | 90% band | 10% | 490 | 56 | 11.4286% | 1.067220 | 0.301574 | Pass |
| GARCH full | Lower tail | 5% | 490 | 23 | 4.6939% | 0.098599 | 0.753518 | Pass |
| GARCH variance-target | 90% band | 10% | 490 | 56 | 11.4286% | 1.067220 | 0.301574 | Pass |
| GARCH variance-target | Lower tail | 5% | 490 | 23 | 4.6939% | 0.098599 | 0.753518 | Pass |

All 20 per-stock Kupiec tests (10 stocks x 2 tests) pass at the 5% level for
each GARCH estimator; unlike GBM, there are no zero-failure lower-tail
rejections. As in `RESULTS.md`, a pass is not proof the model is right, and
the pooled p-value assumes independence across correlated stocks.

---

## 4. Findings

- Verification: all 34 GARCH checks pass, covering constant-variance reduction
  to GBM, zero drift, `v0` as daily variance, multi-step expected price,
  determinism, path output, invalid inputs, accepted boundary fits, and QMLE
  recovery on 20,000 synthetic points. Both estimators recover the synthetic
  parameters within tolerance.
- Fit robustness: all 3,860 windows returned valid parameters with zero failed
  starts. Boundary fits were treated as valid and counted: 495 fits (25.65%)
  for full QMLE and 459 fits (23.78%) for variance targeting.
- Under the fixed criterion, **neither GARCH estimator is better than GBM**:
  pooled 90% coverage is within 2 points of 90% for both (89.2746% full,
  89.1192% variance-target), but pooled mean interval scores are higher than
  GBM's 26.6235% (26.7007% full, 26.6415% variance-target; deltas +0.0772 and
  +0.0180 percentage points of S0).
- Between the two GARCH estimators, variance targeting has the lower pooled
  interval score and narrower mean interval width (19.5155% vs 19.6680% of S0),
  while full QMLE has slightly higher overall 90% and 50% coverage and higher
  2026 coverage (83.4146% vs 82.1951%). The differences are small, and neither
  beats the GBM baseline under the fixed rule.
- Neither GARCH estimator beats the no-change baseline on overall median MAPE
  (4.7345% full, 4.7340% variance-target, 4.7264% no-change), matching the GBM
  conclusion. Each beats no-change on 3 of 10 stocks.
- Tail frequencies for both GARCH estimators are closer to symmetric than GBM
  but breach slightly more often on both sides: full 83 below p05 / 124 above
  p95; variance-target 85 / 125; nominal expectation is about 5% per tail.
- Yearly coverage is similar to GBM: non-flagged years range from 87.96% to
  93.40% for GARCH 90% coverage; 2026 is lower for all three models (83.41%
  GBM, 83.41% full, 82.20% variance-target) and was reported separately, not
  tuned on.
- Kupiec POF passes the pooled 90% band and lower-tail tests for both GARCH
  estimators, and all 20 per-stock tests pass for each.

### Status and decision

**Decision (2026-12-22):** GBM remains the default model and benchmark.
Neither GARCH estimator is adopted; GARCH(1,1) (full and variance-target QMLE)
is retained as optional reference work only, because neither estimator
improved on GBM under the pre-fixed criterion. Between the GARCH variants,
variance targeting had the marginally lower pooled interval score while full
QMLE had slightly better overall and 2026 coverage.

**Update (2026-12-24):** The local FastAPI/dashboard can run GARCH(1,1) on
demand as an optional simulation (`model=garch`, variance-target QMLE on the
same 252-day window) alongside the default GBM, using the existing C++
`garch_cli` engine. GBM remains the default benchmark and the dashboard labels
GARCH as optional, not superior. Subsequent frontend work (Weather Forecast dark
redesign, three views, hidden-by-default charts, plot-area reveal, ticker-change
value fade and expand-in-place details) did not retune or rerun any engine or
backtest; the 2026-12-22 adoption decision and all results in this file are
unchanged. See `PROJECT_CONTEXT.md` and `docs/frontend-design.md` for the
current application state.

---

## 5. Reproducibility

```bash
# Build garch_cli and run engine/estimator verification (34 checks)
.venv/bin/python scripts/verify_garch.py

# Walk-forward backtest for both estimators
.venv/bin/python scripts/backtest_garch.py

# Force local CSV prices instead of DB-with-fallback
.venv/bin/python scripts/backtest_garch.py --prices-source csv
```

Defaults: 10 stocks, `2021-12-01` to `2026-11-30`, 20-day horizon, 5-day
origin step, 252-day estimation window, 10,000 simulations, zero drift, 8
workers. The backtest took about 6 minutes 13 seconds on this machine.

---

## 6. VaR and CVaR (95%) verification and backtest (added 2026-12-24)

This section records the additive 95% VaR and CVaR outputs for the GARCH(1,1)
engine. The RNG, simulation paths, existing summary fields and the
walk-forward origins/seeds were not changed, and Sections 1–5 are preserved as
the original 2026-12-22 record. This appended run used the available
TimescaleDB price source (the earlier Section 3 run used local CSV fallback);
the fixed success criterion and 2026-12-22 adoption decision are unchanged.
GBM remains the default benchmark; GARCH(1,1) remains optional and not
adopted. VaR/CVaR are model estimates, not a maximum possible loss or
investment advice.

Definitions (positive values indicate an estimated loss relative to `S0`):

- **95% VaR:** `S0 - p05`, where `p05` is the simulated 5th percentile of
  terminal prices.
- **95% CVaR:** `S0 - mean(worst 5% of simulated terminal prices)`, using
  `k = max(1, round(0.05 * sims))` lowest sorted terminal prices (500 of
  10,000 in this backtest). By construction `CVaR >= VaR`.

### Verification additions

`scripts/verify_garch.py` now runs **42 checks; all pass** (the 34 existing
checks plus 8 VaR/CVaR checks). On the constant-variance reduction case
(`S0=100`, `mu=0.08`, `sigma=0.25`, `omega=h`, `alpha=beta=0`, `v0=h`, 252
days, 200,000 sims, seed `12345`):

| Check | Actual | Expected | Abs error | Tolerance | Result |
|---|---:|---:|---:|---:|---|
| `constant_variance_var_95` | 30.39675543 | 30.40402193 | 0.00726650 | 0.1 | Pass |
| `constant_variance_cvar_95_tail_average_closed_form` | 62.94998802 | 62.94510049 | 0.00488753 | 0.75 | Pass |
| `constant_variance_var_95_matches_gbm` | 30.39675543 | 30.39675543 | 0.00000000 | 1e-06 | Pass |
| `constant_variance_cvar_95_matches_gbm` | 37.05001198 | 37.05001198 | 0.00000000 | 1e-06 | Pass |
| `constant_variance_var_pct_of_s0` | 30.39675543% | 30.39675543% | 0.00000000 | 1e-06 | Pass |
| `constant_variance_cvar_pct_of_s0` | 37.05001198% | 37.05001198% | 0.00000000 | 1e-06 | Pass |
| `constant_variance_cvar_ge_var` (CVaR 37.05001198 >= VaR 30.39675543) | `true` | `true` | — | — | Pass |
| `garch_stochastic_cvar_ge_var` (CVaR 16.63951871 >= VaR) | `true` | `true` | — | — | Pass |

The closed-form expected tail average is
`S0 * exp(mu*T) * N(-1.6449 - sigma*sqrt(T)) / 0.05`. With
`alpha = beta = 0`, the GARCH engine reproduces GBM's VaR, CVaR and
percentage fields for the same seed and inputs, and `CVaR >= VaR` also holds
on a stochastic-variance case. Existing same-seed outputs (`mean`, `median`,
`p05`, `p95`, `profit_probability`) are unchanged.

### VaR breach backtest

A VaR breach is `(S0 - actual) > var_95`, equivalent to the existing
`actual < p05` lower-tail condition.

| Metric | GARCH full QMLE | GARCH variance-target QMLE |
|---|---:|---:|
| Origins | 1,930 | 1,930 |
| VaR breaches (actual < p05) | 83 (4.3005%) | 85 (4.4041%) |
| Pooled Kupiec lower-tail windows (non-overlapping) | 490 | 490 |
| Pooled Kupiec failures / observed rate | 23 / 4.6939% (expected 5%) | 23 / 4.6939% |
| Pooled Kupiec LR statistic | 0.098599 | 0.098599 |
| Pooled Kupiec p-value (5% level) | 0.753518 (Pass) | 0.753518 (Pass) |
| Breach days for CVaR (descriptive only) | 83 | 85 |
| Mean realised loss on breach days | INR 402.3400 (11.9267% of S0) | INR 400.1768 (12.0531% of S0) |
| Mean predicted CVaR on breach days | INR 373.4954 (10.8822% of S0) | INR 374.6600 (11.1881% of S0) |

All 20 per-stock non-overlapping lower-tail Kupiec tests (10 stocks x 2
estimators, 49 windows each) pass at the 5% level.

### Per-stock result: full QMLE

| Stock | VaR breaches | Kupiec 49-window lower tail | Mean realised loss on breach days (% S0) | Mean predicted CVaR on breach days (% S0) |
|---|---:|---|---:|---:|
| RELIANCE.NS | 8 (4.1451%) | 3/49, LR 0.121670, p 0.727231, Pass | 10.0408% | 10.7811% |
| TCS.NS | 11 (5.6995%) | 3/49, LR 0.121670, p 0.727231, Pass | 12.7108% | 11.3583% |
| INFY.NS | 14 (7.2539%) | 3/49, LR 0.121670, p 0.727231, Pass | 14.1067% | 12.2559% |
| ITC.NS | 10 (5.1813%) | 2/49, LR 0.092573, p 0.760931, Pass | 12.7841% | 9.8726% |
| TATASTEEL.NS | 2 (1.0363%) | 1/49, LR 1.152529, p 0.283020, Pass | 12.8275% | 15.3469% |
| HDFCBANK.NS | 13 (6.7358%) | 4/49, LR 0.873844, p 0.349893, Pass | 11.5080% | 9.1366% |
| ICICIBANK.NS | 4 (2.0725%) | 2/49, LR 0.092573, p 0.760931, Pass | 9.7158% | 9.5373% |
| MARUTI.NS | 12 (6.2176%) | 3/49, LR 0.121670, p 0.727231, Pass | 12.4414% | 11.7450% |
| SUNPHARMA.NS | 5 (2.5907%) | 1/49, LR 1.152529, p 0.283020, Pass | 8.4108% | 9.9552% |
| BHARTIARTL.NS | 4 (2.0725%) | 1/49, LR 1.152529, p 0.283020, Pass | 9.7411% | 10.8466% |

### Per-stock result: variance-target QMLE

| Stock | VaR breaches | Kupiec 49-window lower tail | Mean realised loss on breach days (% S0) | Mean predicted CVaR on breach days (% S0) |
|---|---:|---|---:|---:|
| RELIANCE.NS | 6 (3.1088%) | 2/49, LR 0.092573, p 0.760931, Pass | 10.5602% | 10.8440% |
| TCS.NS | 12 (6.2176%) | 2/49, LR 0.092573, p 0.760931, Pass | 12.5267% | 11.6094% |
| INFY.NS | 17 (8.8083%) | 4/49, LR 0.873844, p 0.349893, Pass | 13.8276% | 13.2584% |
| ITC.NS | 11 (5.6995%) | 3/49, LR 0.121670, p 0.727231, Pass | 12.5399% | 9.7518% |
| TATASTEEL.NS | 2 (1.0363%) | 1/49, LR 1.152529, p 0.283020, Pass | 12.8275% | 15.5028% |
| HDFCBANK.NS | 13 (6.7358%) | 4/49, LR 0.873844, p 0.349893, Pass | 11.5080% | 9.1242% |
| ICICIBANK.NS | 4 (2.0725%) | 2/49, LR 0.092573, p 0.760931, Pass | 9.7158% | 9.4804% |
| MARUTI.NS | 12 (6.2176%) | 3/49, LR 0.121670, p 0.727231, Pass | 12.4414% | 11.7099% |
| SUNPHARMA.NS | 4 (2.0725%) | 1/49, LR 1.152529, p 0.283020, Pass | 8.8598% | 10.4913% |
| BHARTIARTL.NS | 4 (2.0725%) | 1/49, LR 1.152529, p 0.283020, Pass | 9.7411% | 10.9808% |

Price-unit averages are in INR for this NSE-only universe. The CVaR
comparison is descriptive and conditional on VaR breach days; it is not a
maximum possible loss and does not change the fixed evaluation criterion,
the 2026-12-22 adoption decision, or the GBM default.

