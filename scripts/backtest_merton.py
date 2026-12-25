"""Walk-forward Merton jump-diffusion vs re-scored GBM backtest.

Runs both models on the exact same aligned origin dates from the original
10-stock NSE backtest universe (`backend/config/backtest_universe_nse10.json`):

- Origin grid: original GBM step grid (252, 257, ...) restricted to
  origin_index >= 756 so Merton has a full 756-return trailing window
  (92 origins/stock, 920 total: 2024-12-24 to 2026-10-27).
- Merton: trailing 756 daily log returns -> bounded MLE -> C++ `merton_cli`.
- GBM (re-scored): exact same 920 origin dates, trailing 252 daily log returns
  (existing RESULTS.md definition) -> C++ `simulate_cli`, same seeds.

Does not modify existing RESULTS.md, GARCH_RESULTS.md, or prior backtest scripts.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import subprocess
import sys
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from backtest_garch import load_prices_auto_with_source  # noqa: E402
from backtest_gbm import (  # noqa: E402
    build_by_origin_year,
    summarize,
    summarize_kupiec,
    summarize_var_cvar,
)
from build_engine import build_engine, build_merton_engine  # noqa: E402
from merton_estimation import (  # noqa: E402
    BOUNDARY_THRESHOLDS,
    BOUNDS,
    K_MAX,
    fit_merton_job,
)

TRADING_DAYS_PER_YEAR = 252.0
SUCCESS_COVERAGE_TOLERANCE_PTS = 2.0


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default="backend/config/backtest_universe_nse10.json")
    parser.add_argument("--start", default="2021-12-01")
    parser.add_argument("--end", default="2026-11-30")
    parser.add_argument("--sims", type=int, default=10_000)
    parser.add_argument("--horizon", type=int, default=20)
    parser.add_argument("--merton-window", type=int, default=756, help="Trailing daily returns for Merton MLE.")
    parser.add_argument("--gbm-window", type=int, default=252, help="Trailing daily returns for GBM.")
    parser.add_argument("--step", type=int, default=5, help="Trading days between origins.")
    parser.add_argument("--drift", type=float, default=0.0, help="Annualized drift.")
    parser.add_argument("--workers", type=int, default=min(8, os.cpu_count() or 1))
    parser.add_argument(
        "--prices-source",
        choices=("auto", "db", "csv"),
        default="auto",
        help="Price data source ('auto' uses DB and falls back to local CSVs).",
    )
    parser.add_argument(
        "--output",
        default="",
        help="Optional path to write JSON output in addition to stdout.",
    )
    return parser.parse_args()


def _score_record(
    *,
    model: str,
    sc: dict,
    summary: dict,
) -> dict:
    p05 = summary["p05"]
    p25 = summary["p25"]
    p50 = summary["p50"]
    p75 = summary["p75"]
    p95 = summary["p95"]
    actual = sc["actual"]
    s0 = sc["s0"]

    alpha = 0.10
    if actual < p05:
        interval_penalty = (2.0 / alpha) * (p05 - actual)
    elif actual > p95:
        interval_penalty = (2.0 / alpha) * (actual - p95)
    else:
        interval_penalty = 0.0
    interval_score = (p95 - p05) + interval_penalty

    median_rel_err = (p50 - actual) / actual
    baseline_rel_err = (s0 - actual) / actual

    return {
        "model": model,
        "ticker": sc["ticker"],
        "origin_date": sc["origin_date"],
        "target_date": sc["target_date"],
        "origin_pos": sc["origin_pos"],
        "s0": s0,
        "actual": actual,
        "p05": p05,
        "p25": p25,
        "p50": p50,
        "p75": p75,
        "p95": p95,
        "var_95": summary["var_95"],
        "cvar_95": summary["cvar_95"],
        "var_95_pct_of_s0": summary["var_95_pct_of_s0"],
        "cvar_95_pct_of_s0": summary["cvar_95_pct_of_s0"],
        "var_95_breach": (s0 - actual) > summary["var_95"],
        "covered90": p05 <= actual <= p95,
        "covered50": p25 <= actual <= p75,
        "below_p05": actual < p05,
        "above_p95": actual > p95,
        "width90_pct": (p95 - p05) / s0 * 100.0,
        "interval_score90_pct": interval_score / s0 * 100.0,
        "median_ape_pct": abs(p50 - actual) / actual * 100.0,
        "baseline_ape_pct": abs(s0 - actual) / actual * 100.0,
        "median_rel_sq_err": median_rel_err * median_rel_err,
        "baseline_rel_sq_err": baseline_rel_err * baseline_rel_err,
    }


def _cvar_gap_metrics(var_cvar_overall: dict) -> dict:
    cvar_info = var_cvar_overall["cvar_on_breach_days"]
    realised = cvar_info["mean_realised_loss_pct_of_s0"]
    predicted = cvar_info["mean_predicted_cvar_pct_of_s0"]
    realised_inr = cvar_info["mean_realised_loss_price_units"]
    predicted_inr = cvar_info["mean_predicted_cvar_price_units"]
    if realised is None or predicted is None:
        return {
            "breach_count": cvar_info["breach_count"],
            "realised_minus_predicted_pct_of_s0": None,
            "abs_gap_pct_of_s0": None,
            "realised_minus_predicted_price_units": None,
            "abs_gap_price_units": None,
        }
    return {
        "breach_count": cvar_info["breach_count"],
        "mean_realised_loss_pct_of_s0": realised,
        "mean_predicted_cvar_pct_of_s0": predicted,
        "realised_minus_predicted_pct_of_s0": round(realised - predicted, 4),
        "abs_gap_pct_of_s0": round(abs(realised - predicted), 4),
        "mean_realised_loss_price_units": realised_inr,
        "mean_predicted_cvar_price_units": predicted_inr,
        "realised_minus_predicted_price_units": round(realised_inr - predicted_inr, 4),
        "abs_gap_price_units": round(abs(realised_inr - predicted_inr), 4),
    }


def summarize_estimation(jobs: list[dict]) -> dict:
    fits = [job["fit"] for job in jobs]
    n = len(fits)

    def value_range(key: str) -> dict:
        values = np.array([fit[key] for fit in fits], dtype=float)
        return {
            "min": float(np.min(values)),
            "median": float(np.median(values)),
            "max": float(np.max(values)),
        }

    boundary_keys = (
        "sigma_boundary",
        "lambda_boundary",
        "mu_j_boundary",
        "sigma_j_boundary",
        "any_boundary",
    )
    boundary_counts = {
        key: sum(bool(fit["boundary"][key]) for fit in fits)
        for key in boundary_keys
    }
    boundary_counts["any_boundary_pct"] = round(
        boundary_counts["any_boundary"] / n * 100.0, 4
    ) if n else 0.0

    # Separate lower/upper counts for clarity.
    t = BOUNDARY_THRESHOLDS
    boundary_breakdown = {
        "sigma_at_low": sum(fit["sigma"] <= t["sigma_low"] for fit in fits),
        "sigma_at_high": sum(fit["sigma"] >= t["sigma_high"] for fit in fits),
        "lambda_at_low": sum(fit["lambda"] <= t["lambda_low"] for fit in fits),
        "lambda_at_high": sum(fit["lambda"] >= t["lambda_high"] for fit in fits),
        "mu_j_at_low": sum(fit["mu_j"] <= -t["mu_j_abs"] for fit in fits),
        "mu_j_at_high": sum(fit["mu_j"] >= t["mu_j_abs"] for fit in fits),
        "sigma_j_at_low": sum(fit["sigma_j"] <= t["sigma_j_low"] for fit in fits),
        "sigma_j_at_high": sum(fit["sigma_j"] >= t["sigma_j_high"] for fit in fits),
    }

    return {
        "n_fits": n,
        "n_starts_attempted": sum(int(fit["n_starts_attempted"]) for fit in fits),
        "n_starts_failed": sum(int(fit["n_starts_failed"]) for fit in fits),
        "boundary_counts": boundary_counts,
        "boundary_breakdown": boundary_breakdown,
        "parameter_ranges": {
            key: value_range(key)
            for key in ("sigma", "lambda", "mu_j", "sigma_j", "kappa", "total_vol_annual", "sample_vol_annual")
        },
    }


def build_model_report(
    records: list[dict], symbols: list[str]
) -> dict:
    by_ticker: dict[str, list[dict]] = defaultdict(list)
    for record in records:
        by_ticker[record["ticker"]].append(record)

    overall = summarize(records)
    yearly = build_by_origin_year(records, by_ticker, symbols)
    year_2026 = yearly["overall"].get("2026", {})
    kupiec_non_overlapping = {
        "overall": summarize_kupiec(records),
        "per_stock": {
            ticker: summarize_kupiec(by_ticker[ticker]) for ticker in symbols
        },
    }
    var_cvar_overall = summarize_var_cvar(records)
    var_cvar = {
        "definitions": {
            "var_95": "S0 - simulated p05 of terminal prices; positive means a loss",
            "var_95_breach": "(S0 - actual) > var_95, equivalent to actual < p05",
            "cvar_95": "S0 - mean of the worst 5% of simulated terminal prices; positive means a loss",
            "cvar_on_breach_days": (
                "Conditional comparison on VaR breach days; used here only for "
                "the pre-fixed realised-vs-predicted CVaR gap criterion and not "
                "a maximum possible loss."
            ),
        },
        "overall": var_cvar_overall,
        "cvar_gap_pooled": _cvar_gap_metrics(var_cvar_overall),
        "per_stock": {
            ticker: summarize_var_cvar(by_ticker[ticker]) for ticker in symbols
        },
        "var_95_kupiec_non_overlapping": kupiec_non_overlapping,
    }
    return {
        "overall": overall,
        "coverage_2026": {
            "n_origins": year_2026.get("n_origins", 0),
            "coverage_90pct": year_2026.get("coverage_90pct"),
            "coverage_50pct": year_2026.get("coverage_50pct"),
            "mean_width_90_pct_of_S0": year_2026.get("mean_width_90_pct_of_S0"),
        },
        "per_stock": {ticker: summarize(by_ticker[ticker]) for ticker in symbols},
        "by_origin_year": yearly,
        "kupiec_non_overlapping": kupiec_non_overlapping,
        "var_cvar": var_cvar,
    }


def evaluate_success(merton_report: dict, gbm_report: dict) -> dict:
    m_overall = merton_report["overall"]
    g_overall = gbm_report["overall"]
    m_gap = merton_report["var_cvar"]["cvar_gap_pooled"]
    g_gap = gbm_report["var_cvar"]["cvar_gap_pooled"]

    cov_ok = abs(m_overall["coverage_90pct"] - 90.0) <= SUCCESS_COVERAGE_TOLERANCE_PTS
    score_lower = (
        m_overall["mean_interval_score_90_pct_of_S0"]
        < g_overall["mean_interval_score_90_pct_of_S0"]
    )
    cvar_gap_smaller = (
        m_gap["abs_gap_pct_of_s0"] is not None
        and g_gap["abs_gap_pct_of_s0"] is not None
        and m_gap["abs_gap_pct_of_s0"] < g_gap["abs_gap_pct_of_s0"]
    )

    return {
        "merton_90_coverage_pct": m_overall["coverage_90pct"],
        "coverage_delta_from_90_pts": round(m_overall["coverage_90pct"] - 90.0, 4),
        "criterion_1_coverage_within_2_pts_of_90": bool(cov_ok),
        "merton_interval_score_90_pct_of_S0": m_overall["mean_interval_score_90_pct_of_S0"],
        "gbm_interval_score_90_pct_of_S0": g_overall["mean_interval_score_90_pct_of_S0"],
        "interval_score_delta_pct_of_S0": round(
            m_overall["mean_interval_score_90_pct_of_S0"]
            - g_overall["mean_interval_score_90_pct_of_S0"],
            4,
        ),
        "criterion_2_interval_score_lower_than_gbm": bool(score_lower),
        "merton_cvar_abs_gap_pct_of_s0": m_gap["abs_gap_pct_of_s0"],
        "gbm_cvar_abs_gap_pct_of_s0": g_gap["abs_gap_pct_of_s0"],
        "cvar_abs_gap_delta_pct_of_s0": (
            round(m_gap["abs_gap_pct_of_s0"] - g_gap["abs_gap_pct_of_s0"], 4)
            if m_gap["abs_gap_pct_of_s0"] is not None and g_gap["abs_gap_pct_of_s0"] is not None
            else None
        ),
        "merton_cvar_gap_detail": m_gap,
        "gbm_cvar_gap_detail": g_gap,
        "criterion_3_cvar_gap_smaller_than_gbm": bool(cvar_gap_smaller),
        "beats_gbm_by_fixed_criterion": bool(cov_ok and score_lower and cvar_gap_smaller),
        "selection_rule": (
            "Merton is better than GBM only if all three hold: "
            "(1) pooled 90% coverage within 2 percentage points of 90%, "
            "(2) pooled mean 90% interval score lower than re-scored GBM on the same dates, and "
            "(3) pooled absolute realised-vs-predicted CVaR gap (% of S0) on VaR breach days "
            "smaller than re-scored GBM on the same dates. No post-hoc tuning."
        ),
    }


def main() -> int:
    args = parse_args()
    merton_binary = build_merton_engine()
    gbm_binary = build_engine()

    config = json.loads(Path(args.config).read_text())
    symbols = config["symbols"]
    prices_by_symbol, resolved_prices_source = load_prices_auto_with_source(
        symbols, args.start, args.end, args.prices_source
    )

    missing = [s for s in symbols if s not in prices_by_symbol]
    if missing:
        raise SystemExit(f"ERROR: missing price data for {missing}")

    jobs = []
    origins_per_stock = {}
    for symbol_index, ticker in enumerate(symbols):
        rows = prices_by_symbol[ticker]
        dates = [r[0] for r in rows]
        prices = np.array([r[1] for r in rows], dtype=float)
        returns = np.diff(np.log(prices))

        max_origin_index = len(prices) - args.horizon - 1
        # Align to the original GBM step grid (gbm_window, gbm_window + step, ...)
        # restricted to origins with at least merton_window trailing returns.
        gbm_grid = range(args.gbm_window, max_origin_index + 1, args.step)
        aligned_origins = [idx for idx in gbm_grid if idx >= args.merton_window]
        origins_per_stock[ticker] = len(aligned_origins)

        for origin_pos, origin_index in enumerate(aligned_origins):
            merton_returns = returns[origin_index - args.merton_window : origin_index]
            gbm_returns = returns[origin_index - args.gbm_window : origin_index]
            sigma_gbm = float(np.std(gbm_returns, ddof=1)) * math.sqrt(TRADING_DAYS_PER_YEAR)
            jobs.append({
                "ticker": ticker,
                "origin_index": origin_index,
                "origin_date": dates[origin_index],
                "target_date": dates[origin_index + args.horizon],
                "origin_pos": origin_pos,
                "s0": float(prices[origin_index]),
                "actual": float(prices[origin_index + args.horizon]),
                "seed": (symbol_index + 1) * 100_000 + origin_index,
                "merton_returns": merton_returns.tolist(),
                "gbm_sigma": sigma_gbm,
            })

    if not jobs:
        raise SystemExit("ERROR: no valid aligned origins found")

    # Fit Merton MLE parameters in parallel processes.
    payloads = [
        (job["ticker"], job["origin_date"], job["merton_returns"], args.drift)
        for job in jobs
    ]
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        fit_results = list(pool.map(fit_merton_job, payloads, chunksize=1))

    errors = [r for r in fit_results if r["error"]]
    if errors:
        for err in errors[:10]:
            print(
                f"ERROR: Merton fit failed for {err['ticker']} {err['origin_date']}: {err['error']}",
                file=sys.stderr,
            )
        raise SystemExit(f"ERROR: {len(errors)} Merton fits failed; stopping.")

    for job, fit_res in zip(jobs, fit_results):
        job["fit"] = fit_res["fit"]

    def run_merton_scenario(job: dict) -> dict:
        fit = job["fit"]
        cmd = [
            str(merton_binary),
            "--s0", format(job["s0"], ".15g"),
            "--mu", format(args.drift, ".15g"),
            "--sigma", format(fit["sigma"], ".15g"),
            "--lambda", format(fit["lambda"], ".15g"),
            "--mu-j", format(fit["mu_j"], ".15g"),
            "--sigma-j", format(fit["sigma_j"], ".15g"),
            "--days", str(args.horizon),
            "--sims", str(args.sims),
            "--seed", str(job["seed"]),
            "--final-only",
        ]
        cp = subprocess.run(cmd, capture_output=True, text=True, check=True)
        summary = json.loads(cp.stdout)["summary"]
        return _score_record(model="Merton", sc=job, summary=summary)

    def run_gbm_scenario(job: dict) -> dict:
        cmd = [
            str(gbm_binary),
            "--s0", format(job["s0"], ".15g"),
            "--mu", format(args.drift, ".15g"),
            "--sigma", format(job["gbm_sigma"], ".15g"),
            "--days", str(args.horizon),
            "--sims", str(args.sims),
            "--seed", str(job["seed"]),
            "--final-only",
        ]
        cp = subprocess.run(cmd, capture_output=True, text=True, check=True)
        summary = json.loads(cp.stdout)["summary"]
        return _score_record(model="GBM", sc=job, summary=summary)

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        merton_records = list(pool.map(run_merton_scenario, jobs))
        gbm_records = list(pool.map(run_gbm_scenario, jobs))

    # Sanity check exact date alignment.
    for m_rec, g_rec in zip(merton_records, gbm_records):
        if (
            m_rec["ticker"] != g_rec["ticker"]
            or m_rec["origin_date"] != g_rec["origin_date"]
            or m_rec["target_date"] != g_rec["target_date"]
        ):
            raise SystemExit("ERROR: Merton and GBM origin dates are misaligned")

    merton_report = build_model_report(merton_records, symbols)
    merton_report["estimation"] = summarize_estimation(jobs)
    gbm_report = build_model_report(gbm_records, symbols)

    first_origin = min(job["origin_date"] for job in jobs)
    last_origin = max(job["origin_date"] for job in jobs)
    last_target = max(job["target_date"] for job in jobs)

    output = {
        "settings": {
            "universe_config": args.config,
            "n_symbols": len(symbols),
            "start": args.start,
            "end": args.end,
            "first_origin_date": first_origin,
            "last_origin_date": last_origin,
            "last_target_date": last_target,
            "n_total_origins": len(jobs),
            "origins_per_stock": origins_per_stock,
            "origin_grid": (
                f"original GBM grid ({args.gbm_window}, {args.gbm_window + args.step}, ...) "
                f"restricted to origin_index >= {args.merton_window}"
            ),
            "sims": args.sims,
            "horizon_trading_days": args.horizon,
            "merton_trailing_returns_window": args.merton_window,
            "gbm_trailing_returns_window": args.gbm_window,
            "origin_step_trading_days": args.step,
            "drift_annual": args.drift,
            "price_field": "adj_close",
            "prices_source_requested": args.prices_source,
            "prices_source_used": resolved_prices_source,
            "trading_days_per_year": 252,
            "merton_mle_k_max": K_MAX,
            "merton_bounds": {
                "sigma": list(BOUNDS[0]),
                "lambda": list(BOUNDS[1]),
                "mu_j": list(BOUNDS[2]),
                "sigma_j": list(BOUNDS[3]),
            },
            "merton_boundary_thresholds": BOUNDARY_THRESHOLDS,
            "non_overlapping_rule": "every 4th origin per stock (origins[::4])",
            "engines": {
                "merton": "C++ merton_cli",
                "gbm": "C++ simulate_cli",
            },
        },
        "comparison_to_gbm": evaluate_success(merton_report, gbm_report),
        "merton": merton_report,
        "gbm_rescored": gbm_report,
    }

    text = json.dumps(output, indent=2)
    if args.output:
        Path(args.output).write_text(text + "\n")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
