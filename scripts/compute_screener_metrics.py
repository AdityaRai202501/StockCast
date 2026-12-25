"""Compute Stage 2 per-stock screener metrics once into screener_metrics.

Safe to rerun (idempotent upsert). Uses the same shared price read path as
/forecast and /prices so price_events apply. Backtests are untouched.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend.api.db import (
    get_all_price_events,
    get_prices,
    get_screener_metrics,
    get_symbol,
    list_stock_symbols,
    upsert_screener_metrics,
)
from backend.api.forecast import run_gbm_engine
from backend.db.migrate import ensure_price_events_schema, ensure_screener_metrics_schema, ensure_stage1_schema
from backend.metrics.screener import (
    compute_beta,
    compute_calendar_return,
    compute_max_drawdown_1y,
    compute_var_cvar_gbm,
    compute_volatility,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", action="store_true", help="Print unavailable counts and top/bottom 5 values")
    args = parser.parse_args()

    ensure_stage1_schema()
    ensure_price_events_schema()
    ensure_screener_metrics_schema()

    events = get_all_price_events()
    index_symbol = get_symbol("^NSEI")
    if index_symbol is None:
        raise RuntimeError("Index ^NSEI not found in database")
    index_rows = get_prices(int(index_symbol["id"]))

    stocks = list_stock_symbols()
    rows_out = []
    for stock in stocks:
        ticker = stock["ticker"]
        prices = get_prices(int(stock["id"]))
        if not prices:
            continue
        as_of = prices[-1]["date"]
        r1m = compute_calendar_return(ticker, prices, events, "1m")
        r1y = compute_calendar_return(ticker, prices, events, "1y")
        r5y = compute_calendar_return(ticker, prices, events, "5y")
        vol = compute_volatility(ticker, prices, events)
        dd = compute_max_drawdown_1y(ticker, prices, events)
        beta = compute_beta(ticker, prices, index_rows, events)
        var_cvar = compute_var_cvar_gbm(ticker, prices, events, run_engine=run_gbm_engine)

        rows_out.append(
            {
                "ticker": ticker,
                "exchange": stock["exchange"],
                "currency": stock["currency"],
                "as_of_date": as_of,
                "return_1m_pct": r1m["value"],
                "return_1m_start": r1m["start_date"],
                "return_1m_reason": r1m["reason"],
                "return_1y_pct": r1y["value"],
                "return_1y_start": r1y["start_date"],
                "return_1y_reason": r1y["reason"],
                "return_5y_pct": r5y["value"],
                "return_5y_start": r5y["start_date"],
                "return_5y_reason": r5y["reason"],
                "volatility_ann_pct": vol["value"],
                "volatility_reason": vol["reason"],
                "volatility_note": vol["note"],
                "max_drawdown_1y_pct": dd["value"],
                "max_drawdown_start": dd["start_date"],
                "max_drawdown_reason": dd["reason"],
                "beta_nifty50": beta["value"],
                "beta_reason": beta["reason"],
                "beta_note": beta["note"],
                "var_95_20d_pct": var_cvar["var_95_20d_pct"],
                "cvar_95_20d_pct": var_cvar["cvar_95_20d_pct"],
                "var_95_20d": var_cvar["var_95_20d"],
                "cvar_95_20d": var_cvar["cvar_95_20d"],
                "var_cvar_reason": var_cvar["reason"],
                "var_cvar_note": var_cvar["note"],
            }
        )

    upsert_screener_metrics(rows_out)
    print(f"Computed and stored screener metrics for {len(rows_out)} stocks")

    if args.report:
        print_report(get_screener_metrics())
    return 0


def print_report(metrics: list[dict[str, Any]]) -> None:
    from collections import Counter

    metric_keys = [
        ("return_1m", "value", "reason"),
        ("return_1y", "value", "reason"),
        ("return_5y", "value", "reason"),
        ("volatility_ann", "value", "reason"),
        ("max_drawdown_1y", "value", "reason"),
        ("beta_nifty50", "value", "reason"),
    ]
    print("\n=== UNAVAILABLE COUNTS ===")
    for key, vk, rk in metric_keys:
        missing = [m for m in metrics if m[key][vk] is None]
        reasons = Counter(m[key][rk] or "unknown" for m in missing)
        print(f"{key}: {len(missing)} unavailable")
        for reason, count in reasons.most_common():
            print(f"  - {count}: {reason}")
    missing_vc = [m for m in metrics if m["var_cvar_95_20d_gbm"]["var_pct"] is None]
    reasons = Counter(m["var_cvar_95_20d_gbm"]["reason"] or "unknown" for m in missing_vc)
    print(f"var_cvar_95_20d_gbm: {len(missing_vc)} unavailable")
    for reason, count in reasons.most_common():
        print(f"  - {count}: {reason}")

    print("\n=== TOP 5 / BOTTOM 5 ===")
    for key, vk, _rk in metric_keys:
        vals = [(m["ticker"], m[key][vk]) for m in metrics if m[key][vk] is not None]
        vals.sort(key=lambda x: x[1], reverse=True)
        print(f"{key} highest: {vals[:5]}")
        print(f"{key} lowest:  {vals[-5:]}")
    vals = [(m["ticker"], m["var_cvar_95_20d_gbm"]["var_pct"]) for m in metrics if m["var_cvar_95_20d_gbm"]["var_pct"] is not None]
    vals.sort(key=lambda x: x[1], reverse=True)
    print(f"var_95_20d_pct highest: {vals[:5]}")
    print(f"var_95_20d_pct lowest:  {vals[-5:]}")
    vals = [(m["ticker"], m["var_cvar_95_20d_gbm"]["cvar_pct"]) for m in metrics if m["var_cvar_95_20d_gbm"]["cvar_pct"] is not None]
    vals.sort(key=lambda x: x[1], reverse=True)
    print(f"cvar_95_20d_pct highest: {vals[:5]}")
    print(f"cvar_95_20d_pct lowest:  {vals[-5:]}")
    for label, key in (("var_95_20d", "var"), ("cvar_95_20d", "cvar")):
        vals = [(m["ticker"], m["var_cvar_95_20d_gbm"][key]) for m in metrics if m["var_cvar_95_20d_gbm"][key] is not None]
        vals.sort(key=lambda x: x[1], reverse=True)
        print(f"{label} highest: {vals[:5]}")
        print(f"{label} lowest:  {vals[-5:]}")


if __name__ == "__main__":
    raise SystemExit(main())
