"""Gaussian QMLE for GARCH(1,1) with a GBM-consistent mean.

Model (daily log returns, dt = 1/252):

    r_t = mu*dt - 0.5*h_t + sqrt(h_t)*z_t,   z_t ~ N(0, 1)
    h_{t+1} = omega + alpha*eps_t^2 + beta*h_t
    eps_t = sqrt(h_t)*z_t

`h_t` and the simulation input `v0` are daily variances. `mu` is an
annualized expected arithmetic-return drift. The mean convention matches the
GBM engine: E[P_{t+1} | F_t] = P_t * exp(mu*dt), and constant h reduces to GBM.

For estimation, the observed innovation is defined consistently with the
simulation mean:

    eps_t = r_t - mu*dt + 0.5*h_t

Two estimators are supported:

- ``full``: estimate omega, alpha and beta by Gaussian QMLE.
- ``variance_target``: fix the unconditional variance to the estimation-window
  sample variance and estimate alpha and beta; omega is then
  ``sample_variance * (1 - alpha - beta)``.

The optimizer uses a stationarity-preserving reparameterization. Boundary fits
(alpha or beta near zero, persistence near its upper bound) are valid and are
counted rather than rejected.
"""

from __future__ import annotations

import math
from typing import Iterable

import numpy as np
from scipy.optimize import minimize

TRADING_DAYS_PER_YEAR = 252.0
DT = 1.0 / TRADING_DAYS_PER_YEAR
MAX_PERSISTENCE = 0.9999
BOUNDARY_EPS = 1e-4
PERSISTENCE_BOUNDARY = 0.999
DEFAULT_STARTS = (
    (0.95, 0.05),
    (0.80, 0.10),
)


class GarchFitError(RuntimeError):
    """Raised when no valid GARCH fit can be produced."""


def _sigmoid(x: float) -> float:
    if x >= 0.0:
        z = math.exp(-x)
        return 1.0 / (1.0 + z)
    z = math.exp(x)
    return z / (1.0 + z)


def _logit(p: float) -> float:
    return math.log(p / (1.0 - p))


def _unpack(
    theta: np.ndarray, target_variance: float | None
) -> tuple[float, float, float, float, float]:
    """Map unconstrained optimizer variables to valid GARCH parameters."""
    if target_variance is None:
        uncond_var = math.exp(float(theta[0]))
        offset = 1
    else:
        uncond_var = target_variance
        offset = 0

    persistence = MAX_PERSISTENCE * _sigmoid(float(theta[offset]))
    alpha_share = _sigmoid(float(theta[offset + 1]))
    alpha = persistence * alpha_share
    beta = persistence - alpha
    omega = uncond_var * (1.0 - persistence)
    return omega, alpha, beta, persistence, uncond_var


def _filter(
    returns: np.ndarray,
    omega: float,
    alpha: float,
    beta: float,
    mu: float,
    h0: float,
) -> tuple[float, float, np.ndarray, np.ndarray]:
    """Filter the GARCH variance recursion and return (nll, h_next, eps, h)."""
    n = len(returns)
    h = h0
    eps_values = np.empty(n, dtype=float)
    h_values = np.empty(n, dtype=float)
    loglik = 0.0

    for i in range(n):
        if not math.isfinite(h) or h <= 0.0:
            raise ValueError("conditional variance became non-positive")
        h_values[i] = h
        eps = float(returns[i]) - mu * DT + 0.5 * h
        eps_values[i] = eps
        loglik += math.log(h) + eps * eps / h
        h = omega + alpha * eps * eps + beta * h

    nll = 0.5 * (n * math.log(2.0 * math.pi) + loglik)
    return nll, h, eps_values, h_values


def _objective(
    theta: np.ndarray,
    returns: np.ndarray,
    mu: float,
    h0: float,
    target_variance: float | None,
) -> float:
    try:
        omega, alpha, beta, _, _ = _unpack(theta, target_variance)
        if (
            not math.isfinite(omega)
            or not math.isfinite(alpha)
            or not math.isfinite(beta)
            or omega <= 0.0
            or alpha < 0.0
            or beta < 0.0
            or alpha + beta >= 1.0
        ):
            return 1e100
        nll, _, _, _ = _filter(returns, omega, alpha, beta, mu, h0)
        return nll if math.isfinite(nll) else 1e100
    except (ArithmeticError, ValueError):
        return 1e100


def _bounds(
    target_variance: float | None, log_target: float
) -> list[tuple[float, float]]:
    if target_variance is None:
        return [
            (log_target - 4.0, log_target + 4.0),
            (-10.0, 10.0),
            (-10.0, 10.0),
        ]
    return [(-10.0, 10.0), (-10.0, 10.0)]


def _initial_theta(
    persistence: float, alpha_share: float, target_variance: float | None, log_target: float
) -> np.ndarray:
    tail = [
        _logit(persistence / MAX_PERSISTENCE),
        _logit(alpha_share),
    ]
    if target_variance is None:
        return np.array([log_target, *tail], dtype=float)
    return np.array(tail, dtype=float)


def _boundary_flags(omega: float, alpha: float, beta: float, persistence: float) -> dict:
    alpha_boundary = alpha <= BOUNDARY_EPS
    beta_boundary = beta <= BOUNDARY_EPS
    persistence_boundary = persistence >= PERSISTENCE_BOUNDARY
    return {
        "alpha_boundary": bool(alpha_boundary),
        "beta_boundary": bool(beta_boundary),
        "persistence_boundary": bool(persistence_boundary),
        "any_boundary": bool(
            alpha_boundary or beta_boundary or persistence_boundary
        ),
    }


def fit_garch(
    returns: Iterable[float],
    *,
    method: str = "full",
    mu: float = 0.0,
    starts: Iterable[tuple[float, float]] = DEFAULT_STARTS,
) -> dict:
    """Fit GARCH(1,1) by Gaussian QMLE.

    Args:
        returns: Daily log returns for the estimation window.
        method: ``full`` or ``variance_target``.
        mu: Annualized expected arithmetic-return drift.
        starts: (persistence, alpha_share) starting values.

    Returns:
        Parameter summary including ``v0``, the daily conditional variance for
        the first forecast day, and boundary-fit counts.

    Raises:
        GarchFitError: if no optimizer start produces valid parameters.
    """
    if method not in {"full", "variance_target"}:
        raise ValueError("method must be 'full' or 'variance_target'")

    values = np.asarray(list(returns), dtype=float)
    if values.ndim != 1 or len(values) < 50:
        raise ValueError("at least 50 daily returns are required")
    if not np.all(np.isfinite(values)):
        raise ValueError("returns contain non-finite values")

    sample_variance = float(np.var(values, ddof=1))
    if not math.isfinite(sample_variance) or sample_variance <= 0.0:
        raise ValueError("sample variance must be positive")

    target_variance = sample_variance if method == "variance_target" else None
    h0 = sample_variance
    log_target = math.log(sample_variance)
    bounds = _bounds(target_variance, log_target)
    start_values = tuple(starts)

    attempts: list[dict] = []
    failures: list[str] = []
    for persistence, alpha_share in start_values:
        theta0 = _initial_theta(
            persistence, alpha_share, target_variance, log_target
        )
        result = minimize(
            _objective,
            theta0,
            args=(values, mu, h0, target_variance),
            method="L-BFGS-B",
            bounds=bounds,
            options={"maxiter": 1000, "ftol": 1e-9, "gtol": 1e-6, "maxls": 50},
        )
        if not result.success:
            failures.append(str(result.message))
            continue

        try:
            omega, alpha, beta, persistence_fit, uncond_var = _unpack(
                result.x, target_variance
            )
            nll, h_next, _, _ = _filter(
                values, omega, alpha, beta, mu, h0
            )
        except (ArithmeticError, ValueError) as exc:
            failures.append(str(exc))
            continue

        if (
            not math.isfinite(nll)
            or not math.isfinite(omega)
            or not math.isfinite(alpha)
            or not math.isfinite(beta)
            or not math.isfinite(h_next)
            or omega <= 0.0
            or alpha < 0.0
            or beta < 0.0
            or persistence_fit >= 1.0
            or h_next <= 0.0
        ):
            failures.append("optimizer returned invalid parameters")
            continue

        attempts.append({
            "omega": omega,
            "alpha": alpha,
            "beta": beta,
            "persistence": persistence_fit,
            "unconditional_variance": uncond_var,
            "log_likelihood": -nll,
            "nll": nll,
            "v0": h_next,
            "optimizer_success": True,
            "optimizer_message": str(result.message),
            "optimizer_nit": int(result.nit),
            "optimizer_nfev": int(result.nfev),
        })

    if not attempts:
        raise GarchFitError(
            "GARCH optimization failed for all starts: "
            + ("; ".join(failures) if failures else "unknown error")
        )

    best = min(attempts, key=lambda item: item["nll"])
    best["method"] = method
    best["h0"] = h0
    best["sample_variance"] = sample_variance
    best["n_starts_attempted"] = len(start_values)
    best["n_starts_failed"] = len(failures)
    best["boundary"] = _boundary_flags(
        best["omega"], best["alpha"], best["beta"], best["persistence"]
    )
    return best


def fit_methods(
    returns: Iterable[float],
    *,
    methods: Iterable[str] = ("full", "variance_target"),
    mu: float = 0.0,
) -> dict[str, dict]:
    """Fit each requested estimator on the same return window."""
    return {
        method: fit_garch(returns, method=method, mu=mu)
        for method in methods
    }


def fit_methods_job(payload: tuple) -> dict:
    """Process-pool job wrapper that keeps stock/origin context on errors."""
    ticker, origin_date, returns, methods, mu = payload
    try:
        fits = fit_methods(returns, methods=methods, mu=mu)
        return {
            "ticker": ticker,
            "origin_date": origin_date,
            "fits": fits,
            "error": None,
        }
    except Exception as exc:  # noqa: BLE001 - reported by the backtest driver
        return {
            "ticker": ticker,
            "origin_date": origin_date,
            "fits": None,
            "error": f"{type(exc).__name__}: {exc}",
        }
