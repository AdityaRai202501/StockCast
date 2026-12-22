"""GBM forecast service for the FastAPI bridge.

Uses the existing C++ simulate_cli engine via subprocess (arg list, no shell).
Volatility uses the same formula/path as scripts/backtest_gbm.py.
"""

from __future__ import annotations

import json
import math
import subprocess
import threading
from pathlib import Path
from typing import Any

import numpy as np

from scripts.build_engine import build_engine

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_BINARY = ROOT / "engine" / "build" / "simulate_cli"
TRADING_DAYS_PER_YEAR = 252.0
TRAILING_WINDOW = 252
MIN_PRICES = TRAILING_WINDOW + 1
ENGINE_TIMEOUT_SECONDS = 30
MAX_CONCURRENT_ENGINE_RUNS = 2

_engine_semaphore = threading.BoundedSemaphore(MAX_CONCURRENT_ENGINE_RUNS)
_engine_binary: Path | None = None


class EngineError(RuntimeError):
    """Raised when the GBM engine cannot be executed or returns invalid output."""


def _coerce_price(value: Any) -> float:
    price = float(value)
    if not math.isfinite(price) or price <= 0:
        raise ValueError("prices must be finite positive numbers")
    return price


def annualized_sigma_from_adj_closes(adj_closes: list[float]) -> float:
    """Annualized trailing volatility, same formula as scripts/backtest_gbm.py.

    - daily log returns from adj_close
    - trailing 252 returns (requires >= 253 prices)
    - sample std dev (ddof=1)
    - annualized by sqrt(252)
    """
    if len(adj_closes) < MIN_PRICES:
        raise ValueError(
            f"need at least {MIN_PRICES} adjusted-close prices for a {TRAILING_WINDOW}-return trailing window"
        )

    prices = np.array([_coerce_price(p) for p in adj_closes], dtype=float)
    returns = np.diff(np.log(prices))
    trailing_returns = returns[-TRAILING_WINDOW:]
    if len(trailing_returns) != TRAILING_WINDOW:
        raise ValueError(
            f"need at least {MIN_PRICES} adjusted-close prices for a {TRAILING_WINDOW}-return trailing window"
        )

    sigma_daily = float(np.std(trailing_returns, ddof=1))
    sigma_annual = sigma_daily * math.sqrt(TRADING_DAYS_PER_YEAR)
    if not math.isfinite(sigma_annual) or sigma_annual < 0:
        raise ValueError("computed sigma is invalid")
    return sigma_annual


def initialize_engine() -> Path:
    """Build/locate the GBM engine once at startup. Fails early with a clear message."""
    global _engine_binary
    try:
        binary = build_engine()
    except Exception as exc:  # noqa: BLE001
        raise EngineError(
            f"GBM engine unavailable: could not build/locate simulate_cli ({exc})"
        ) from exc

    if not binary.exists():
        raise EngineError(f"GBM engine unavailable: expected binary at {binary}")
    _engine_binary = binary
    return binary


def get_engine_binary() -> Path:
    global _engine_binary
    if _engine_binary is None:
        return initialize_engine()
    return _engine_binary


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
