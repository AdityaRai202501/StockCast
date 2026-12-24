"""Verify the C++ GARCH(1,1) engine and the Python QMLE estimator."""

from __future__ import annotations

import json
import math
import subprocess
import sys
from pathlib import Path
from statistics import NormalDist

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

from build_engine import build_engine, build_garch_engine  # noqa: E402
from garch_estimation import DT, fit_garch  # noqa: E402


def run_engine(
    binary: Path,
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
    final_only: bool = True,
) -> dict:
    cmd = [
        str(binary),
        "--s0", format(s0, ".15g"),
        "--mu", format(mu, ".15g"),
        "--omega", format(omega, ".15g"),
        "--alpha", format(alpha, ".15g"),
        "--beta", format(beta, ".15g"),
        "--v0", format(v0, ".15g"),
        "--days", str(days),
        "--sims", str(sims),
        "--seed", str(seed),
    ]
    if final_only:
        cmd.append("--final-only")
    result = subprocess.run(cmd, capture_output=True, text=True, check=True)
    return json.loads(result.stdout)


def run_gbm_engine(
    binary: Path,
    *,
    s0: float,
    mu: float,
    sigma: float,
    days: int,
    sims: int,
    seed: int,
    final_only: bool = True,
) -> dict:
    cmd = [
        str(binary),
        "--s0", format(s0, ".15g"),
        "--mu", format(mu, ".15g"),
        "--sigma", format(sigma, ".15g"),
        "--days", str(days),
        "--sims", str(sims),
        "--seed", str(seed),
    ]
    if final_only:
        cmd.append("--final-only")
    result = subprocess.run(cmd, capture_output=True, text=True, check=True)
    return json.loads(result.stdout)


def main() -> int:
    binary = build_garch_engine()
    gbm_binary = build_engine()
    nd = NormalDist()
    checks = []

    def add_check(
        name: str, actual: float, expected: float, tolerance: float
    ) -> None:
        passed = abs(actual - expected) <= tolerance
        checks.append({
            "name": name,
            "actual": actual,
            "expected": expected,
            "abs_error": abs(actual - expected),
            "tolerance": tolerance,
            "passed": passed,
        })

    # Constant variance must reduce to the GBM closed form.
    s0 = 100.0
    mu = 0.08
    sigma = 0.25
    days = 252
    sims = 200_000
    seed = 12345
    t = days / 252.0
    h = sigma * sigma / 252.0

    result = run_engine(
        binary,
        s0=s0,
        mu=mu,
        omega=h,
        alpha=0.0,
        beta=0.0,
        v0=h,
        days=days,
        sims=sims,
        seed=seed,
        final_only=True,
    )
    summary = result["summary"]

    log_drift = (mu - 0.5 * sigma * sigma) * t
    log_vol = sigma * math.sqrt(t)
    expected_mean = s0 * math.exp(mu * t)
    expected_median = s0 * math.exp(log_drift)
    theoretical_sd = math.sqrt(
        s0 * s0 * math.exp(2.0 * mu * t) * (math.exp(sigma * sigma * t) - 1.0)
    )
    mean_se = theoretical_sd / math.sqrt(sims)
    expected_p05 = s0 * math.exp(log_drift + log_vol * nd.inv_cdf(0.05))
    expected_p95 = s0 * math.exp(log_drift + log_vol * nd.inv_cdf(0.95))
    expected_prob = 100.0 * nd.cdf(log_drift / log_vol)

    add_check("constant_variance_mean", summary["mean"], expected_mean, 4.0 * mean_se)
    add_check("constant_variance_median", summary["median"], expected_median, 0.5)
    add_check("constant_variance_p05", summary["p05"], expected_p05, 1.0)
    add_check("constant_variance_p95", summary["p95"], expected_p95, 1.5)
    add_check(
        "constant_variance_profit_probability_pct",
        summary["profit_probability"],
        expected_prob,
        0.6,
    )

    # Constant-variance VaR/CVaR must match GBM closed form and the GBM engine.
    expected_tail_mean = s0 * math.exp(mu * t) * nd.cdf(-1.6449 - log_vol) / 0.05
    gbm_summary = run_gbm_engine(
        gbm_binary,
        s0=s0,
        mu=mu,
        sigma=sigma,
        days=days,
        sims=sims,
        seed=seed,
        final_only=True,
    )["summary"]
    add_check("constant_variance_var_95", summary["var_95"], s0 - expected_p05, 0.1)
    add_check(
        "constant_variance_cvar_95_tail_average_closed_form",
        s0 - summary["cvar_95"],
        expected_tail_mean,
        0.75,
    )
    add_check(
        "constant_variance_var_95_matches_gbm",
        summary["var_95"],
        gbm_summary["var_95"],
        1e-6,
    )
    add_check(
        "constant_variance_cvar_95_matches_gbm",
        summary["cvar_95"],
        gbm_summary["cvar_95"],
        1e-6,
    )
    add_check(
        "constant_variance_var_pct_of_s0",
        summary["var_95_pct_of_s0"],
        100.0 * summary["var_95"] / s0,
        1e-6,
    )
    add_check(
        "constant_variance_cvar_pct_of_s0",
        summary["cvar_95_pct_of_s0"],
        100.0 * summary["cvar_95"] / s0,
        1e-6,
    )
    checks.append({
        "name": "constant_variance_cvar_ge_var",
        "actual": summary["cvar_95"],
        "expected": ">= var_95",
        "passed": summary["cvar_95"] >= summary["var_95"],
    })

    # Zero drift: expected price remains S0, median is below S0.
    zero = run_engine(
        binary,
        s0=s0,
        mu=0.0,
        omega=h,
        alpha=0.0,
        beta=0.0,
        v0=h,
        days=days,
        sims=100_000,
        seed=67890,
        final_only=True,
    )["summary"]
    zero_sd = math.sqrt(s0 * s0 * (math.exp(sigma * sigma * t) - 1.0))
    add_check(
        "zero_drift_mean",
        zero["mean"],
        s0,
        4.0 * zero_sd / math.sqrt(100_000),
    )
    add_check(
        "zero_drift_median",
        zero["median"],
        s0 * math.exp(-0.5 * sigma * sigma * t),
        0.8,
    )

    # One-day horizon: v0 is the daily conditional variance.
    h1 = 0.0004
    one_day = run_engine(
        binary,
        s0=100.0,
        mu=0.0,
        omega=1e-6,
        alpha=0.05,
        beta=0.90,
        v0=h1,
        days=1,
        sims=200_000,
        seed=24680,
        final_only=True,
    )["summary"]
    one_day_expected_median = 100.0 * math.exp(-0.5 * h1)
    one_day_expected_p05 = 100.0 * math.exp(
        -0.5 * h1 + math.sqrt(h1) * nd.inv_cdf(0.05)
    )
    one_day_expected_p95 = 100.0 * math.exp(
        -0.5 * h1 + math.sqrt(h1) * nd.inv_cdf(0.95)
    )
    one_day_expected_prob = 100.0 * nd.cdf(-0.5 * math.sqrt(h1))
    add_check(
        "one_day_v0_median", one_day["median"], one_day_expected_median, 0.1
    )
    add_check("one_day_v0_p05", one_day["p05"], one_day_expected_p05, 0.2)
    add_check("one_day_v0_p95", one_day["p95"], one_day_expected_p95, 0.2)
    add_check(
        "one_day_v0_profit_probability_pct",
        one_day["profit_probability"],
        one_day_expected_prob,
        0.5,
    )

    # Multi-step drift: E[S_T] = S0 * exp(mu*T), even with stochastic variance.
    stochastic = run_engine(
        binary,
        s0=100.0,
        mu=0.08,
        omega=5e-6,
        alpha=0.08,
        beta=0.90,
        v0=0.0004,
        days=20,
        sims=200_000,
        seed=555,
        final_only=True,
    )["summary"]
    add_check(
        "garch_expected_price",
        stochastic["mean"],
        100.0 * math.exp(0.08 * 20.0 / 252.0),
        0.5,
    )
    checks.append({
        "name": "garch_stochastic_cvar_ge_var",
        "actual": stochastic["cvar_95"],
        "expected": ">= var_95",
        "passed": stochastic["cvar_95"] >= stochastic["var_95"],
    })

    # Determinism.
    a = run_engine(
        binary,
        s0=100.0,
        mu=0.0,
        omega=5e-6,
        alpha=0.08,
        beta=0.90,
        v0=0.0004,
        days=20,
        sims=5_000,
        seed=7,
        final_only=True,
    )
    b = run_engine(
        binary,
        s0=100.0,
        mu=0.0,
        omega=5e-6,
        alpha=0.08,
        beta=0.90,
        v0=0.0004,
        days=20,
        sims=5_000,
        seed=7,
        final_only=True,
    )
    checks.append({
        "name": "same_seed_identical",
        "actual": a == b,
        "expected": True,
        "passed": a == b,
    })

    # Path output consistency.
    path_result = run_engine(
        binary,
        s0=100.0,
        mu=0.05,
        omega=5e-6,
        alpha=0.08,
        beta=0.90,
        v0=0.0003,
        days=20,
        sims=5_000,
        seed=99,
        final_only=False,
    )
    path_days = path_result["forecast"]["days"]
    terminal_path_p50 = path_result["forecast"]["p50"][-1]
    checks.append({
        "name": "path_terminal_p50_matches_summary",
        "actual": terminal_path_p50,
        "expected": path_result["summary"]["median"],
        "passed": terminal_path_p50 == path_result["summary"]["median"],
    })
    checks.append({
        "name": "path_days_span_0_to_days",
        "actual": [path_days[0], path_days[-1]],
        "expected": [0, 20],
        "passed": path_days[0] == 0 and path_days[-1] == 20,
    })

    # Invalid inputs must be rejected.
    invalid_cases = {
        "invalid_persistence": [
            "--s0", "100", "--mu", "0", "--omega", "0.00001",
            "--alpha", "0.5", "--beta", "0.5", "--v0", "0.0002",
            "--days", "20", "--sims", "1000", "--seed", "1", "--final-only",
        ],
        "invalid_negative_alpha": [
            "--s0", "100", "--mu", "0", "--omega", "0.00001",
            "--alpha", "-0.01", "--beta", "0.90", "--v0", "0.0002",
            "--days", "20", "--sims", "1000", "--seed", "1", "--final-only",
        ],
        "invalid_omega": [
            "--s0", "100", "--mu", "0", "--omega", "0",
            "--alpha", "0.05", "--beta", "0.90", "--v0", "0.0002",
            "--days", "20", "--sims", "1000", "--seed", "1", "--final-only",
        ],
        "invalid_v0": [
            "--s0", "100", "--mu", "0", "--omega", "0.00001",
            "--alpha", "0.05", "--beta", "0.90", "--v0", "0",
            "--days", "20", "--sims", "1000", "--seed", "1", "--final-only",
        ],
    }
    for name, args in invalid_cases.items():
        cp = subprocess.run(
            [str(binary), *args], capture_output=True, text=True
        )
        checks.append({
            "name": name,
            "actual": cp.returncode,
            "expected": "non-zero",
            "passed": cp.returncode != 0,
        })

    # Boundary fits are valid and must be counted, not rejected.
    rng_boundary = np.random.default_rng(4242)
    flat_h = 0.00025
    flat_returns = -0.5 * flat_h + math.sqrt(flat_h) * rng_boundary.normal(
        size=20_000
    )
    boundary_fit = fit_garch(
        flat_returns, method="variance_target", mu=0.0
    )
    checks.append({
        "name": "boundary_fit_accepted",
        "actual": boundary_fit["boundary"]["any_boundary"],
        "expected": True,
        "passed": bool(boundary_fit["boundary"]["any_boundary"]),
    })
    checks.append({
        "name": "boundary_fit_valid_alpha_beta",
        "actual": [boundary_fit["alpha"], boundary_fit["beta"]],
        "expected": "non-negative, sum < 1",
        "passed": (
            boundary_fit["alpha"] >= 0.0
            and boundary_fit["beta"] >= 0.0
            and boundary_fit["alpha"] + boundary_fit["beta"] < 1.0
        ),
    })
    checks.append({
        "name": "boundary_fit_valid_v0",
        "actual": boundary_fit["v0"],
        "expected": "> 0",
        "passed": math.isfinite(boundary_fit["v0"]) and boundary_fit["v0"] > 0.0,
    })

    # QMLE recovery on a long synthetic GARCH sample.
    rng = np.random.default_rng(20261222)
    n = 20_000
    true_omega = 0.00000496
    true_alpha = 0.08
    true_beta = 0.90
    true_uncond = true_omega / (1.0 - true_alpha - true_beta)
    h_state = true_uncond
    synthetic = np.empty(n)
    for i in range(n):
        z = rng.normal()
        eps = math.sqrt(h_state) * z
        synthetic[i] = -0.5 * h_state + eps
        h_state = true_omega + true_alpha * eps * eps + true_beta * h_state

    for method in ("full", "variance_target"):
        fit = fit_garch(synthetic, method=method, mu=0.0)
        prefix = f"qmle_{method}"
        add_check(
            f"{prefix}_alpha", fit["alpha"], true_alpha, 0.02
        )
        add_check(
            f"{prefix}_beta", fit["beta"], true_beta, 0.02
        )
        add_check(
            f"{prefix}_persistence",
            fit["persistence"],
            true_alpha + true_beta,
            0.02,
        )
        add_check(
            f"{prefix}_omega",
            fit["omega"],
            true_omega,
            0.25 * true_omega,
        )
        add_check(
            f"{prefix}_unconditional_variance",
            fit["unconditional_variance"],
            true_uncond,
            0.10 * true_uncond,
        )
        checks.append({
            "name": f"{prefix}_valid_v0",
            "actual": fit["v0"],
            "expected": "> 0",
            "passed": math.isfinite(fit["v0"]) and fit["v0"] > 0.0,
        })

    all_passed = all(c["passed"] for c in checks)
    print(json.dumps({"all_passed": all_passed, "checks": checks}, indent=2))
    return 0 if all_passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
