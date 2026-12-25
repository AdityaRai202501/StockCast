"""Maximum-likelihood estimation for Merton jump-diffusion.

Model (daily log returns, dt = 1/252):

    r_t = (mu - lambda*kappa - 0.5*sigma^2)*dt + sigma*sqrt(dt)*Z
          + sum_{i=1}^{K_t} J_i
    kappa = exp(mu_j + 0.5*sigma_j^2) - 1
    Z ~ N(0, 1), K_t ~ Poisson(lambda*dt), J_i ~ N(mu_j, sigma_j^2)

Exact daily density is a Poisson-weighted Gaussian mixture truncated at
K_max = 15. With lambda <= 50, lambda*dt <= 0.1984 so P(K > 15) < 1e-21.

Four parameters are estimated by bounded multi-start L-BFGS-B:
(sigma, lambda, mu_j, sigma_j), with annualized drift `mu` held fixed
(default 0.0 in backtests, matching GBM and GARCH).

Boundary fits are valid and counted rather than rejected.
"""

from __future__ import annotations

import math
from typing import Iterable

import numpy as np
from scipy.optimize import minimize
from scipy.special import gammaln, logsumexp

TRADING_DAYS_PER_YEAR = 252.0
DT = 1.0 / TRADING_DAYS_PER_YEAR
K_MAX = 15
_K_VALUES = np.arange(K_MAX + 1, dtype=float)
_LOG_K_FACT = gammaln(_K_VALUES + 1.0)
_LOG_2PI = math.log(2.0 * math.pi)

BOUNDS = (
    (0.01, 2.0),     # sigma: annualized diffusive volatility
    (0.0, 50.0),     # lambda: annualized jump intensity
    (-0.20, 0.20),   # mu_j: mean log-jump
    (0.005, 0.30),   # sigma_j: std dev of log-jump
)

BOUNDARY_THRESHOLDS = {
    "sigma_low": 0.011,
    "sigma_high": 1.99,
    "lambda_low": 1e-3,
    "lambda_high": 49.9,
    "mu_j_abs": 0.199,
    "sigma_j_low": 0.006,
    "sigma_j_high": 0.299,
}

# (sigma_scale_of_sample_vol, lambda, mu_j, sigma_j)
DEFAULT_STARTS = (
    (0.95, 2.0, -0.02, 0.03),
    (0.85, 10.0, -0.01, 0.04),
    (0.75, 20.0, 0.00, 0.05),
)


class MertonFitError(RuntimeError):
    """Raised when no valid Merton fit can be produced."""


def jump_compensator(mu_j: float, sigma_j: float) -> float:
    return math.exp(mu_j + 0.5 * sigma_j * sigma_j) - 1.0


def merton_nll(
    params: Iterable[float],
    returns: np.ndarray,
    mu: float = 0.0,
) -> float:
    sigma, lam, mu_j, sigma_j = (float(x) for x in params)
    if (
        not all(math.isfinite(x) for x in (sigma, lam, mu_j, sigma_j))
        or sigma <= 0.0
        or lam < 0.0
        or sigma_j <= 0.0
    ):
        return 1e100

    try:
        kappa = jump_compensator(mu_j, sigma_j)
    except OverflowError:
        return 1e100
    if not math.isfinite(kappa):
        return 1e100

    drift_dt = (mu - lam * kappa - 0.5 * sigma * sigma) * DT
    diff_var_dt = sigma * sigma * DT
    jump_var = sigma_j * sigma_j

    if lam == 0.0:
        diff = returns - drift_dt
        nll = 0.5 * (
            len(returns) * (_LOG_2PI + math.log(diff_var_dt))
            + float(np.sum(diff * diff)) / diff_var_dt
        )
        return nll if math.isfinite(nll) else 1e100

    lam_dt = lam * DT
    log_pois = -lam_dt + _K_VALUES * math.log(lam_dt) - _LOG_K_FACT  # (K+1,)
    means = drift_dt + _K_VALUES * mu_j                              # (K+1,)
    variances = diff_var_dt + _K_VALUES * jump_var                   # (K+1,)
    log_norm_const = -0.5 * (_LOG_2PI + np.log(variances))           # (K+1,)

    # Broadcast: (K+1, N)
    diffs = returns[None, :] - means[:, None]
    log_comp = (
        log_pois[:, None]
        + log_norm_const[:, None]
        - 0.5 * (diffs * diffs) / variances[:, None]
    )
    log_lik = logsumexp(log_comp, axis=0)
    nll = -float(np.sum(log_lik))
    return nll if math.isfinite(nll) else 1e100


def _boundary_flags(
    sigma: float, lam: float, mu_j: float, sigma_j: float
) -> dict[str, bool]:
    t = BOUNDARY_THRESHOLDS
    sigma_b = sigma <= t["sigma_low"] or sigma >= t["sigma_high"]
    lambda_b = lam <= t["lambda_low"] or lam >= t["lambda_high"]
    mu_j_b = abs(mu_j) >= t["mu_j_abs"]
    sigma_j_b = sigma_j <= t["sigma_j_low"] or sigma_j >= t["sigma_j_high"]
    return {
        "sigma_boundary": bool(sigma_b),
        "lambda_boundary": bool(lambda_b),
        "mu_j_boundary": bool(mu_j_b),
        "sigma_j_boundary": bool(sigma_j_b),
        "any_boundary": bool(sigma_b or lambda_b or mu_j_b or sigma_j_b),
    }


def _clip_start(
    sigma_raw: float, lam: float, mu_j: float, sigma_j: float
) -> np.ndarray:
    vals = (sigma_raw, lam, mu_j, sigma_j)
    clipped = []
    for val, (lo, hi) in zip(vals, BOUNDS):
        clipped.append(float(min(max(val, lo), hi)))
    return np.array(clipped, dtype=float)


def fit_merton(
    returns: Iterable[float],
    *,
    mu: float = 0.0,
    starts: Iterable[tuple[float, float, float, float]] = DEFAULT_STARTS,
) -> dict:
    """Fit Merton jump-diffusion parameters by bounded MLE.

    Args:
        returns: Daily log returns for the estimation window.
        mu: Annualized expected arithmetic-return drift (fixed input).
        starts: Sequence of (sigma_scale, lambda, mu_j, sigma_j) initializations.

    Returns:
        Dictionary with estimated parameters, kappa, log-likelihood,
        optimizer diagnostics, and boundary-fit flags.
    """
    values = np.asarray(list(returns), dtype=float)
    if values.ndim != 1 or len(values) < 100:
        raise ValueError("at least 100 daily returns are required")
    if not np.all(np.isfinite(values)):
        raise ValueError("returns contain non-finite values")

    sample_var = float(np.var(values, ddof=1))
    if not math.isfinite(sample_var) or sample_var <= 0.0:
        raise ValueError("sample variance must be positive")
    sample_vol_annual = math.sqrt(sample_var * TRADING_DAYS_PER_YEAR)

    start_list = tuple(starts)
    attempts: list[dict] = []
    failures: list[str] = []

    for sigma_scale, lam0, mu_j0, sigma_j0 in start_list:
        theta0 = _clip_start(sigma_scale * sample_vol_annual, lam0, mu_j0, sigma_j0)
        result = minimize(
            merton_nll,
            theta0,
            args=(values, mu),
            method="L-BFGS-B",
            bounds=BOUNDS,
            options={"maxiter": 1000, "ftol": 1e-10, "gtol": 1e-7, "maxls": 50},
        )
        if not result.success:
            failures.append(str(result.message))
            continue

        sigma, lam, mu_j, sigma_j = (float(x) for x in result.x)
        nll = float(result.fun)
        if (
            not math.isfinite(nll)
            or not all(math.isfinite(x) for x in (sigma, lam, mu_j, sigma_j))
            or sigma <= 0.0
            or lam < 0.0
            or sigma_j <= 0.0
        ):
            failures.append("optimizer returned invalid parameters")
            continue

        kappa = jump_compensator(mu_j, sigma_j)
        total_var_annual = sigma * sigma + lam * (mu_j * mu_j + sigma_j * sigma_j)
        attempts.append({
            "sigma": sigma,
            "lambda": lam,
            "mu_j": mu_j,
            "sigma_j": sigma_j,
            "kappa": kappa,
            "total_vol_annual": math.sqrt(total_var_annual),
            "log_likelihood": -nll,
            "nll": nll,
            "optimizer_success": True,
            "optimizer_message": str(result.message),
            "optimizer_nit": int(result.nit),
            "optimizer_nfev": int(result.nfev),
        })

    if not attempts:
        raise MertonFitError(
            "Merton optimization failed for all starts: "
            + ("; ".join(failures) if failures else "unknown error")
        )

    best = min(attempts, key=lambda item: item["nll"])
    best["sample_vol_annual"] = sample_vol_annual
    best["n_returns"] = len(values)
    best["n_starts_attempted"] = len(start_list)
    best["n_starts_failed"] = len(failures)
    best["boundary"] = _boundary_flags(
        best["sigma"], best["lambda"], best["mu_j"], best["sigma_j"]
    )
    return best


def fit_merton_job(payload: tuple) -> dict:
    """Process-pool job wrapper that preserves stock/origin context on errors."""
    ticker, origin_date, returns, mu = payload
    try:
        fit = fit_merton(returns, mu=mu)
        return {
            "ticker": ticker,
            "origin_date": origin_date,
            "fit": fit,
            "error": None,
        }
    except Exception as exc:  # noqa: BLE001 - reported by the backtest driver
        return {
            "ticker": ticker,
            "origin_date": origin_date,
            "fit": None,
            "error": f"{type(exc).__name__}: {exc}",
        }
