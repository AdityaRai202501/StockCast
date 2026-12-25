from __future__ import annotations

from datetime import date

import numpy as np

from backend.api.forecast import annualized_sigma_from_adj_closes
from backend.api.price_events import PriceEvent, apply_price_events


def make_rows(start_date: str, prices: list[float]) -> list[dict]:
    d0 = date.fromisoformat(start_date)
    return [
        {"date": date.fromordinal(d0.toordinal() + i).isoformat(), "adj_close": p, "close": p}
        for i, p in enumerate(prices)
    ]


def test_skip_row_event_removes_holiday_row():
    rows = make_rows("2026-01-14", [100.0, 101.0, 102.0])
    events = [PriceEvent("RELIANCE.NS", date(2026, 1, 15), "holiday_non_trading", None, "skip_row", "https://nse", "note")]
    out = apply_price_events("RELIANCE.NS", rows, events)
    assert [r["date"] for r in out["prices"]] == ["2026-01-14", "2026-01-16"]
    # The bad row is removed entirely; the adjacent return remains but now spans the holiday gap.
    assert out["excluded_return_dates"] == []
    assert any("2026-01-15" in w for w in out["warnings"])


def test_scale_before_date_divides_pre_event_prices():
    rows = [
        {"date": "2025-12-31", "adj_close": 4279.0, "close": 4279.0},
        {"date": "2026-01-01", "adj_close": 2864.933349609375, "close": 2864.933349609375},
        {"date": "2026-01-02", "adj_close": 2939.7333984375, "close": 2939.7333984375},
    ]
    events = [PriceEvent("TRENT.NS", date(2026, 1, 1), "bonus_adjustment_timing", 1.5, "scale_before_date", "https://nse", "fix")]
    out = apply_price_events("TRENT.NS", rows, events)
    prices = out["prices"]
    assert prices[0]["adj_close"] == 4279.0 / 1.5
    assert prices[1]["adj_close"] == 2864.933349609375
    # continuity: no huge jump after scaling
    ratio = prices[1]["adj_close"] / prices[0]["adj_close"]
    assert 0.95 < ratio < 1.05


def test_demerger_excludes_single_return_only_for_crossing_window():
    rows = make_rows("2025-12-01", [100 + i for i in range(40)])
    # set explicit event date in window
    event_day = rows[5]["date"]
    events = [PriceEvent("ITC.NS", date.fromisoformat(event_day), "demerger", None, "not_comparable", "https://nse", "demerger")]
    out = apply_price_events("ITC.NS", rows, events)
    assert out["excluded_return_dates"] == [event_day]
    assert out["not_comparable_window"] is True

    # event outside window should not mark comparability
    outside = [PriceEvent("ITC.NS", date(2020, 1, 1), "demerger", None, "not_comparable", "https://nse", "old")]
    out2 = apply_price_events("ITC.NS", rows, outside)
    assert out2["excluded_return_dates"] == []
    assert out2["not_comparable_window"] is False


def test_sigma_excludes_demerger_return_but_keeps_window_size():
    # 260 prices => 259 returns
    base = 100.0
    prices = [base]
    for i in range(259):
        # normal small move
        prices.append(prices[-1] * (1.001 if i % 2 == 0 else 0.999))
    rows = make_rows("2024-01-01", prices)
    dates = [r["date"] for r in rows]
    # inject a huge one-day jump at a known date to simulate demerger distortion
    jump_idx = 200
    prices2 = prices.copy()
    prices2[jump_idx] = prices2[jump_idx - 1] * 0.6
    for i in range(jump_idx, len(prices2)):
        if i == jump_idx:
            continue
        # keep later path roughly similar scale
        prices2[i] = prices2[i-1] * (1.001 if i % 2 == 0 else 0.999)
    bad_sigma = annualized_sigma_from_adj_closes(prices2)
    good_sigma = annualized_sigma_from_adj_closes(prices2, dates=dates, excluded_return_end_dates=[dates[jump_idx]])
    assert good_sigma < bad_sigma

def test_forecast_real_read_path_with_holiday_and_demerger(monkeypatch):
    """Regression: real DB read path must survive skipped-row + excluded return in window."""
    from datetime import date as _date
    import math
    import numpy as np
    from fastapi.testclient import TestClient
    from backend.api.app import app
    import backend.api.db as dbmod

    symbol = {"id": 1, "ticker": "TEST.NS", "exchange": "NSE", "market": "IN", "currency": "INR", "name": "Test", "instrument_type": "stock"}

    # 280 business-like rows => enough buffer; one holiday row will be skipped and one demerger return excluded.
    base = _date(2025, 1, 1)
    rows = []
    price = 100.0
    for i in range(280):
        d = _date.fromordinal(base.toordinal() + i).isoformat()
        wiggle = 0.001 * math.sin(i / 7.0)
        price = price * (1.0 + 0.0005 + wiggle)
        rows.append((symbol["ticker"], d, price))  # ticker,date,adj_close

    holiday = rows[-30][1]   # inside last 253 window; will be skipped
    demerger = rows[-10][1]  # inside last 253 window; return ending here excluded

    class FakeCursor:
        def __init__(self):
            self._result = []
        def execute(self, query, params=None):
            q = " ".join(query.split())
            if "to_regclass('public.price_events')" in q:
                self._result = [("price_events",)]
            elif "FROM price_events" in q:
                self._result = [
                    ("*", holiday, "holiday_non_trading", None, "skip_row", "https://nse", "holiday"),
                    ("TEST.NS", demerger, "demerger", None, "not_comparable", "https://nse", "demerger"),
                ]
            elif "FROM (" in q and "daily_prices" in q and "JOIN symbols" in q:
                # recent adjusted close series query
                limit = params[1]
                selected = rows[-limit:]
                self._result = [(symbol["ticker"], d, p) for _, d, p in selected]
            elif "SELECT ticker FROM symbols WHERE id" in q:
                self._result = [(symbol["ticker"],)]
            elif "SELECT id, ticker, exchange, market, currency, name, instrument_type" in q:
                self._result = [(1, symbol["ticker"], symbol["exchange"], symbol["market"], symbol["currency"], symbol["name"], symbol["instrument_type"])]
            else:
                raise AssertionError(f"Unexpected query: {q} params={params}")
        def fetchall(self):
            return self._result
        def fetchone(self):
            return self._result[0] if self._result else None
        def __enter__(self): return self
        def __exit__(self, *a): return False

    class FakeConn:
        def cursor(self): return FakeCursor()
        def __enter__(self): return self
        def __exit__(self, *a): return False

    monkeypatch.setattr(dbmod, "connect", lambda: FakeConn())
    monkeypatch.setattr("backend.api.app.get_symbol", lambda ticker: symbol)

    with TestClient(app) as client:
        for model in ("gbm", "garch"):
            resp = client.get(f"/forecast/TEST.NS?days=5&sims=1000&mu=0&seed=7&model={model}")
            assert resp.status_code == 200, (model, resp.text)
            body = resp.json()
            assert body["model"] == model
            assert body["inputs"]["trailing_window_trading_days"] == 252
            warnings = (body.get("assumptions") or {}).get("warnings") or []
            assert any(holiday in w or "holiday" in w.lower() for w in warnings)
            assert any(demerger in w or "demerger" in w.lower() for w in warnings)
            excluded = (body.get("assumptions") or {}).get("excluded_return_dates") or []
            assert demerger in excluded
