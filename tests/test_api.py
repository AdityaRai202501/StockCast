from __future__ import annotations

import json
import math
import subprocess
from datetime import date, datetime, timezone

import numpy as np
import pytest
import warnings
from fastapi.testclient import TestClient
# silence upstream starlette TestClient httpx2 deprecation in this test env
warnings.filterwarnings("ignore", message="Using `httpx` with `starlette.testclient` is deprecated")

from backend.api.app import app, GARCH_NEAR_GBM_PERSISTENCE_THRESHOLD
from backend.api.db import DatabaseUnavailableError, PriceEventsNotReadyError
from backend.api.forecast import (
    TRADING_DAYS_PER_YEAR,
    annualized_sigma_from_adj_closes,
    garch_params_from_adj_closes,
    run_garch_engine,
    run_gbm_engine,
)
from scripts.backtest_gbm import TRADING_DAYS_PER_YEAR as BT_TRADING_DAYS_PER_YEAR
from scripts.build_engine import build_engine, build_garch_engine


def make_symbol() -> dict:
    return {
        "id": 1,
        "ticker": "RELIANCE.NS",
        "exchange": "NSE",
        "market": "IN",
        "currency": "INR",
        "name": "Reliance Industries",
    }


def make_recent_rows(n: int = 253, start: float = 100.0, step: float = 0.002) -> list[dict]:
    # Deterministic ascending price series (no DB needed).
    rows: list[dict] = []
    price = start
    base = date(2025, 1, 1)
    for i in range(n):
        # small deterministic variation
        wiggle = 0.001 * math.sin(i / 7.0)
        price = price * (1.0 + step + wiggle)
        d = date.fromordinal(base.toordinal() + i)
        rows.append({"date": d.isoformat(), "adj_close": price})
    return rows


@pytest.fixture()
def client():
    # Startup builds the engine (real binary) so engine-ready behavior is exercised.
    with TestClient(app) as c:
        yield c


def test_health_ok(client, monkeypatch):
    monkeypatch.setattr("backend.api.app.check_db", lambda: None)
    resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["database"] == {"connected": True}


def test_health_db_down_returns_503(client, monkeypatch):
    def _boom():
        raise DatabaseUnavailableError("Database unavailable; check TimescaleDB/Postgres connection.")

    monkeypatch.setattr("backend.api.app.check_db", _boom)
    resp = client.get("/health")
    assert resp.status_code == 503
    body = resp.json()
    assert body["status"] == "degraded"
    assert body["database"]["connected"] is False
    assert "Database unavailable" in body["detail"]
    assert "password" not in body["detail"].lower()


def test_symbols_db_down_returns_503(client, monkeypatch):
    monkeypatch.setattr(
        "backend.api.app.list_symbols",
        lambda: (_ for _ in ()).throw(DatabaseUnavailableError("Database unavailable; check TimescaleDB/Postgres connection.")),
    )
    resp = client.get("/symbols")
    assert resp.status_code == 503
    assert "Database unavailable" in resp.json()["detail"]

def test_prices_missing_price_events_returns_503(client, monkeypatch):
    monkeypatch.setattr("backend.api.app.get_symbol", lambda ticker: make_symbol())
    def _boom(*args, **kwargs):
        raise PriceEventsNotReadyError(
            "price_events table is missing; run `python -m backend.db.migrate` before using read APIs"
        )
    monkeypatch.setattr("backend.api.app.get_prices", _boom)
    resp = client.get("/prices/RELIANCE.NS")
    assert resp.status_code == 503
    assert "python -m backend.db.migrate" in resp.json()["detail"]


def test_forecast_missing_price_events_returns_503(client, monkeypatch):
    monkeypatch.setattr("backend.api.app.get_symbol", lambda ticker: make_symbol())
    def _boom(*args, **kwargs):
        raise PriceEventsNotReadyError(
            "price_events table is empty; run `python -m backend.db.migrate` to seed required read-path events"
        )
    monkeypatch.setattr("backend.api.app.get_recent_adjusted_close_series", _boom)
    resp = client.get("/forecast/RELIANCE.NS")
    assert resp.status_code == 503
    assert "python -m backend.db.migrate" in resp.json()["detail"]



def test_symbols_include_instrument_type(client, monkeypatch):
    monkeypatch.setattr(
        "backend.api.app.list_symbols",
        lambda: [
            {
                "ticker": "RELIANCE.NS",
                "exchange": "NSE",
                "market": "IN",
                "currency": "INR",
                "name": "Reliance Industries",
                "instrument_type": "stock",
            },
            {
                "ticker": "^NSEI",
                "exchange": "NSE",
                "market": "IN",
                "currency": "INR",
                "name": "Nifty 50 Index",
                "instrument_type": "index",
            },
        ],
    )
    resp = client.get("/symbols")
    assert resp.status_code == 200
    by_ticker = {s["ticker"]: s for s in resp.json()["symbols"]}
    assert by_ticker["RELIANCE.NS"]["instrument_type"] == "stock"
    assert by_ticker["^NSEI"]["instrument_type"] == "index"


def test_forecast_rejects_index_with_clear_error(client, monkeypatch):
    index_symbol = {
        "id": 99,
        "ticker": "^NSEI",
        "exchange": "NSE",
        "market": "IN",
        "currency": "INR",
        "name": "Nifty 50 Index",
        "instrument_type": "index",
    }
    monkeypatch.setattr("backend.api.app.get_symbol", lambda ticker: index_symbol)
    monkeypatch.setattr(
        "backend.api.app.get_recent_adjusted_close_series",
        lambda symbol_id, limit: (_ for _ in ()).throw(AssertionError("should not query prices for an index")),
    )
    resp = client.get("/forecast/%5ENSEI")
    assert resp.status_code == 400
    detail = resp.json()["detail"].lower()
    assert "index" in detail
    assert "stock" in detail


def test_forecast_unknown_ticker_returns_404(client, monkeypatch):
    monkeypatch.setattr("backend.api.app.get_symbol", lambda ticker: None)
    resp = client.get("/forecast/DOESNOTEXIST.NS")
    assert resp.status_code == 404
    assert "not found" in resp.json()["detail"].lower()


def test_prices_unknown_ticker_returns_404_case_normalized(client, monkeypatch):
    captured = {}

    def fake_get_symbol(ticker):
        captured["ticker"] = ticker
        return None

    monkeypatch.setattr("backend.api.app.get_symbol", fake_get_symbol)
    resp = client.get("/prices/reliance.ns")
    assert resp.status_code == 404
    assert captured["ticker"] == "RELIANCE.NS"


def test_input_validation_forecast_limits(client, monkeypatch):
    monkeypatch.setattr("backend.api.app.get_symbol", lambda ticker: make_symbol())
    # days too small
    r = client.get("/forecast/RELIANCE.NS?days=0")
    assert r.status_code == 422
    # days too large
    r = client.get("/forecast/RELIANCE.NS?days=61")
    assert r.status_code == 422
    # sims too small
    r = client.get("/forecast/RELIANCE.NS?sims=999")
    assert r.status_code == 422
    # sims too large
    r = client.get("/forecast/RELIANCE.NS?sims=50001")
    assert r.status_code == 422
    # mu out of range
    r = client.get("/forecast/RELIANCE.NS?mu=2")
    assert r.status_code == 422
    r = client.get("/forecast/RELIANCE.NS?mu=-1.5")
    assert r.status_code == 422


def test_input_validation_prices_bad_date(client, monkeypatch):
    monkeypatch.setattr("backend.api.app.get_symbol", lambda ticker: make_symbol())
    monkeypatch.setattr("backend.api.app.get_prices", lambda *args, **kwargs: [])
    r = client.get("/prices/RELIANCE.NS?start=2026-99-99")
    assert r.status_code == 400
    assert "Invalid date" in r.json()["detail"]


def test_forecast_matches_engine_for_same_origin_and_seed(client, monkeypatch):
    symbol = make_symbol()
    rows = make_recent_rows(n=253)
    monkeypatch.setattr("backend.api.app.get_symbol", lambda ticker: symbol)
    monkeypatch.setattr("backend.api.app.get_recent_adjusted_close_series", lambda symbol_id, limit: {"prices": rows, "warnings": [], "excluded_return_dates": [], "not_comparable_window": False, "ticker": rows[0].get('ticker','T') if rows else 'T'})

    ticker = "RELIANCE.NS"
    days = 20
    sims = 10000
    mu = 0.0
    seed = 42

    resp = client.get(f"/forecast/{ticker}?days={days}&sims={sims}&mu={mu}&seed={seed}")
    assert resp.status_code == 200
    body = resp.json()

    adj_closes = [r["adj_close"] for r in rows]
    s0 = adj_closes[-1]
    # same formula as scripts/backtest_gbm.py
    returns = np.diff(np.log(np.array(adj_closes, dtype=float)))
    trailing_returns = returns[-252:]
    sigma_annual = float(np.std(trailing_returns, ddof=1)) * math.sqrt(252.0)

    binary = build_engine()
    cmd = [
        str(binary),
        "--s0",
        format(s0, ".15g"),
        "--mu",
        format(mu, ".15g"),
        "--sigma",
        format(sigma_annual, ".15g"),
        "--days",
        str(days),
        "--sims",
        str(sims),
        "--seed",
        str(seed),
    ]
    cp = subprocess.run(cmd, capture_output=True, text=True, check=True)
    engine = json.loads(cp.stdout)

    assert body["ticker"] == ticker
    assert body["inputs"]["s0"] == pytest.approx(s0)
    assert body["inputs"]["sigma_annual"] == pytest.approx(sigma_annual)
    assert body["inputs"]["mu_annual"] == pytest.approx(mu)
    assert body["inputs"]["days"] == days
    assert body["inputs"]["sims"] == sims
    assert body["inputs"]["seed"] == seed
    assert body["inputs"]["last_data_date"] == rows[-1]["date"]
    assert body["inputs"]["trailing_window_trading_days"] == 252
    assert body["inputs"]["data_age_days"] == max(
        0, (datetime.now(timezone.utc).date() - date.fromisoformat(rows[-1]["date"])).days
    )

    # Engine-derived outputs must match exactly for same origin/seed/inputs.
    assert body["forecast"] == engine["forecast"]
    assert body["summary"] == engine["summary"]
    assert "last available" in body["assumptions"]["note"].lower()
    assert "not a maximum possible loss" in body["assumptions"]["note"].lower()
    assert_tail_risk_fields(body)
    assert "buy" not in json.dumps(body).lower()
    assert "sell" not in json.dumps(body).lower()


def assert_tail_risk_fields(body: dict) -> None:
    summary = body["summary"]
    s0 = body["inputs"]["s0"]
    assert summary["var_95"] == pytest.approx(s0 - summary["p05"])
    assert summary["var_95_pct_of_s0"] == pytest.approx(
        100.0 * summary["var_95"] / s0
    )
    assert summary["cvar_95_pct_of_s0"] == pytest.approx(
        100.0 * summary["cvar_95"] / s0
    )
    assert summary["cvar_95"] >= summary["var_95"]
    assert summary["var_95"] > 0
    assert summary["cvar_95"] > 0


def test_forecast_garch_matches_engine_for_same_origin_and_seed(client, monkeypatch):
    symbol = make_symbol()
    rows = make_recent_rows(n=253)
    monkeypatch.setattr("backend.api.app.get_symbol", lambda ticker: symbol)
    monkeypatch.setattr("backend.api.app.get_recent_adjusted_close_series", lambda symbol_id, limit: {"prices": rows, "warnings": [], "excluded_return_dates": [], "not_comparable_window": False, "ticker": rows[0].get('ticker','T') if rows else 'T'})

    ticker = "RELIANCE.NS"
    days = 20
    sims = 10000
    mu = 0.0
    seed = 42

    resp = client.get(
        f"/forecast/{ticker}?days={days}&sims={sims}&mu={mu}&seed={seed}&model=garch"
    )
    assert resp.status_code == 200
    body = resp.json()

    adj_closes = [r["adj_close"] for r in rows]
    s0 = adj_closes[-1]
    garch = garch_params_from_adj_closes(adj_closes, mu=mu)
    binary = build_garch_engine()
    cmd = [
        str(binary),
        "--s0", format(s0, ".15g"),
        "--mu", format(mu, ".15g"),
        "--omega", format(garch["omega"], ".15g"),
        "--alpha", format(garch["alpha"], ".15g"),
        "--beta", format(garch["beta"], ".15g"),
        "--v0", format(garch["v0"], ".15g"),
        "--days", str(days),
        "--sims", str(sims),
        "--seed", str(seed),
    ]
    cp = subprocess.run(cmd, capture_output=True, text=True, check=True)
    engine = json.loads(cp.stdout)

    assert body["ticker"] == ticker
    assert body["model"] == "garch"
    assert body["inputs"]["model"] == "garch"
    assert body["inputs"]["garch_method"] == "variance_target_qmle"
    assert body["inputs"]["omega"] == pytest.approx(garch["omega"])
    assert body["inputs"]["alpha"] == pytest.approx(garch["alpha"])
    assert body["inputs"]["beta"] == pytest.approx(garch["beta"])
    assert body["inputs"]["v0"] == pytest.approx(garch["v0"])
    assert body["inputs"]["last_data_date"] == rows[-1]["date"]

    assert body["forecast"] == engine["forecast"]
    assert body["summary"] == engine["summary"]
    note = body["assumptions"]["note"].lower()
    assert "garch(1,1)" in note
    assert "not a maximum possible loss" in note
    assert_tail_risk_fields(body)
    assert "buy" not in json.dumps(body).lower()
    assert "sell" not in json.dumps(body).lower()


def test_forecast_garch_near_gbm_note_threshold(client, monkeypatch):
    symbol = make_symbol()
    rows = make_recent_rows(n=253)
    monkeypatch.setattr("backend.api.app.get_symbol", lambda ticker: symbol)
    monkeypatch.setattr("backend.api.app.get_recent_adjusted_close_series", lambda symbol_id, limit: {"prices": rows, "warnings": [], "excluded_return_dates": [], "not_comparable_window": False, "ticker": rows[0].get('ticker','T') if rows else 'T'})
    assert GARCH_NEAR_GBM_PERSISTENCE_THRESHOLD == 0.01

    fitted = {}

    def fake_garch_params(adj_closes, mu=0.0, dates=None, excluded_return_end_dates=None):
        return fitted

    monkeypatch.setattr("backend.api.app.garch_params_from_adj_closes", fake_garch_params)
    query = "days=5&sims=1000&mu=0&seed=42"

    for persistence, should_show_note in (
        (GARCH_NEAR_GBM_PERSISTENCE_THRESHOLD - 0.0001, True),
        (GARCH_NEAR_GBM_PERSISTENCE_THRESHOLD, False),
        (GARCH_NEAR_GBM_PERSISTENCE_THRESHOLD + 0.0001, False),
    ):
        v0 = 0.0001
        fitted = {
            "omega": v0 * (1.0 - persistence),
            "alpha": 0.75 * persistence,
            "beta": 0.25 * persistence,
            "v0": v0,
            "persistence": persistence,
            "unconditional_variance_daily": v0,
            "sigma_annual_from_v0": math.sqrt(TRADING_DAYS_PER_YEAR * v0),
            "method": "variance_target_qmle",
        }
        resp = client.get(f"/forecast/RELIANCE.NS?{query}&model=garch")
        assert resp.status_code == 200
        note = resp.json()["assumptions"]["garch_near_gbm_note"]
        if should_show_note:
            assert note is not None
            assert "nearly the same as GBM for this window" in note
            assert "0.01" in note
        else:
            assert note is None

    gbm_resp = client.get(f"/forecast/RELIANCE.NS?{query}&model=gbm")
    assert gbm_resp.status_code == 200
    assert gbm_resp.json()["assumptions"]["garch_near_gbm_note"] is None


def test_forecast_model_routing_and_parameters_do_not_mix_gbm_and_garch(client, monkeypatch):
    symbol = make_symbol()
    rows = make_recent_rows(n=253)
    monkeypatch.setattr("backend.api.app.get_symbol", lambda ticker: symbol)
    monkeypatch.setattr("backend.api.app.get_recent_adjusted_close_series", lambda symbol_id, limit: {"prices": rows, "warnings": [], "excluded_return_dates": [], "not_comparable_window": False, "ticker": rows[0].get('ticker','T') if rows else 'T'})

    calls = {"gbm": [], "garch": []}
    engine_outputs = {}

    def spy_gbm(**kwargs):
        calls["gbm"].append(kwargs)
        engine_outputs["gbm"] = run_gbm_engine(**kwargs)
        return engine_outputs["gbm"]

    def spy_garch(**kwargs):
        calls["garch"].append(kwargs)
        engine_outputs["garch"] = run_garch_engine(**kwargs)
        return engine_outputs["garch"]

    monkeypatch.setattr("backend.api.app.run_gbm_engine", spy_gbm)
    monkeypatch.setattr("backend.api.app.run_garch_engine", spy_garch)

    query = "days=20&sims=10000&mu=0&seed=42"

    gbm_resp = client.get(f"/forecast/RELIANCE.NS?{query}&model=gbm")
    assert gbm_resp.status_code == 200
    gbm_body = gbm_resp.json()
    assert len(calls["gbm"]) == 1
    assert calls["garch"] == []
    assert "sigma" in calls["gbm"][0]
    assert "omega" not in calls["gbm"][0]

    garch_resp = client.get(f"/forecast/RELIANCE.NS?{query}&model=garch")
    assert garch_resp.status_code == 200
    garch_body = garch_resp.json()
    assert len(calls["gbm"]) == 1
    assert len(calls["garch"]) == 1
    garch_call = calls["garch"][0]
    for key in ("omega", "alpha", "beta", "v0"):
        assert key in garch_call
    assert "sigma" not in garch_call

    assert gbm_body["model"] == gbm_body["inputs"]["model"] == "gbm"
    assert garch_body["model"] == garch_body["inputs"]["model"] == "garch"
    for key in ("omega", "alpha", "beta", "v0", "garch_method"):
        assert gbm_body["inputs"][key] is None
    assert "GBM model" in gbm_body["assumptions"]["note"]
    assert "GARCH(1,1) model" in garch_body["assumptions"]["note"]

    params = garch_params_from_adj_closes([r["adj_close"] for r in rows], mu=0.0)
    for key in ("omega", "alpha", "beta", "v0"):
        assert garch_body["inputs"][key] == pytest.approx(params[key])
        assert garch_call[key] == pytest.approx(params[key])
    assert garch_body["inputs"]["garch_method"] == "variance_target_qmle"
    assert garch_body["inputs"]["sigma_annual"] == pytest.approx(
        math.sqrt(TRADING_DAYS_PER_YEAR * params["v0"])
    )

    assert gbm_body["forecast"] == engine_outputs["gbm"]["forecast"]
    assert gbm_body["summary"] == engine_outputs["gbm"]["summary"]
    assert garch_body["forecast"] == engine_outputs["garch"]["forecast"]
    assert garch_body["summary"] == engine_outputs["garch"]["summary"]
    # This synthetic series has distinct GBM and GARCH outputs, so swapping
    # either engine or the model-specific inputs cannot pass this test.
    assert gbm_body["forecast"] != garch_body["forecast"]
    assert gbm_body["summary"] != garch_body["summary"]
    assert gbm_body["summary"]["p05"] != garch_body["summary"]["p05"]
    assert gbm_body["inputs"]["sigma_annual"] != pytest.approx(
        garch_body["inputs"]["sigma_annual"]
    )


def test_sigma_matches_backtest_formula_and_hand_computed_vector():
    # The backtest computes sigma inline (no importable function), so compare
    # the API helper to the same formula using the backtest's trading-days constant.
    assert BT_TRADING_DAYS_PER_YEAR == TRADING_DAYS_PER_YEAR == 252.0

    # Hand-computed vector: 253 prices => 252 returns of constant 0.01.
    # log-return each day = ln(1.01), sample stdev(ddof=1)=0, wait no: constant returns => std 0.
    # Use a vector with known returns instead.
    # Build prices from known log returns: [0.01, -0.01, 0.02, 0.0, ...] repeated.
    known_returns = np.array([0.01, -0.01, 0.02, 0.0, 0.015, -0.005, 0.005, -0.02] * 31 + [0.01, -0.01, 0.02, 0.0], dtype=float)
    assert len(known_returns) == 252
    prices = [100.0]
    for r in known_returns:
        prices.append(prices[-1] * math.exp(r))
    assert len(prices) == 253

    api_sigma = annualized_sigma_from_adj_closes(prices)

    # Manual/reference calculation (same formula as backtest_gbm.py lines 224-226)
    log_returns = np.diff(np.log(np.array(prices, dtype=float)))
    trailing = log_returns[-252:]
    expected_sigma_daily = float(np.std(trailing, ddof=1))
    expected_sigma_annual = expected_sigma_daily * math.sqrt(BT_TRADING_DAYS_PER_YEAR)

    # Hand-computed check on the vector itself: mean is 0.00375? compute directly.
    mean_r = float(np.mean(known_returns))
    var_manual = sum((float(x) - mean_r) ** 2 for x in known_returns) / (len(known_returns) - 1)
    std_manual = math.sqrt(var_manual)
    sigma_manual = std_manual * math.sqrt(252.0)

    assert api_sigma == pytest.approx(expected_sigma_annual)
    assert api_sigma == pytest.approx(sigma_manual)
    assert api_sigma > 0


def test_forecast_insufficient_history_returns_400(client, monkeypatch):
    symbol = make_symbol()
    rows = make_recent_rows(n=100)
    monkeypatch.setattr("backend.api.app.get_symbol", lambda ticker: symbol)
    monkeypatch.setattr("backend.api.app.get_recent_adjusted_close_series", lambda symbol_id, limit: {"prices": rows, "warnings": [], "excluded_return_dates": [], "not_comparable_window": False, "ticker": rows[0].get('ticker','T') if rows else 'T'})

    resp = client.get("/forecast/RELIANCE.NS")
    assert resp.status_code == 400
    assert "253" in resp.json()["detail"]


def test_forecast_ticker_case_normalized(client, monkeypatch):
    symbol = make_symbol()
    rows = make_recent_rows(n=253)
    seen = {}

    def fake_get_symbol(ticker):
        seen["ticker"] = ticker
        return symbol

    monkeypatch.setattr("backend.api.app.get_symbol", fake_get_symbol)
    monkeypatch.setattr("backend.api.app.get_recent_adjusted_close_series", lambda symbol_id, limit: {"prices": rows, "warnings": [], "excluded_return_dates": [], "not_comparable_window": False, "ticker": rows[0].get('ticker','T') if rows else 'T'})
    resp = client.get("/forecast/reliance.ns?days=5&sims=1000&mu=0&seed=1")
    assert resp.status_code == 200
    assert seen["ticker"] == "RELIANCE.NS"
    assert resp.json()["ticker"] == "RELIANCE.NS"


def test_live_db_symbols_and_prices_smoke():
    """Live DB integration test; skips when DB is down."""
    try:
        from backend.api.db import check_db as real_check_db, list_symbols as real_list_symbols
        real_check_db()
        syms = real_list_symbols()
    except Exception:
        pytest.skip("Database unavailable")

    if not syms:
        pytest.skip("Database has no symbols")

    with TestClient(app) as client:
        resp = client.get("/symbols")
        assert resp.status_code == 200
        body = resp.json()
        assert isinstance(body["symbols"], list)
        assert len(body["symbols"]) >= 1
        first = body["symbols"][0]["ticker"]
        prices = client.get(f"/prices/{first}?start=2024-01-01&end=2024-01-31")
        if prices.status_code == 503 and "python -m backend.db.migrate" in prices.json().get("detail", ""):
            pytest.skip("price_events table missing/empty; run python -m backend.db.migrate")
        assert prices.status_code == 200
        pbody = prices.json()
        assert pbody["ticker"] == first
        assert "prices" in pbody
