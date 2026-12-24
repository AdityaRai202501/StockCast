"""Verify the C++ GBM engine against closed-form GBM expectations."""

from __future__ import annotations

import json
import math
import subprocess
import sys
from pathlib import Path
from statistics import NormalDist

sys.path.insert(0, str(Path(__file__).resolve().parent))

from build_engine import build_engine  # noqa: E402


def run_engine(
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
    binary = build_engine()
    nd = NormalDist()
    s0 = 100.0
    mu = 0.08
    sigma = 0.25
    days = 252
    sims = 200_000
    seed = 12345
    t = days / 252.0

    result = run_engine(
        binary, s0=s0, mu=mu, sigma=sigma, days=days, sims=sims, seed=seed,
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

    checks = []

    def add_check(name: str, actual: float, expected: float, tolerance: float) -> None:
        passed = abs(actual - expected) <= tolerance
        checks.append({
            "name": name,
            "actual": actual,
            "expected": expected,
            "abs_error": abs(actual - expected),
            "tolerance": tolerance,
            "passed": passed,
        })

    add_check("mean", summary["mean"], expected_mean, 4.0 * mean_se)
    add_check("median", summary["median"], expected_median, 0.5)
    add_check("p05", summary["p05"], expected_p05, 1.0)
    add_check("p95", summary["p95"], expected_p95, 1.5)
    add_check("profit_probability_pct", summary["profit_probability"], expected_prob, 0.6)

    # Tail-risk outputs: S0 - p05 (VaR) and S0 - mean of the worst 5% (CVaR).
    expected_tail_mean = s0 * math.exp(mu * t) * nd.cdf(-1.6449 - log_vol) / 0.05
    add_check("var_95", summary["var_95"], s0 - summary["p05"], 1e-6)
    add_check(
        "var_95_pct_of_s0",
        summary["var_95_pct_of_s0"],
        100.0 * (s0 - summary["p05"]) / s0,
        1e-6,
    )
    add_check(
        "cvar_95_pct_of_s0",
        summary["cvar_95_pct_of_s0"],
        100.0 * summary["cvar_95"] / s0,
        1e-6,
    )
    add_check(
        "cvar_95_tail_average_closed_form",
        s0 - summary["cvar_95"],
        expected_tail_mean,
        0.75,
    )
    checks.append({
        "name": "cvar_ge_var",
        "actual": summary["cvar_95"],
        "expected": ">= var_95",
        "passed": summary["cvar_95"] >= summary["var_95"],
    })

    # Zero drift: explicit mu=0 should give E[S_T]=S0 and median below S0.
    zero = run_engine(
        binary, s0=s0, mu=0.0, sigma=sigma, days=days, sims=100_000, seed=67890,
        final_only=True,
    )["summary"]
    expected_zero_mean = s0
    expected_zero_median = s0 * math.exp(-0.5 * sigma * sigma * t)
    zero_sd = math.sqrt(
        s0 * s0 * (math.exp(sigma * sigma * t) - 1.0)
    )
    add_check("zero_drift_mean", zero["mean"], expected_zero_mean, 4.0 * zero_sd / math.sqrt(100_000))
    add_check("zero_drift_median", zero["median"], expected_zero_median, 0.8)

    # Determinism: same seed produces the same output.
    a = run_engine(binary, s0=100.0, mu=0.0, sigma=0.2, days=20, sims=5_000, seed=7)
    b = run_engine(binary, s0=100.0, mu=0.0, sigma=0.2, days=20, sims=5_000, seed=7)
    checks.append({
        "name": "same_seed_identical",
        "actual": a == b,
        "expected": True,
        "passed": a == b,
    })

    # Path output: final path p50 should match terminal summary median.
    path_result = run_engine(
        binary, s0=100.0, mu=0.05, sigma=0.2, days=20, sims=5_000, seed=99,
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

    all_passed = all(c["passed"] for c in checks)
    print(json.dumps({"all_passed": all_passed, "checks": checks}, indent=2))
    return 0 if all_passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
