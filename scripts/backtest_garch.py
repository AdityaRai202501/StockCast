"""Walk-forward GARCH(1,1) backtest on stored NSE adjusted-close data.

The same origins, prices, horizon, step and seeds as the GBM backtest are used.
Two estimators are compared on identical windows:

- ``full``: Gaussian QMLE for omega, alpha and beta.
- ``variance_target``: unconditional variance fixed to the window sample
  variance; alpha and beta estimated, omega = target * (1 - alpha - beta).

Simulation is performed by the C++ ``garch_cli`` engine.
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
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from backtest_gbm import (  # noqa: E402
    build_by_origin_year,
    load_prices,
    summarize,
    summarize_kupiec,
    summarize_var_cvar,
)
from build_engine import build_garch_engine  # noqa: E402
from garch_estimation import (  # noqa: E402
    BOUNDARY_EPS,
    PERSISTENCE_BOUNDARY,
    fit_methods_job,
)

TRADING_DAYS_PER_YEAR = 252.0

# Frozen GBM baseline from RESULTS.md (same data, origins, horizon and seeds).
GBM_BASELINE = {
    "n_origins": 1930,
    "coverage_90pct": 90.2073,
    "coverage_50pct": 51.4508,
    "mean_width_90_pct_of_S0": 19.7718,
    "mean_interval_score_90_pct_of_S0": 26.6235,
    "median_mape_pct": 4.7336,
    "no_change_mape_pct": 4.7264,
}
SUCCESS_COVERAGE_TOLERANCE_PTS = 2.0


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default="backend/config/backtest_universe_nse10.json")
    parser.add_argument("--start", default="2021-12-01")
    parser.add_argument("--end", default="2026-11-30")
    parser.add_argument("--sims", type=int, default=10_000)
    parser.add_argument("--horizon", type=int, default=20)
    parser.add_argument("--window", type=int, default=252, help="Trailing daily returns.")
    parser.add_argument("--step", type=int, default=5, help="Trading days between origins.")
    parser.add_argument("--drift", type=float, default=0.0, help="Annualized drift.")
    parser.add_argument(
        "--methods",
        nargs="+",
        choices=("full", "variance_target"),
        default=("full", "variance_target"),
    )
    parser.add_argument("--workers", type=int, default=min(8, os.cpu_count() or 1))
    parser.add_argument(
        "--prices-source",
        choices=("auto", "db", "csv"),
        default="auto",
        help=(
            "Price data source. 'auto' uses the database and falls back to the "
            "local CSV files when the database is unavailable."
        ),
    )
    return parser.parse_args()


def load_prices_csv(
    symbols: list[str], start: str, end: str
) -> dict[str, list[tuple[str, float]]]:
    """Load the local CSV files that were originally ingested into the DB.

    Only the two canonical range files per symbol are read; the extra
    ``RELIANCE_NS_2024-01-02_2024-01-15.csv`` test file is ignored. Overlapping
    boundary dates (2024-01-01) are de-duplicated.
    """
    data: dict[str, list[tuple[str, float]]] = {}
    for ticker in symbols:
        prefix = ticker.replace(".", "_")
        files = [
            ROOT / "data" / f"{prefix}_{start}_2024-01-01.csv",
            ROOT / "data" / f"{prefix}_2024-01-01_{end}.csv",
        ]
        missing = [str(path) for path in files if not path.exists()]
        if missing:
            raise FileNotFoundError(f"missing CSV price files: {missing}")

        frames = [
            pd.read_csv(path, usecols=["Date", "Adj Close"], parse_dates=["Date"])
            for path in files
        ]
        frame = (
            pd.concat(frames)
            .drop_duplicates("Date")
            .sort_values("Date")
            .reset_index(drop=True)
        )
        frame = frame[
            (frame["Date"] >= pd.Timestamp(start))
            & (frame["Date"] <= pd.Timestamp(end))
        ]
        data[ticker] = [
            (row[0].date().isoformat(), float(row[1]))
            for row in frame.itertuples(index=False, name=None)
        ]
    return data


def load_prices_auto(
    symbols: list[str], start: str, end: str, source: str
) -> dict[str, list[tuple[str, float]]]:
    if source == "csv":
        return load_prices_csv(symbols, start, end)
    if source == "db":
        return load_prices(symbols, start, end)
    try:
        return load_prices(symbols, start, end)
    except Exception as exc:  # noqa: BLE001 - fallback is intentional
        print(
            f"WARNING: database unavailable ({type(exc).__name__}: {exc}); "
            "using local CSV prices instead.",
            file=sys.stderr,
        )
        return load_prices_csv(symbols, start, end)



def load_prices_auto_with_source(
    symbols: list[str], start: str, end: str, source: str
) -> tuple[dict[str, list[tuple[str, float]]], str]:
    """Load prices and return ``(data, resolved_source)`` where source is ``db`` or ``csv``.
    
    Matches the interface expected by backtest_merton.py.
    """
    if source == "csv":
        data = load_prices_csv(symbols, start, end)
        return data, "csv"
    if source == "db":
        try:
            data = load_prices(symbols, start, end)
            return data, "db"
        except Exception:
            print(
                f"WARNING: database unavailable ({type(exc).__name__}: {exc}); "
                "using local CSV prices instead.",
                file=sys.stderr,
            )
            data = load_prices_csv(symbols, start, end)
            return data, "csv"
    # fallback
    try:
        data = load_prices(symbols, start, end)
        return data, "db"
    except Exception:
        print(
            f"WARNING: database unavailable ({type(exc).__name__}: {exc}); "
            "using local CSV prices instead.",
            file=sys.stderr,
        )
        data = load_prices_csv(symbols, start, end)
        return data, "csv"



def load_prices_auto_with_source(
    symbols: list[str], start: str, end: str, source: str
) -> tuple[dict[str, list[tuple[str, float]]], str]:
    """Load prices and return ``(data, resolved_source)`` where source is ``db`` or ``csv``.
    
    Same logic as ``load_prices_auto`` but also returns the resolved source string.
    """
    if source == "csv":
        data = load_prices_csv(symbols, start, end)
        return data, "csv"
    if source == "db":
        try:
            data = load_prices(symbols, start, end)
            return data, "db"
        except Exception:
            print(
                f"WARNING: database unavailable ({type(exc).__name__}: {exc}); "
                "using local CSV prices instead.",
                file=sys.stderr,
            )
            data = load_prices_csv(symbols, start, end)
            return data, "csv"
    # fallback
    try:
        data = load_prices(symbols, start, end)
        return data, "db"
    except Exception:
        print(
            f"WARNING: database unavailable ({type(exc).__name__}: {exc}); "
            "using local CSV prices instead.",
            file=sys.stderr,
        )
        data = load_prices_csv(symbols, start, end)
        return data, "csv"


def summarize_estimation(fit_records: list[dict], method: str) -> dict:
    fits = [r["fits"][method] for r in fit_records]
    n = len(fits)

    def value_range(key: str) -> dict:
        values = np.array([fit[key] for fit in fits], dtype=float)
        return {
            "min": float(np.min(values)),
            "median": float(np.median(values)),
            "max": float(np.max(values)),
        }

    boundary_keys = (
        "alpha_boundary",
        "beta_boundary",
        "persistence_boundary",
        "any_boundary",
    )
    boundary_counts = {
        key: sum(bool(fit["boundary"][key]) for fit in fits)
        for key in boundary_keys
    }
    boundary_counts["any_boundary_pct"] = round(
        boundary_counts["any_boundary"] / n * 100.0, 4
    ) if n else 0.0

    return {
        "n_fits": n,
        "n_starts_failed": sum(int(fit["n_starts_failed"]) for fit in fits),
        "boundary_counts": boundary_counts,
        "parameter_ranges": {
            key: value_range(key)
            for key in (
                "omega",
                "alpha",
                "beta",
                "persistence",
                "unconditional_variance",
                "h0",
                "v0",
            )
        },
    }


def evaluate_success(overall: dict) -> dict:
    """Apply the fixed GARCH-vs-GBM success criterion."""
    score = overall["mean_interval_score_90_pct_of_S0"]
    coverage = overall["coverage_90pct"]
    score_lower = score < GBM_BASELINE["mean_interval_score_90_pct_of_S0"]
    coverage_ok = abs(coverage - 90.0) <= SUCCESS_COVERAGE_TOLERANCE_PTS
    return {
        "gbm_baseline": GBM_BASELINE,
        "interval_score_delta_pct_of_S0": round(
            score - GBM_BASELINE["mean_interval_score_90_pct_of_S0"], 4
        ),
        "coverage_delta_points": round(coverage - 90.0, 4),
        "pooled_interval_score_lower_than_gbm": bool(score_lower),
        "pooled_90_coverage_within_2_points_of_90": bool(coverage_ok),
        "beats_gbm_by_fixed_criterion": bool(score_lower and coverage_ok),
        "selection_rule": (
            "better than GBM only if interval score is lower and 90% coverage "
            "is within 2 percentage points of 90%; 2026 coverage is reported "
            "separately and not used for tuning"
        ),
    }


def main() -> int:
    args = parse_args()
    binary = build_garch_engine()

    config = json.loads(Path(args.config).read_text())
    symbols = config["symbols"]
    prices_by_symbol = load_prices_auto(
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
        origins = range(args.window, max_origin_index + 1, args.step)
        origins_per_stock[ticker] = len(origins)
        for origin_pos, origin_index in enumerate(origins):
            trailing_returns = returns[origin_index - args.window : origin_index]
            jobs.append({
                "ticker": ticker,
                "origin_date": dates[origin_index],
                "target_date": dates[origin_index + args.horizon],
                "origin_pos": origin_pos,
                "s0": float(prices[origin_index]),
                "actual": float(prices[origin_index + args.horizon]),
                "seed": (symbol_index + 1) * 100_000 + origin_index,
                "returns": trailing_returns.tolist(),
            })

    default_backtest = (
        args.start == "2021-12-01"
        and args.end == "2026-11-30"
        and args.window == 252
        and args.horizon == 20
        and args.step == 5
    )
    if default_backtest and (
        len(jobs) != GBM_BASELINE["n_origins"]
        or any(count != 193 for count in origins_per_stock.values())
    ):
        raise SystemExit(
            "ERROR: origin layout does not match the GBM baseline "
            f"(total={len(jobs)}, per_stock={origins_per_stock})"
        )

    payloads = [
        (
            job["ticker"],
            job["origin_date"],
            job["returns"],
            tuple(args.methods),
            args.drift,
        )
        for job in jobs
    ]
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        fit_results = list(pool.map(fit_methods_job, payloads, chunksize=1))

    errors = [r for r in fit_results if r["error"]]
    if errors:
        for error in errors[:10]:
            print(
                f"ERROR: GARCH fit failed for {error['ticker']} "
                f"{error['origin_date']}: {error['error']}",
                file=sys.stderr,
            )
        raise SystemExit(
            f"ERROR: {len(errors)} GARCH fits failed; stopping without results."
        )

    for job, fit_result in zip(jobs, fit_results):
        job["fits"] = fit_result["fits"]

    scenarios = []
    for job in jobs:
        for method in args.methods:
            fit = job["fits"][method]
            scenarios.append({
                "ticker": job["ticker"],
                "origin_date": job["origin_date"],
                "target_date": job["target_date"],
                "origin_pos": job["origin_pos"],
                "s0": job["s0"],
                "actual": job["actual"],
                "seed": job["seed"],
                "method": method,
                "omega": fit["omega"],
                "alpha": fit["alpha"],
                "beta": fit["beta"],
                "v0": fit["v0"],
            })

    def run_scenario(sc: dict) -> dict:
        cmd = [
            str(binary),
            "--s0", format(sc["s0"], ".15g"),
            "--mu", format(args.drift, ".15g"),
            "--omega", format(sc["omega"], ".15g"),
            "--alpha", format(sc["alpha"], ".15g"),
            "--beta", format(sc["beta"], ".15g"),
            "--v0", format(sc["v0"], ".15g"),
            "--days", str(args.horizon),
            "--sims", str(args.sims),
            "--seed", str(sc["seed"]),
            "--final-only",
        ]
        cp = subprocess.run(cmd, capture_output=True, text=True, check=True)
        summary = json.loads(cp.stdout)["summary"]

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
            "ticker": sc["ticker"],
            "method": sc["method"],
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

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        records = list(pool.map(run_scenario, scenarios))

    records_by_method: dict[str, list[dict]] = {
        method: [] for method in args.methods
    }
    for record in records:
        records_by_method[record["method"]].append(record)

    method_outputs = {}
    for method in args.methods:
        method_records = records_by_method[method]
        by_ticker: dict[str, list[dict]] = defaultdict(list)
        for record in method_records:
            by_ticker[record["ticker"]].append(record)

        overall = summarize(method_records)
        yearly = build_by_origin_year(method_records, by_ticker, symbols)
        year_2026 = yearly["overall"].get("2026", {})
        kupiec_non_overlapping = {
            "overall": summarize_kupiec(method_records),
            "per_stock": {
                ticker: summarize_kupiec(by_ticker[ticker])
                for ticker in symbols
            },
        }

        method_outputs[method] = {
            "overall": overall,
            "comparison_to_gbm": evaluate_success(overall),
            "coverage_2026": {
                "n_origins": year_2026.get("n_origins", 0),
                "coverage_90pct": year_2026.get("coverage_90pct"),
                "coverage_50pct": year_2026.get("coverage_50pct"),
                "mean_width_90_pct_of_S0": year_2026.get(
                    "mean_width_90_pct_of_S0"
                ),
            },
            "per_stock": {
                ticker: summarize(by_ticker[ticker]) for ticker in symbols
            },
            "by_origin_year": yearly,
            "kupiec_non_overlapping": kupiec_non_overlapping,
            "var_cvar": {
                "definitions": {
                    "var_95": "S0 - simulated p05 of terminal prices; positive means a loss",
                    "var_95_breach": "(S0 - actual) > var_95, equivalent to actual < p05",
                    "cvar_95": "S0 - mean of the worst 5% of simulated terminal prices; positive means a loss",
                    "cvar_on_breach_days": (
                        "Descriptive only: mean realised loss vs mean predicted CVaR on "
                        "VaR breach days; no pass/fail test and not a maximum possible loss."
                    ),
                },
                "overall": summarize_var_cvar(method_records),
                "per_stock": {
                    ticker: summarize_var_cvar(by_ticker[ticker])
                    for ticker in symbols
                },
                "var_95_kupiec_non_overlapping": kupiec_non_overlapping,
            },
            "estimation": summarize_estimation(jobs, method),
        }

    output = {
        "settings": {
            "model": "GARCH(1,1)",
            "engine": "C++ garch_cli",
            "start": args.start,
            "end": args.end,
            "sims": args.sims,
            "horizon_trading_days": args.horizon,
            "trailing_returns_window": args.window,
            "origin_step_trading_days": args.step,
            "drift_annual": args.drift,
            "price_field": "adj_close",
            "prices_source": args.prices_source,
            "n_total_origins": len(jobs),
            "trading_days_per_year": 252,
            "mean": "r_t = mu*dt - 0.5*h_t + sqrt(h_t)*z_t",
            "daily_variance": True,
            "innovations": "gaussian",
            "estimation_methods": list(args.methods),
            "boundary_thresholds": {
                "alpha_or_beta": BOUNDARY_EPS,
                "persistence": PERSISTENCE_BOUNDARY,
                "max_persistence": 0.9999,
            },
            "non_overlapping_rule": "every 4th origin per stock (origins[::4])",
            "success_criterion": {
                "pooled_interval_score_lower_than_gbm": True,
                "pooled_coverage_90_within_points": 2.0,
                "note": "GARCH is better than GBM only if both conditions hold; 2026 coverage is reported separately.",
            },
        },
        "methods": method_outputs,
    }
    print(json.dumps(output, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
