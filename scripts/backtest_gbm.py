"""Walk-forward GBM backtest on stored NSE adjusted-close data.

Design choices:
- Model: C++ GBM engine (`engine/src/simulate_cli.cpp`), called via subprocess.
- Drift: explicit `--drift` input (default 0 for short-horizon real-world use).
- Volatility: annualized from trailing daily log returns, using only data up
  to each origin (no lookahead).
- No-change baseline: point forecast = origin adjusted close.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import subprocess
import sys
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from scipy.stats import chi2

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from backend.db.connection import connect  # noqa: E402
from build_engine import build_engine  # noqa: E402

TRADING_DAYS_PER_YEAR = 252.0
MIN_ORIGINS_PER_STOCK_YEAR = 20
MIN_POOLED_ORIGINS_PER_YEAR = 200
NON_OVERLAPPING_EVERY = 4
KUPIEC_BAND_90_EXPECTED_FAILURE_RATE = 0.10
KUPIEC_LOWER_TAIL_EXPECTED_FAILURE_RATE = 0.05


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
    parser.add_argument("--workers", type=int, default=min(8, os.cpu_count() or 1))
    return parser.parse_args()


def load_prices(symbols: list[str], start: str, end: str) -> dict[str, list[tuple[str, float]]]:
    placeholders = ",".join(["%s"] * len(symbols))
    query = f"""
        SELECT s.ticker, d.date, d.adj_close
        FROM daily_prices d
        JOIN symbols s ON s.id = d.symbol_id
        WHERE s.ticker IN ({placeholders})
          AND d.date BETWEEN %s AND %s
        ORDER BY s.ticker, d.date
    """
    data: dict[str, list[tuple[str, float]]] = defaultdict(list)
    with connect() as conn:
        with conn.cursor() as cur:
            cur.execute(query, [*symbols, start, end])
            for ticker, date_value, adj_close in cur.fetchall():
                data[ticker].append((date_value.isoformat(), float(adj_close)))
    return data


def summarize(records: list[dict]) -> dict:
    n = len(records)
    if n == 0:
        return {"n": 0}
    coverage90 = sum(r["covered90"] for r in records) / n * 100.0
    coverage50 = sum(r["covered50"] for r in records) / n * 100.0
    below_p05_count = sum(r["below_p05"] for r in records)
    above_p95_count = sum(r["above_p95"] for r in records)
    mean_width90 = sum(r["width90_pct"] for r in records) / n
    mean_interval_score90 = sum(r["interval_score90_pct"] for r in records) / n
    median_mape = sum(r["median_ape_pct"] for r in records) / n
    baseline_mape = sum(r["baseline_ape_pct"] for r in records) / n
    median_rel_rmse = math.sqrt(
        sum(r["median_rel_sq_err"] for r in records) / n
    ) * 100.0
    baseline_rel_rmse = math.sqrt(
        sum(r["baseline_rel_sq_err"] for r in records) / n
    ) * 100.0
    return {
        "n_origins": n,
        "below_p05_count": below_p05_count,
        "below_p05_pct": round(below_p05_count / n * 100.0, 4),
        "above_p95_count": above_p95_count,
        "above_p95_pct": round(above_p95_count / n * 100.0, 4),
        "coverage_90pct": round(coverage90, 4),
        "coverage_50pct": round(coverage50, 4),
        "mean_width_90_pct_of_S0": round(mean_width90, 4),
        "mean_interval_score_90_pct_of_S0": round(mean_interval_score90, 4),
        "median_mape_pct": round(median_mape, 4),
        "no_change_mape_pct": round(baseline_mape, 4),
        "median_relative_rmse_pct": round(median_rel_rmse, 4),
        "no_change_relative_rmse_pct": round(baseline_rel_rmse, 4),
        "median_beats_no_change_mape": median_mape < baseline_mape,
    }


def summarize_by_year(records: list[dict]) -> dict[str, dict]:
    grouped: dict[str, list[dict]] = defaultdict(list)
    for record in records:
        grouped[record["origin_date"][:4]].append(record)

    result: dict[str, dict] = {}
    for year in sorted(grouped):
        subset = grouped[year]
        n = len(subset)
        result[year] = {
            "n_origins": n,
            "coverage_90pct": round(sum(r["covered90"] for r in subset) / n * 100.0, 4),
            "coverage_50pct": round(sum(r["covered50"] for r in subset) / n * 100.0, 4),
            "mean_width_90_pct_of_S0": round(
                sum(r["width90_pct"] for r in subset) / n, 4
            ),
            "very_few_origins": n < MIN_ORIGINS_PER_STOCK_YEAR,
        }
    return result


def build_by_origin_year(
    records: list[dict], by_ticker: dict[str, list[dict]], symbols: list[str]
) -> dict:
    per_stock = {ticker: summarize_by_year(by_ticker[ticker]) for ticker in symbols}
    overall = summarize_by_year(records)
    for year, row in overall.items():
        per_stock_counts = [
            per_stock[ticker].get(year, {}).get("n_origins", 0)
            for ticker in symbols
        ]
        row["min_origins_per_stock"] = min(per_stock_counts)
        row["very_few_origins"] = (
            row["n_origins"] < MIN_POOLED_ORIGINS_PER_YEAR
            or row["min_origins_per_stock"] < MIN_ORIGINS_PER_STOCK_YEAR
        )
    return {"overall": overall, "per_stock": per_stock}


def kupiec_pof(n: int, failures: int, expected_rate: float) -> dict:
    if n <= 0:
        raise ValueError("Kupiec test requires at least one observation")
    if not 0 <= failures <= n:
        raise ValueError("failures must be between 0 and n")
    if not 0.0 < expected_rate < 1.0:
        raise ValueError("expected_rate must be between 0 and 1")

    if failures == 0:
        lr_stat = -2.0 * n * math.log(1.0 - expected_rate)
    elif failures == n:
        lr_stat = -2.0 * n * math.log(expected_rate)
    else:
        observed_rate = failures / n
        lr_stat = -2.0 * (
            (n - failures) * math.log(1.0 - expected_rate)
            + failures * math.log(expected_rate)
            - (n - failures) * math.log1p(-observed_rate)
            - failures * math.log(observed_rate)
        )

    # Guard against tiny negative values from floating-point rounding.
    lr_stat = max(0.0, lr_stat)
    p_value = float(chi2.sf(lr_stat, 1))
    return {
        "sample_size": n,
        "failures": failures,
        "observed_rate_pct": round(failures / n * 100.0, 4),
        "expected_rate": expected_rate,
        "lr_stat": round(lr_stat, 6),
        "p_value": round(p_value, 6),
        "pass_at_5pct": p_value >= 0.05,
    }


def summarize_var_cvar(records: list[dict]) -> dict:
    """VaR breach stats and descriptive CVaR comparison on breach days."""
    n = len(records)
    if n == 0:
        return {"n_origins": 0}
    breaches = [r for r in records if r["var_95_breach"]]
    count = len(breaches)
    result = {
        "n_origins": n,
        "var_95_breach_count": count,
        "var_95_breach_rate_pct": round(count / n * 100.0, 4),
        "cvar_on_breach_days": {
            "breach_count": count,
            "descriptive_only": True,
            "note": (
                "Descriptive conditional comparison on VaR breach days only; "
                "no pass/fail test and not a maximum possible loss."
            ),
            "mean_realised_loss_price_units": None,
            "mean_predicted_cvar_price_units": None,
            "mean_realised_loss_pct_of_s0": None,
            "mean_predicted_cvar_pct_of_s0": None,
        },
    }
    if count:
        realised_amounts = [r["s0"] - r["actual"] for r in breaches]
        predicted_amounts = [r["cvar_95"] for r in breaches]
        realised_pcts = [
            (r["s0"] - r["actual"]) / r["s0"] * 100.0 for r in breaches
        ]
        predicted_pcts = [r["cvar_95_pct_of_s0"] for r in breaches]
        result["cvar_on_breach_days"].update({
            "mean_realised_loss_price_units": round(
                sum(realised_amounts) / count, 4
            ),
            "mean_predicted_cvar_price_units": round(
                sum(predicted_amounts) / count, 4
            ),
            "mean_realised_loss_pct_of_s0": round(
                sum(realised_pcts) / count, 4
            ),
            "mean_predicted_cvar_pct_of_s0": round(
                sum(predicted_pcts) / count, 4
            ),
        })
    return result


def summarize_kupiec(records: list[dict]) -> dict:
    non_overlapping = [
        r for r in records if r["origin_pos"] % NON_OVERLAPPING_EVERY == 0
    ]
    n = len(non_overlapping)
    band_failures = sum(not r["covered90"] for r in non_overlapping)
    lower_failures = sum(r["below_p05"] for r in non_overlapping)
    return {
        "n_windows": n,
        "band_90pct": kupiec_pof(
            n, band_failures, KUPIEC_BAND_90_EXPECTED_FAILURE_RATE
        ),
        "lower_tail_p05": kupiec_pof(
            n, lower_failures, KUPIEC_LOWER_TAIL_EXPECTED_FAILURE_RATE
        ),
    }


def main() -> int:
    args = parse_args()
    binary = build_engine()

    config = json.loads(Path(args.config).read_text())
    symbols = config["symbols"]
    prices_by_symbol = load_prices(symbols, args.start, args.end)

    missing = [s for s in symbols if s not in prices_by_symbol]
    if missing:
        raise SystemExit(f"ERROR: missing price data for {missing}")

    scenarios = []
    for symbol_index, ticker in enumerate(symbols):
        rows = prices_by_symbol[ticker]
        dates = [r[0] for r in rows]
        prices = np.array([r[1] for r in rows], dtype=float)
        returns = np.diff(np.log(prices))

        max_origin_index = len(prices) - args.horizon - 1
        origins = range(args.window, max_origin_index + 1, args.step)
        for origin_pos, origin_index in enumerate(origins):
            trailing_returns = returns[origin_index - args.window : origin_index]
            sigma_daily = float(np.std(trailing_returns, ddof=1))
            sigma_annual = sigma_daily * math.sqrt(TRADING_DAYS_PER_YEAR)
            s0 = float(prices[origin_index])
            actual = float(prices[origin_index + args.horizon])
            seed = (symbol_index + 1) * 100_000 + origin_index
            scenarios.append({
                "ticker": ticker,
                "origin_date": dates[origin_index],
                "target_date": dates[origin_index + args.horizon],
                "origin_pos": origin_pos,
                "s0": s0,
                "actual": actual,
                "sigma": sigma_annual,
                "seed": seed,
            })

    def run_scenario(sc: dict) -> dict:
        cmd = [
            str(binary),
            "--s0", format(sc["s0"], ".15g"),
            "--mu", format(args.drift, ".15g"),
            "--sigma", format(sc["sigma"], ".15g"),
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
            "origin_date": sc["origin_date"],
            "target_date": sc["target_date"],
            "origin_pos": sc["origin_pos"],
            "sigma": sc["sigma"],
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

    by_ticker: dict[str, list[dict]] = defaultdict(list)
    for record in records:
        by_ticker[record["ticker"]].append(record)

    by_origin_year = build_by_origin_year(records, by_ticker, symbols)
    kupiec_non_overlapping = {
        "overall": summarize_kupiec(records),
        "per_stock": {
            ticker: summarize_kupiec(by_ticker[ticker]) for ticker in symbols
        },
    }
    var_cvar = {
        "definitions": {
            "var_95": "S0 - simulated p05 of terminal prices; positive means a loss",
            "var_95_breach": "(S0 - actual) > var_95, equivalent to actual < p05",
            "cvar_95": "S0 - mean of the worst 5% of simulated terminal prices; positive means a loss",
            "cvar_on_breach_days": (
                "Descriptive only: mean realised loss vs mean predicted CVaR on "
                "VaR breach days; no pass/fail test and not a maximum possible loss."
            ),
        },
        "overall": summarize_var_cvar(records),
        "per_stock": {
            ticker: summarize_var_cvar(by_ticker[ticker]) for ticker in symbols
        },
        "var_95_kupiec_non_overlapping": kupiec_non_overlapping,
    }

    output = {
        "settings": {
            "model": "GBM",
            "engine": "C++ simulate_cli",
            "start": args.start,
            "end": args.end,
            "sims": args.sims,
            "horizon_trading_days": args.horizon,
            "trailing_returns_window": args.window,
            "origin_step_trading_days": args.step,
            "drift_annual": args.drift,
            "volatility": "annualized trailing sample stdev of daily log adj_close returns, no lookahead",
            "price_field": "adj_close",
            "trading_days_per_year": 252,
            "non_overlapping_rule": "every 4th origin per stock (origins[::4])",
            "very_few_origins_thresholds": {
                "per_stock_year": MIN_ORIGINS_PER_STOCK_YEAR,
                "pooled_year": MIN_POOLED_ORIGINS_PER_YEAR,
            },
        },
        "overall": summarize(records),
        "per_stock": {
            ticker: summarize(by_ticker[ticker])
            for ticker in symbols
        },
        "by_origin_year": by_origin_year,
        "kupiec_non_overlapping": kupiec_non_overlapping,
        "var_cvar": var_cvar,
    }
    print(json.dumps(output, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
