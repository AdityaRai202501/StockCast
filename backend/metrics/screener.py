"""Pure metric calculations for Stage 2 screener.

All price inputs are adjusted closes after shared read-time price_events.
No DB access and no C++ calls here.
"""

from __future__ import annotations

import calendar
import math
from datetime import date
from typing import Any

import numpy as np

from backend.api.forecast import annualized_sigma_from_adj_closes

TRADING_DAYS_PER_YEAR = 252.0
TRAILING_RETURN_WINDOW = 252
MIN_PRICES_FOR_252_RETURNS = TRAILING_RETURN_WINDOW + 1
SCREENER_DAYS = 20
SCREENER_SIMS = 10_000
SCREENER_SEED = 42
SCREENER_MU = 0.0
CALENDAR_TARGET_MAX_DAYS = 7


def _parse_date(value: Any) -> date:
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value))


def _as_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out = [
        {"date": _parse_date(row["date"]), "adj_close": float(row["adj_close"])}
        for row in rows
    ]
    out.sort(key=lambda r: r["date"])
    return out


def _month_shift(d: date, months: int) -> date:
    total = d.year * 12 + (d.month - 1) + months
    year = total // 12
    month = total % 12 + 1
    day = min(d.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def calendar_target(as_of: date, kind: str) -> date:
    if kind == "1m":
        return _month_shift(as_of, -1)
    if kind == "1y":
        return _month_shift(as_of, -12)
    if kind == "5y":
        return _month_shift(as_of, -60)
    raise ValueError(f"unknown return window: {kind}")


def find_start_on_or_after_within(
    rows: list[dict[str, Any]], target: date, max_days: int = CALENDAR_TARGET_MAX_DAYS
) -> dict[str, Any] | None:
    """First trading bar on/after target, only if within `max_days` of target."""
    for row in rows:
        d = row["date"]
        if d >= target:
            if (d - target).days <= max_days:
                return row
            return None
    return None


def _start_reason(rows: list[dict[str, Any]], target: date) -> str:
    as_of = rows[-1]["date"]
    if as_of < target:
        return (
            f"insufficient history: as-of date {as_of.isoformat()} is before "
            f"{target.isoformat()} lookback target"
        )
    return (
        f"no trading day on/after target {target.isoformat()} "
        f"within {CALENDAR_TARGET_MAX_DAYS} days"
    )


def _demerger_events(events: list[Any], ticker: str) -> list[Any]:
    t = ticker.upper()
    return [
        e
        for e in events
        if str(getattr(e, "ticker", "")).upper() in (t, "*", "ALL")
        and (
            str(getattr(e, "action", "")) in ("not_comparable", "not_comparable_window")
            or str(getattr(e, "type", "")) == "demerger"
        )
    ]


def demerger_crossing_window(
    rows: list[dict[str, Any]], start_date: date, end_date: date, events: list[Any], ticker: str
) -> Any | None:
    """Return demerger event whose return falls inside (start_date, end_date]."""
    for e in _demerger_events(events, ticker):
        d = _parse_date(getattr(e, "event_date"))
        if start_date < d <= end_date:
            return e
    return None


def _demerger_reason(event: Any) -> str:
    d = _parse_date(getattr(event, "event_date")).isoformat()
    etype = str(getattr(event, "type", "demerger"))
    return f"window crosses demerger on {d} ({etype}); not comparable"


def _excluded_return_dates_for_window(
    end_dates: list[date], events: list[Any], ticker: str
) -> list[date]:
    demergers = {_parse_date(getattr(e, "event_date")) for e in _demerger_events(events, ticker)}
    return [d for d in end_dates if d in demergers]


def _exclusion_note(excluded_dates: list[date], end_dates: list[date], needed_returns: int) -> str | None:
    """Note exclusions that affect the trailing `needed_returns` return window."""
    if not excluded_dates:
        return None
    # Each excluded return reduces the raw span needed by one bar.
    raw_start = max(0, len(end_dates) - (needed_returns + len(excluded_dates)))
    relevant = [d for d in excluded_dates if d >= end_dates[raw_start]]
    if not relevant:
        return None
    return "; ".join(
        f"excluded return ending {d.isoformat()} (demerger/not comparable)" for d in relevant
    )


def compute_calendar_return(
    ticker: str, rows: list[dict[str, Any]], events: list[Any], kind: str
) -> dict[str, Any]:
    srows = _as_rows(rows)
    if len(srows) < 2:
        return {"value": None, "start_date": None, "reason": "insufficient price history"}
    as_of = srows[-1]["date"]
    target = calendar_target(as_of, kind)
    start = find_start_on_or_after_within(srows, target)
    if start is None:
        return {"value": None, "start_date": None, "reason": _start_reason(srows, target)}
    start_date = start["date"]
    crossing = demerger_crossing_window(srows, start_date, as_of, events, ticker)
    if crossing is not None:
        return {
            "value": None,
            "start_date": start_date.isoformat(),
            "reason": _demerger_reason(crossing),
        }
    start_price = float(start["adj_close"])
    end_price = float(srows[-1]["adj_close"])
    if start_price <= 0 or not math.isfinite(start_price) or not math.isfinite(end_price):
        return {"value": None, "start_date": start_date.isoformat(), "reason": "invalid price"}
    return {
        "value": float((end_price / start_price - 1.0) * 100.0),
        "start_date": start_date.isoformat(),
        "reason": None,
    }


def compute_max_drawdown_1y(ticker: str, rows: list[dict[str, Any]], events: list[Any]) -> dict[str, Any]:
    srows = _as_rows(rows)
    if len(srows) < 2:
        return {"value": None, "start_date": None, "reason": "insufficient price history"}
    as_of = srows[-1]["date"]
    target = calendar_target(as_of, "1y")
    start = find_start_on_or_after_within(srows, target)
    if start is None:
        return {"value": None, "start_date": None, "reason": _start_reason(srows, target)}
    start_date = start["date"]
    crossing = demerger_crossing_window(srows, start_date, as_of, events, ticker)
    if crossing is not None:
        return {
            "value": None,
            "start_date": start_date.isoformat(),
            "reason": _demerger_reason(crossing),
        }
    window = [r for r in srows if r["date"] >= start_date]
    if len(window) < 2:
        return {"value": None, "start_date": start_date.isoformat(), "reason": "insufficient 1y window"}
    peak = float(window[0]["adj_close"])
    min_dd = 0.0
    for r in window:
        p = float(r["adj_close"])
        if p <= 0 or not math.isfinite(p) or not math.isfinite(peak) or peak <= 0:
            return {"value": None, "start_date": start_date.isoformat(), "reason": "invalid price in window"}
        if p > peak:
            peak = p
        dd = (p / peak - 1.0) * 100.0
        if dd < min_dd:
            min_dd = dd
    return {"value": float(min_dd), "start_date": start_date.isoformat(), "reason": None}


def _returns_with_end_dates(rows: list[dict[str, Any]]) -> tuple[list[date], np.ndarray]:
    srows = _as_rows(rows)
    if len(srows) < 2:
        return [], np.array([], dtype=float)
    prices = np.array([r["adj_close"] for r in srows], dtype=float)
    return [r["date"] for r in srows[1:]], np.diff(np.log(prices))


def _filter_demerger_returns(
    ticker: str, end_dates: list[date], returns: np.ndarray, events: list[Any]
) -> tuple[np.ndarray, list[date]]:
    """Drop returns ending on demerger/not-comparable dates (same rule as /forecast)."""
    excluded_dates = _excluded_return_dates_for_window(end_dates, events, ticker)
    excluded_set = set(excluded_dates)
    keep_idx = [i for i, d in enumerate(end_dates) if d not in excluded_set]
    if not keep_idx:
        return np.array([], dtype=float), excluded_dates
    return returns[np.array(keep_idx, dtype=int)], excluded_dates


def compute_volatility(ticker: str, rows: list[dict[str, Any]], events: list[Any]) -> dict[str, Any]:
    end_dates, rets = _returns_with_end_dates(rows)
    filtered, excluded_dates = _filter_demerger_returns(ticker, end_dates, rets, events)
    trailing = filtered[-TRAILING_RETURN_WINDOW:]
    note = _exclusion_note(excluded_dates, end_dates, TRAILING_RETURN_WINDOW)
    if len(trailing) < TRAILING_RETURN_WINDOW:
        return {
            "value": None,
            "reason": f"need {TRAILING_RETURN_WINDOW} usable daily returns, found {len(trailing)}",
            "note": note,
        }
    sigma = float(np.std(trailing, ddof=1) * math.sqrt(TRADING_DAYS_PER_YEAR) * 100.0)
    if not math.isfinite(sigma) or sigma < 0:
        return {"value": None, "reason": "computed volatility is invalid", "note": note}
    return {"value": sigma, "reason": None, "note": note}


def _aligned_log_returns(
    stock_rows: list[dict[str, Any]], index_rows: list[dict[str, Any]]
) -> tuple[list[date], np.ndarray, np.ndarray]:
    s = {r["date"]: float(r["adj_close"]) for r in _as_rows(stock_rows)}
    ix = {r["date"]: float(r["adj_close"]) for r in _as_rows(index_rows)}
    common = sorted(set(s) & set(ix))
    if len(common) < 2:
        return [], np.array([], dtype=float), np.array([], dtype=float)
    sp = np.array([s[d] for d in common], dtype=float)
    ip = np.array([ix[d] for d in common], dtype=float)
    return common[1:], np.diff(np.log(sp)), np.diff(np.log(ip))


def compute_beta(
    ticker: str, stock_rows: list[dict[str, Any]], index_rows: list[dict[str, Any]], events: list[Any]
) -> dict[str, Any]:
    """Beta vs Nifty 50 on trailing 252 aligned log returns (common dates only)."""
    end_dates, sret, iret = _aligned_log_returns(stock_rows, index_rows)
    if len(sret) < 2:
        return {"value": None, "reason": "insufficient overlapping history with index", "note": None}
    _, excluded_dates = _filter_demerger_returns(ticker, end_dates, sret, events)
    excluded_set = set(excluded_dates)
    keep_idx = [i for i, d in enumerate(end_dates) if d not in excluded_set]
    note = _exclusion_note(excluded_dates, end_dates, TRAILING_RETURN_WINDOW)
    if len(keep_idx) < TRAILING_RETURN_WINDOW:
        return {
            "value": None,
            "reason": f"need {TRAILING_RETURN_WINDOW} usable overlapping returns, found {len(keep_idx)}",
            "note": note,
        }
    keep_tail = keep_idx[-TRAILING_RETURN_WINDOW:]
    s_win = sret[np.array(keep_tail, dtype=int)]
    i_win = iret[np.array(keep_tail, dtype=int)]
    var_i = float(np.var(i_win, ddof=1))
    if not math.isfinite(var_i) or var_i <= 0:
        return {"value": None, "reason": "index variance is zero/invalid", "note": note}
    cov = float(np.cov(s_win, i_win, ddof=1)[0, 1])
    beta = cov / var_i
    if not math.isfinite(beta):
        return {"value": None, "reason": "beta is not finite", "note": note}
    return {"value": float(beta), "reason": None, "note": note}


def compute_var_cvar_gbm(
    ticker: str, rows: list[dict[str, Any]], events: list[Any], *, run_engine
) -> dict[str, Any]:
    """20d 95% VaR/CVaR with the exact inputs used by /forecast (GBM, mu=0, 10000, seed=42)."""
    srows = _as_rows(rows)
    if len(srows) < MIN_PRICES_FOR_252_RETURNS:
        return {
            "var_95_20d_pct": None,
            "cvar_95_20d_pct": None,
            "var_95_20d": None,
            "cvar_95_20d": None,
            "reason": f"need at least {MIN_PRICES_FOR_252_RETURNS} adjusted-close prices, found {len(srows)}",
            "note": None,
        }
    dates = [r["date"].isoformat() for r in srows]
    prices = [float(r["adj_close"]) for r in srows]
    end_dates, rets = _returns_with_end_dates(srows)
    _, excluded_dates = _filter_demerger_returns(ticker, end_dates, rets, events)
    excluded = [d.isoformat() for d in excluded_dates]
    note = _exclusion_note(excluded_dates, end_dates, TRAILING_RETURN_WINDOW)

    try:
        sigma = annualized_sigma_from_adj_closes(prices, dates=dates, excluded_return_end_dates=excluded)
    except ValueError as exc:
        return {
            "var_95_20d_pct": None,
            "cvar_95_20d_pct": None,
            "var_95_20d": None,
            "cvar_95_20d": None,
            "reason": str(exc),
            "note": note,
        }

    s0 = float(prices[-1])
    try:
        engine = run_engine(
            s0=s0,
            mu=SCREENER_MU,
            sigma=sigma,
            days=SCREENER_DAYS,
            sims=SCREENER_SIMS,
            seed=SCREENER_SEED,
        )
    except Exception as exc:  # noqa: BLE001
        return {
            "var_95_20d_pct": None,
            "cvar_95_20d_pct": None,
            "var_95_20d": None,
            "cvar_95_20d": None,
            "reason": f"simulation unavailable: {exc}",
            "note": note,
        }
    summary = engine["summary"]
    return {
        "var_95_20d_pct": float(summary["var_95_pct_of_s0"]),
        "cvar_95_20d_pct": float(summary["cvar_95_pct_of_s0"]),
        "var_95_20d": float(summary["var_95"]),
        "cvar_95_20d": float(summary["cvar_95"]),
        "reason": None,
        "note": note,
        "sigma_annual": float(sigma),
        "s0": s0,
    }
