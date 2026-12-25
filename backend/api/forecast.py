"""Forecast service for the FastAPI bridge.

Uses existing C++ engines via subprocess (arg list, no shell).
GBM volatility uses the same formula/path as scripts/backtest_gbm.py.
GARCH(1,1) uses the existing Gaussian QMLE estimator (scripts/garch_estimation.py).
"""

from __future__ import annotations

import json
import math
import subprocess
import threading
from pathlib import Path
from typing import Any

import numpy as np

from backend.api.price_events import filter_returns_for_window
from scripts.build_engine import build_engine, build_garch_engine
from scripts.garch_estimation import fit_garch

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_BINARY = ROOT / "engine" / "build" / "simulate_cli"
DEFAULT_GARCH_BINARY = ROOT / "engine" / "build" / "garch_cli"
TRADING_DAYS_PER_YEAR = 252.0
TRAILING_WINDOW = 252
MIN_PRICES = TRAILING_WINDOW + 1
ENGINE_TIMEOUT_SECONDS = 30
MAX_CONCURRENT_ENGINE_RUNS = 2

_engine_semaphore = threading.BoundedSemaphore(MAX_CONCURRENT_ENGINE_RUNS)
_engine_binary: Path | None = None
_garch_engine_binary: Path | None = None


class EngineError(RuntimeError):
    """Raised when a simulation engine cannot be executed or returns invalid output."""


def _coerce_price(value: Any) -> float:
    price = float(value)
    if not math.isfinite(price) or price <= 0:
        raise ValueError("prices must be finite positive numbers")
    return price


def _prices_array(adj_closes: list[float]) -> np.ndarray:
    if len(adj_closes) < MIN_PRICES:
        raise ValueError(
            f"need at least {MIN_PRICES} adjusted-close prices for a {TRAILING_WINDOW}-return trailing window"
        )
    prices = np.array([_coerce_price(p) for p in adj_closes], dtype=float)
    return prices


def trailing_log_returns(
    adj_closes: list[float],
    dates: list[str] | None = None,
    excluded_return_end_dates: list[str] | None = None,
) -> np.ndarray:
    """Trailing daily log returns from adjusted closes (same window as GBM).

    When event dates are excluded, returns whose end date is excluded are
    dropped and the window is taken from the remaining returns.
    """
    prices = _prices_array(adj_closes)
    returns = np.diff(np.log(prices))
    if dates is not None and excluded_return_end_dates:
        if len(dates) != len(prices):
            raise ValueError("dates and adj_closes must have equal length")
        returns, _ = filter_returns_for_window(dates, returns, excluded_return_end_dates)
    trailing_returns = returns[-TRAILING_WINDOW:]
    if len(trailing_returns) < TRAILING_WINDOW:
        raise ValueError(
            f"need at least {TRAILING_WINDOW} usable daily returns for a {TRAILING_WINDOW}-return trailing window "
            f"after applying price-event exclusions (found {len(trailing_returns)})"
        )
    if len(trailing_returns) > TRAILING_WINDOW:
        trailing_returns = trailing_returns[-TRAILING_WINDOW:]
    if not np.all(np.isfinite(trailing_returns)):
        raise ValueError("returns contain non-finite values")
    return trailing_returns


def annualized_sigma_from_adj_closes(
    adj_closes: list[float],
    dates: list[str] | None = None,
    excluded_return_end_dates: list[str] | None = None,
) -> float:
    """Annualized trailing volatility, same formula as scripts/backtest_gbm.py.

    - daily log returns from adj_close
    - trailing 252 returns (requires >= 253 prices)
    - sample std dev (ddof=1)
    - annualized by sqrt(252)
    """
    trailing_returns = trailing_log_returns(adj_closes, dates=dates, excluded_return_end_dates=excluded_return_end_dates)
    sigma_daily = float(np.std(trailing_returns, ddof=1))
    sigma_annual = sigma_daily * math.sqrt(TRADING_DAYS_PER_YEAR)
    if not math.isfinite(sigma_annual) or sigma_annual < 0:
        raise ValueError("computed sigma is invalid")
    return sigma_annual


def garch_params_from_adj_closes(
    adj_closes: list[float],
    mu: float = 0.0,
    dates: list[str] | None = None,
    excluded_return_end_dates: list[str] | None = None,
) -> dict[str, Any]:
    """Fit GARCH(1,1) (variance-target QMLE) on the same trailing window.

    Uses the existing estimator in scripts/garch_estimation.py. Variance targeting
    is used because it had the marginally lower pooled interval score in
    GARCH_RESULTS.md (while GBM remains the default benchmark).
    """
    trailing_returns = trailing_log_returns(adj_closes, dates=dates, excluded_return_end_dates=excluded_return_end_dates)
    fit = fit_garch(trailing_returns, method="variance_target", mu=mu)
    return {
        "omega": float(fit["omega"]),
        "alpha": float(fit["alpha"]),
        "beta": float(fit["beta"]),
        "v0": float(fit["v0"]),
        "persistence": float(fit["persistence"]),
        "unconditional_variance_daily": float(fit["unconditional_variance"]),
        "sigma_annual_from_v0": float(math.sqrt(TRADING_DAYS_PER_YEAR * fit["v0"])),
        "method": "variance_target_qmle",
    }


def _build_binary(builder, name: str) -> Path:
    try:
        binary = builder()
    except Exception as exc:  # noqa: BLE001
        raise EngineError(
            f"simulation engine unavailable: could not build/locate {name} ({exc})"
        ) from exc
    if not binary.exists():
        raise EngineError(f"simulation engine unavailable: expected binary at {binary}")
    return binary


def initialize_engine() -> Path:
    """Build/locate the GBM engine once at startup. Fails early with a clear message."""
    global _engine_binary
    _engine_binary = _build_binary(build_engine, "simulate_cli")
    return _engine_binary


def initialize_garch_engine() -> Path:
    """Build/locate the GARCH engine once at startup. Fails early with a clear message."""
    global _garch_engine_binary
    _garch_engine_binary = _build_binary(build_garch_engine, "garch_cli")
    return _garch_engine_binary


def initialize_engines() -> dict[str, Path]:
    """Build/locate both simulation engines at startup."""
    return {
        "gbm": initialize_engine(),
        "garch": initialize_garch_engine(),
    }


def get_engine_binary() -> Path:
    global _engine_binary
    if _engine_binary is None:
        return initialize_engine()
    return _engine_binary


def get_garch_engine_binary() -> Path:
    global _garch_engine_binary
    if _garch_engine_binary is None:
        return initialize_garch_engine()
    return _garch_engine_binary


def _run_engine(cmd: list[str], timeout_seconds: int) -> dict[str, Any]:
    acquired = _engine_semaphore.acquire(timeout=timeout_seconds)
    if not acquired:
        raise EngineError("forecast engine is busy; try again shortly")

    try:
        cp = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise EngineError("forecast engine timed out") from exc
    except OSError as exc:
        raise EngineError(f"forecast engine could not be started: {exc.__class__.__name__}") from exc
    finally:
        _engine_semaphore.release()

    if cp.returncode != 0:
        stderr = (cp.stderr or "").strip()
        detail = stderr.splitlines()[-1] if stderr else f"exit code {cp.returncode}"
        raise EngineError(f"forecast engine failed: {detail}")

    try:
        payload = json.loads(cp.stdout)
    except json.JSONDecodeError as exc:
        raise EngineError("forecast engine returned invalid JSON") from exc

    if not isinstance(payload, dict):
        raise EngineError("forecast engine returned an invalid response")
    return payload


def run_gbm_engine(
    *,
    s0: float,
    mu: float,
    sigma: float,
    days: int,
    sims: int,
    seed: int,
    timeout_seconds: int = ENGINE_TIMEOUT_SECONDS,
) -> dict[str, Any]:
    binary = get_engine_binary()
    cmd = [
        str(binary),
        "--s0",
        format(s0, ".15g"),
        "--mu",
        format(mu, ".15g"),
        "--sigma",
        format(sigma, ".15g"),
        "--days",
        str(int(days)),
        "--sims",
        str(int(sims)),
        "--seed",
        str(int(seed)),
    ]
    return _run_engine(cmd, timeout_seconds)


def run_garch_engine(
    *,
    s0: float,
    mu: float,
    omega: float,
    alpha: float,
    beta: float,
    v0: float,
    days: int,
    sims: int,
    seed: int,
    timeout_seconds: int = ENGINE_TIMEOUT_SECONDS,
) -> dict[str, Any]:
    binary = get_garch_engine_binary()
    cmd = [
        str(binary),
        "--s0",
        format(s0, ".15g"),
        "--mu",
        format(mu, ".15g"),
        "--omega",
        format(omega, ".15g"),
        "--alpha",
        format(alpha, ".15g"),
        "--beta",
        format(beta, ".15g"),
        "--v0",
        format(v0, ".15g"),
        "--days",
        str(int(days)),
        "--sims",
        str(int(sims)),
        "--seed",
        str(int(seed)),
    ]
    return _run_engine(cmd, timeout_seconds)
