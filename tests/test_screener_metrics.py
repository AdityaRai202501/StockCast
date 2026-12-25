from __future__ import annotations

import math
from datetime import date

import pytest

from backend.metrics.screener import (
    compute_beta,
    compute_calendar_return,
    compute_max_drawdown_1y,
    compute_var_cvar_gbm,
    compute_volatility,
)


def rows(prices: list[float], start: str = "2025-01-01") -> list[dict]:
    d0 = date.fromisoformat(start)
    return [
        {"date": date.fromordinal(d0.toordinal() + i).isoformat(), "adj_close": p}
        for i, p in enumerate(prices)
    ]


def rows_dates(prices: list[float], dates: list[str]) -> list[dict]:
    return [{"date": d, "adj_close": p} for p, d in zip(prices, dates)]


class Ev:
    def __init__(self, ticker, event_date, type_="demerger", action="not_comparable"):
        self.ticker = ticker
        self.event_date = event_date
        self.type = type_
        self.action = action


def test_calendar_return_hand_checked():
    # as_of 2025-06-16 -> 1m target 2025-05-16; choose first row >= target.
    data = rows_dates([100.0, 110.0, 121.0], ["2025-05-16", "2025-06-02", "2025-06-16"])
    r = compute_calendar_return("TEST.NS", data, [], "1m")
    assert r["value"] == pytest.approx(21.0)
    assert r["start_date"] == "2025-05-16"
    assert r["reason"] is None
    # target date 2025-05-17, next trading day 2025-05-19 (2 days) -> within 7
    data2 = rows_dates([100.0, 120.0], ["2025-05-19", "2025-06-16"])
    r2 = compute_calendar_return("TEST.NS", data2, [], "1m")
    assert r2["value"] == pytest.approx(20.0)
    assert r2["start_date"] == "2025-05-19"
    # > 7 days gap -> not available
    data3 = rows_dates([100.0, 120.0], ["2025-05-01", "2025-06-16"])
    r3 = compute_calendar_return("TEST.NS", data3, [], "1m")
    assert r3["value"] is None
    assert "within 7 days" in r3["reason"]


def test_max_drawdown_1y_hand_checked():
    # 1y window 2024-06-16..2025-06-16 (start first row >= 2024-06-16)
    # prices: 100 -> 150 (peak) -> 90 (trough 40% dd) -> 120
    data = rows_dates(
        [100.0, 150.0, 90.0, 120.0],
        ["2024-06-16", "2024-09-01", "2025-01-01", "2025-06-16"],
    )
    r = compute_max_drawdown_1y("TEST.NS", data, [])
    assert r["value"] == pytest.approx(-40.0)
    assert r["start_date"] == "2024-06-16"
    assert r["reason"] is None


def test_beta_hand_checked():
    # stock = 2*index in log returns => beta = 2
    # index prices: 100, 110, 99, 108.9; stock prices chosen as (index)^2 roughly
    idx = [100.0, 110.0, 99.0, 110.0]
    stk = [100.0, 121.0, 98.01, 121.0]
    dates = ["2024-01-01", "2024-01-02", "2024-01-03", "2024-01-04"]
    r = compute_beta("TEST.NS", rows_dates(stk, dates), rows_dates(idx, dates), [])
    assert r["value"] is None  # insufficient 252 returns


def test_beta_hand_checked_exact_252_returns():
    # construct 253 aligned dates, index returns deterministic alternating, stock = 1.5*index
    dates = [date.fromordinal(date(2024, 1, 1).toordinal() + i).isoformat() for i in range(253)]
    idx_rets = [0.01 if i % 2 == 0 else -0.005 for i in range(252)]
    stk_rets = [1.5 * r for r in idx_rets]
    idx_prices = [100.0]
    stk_prices = [100.0]
    for ir, sr in zip(idx_rets, stk_rets):
        idx_prices.append(idx_prices[-1] * math.exp(ir))
        stk_prices.append(stk_prices[-1] * math.exp(sr))
    r = compute_beta("TEST.NS", rows_dates(stk_prices, dates), rows_dates(idx_prices, dates), [])
    assert r["value"] == pytest.approx(1.5, rel=1e-9)
    assert r["reason"] is None


def test_beta_uses_only_common_dates():
    dates = [date.fromordinal(date(2024, 1, 1).toordinal() + i).isoformat() for i in range(253)]
    idx_rets = [0.01 if i % 2 == 0 else -0.005 for i in range(252)]
    stk_rets = [2.0 * r for r in idx_rets]
    idx_p = [100.0]
    stk_p = [100.0]
    for ir, sr in zip(idx_rets, stk_rets):
        idx_p.append(idx_p[-1] * math.exp(ir))
        stk_p.append(stk_p[-1] * math.exp(sr))
    # stock missing 5 dates
    stk_rows = rows_dates(stk_p, dates)[5:]
    r = compute_beta("TEST.NS", stk_rows, rows_dates(idx_p, dates), [])
    assert r["value"] is None  # only 247 aligned returns

    # index has extra dates, still 252 common returns
    extra_dates = ["2023-12-27", "2023-12-28", "2023-12-29", "2023-12-30", "2023-12-31"]
    idx_extra = rows_dates([100.0] * 5, extra_dates) + rows_dates(idx_p, dates)
    r2 = compute_beta("TEST.NS", rows_dates(stk_p, dates), idx_extra, [])
    assert r2["value"] == pytest.approx(2.0, rel=1e-9)


def test_short_history_not_available_reason():
    short = rows([100.0, 101.0, 102.0], "2025-01-01")
    r1m = compute_calendar_return("TEST.NS", short, [], "1m")
    assert r1m["value"] is None
    assert r1m["reason"] is not None
    vol = compute_volatility("TEST.NS", short, [])
    assert vol["value"] is None
    assert "need 252" in vol["reason"]


def test_demerger_makes_return_and_drawdown_unavailable_but_volatility_excludes_return():
    # 700 calendar days from 2024-01-01 => as_of 2025-12-01; 1y target 2024-12-01.
    dates = [date.fromordinal(date(2024, 1, 1).toordinal() + i).isoformat() for i in range(700)]
    idx_rets = [0.001 if i % 2 == 0 else -0.0005 for i in range(699)]
    prices = [100.0]
    for r in idx_rets:
        prices.append(prices[-1] * math.exp(r))
    dem_date = dates[650]  # inside both the 1y window and the trailing 252 returns
    events = [Ev("TEST.NS", date.fromisoformat(dem_date))]
    data = rows_dates(prices, dates)
    r1y = compute_calendar_return("TEST.NS", data, events, "1y")
    assert r1y["value"] is None
    assert "demerger" in r1y["reason"]
    dd = compute_max_drawdown_1y("TEST.NS", data, events)
    assert dd["value"] is None
    assert "demerger" in dd["reason"]
    vol = compute_volatility("TEST.NS", data, events)
    assert vol["value"] is not None
    assert vol["note"] and dem_date in vol["note"]


def test_var_cvar_matches_forecast_engine_inputs_for_same_stock():
    # Use deterministic series and real GBM engine, assert same summary as /forecast path inputs.
    from backend.api.forecast import annualized_sigma_from_adj_closes, run_gbm_engine

    dates = [date.fromordinal(date(2024, 1, 1).toordinal() + i).isoformat() for i in range(253)]
    rets = [0.002 if i % 2 == 0 else -0.001 for i in range(252)]
    prices = [100.0]
    for r in rets:
        prices.append(prices[-1] * math.exp(r))
    data = rows_dates(prices, dates)
    events = []
    out = compute_var_cvar_gbm("TEST.NS", data, events, run_engine=run_gbm_engine)
    sigma = annualized_sigma_from_adj_closes(prices)
    expected = run_gbm_engine(s0=prices[-1], mu=0.0, sigma=sigma, days=20, sims=10000, seed=42)["summary"]
    assert out["reason"] is None
    assert out["var_95_20d"] == pytest.approx(expected["var_95"], abs=1e-6)
    assert out["cvar_95_20d"] == pytest.approx(expected["cvar_95"], abs=1e-6)
    assert out["var_95_20d_pct"] == pytest.approx(expected["var_95_pct_of_s0"], abs=1e-6)
    assert out["cvar_95_20d_pct"] == pytest.approx(expected["cvar_95_pct_of_s0"], abs=1e-6)


def test_screener_endpoint_returns_metrics_with_as_of_and_reasons(monkeypatch):
    import warnings
    from fastapi.testclient import TestClient
    from backend.api.app import app

    warnings.filterwarnings("ignore", message="Using `httpx` with `starlette.testclient` is deprecated")
    sample = [{
        "ticker": "TEST.NS",
        "exchange": "NSE",
        "currency": "INR",
        "as_of_date": "2026-11-30",
        "computed_at": "2026-11-30T10:00:00+00:00",
        "return_1m": {"value": 5.0, "start_date": "2026-10-30", "reason": None},
        "return_1y": {"value": None, "start_date": None, "reason": "window crosses demerger on 2025-12-05 (demerger); not comparable"},
        "return_5y": {"value": 125.0, "start_date": "2021-11-30", "reason": None},
        "volatility_ann": {"value": 30.0, "reason": None, "note": None},
        "max_drawdown_1y": {"value": -20.0, "start_date": "2025-11-28", "reason": None},
        "beta_nifty50": {"value": 1.1, "reason": None, "note": None},
        "var_cvar_95_20d_gbm": {
            "var_pct": 12.0, "cvar_pct": 15.0, "var": 120.0, "cvar": 150.0,
            "reason": None, "note": None, "model": "gbm", "days": 20,
            "sims": 10000, "seed": 42, "mu": 0.0,
        },
    }]
    monkeypatch.setattr("backend.api.app.get_screener_metrics", lambda: sample)
    with TestClient(app) as client:
        resp = client.get("/screener")
        assert resp.status_code == 200
        body = resp.json()
        assert len(body["metrics"]) == 1
        m = body["metrics"][0]
        assert m["as_of_date"] == "2026-11-30"
        assert m["return_1m"]["value"] == pytest.approx(5.0)
        assert m["return_1m"]["start_date"] == "2026-10-30"
        assert m["return_1y"]["value"] is None
        assert "demerger" in m["return_1y"]["reason"]
        assert m["var_cvar_95_20d_gbm"]["sims"] == 10000
        assert m["var_cvar_95_20d_gbm"]["seed"] == 42


def test_screener_endpoint_unavailable_returns_503(monkeypatch):
    import warnings
    from fastapi.testclient import TestClient
    from backend.api.app import app
    from backend.api.db import DatabaseUnavailableError, PriceEventsNotReadyError

    warnings.filterwarnings("ignore", message="Using `httpx` with `starlette.testclient` is deprecated")
    for exc in (
        DatabaseUnavailableError("screener_metrics table is missing; run `python -m backend.db.migrate` and compute metrics"),
        PriceEventsNotReadyError("price_events table is missing; run `python -m backend.db.migrate` before using read APIs"),
    ):
        monkeypatch.setattr("backend.api.app.get_screener_metrics", lambda e=exc: (_ for _ in ()).throw(e))
        with TestClient(app) as client:
            resp = client.get("/screener")
            assert resp.status_code == 503
            assert "python -m backend.db.migrate" in resp.json()["detail"]


def test_screener_var_cvar_matches_forecast_for_live_db():
    """All stocks: stored screener VaR/CVaR must equal /forecast (20d, 10000 sims, seed 42)."""
    import warnings
    from fastapi.testclient import TestClient
    from backend.api.app import app

    warnings.filterwarnings("ignore", message="Using `httpx` with `starlette.testclient` is deprecated")
    try:
        from backend.api.db import get_screener_metrics
        metrics = get_screener_metrics()
    except Exception:
        pytest.skip("Live DB or screener_metrics unavailable")
    if not metrics:
        pytest.skip("screener_metrics is empty; run python -m scripts.compute_screener_metrics")

    with TestClient(app) as client:
        for m in metrics:
            ticker = m["ticker"]
            resp = client.get(f"/forecast/{ticker}?model=gbm&days=20&sims=10000&mu=0&seed=42")
            assert resp.status_code == 200, (ticker, resp.text)
            summary = resp.json()["summary"]
            vc = m["var_cvar_95_20d_gbm"]
            assert vc["model"] == "gbm" and vc["days"] == 20 and vc["sims"] == 10000 and vc["seed"] == 42
            if vc["var_pct"] is None:
                assert vc["reason"]
                continue
            assert vc["var_pct"] == pytest.approx(summary["var_95_pct_of_s0"], abs=1e-9), ticker
            assert vc["cvar_pct"] == pytest.approx(summary["cvar_95_pct_of_s0"], abs=1e-9), ticker
            assert vc["var"] == pytest.approx(summary["var_95"], abs=1e-9), ticker
            assert vc["cvar"] == pytest.approx(summary["cvar_95"], abs=1e-9), ticker
