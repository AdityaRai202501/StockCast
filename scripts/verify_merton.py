"""Verify the C++ Merton jump-diffusion engine and Python MLE estimator."""

from __future__ import annotations

import json
import math
import subprocess
import sys
from pathlib import Path
from statistics import NormalDist

import numpy as np
from scipy.optimize import brentq

sys.path.insert(0, str(Path(__file__).resolve().parent))

from build_engine import build_engine, build_merton_engine  # noqa: E402
from merton_estimation import DT, fit_merton, jump_compensator  # noqa: E402


def run_gbm(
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
    cp = subprocess.run(cmd, capture_output=True, text=True, check=True)
    return json.loads(cp.stdout)


def run_merton(
    binary: Path,
    *,
    s0: float,
    mu: float,
    sigma: float,
    lam: float,
    mu_j: float,
    sigma_j: float,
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
        "--lambda", format(lam, ".15g"),
        "--mu-j", format(mu_j, ".15g"),
        "--sigma-j", format(sigma_j, ".15g"),
        "--days", str(days),
        "--sims", str(sims),
        "--seed", str(seed),
    ]
    if final_only:
        cmd.append("--final-only")
    cp = subprocess.run(cmd, capture_output=True, text=True, check=True)
    return json.loads(cp.stdout)


def merton_price_cdf(
    x: float,
    *,
    s0: float,
    mu: float,
    sigma: float,
    lam: float,
    mu_j: float,
    sigma_j: float,
    t: float,
    k_max: int = 80,
) -> float:
    """Exact Poisson-mixture CDF of terminal price S_T under Merton."""
    nd = NormalDist()
    kappa = jump_compensator(mu_j, sigma_j)
    drift_t = (mu - lam * kappa - 0.5 * sigma * sigma) * t
    diff_var_t = sigma * sigma * t
    jump_var = sigma_j * sigma_j
    lam_t = lam * t
    log_ratio = math.log(x / s0)

    cdf = 0.0
    for k in range(k_max + 1):
        log_w = -lam_t + k * math.log(lam_t) - math.lgamma(k + 1) if lam_t > 0 else (0.0 if k == 0 else -1e100)
        w = math.exp(log_w)
        if w < 1e-18 and k > lam_t:
            break
        mean_k = drift_t + k * mu_j
        var_k = diff_var_t + k * jump_var
        if var_k <= 0.0:
            cdf += w * (1.0 if log_ratio >= mean_k else 0.0)
        else:
            cdf += w * nd.cdf((log_ratio - mean_k) / math.sqrt(var_k))
    return cdf


def merton_price_quantile(q: float, **kwargs) -> float:
    s0 = kwargs["s0"]
    lo = s0 * 1e-4
    hi = s0 * 100.0
    return brentq(lambda x: merton_price_cdf(x, **kwargs) - q, lo, hi, xtol=1e-9)


def merton_moments(
    *, s0: float, mu: float, sigma: float, lam: float, mu_j: float, sigma_j: float, t: float
) -> dict[str, float]:
    kappa = jump_compensator(mu_j, sigma_j)
    mean_price = s0 * math.exp(mu * t)
    second_moment_rate = (
        2.0 * (mu - lam * kappa)
        + sigma * sigma
        + lam * (math.exp(2.0 * mu_j + 2.0 * sigma_j * sigma_j) - 1.0)
    )
    second_moment = s0 * s0 * math.exp(second_moment_rate * t)
    var_price = second_moment - mean_price * mean_price
    log_ret_mean = (mu - lam * kappa - 0.5 * sigma * sigma + lam * mu_j) * t
    log_ret_var = (sigma * sigma + lam * (mu_j * mu_j + sigma_j * sigma_j)) * t
    return {
        "mean_price": mean_price,
        "var_price": var_price,
        "sd_price": math.sqrt(var_price),
        "log_ret_mean": log_ret_mean,
        "log_ret_var": log_ret_var,
    }


def main() -> int:
    merton_bin = build_merton_engine()
    gbm_bin = build_engine()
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

    # 1. Exact reduction to GBM when lambda = 0 (same summary fields & values).
    s0, mu, sigma, days, sims, seed = 100.0, 0.08, 0.25, 252, 200_000, 12345
    gbm_out = run_gbm(gbm_bin, s0=s0, mu=mu, sigma=sigma, days=days, sims=sims, seed=seed)
    merton_zero_lam = run_merton(
        merton_bin,
        s0=s0,
        mu=mu,
        sigma=sigma,
        lam=0.0,
        mu_j=-0.03,
        sigma_j=0.05,
        days=days,
        sims=sims,
        seed=seed,
    )
    checks.append({
        "name": "summary_keys_match_gbm",
        "actual": sorted(merton_zero_lam["summary"].keys()),
        "expected": sorted(gbm_out["summary"].keys()),
        "passed": set(merton_zero_lam["summary"].keys()) == set(gbm_out["summary"].keys()),
    })
    for key in (
        "mean", "median", "p05", "p25", "p50", "p75", "p95",
        "profit_probability", "var_95", "cvar_95",
        "var_95_pct_of_s0", "cvar_95_pct_of_s0",
    ):
        add_check(
            f"lambda0_matches_gbm_{key}",
            merton_zero_lam["summary"][key],
            gbm_out["summary"][key],
            1e-6,
        )

    # 2. Moments and full distribution check with jumps (mu = 0.08 and mu = 0.0).
    lam, mu_j, sigma_j = 12.0, -0.04, 0.06
    t = days / 252.0
    j_sims = 200_000

    # Non-zero drift with jumps.
    j_params = dict(s0=s0, mu=mu, sigma=0.18, lam=lam, mu_j=mu_j, sigma_j=sigma_j)
    j_out = run_merton(merton_bin, **j_params, days=days, sims=j_sims, seed=2026)
    j_sum = j_out["summary"]
    j_mom = merton_moments(**j_params, t=t)
    mean_se = j_mom["sd_price"] / math.sqrt(j_sims)
    add_check("jump_mean_matches_formula", j_sum["mean"], j_mom["mean_price"], 4.0 * mean_se)

    # Full closed-form distribution checks (verify variance, skew & tails directly).
    for label, q in (("p05", 0.05), ("p25", 0.25), ("p50", 0.50), ("p75", 0.75), ("p95", 0.95)):
        expected_q = merton_price_quantile(q, **j_params, t=t)
        tol = max(0.75, 0.015 * expected_q)
        add_check(f"jump_{label}_matches_mixture_cdf", j_sum[label], expected_q, tol)

    expected_prob = 100.0 * (1.0 - merton_price_cdf(s0, **j_params, t=t))
    add_check("jump_profit_prob_matches_mixture_cdf", j_sum["profit_probability"], expected_prob, 0.6)

    # Exact tail-risk consistency on Merton output.
    add_check("jump_var_95_definition", j_sum["var_95"], s0 - j_sum["p05"], 1e-6)
    add_check("jump_var_95_pct", j_sum["var_95_pct_of_s0"], 100.0 * j_sum["var_95"] / s0, 1e-6)
    add_check("jump_cvar_95_pct", j_sum["cvar_95_pct_of_s0"], 100.0 * j_sum["cvar_95"] / s0, 1e-6)
    checks.append({
        "name": "jump_cvar_ge_var",
        "actual": j_sum["cvar_95"],
        "expected": ">= var_95",
        "passed": j_sum["cvar_95"] >= j_sum["var_95"],
    })

    # Zero-drift compensator check: E[S_T] stays at S0 even with asymmetric negative jumps.
    z_params = dict(s0=s0, mu=0.0, sigma=0.18, lam=15.0, mu_j=-0.06, sigma_j=0.05)
    z_out = run_merton(merton_bin, **z_params, days=days, sims=200_000, seed=77777)
    z_mom = merton_moments(**z_params, t=t)
    z_se = z_mom["sd_price"] / math.sqrt(200_000)
    add_check("zero_drift_jumps_mean_is_s0", z_out["summary"]["mean"], s0, 4.0 * z_se)

    # Verify log-return mean/variance and terminal price variance numerically on a
    # daily step simulation matched to the same formula.
    rng_mc = np.random.default_rng(314159)
    n_mc = 200_000
    h_days = 20
    t_h = h_days / 252.0
    h_params = dict(s0=s0, mu=0.0, sigma=0.18, lam=lam, mu_j=mu_j, sigma_j=sigma_j)
    h_mom = merton_moments(**h_params, t=t_h)
    kappa = jump_compensator(mu_j, sigma_j)
    drift_dt = (0.0 - lam * kappa - 0.5 * 0.18 * 0.18) * DT
    diff_sd = 0.18 * math.sqrt(DT)
    total_log_r = np.zeros(n_mc)
    for _ in range(h_days):
        k_draw = rng_mc.poisson(lam * DT, size=n_mc)
        j_sum_draw = np.where(
            k_draw > 0,
            rng_mc.normal(k_draw * mu_j, np.sqrt(np.maximum(k_draw, 1)) * sigma_j),
            0.0,
        )
        total_log_r += drift_dt + diff_sd * rng_mc.normal(size=n_mc) + j_sum_draw
    st_mc = s0 * np.exp(total_log_r)
    add_check("formula_log_ret_mean_20d", float(np.mean(total_log_r)), h_mom["log_ret_mean"], 4.0 * math.sqrt(h_mom["log_ret_var"] / n_mc))
    add_check("formula_log_ret_var_20d", float(np.var(total_log_r, ddof=1)), h_mom["log_ret_var"], 0.05 * h_mom["log_ret_var"])
    add_check("formula_price_var_20d", float(np.var(st_mc, ddof=1)), h_mom["var_price"], 0.05 * h_mom["var_price"])

    # Also verify C++ engine at 20d matches analytical quantiles & mean (same variance/spread).
    h_out = run_merton(merton_bin, **h_params, days=h_days, sims=200_000, seed=9999)
    h_sum = h_out["summary"]
    add_check("engine_20d_mean_is_s0", h_sum["mean"], s0, 4.0 * h_mom["sd_price"] / math.sqrt(200_000))
    for label, q in (("p05", 0.05), ("p95", 0.95)):
        expected_q = merton_price_quantile(q, **h_params, t=t_h)
        add_check(f"engine_20d_{label}_matches_cdf", h_sum[label], expected_q, max(0.3, 0.01 * expected_q))

    # 3. Determinism and path output consistency.
    a = run_merton(merton_bin, s0=100.0, mu=0.0, sigma=0.2, lam=8.0, mu_j=-0.03, sigma_j=0.05, days=20, sims=5_000, seed=7)
    b = run_merton(merton_bin, s0=100.0, mu=0.0, sigma=0.2, lam=8.0, mu_j=-0.03, sigma_j=0.05, days=20, sims=5_000, seed=7)
    checks.append({
        "name": "same_seed_identical",
        "actual": a == b,
        "expected": True,
        "passed": a == b,
    })

    path_out = run_merton(
        merton_bin, s0=100.0, mu=0.05, sigma=0.2, lam=8.0, mu_j=-0.02, sigma_j=0.04,
        days=20, sims=5_000, seed=99, final_only=False,
    )
    path_days = path_out["forecast"]["days"]
    checks.append({
        "name": "path_terminal_p50_matches_summary",
        "actual": path_out["forecast"]["p50"][-1],
        "expected": path_out["summary"]["median"],
        "passed": path_out["forecast"]["p50"][-1] == path_out["summary"]["median"],
    })
    checks.append({
        "name": "path_days_span_0_to_days",
        "actual": [path_days[0], path_days[-1]],
        "expected": [0, 20],
        "passed": path_days[0] == 0 and path_days[-1] == 20,
    })

    # 4. Invalid inputs rejected.
    invalid_cases = {
        "invalid_negative_lambda": [
            "--s0", "100", "--mu", "0", "--sigma", "0.2",
            "--lambda", "-1", "--mu-j", "0", "--sigma-j", "0.05",
            "--days", "20", "--sims", "1000", "--seed", "1", "--final-only",
        ],
        "invalid_negative_sigma_j": [
            "--s0", "100", "--mu", "0", "--sigma", "0.2",
            "--lambda", "5", "--mu-j", "0", "--sigma-j", "-0.01",
            "--days", "20", "--sims", "1000", "--seed", "1", "--final-only",
        ],
        "invalid_negative_sigma": [
            "--s0", "100", "--mu", "0", "--sigma", "-0.1",
            "--lambda", "5", "--mu-j", "0", "--sigma-j", "0.05",
            "--days", "20", "--sims", "1000", "--seed", "1", "--final-only",
        ],
        "invalid_zero_s0": [
            "--s0", "0", "--mu", "0", "--sigma", "0.2",
            "--lambda", "5", "--mu-j", "0", "--sigma-j", "0.05",
            "--days", "20", "--sims", "1000", "--seed", "1", "--final-only",
        ],
    }
    for name, args in invalid_cases.items():
        cp = subprocess.run([str(merton_bin), *args], capture_output=True, text=True)
        checks.append({
            "name": name,
            "actual": cp.returncode,
            "expected": "non-zero",
            "passed": cp.returncode != 0,
        })

    # 5. Boundary fit on pure Gaussian (no-jump) sample is accepted and flagged.
    rng_b = np.random.default_rng(4242)
    flat_sigma = 0.20
    flat_rets = (-0.5 * flat_sigma * flat_sigma * DT) + (flat_sigma * math.sqrt(DT)) * rng_b.normal(size=20_000)
    b_fit = fit_merton(flat_rets, mu=0.0)
    checks.append({
        "name": "boundary_fit_accepted",
        "actual": b_fit["boundary"]["any_boundary"],
        "expected": True,
        "passed": bool(b_fit["boundary"]["any_boundary"]),
    })
    checks.append({
        "name": "boundary_fit_valid_params",
        "actual": [b_fit["sigma"], b_fit["lambda"], b_fit["mu_j"], b_fit["sigma_j"]],
        "expected": "finite and inside bounds",
        "passed": (
            b_fit["sigma"] > 0.0
            and b_fit["lambda"] >= 0.0
            and b_fit["sigma_j"] > 0.0
            and math.isfinite(b_fit["kappa"])
        ),
    })

    # 6. Synthetic MLE recovery on long Merton sample (20,000 daily points).
    rng_s = np.random.default_rng(20261225)
    n_syn = 20_000
    true_sigma, true_lam, true_mu_j, true_sigma_j = 0.15, 12.0, -0.04, 0.06
    true_kappa = jump_compensator(true_mu_j, true_sigma_j)
    true_total_vol = math.sqrt(true_sigma ** 2 + true_lam * (true_mu_j ** 2 + true_sigma_j ** 2))
    drift_dt = (0.0 - true_lam * true_kappa - 0.5 * true_sigma ** 2) * DT
    diff_sd = true_sigma * math.sqrt(DT)
    k_syn = rng_s.poisson(true_lam * DT, size=n_syn)
    jumps_syn = np.where(
        k_syn > 0,
        rng_s.normal(k_syn * true_mu_j, np.sqrt(np.maximum(k_syn, 1)) * true_sigma_j),
        0.0,
    )
    syn_rets = drift_dt + diff_sd * rng_s.normal(size=n_syn) + jumps_syn

    syn_fit = fit_merton(syn_rets, mu=0.0)
    add_check("mle_recovery_sigma", syn_fit["sigma"], true_sigma, 0.015)
    add_check("mle_recovery_lambda", syn_fit["lambda"], true_lam, 3.0)
    add_check("mle_recovery_mu_j", syn_fit["mu_j"], true_mu_j, 0.015)
    add_check("mle_recovery_sigma_j", syn_fit["sigma_j"], true_sigma_j, 0.015)
    add_check("mle_recovery_total_vol", syn_fit["total_vol_annual"], true_total_vol, 0.02)

    all_passed = all(c["passed"] for c in checks)
    print(json.dumps({
        "all_passed": all_passed,
        "n_checks": len(checks),
        "n_passed": sum(1 for c in checks if c["passed"]),
        "boundary_fit_sample": {
            "sigma": b_fit["sigma"],
            "lambda": b_fit["lambda"],
            "mu_j": b_fit["mu_j"],
            "sigma_j": b_fit["sigma_j"],
            "boundary": b_fit["boundary"],
        },
        "mle_recovery_sample": {
            "true": {
                "sigma": true_sigma,
                "lambda": true_lam,
                "mu_j": true_mu_j,
                "sigma_j": true_sigma_j,
                "kappa": true_kappa,
                "total_vol_annual": true_total_vol,
            },
            "estimated": {
                "sigma": syn_fit["sigma"],
                "lambda": syn_fit["lambda"],
                "mu_j": syn_fit["mu_j"],
                "sigma_j": syn_fit["sigma_j"],
                "kappa": syn_fit["kappa"],
                "total_vol_annual": syn_fit["total_vol_annual"],
                "n_starts_failed": syn_fit["n_starts_failed"],
                "boundary": syn_fit["boundary"],
            },
        },
        "checks": checks,
    }, indent=2))
    return 0 if all_passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
