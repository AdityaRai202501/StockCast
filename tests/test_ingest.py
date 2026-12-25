from __future__ import annotations

import json
import sys

import pandas as pd

from backend.data.fetch_data import fetch_history
from scripts import ingest_nse


class FakePriceSource:
    name = "fake"

    def fetch_close_prices(self, symbol: str, start_date: str, end_date: str) -> pd.DataFrame:
        index = pd.to_datetime(["2026-01-02", "2026-01-05", "2026-01-06"])
        return pd.DataFrame(
            {"Close": [100.0, 102.0, 101.0], "Adj Close": [99.0, 101.0, 100.0]},
            index=index,
        )


def test_fetch_history_creates_missing_parent_directories(tmp_path):
    output = tmp_path / "missing" / "nested" / "TEST_NS_2026-01-01_2026-01-06.csv"
    assert not output.parent.exists()

    result = fetch_history(
        "TEST.NS",
        "2026-01-01",
        "2026-01-06",
        prices_file=str(output),
        source=FakePriceSource(),
    )

    assert output.is_file()
    assert result["symbol"] == "TEST.NS"
    assert result["stats"]["trading_days"] == 3
    written = pd.read_csv(output)
    assert len(written) == 3
    assert "Adj Close" in written.columns


def test_ingest_nse_returns_nonzero_when_any_symbol_fails(tmp_path, monkeypatch, capsys):
    config = tmp_path / "config.json"
    config.write_text(
        json.dumps(
            {
                "exchange": "NSE",
                "market": "IN",
                "currency": "INR",
                "start_date": "2026-01-01",
                "end_date": "2026-01-05",
                "symbols": ["OK.NS", "BAD.NS"],
            }
        )
    )

    def fake_fetch(symbol, start_date, end_date, prices_file, source):
        if symbol == "BAD.NS":
            raise RuntimeError("provider failed")
        return {
            "symbol": symbol,
            "source": "fake",
            "dates": [],
            "closes": [],
            "adj_closes": [],
            "stats": {"trading_days": 0},
        }

    monkeypatch.setattr(ingest_nse, "fetch_history", fake_fetch)
    monkeypatch.setattr(
        ingest_nse,
        "ingest_fetch_result",
        lambda result, **kwargs: {"symbol": result["symbol"]},
    )
    monkeypatch.setattr(sys, "argv", ["ingest_nse.py", "--config", str(config)])

    assert ingest_nse.main() == 1
    payload = json.loads(capsys.readouterr().out)
    assert payload["succeeded"] == 1
    assert payload["failed"] == 1


def test_ingest_nse_protects_existing_and_assigns_instrument_type(tmp_path, monkeypatch, capsys):
    config = tmp_path / "stage1.json"
    config.write_text(
        json.dumps(
            {
                "exchange": "NSE",
                "market": "IN",
                "currency": "INR",
                "start_date": "2021-12-01",
                "end_date": "2026-11-30",
                "protected_tickers": ["RELIANCE.NS"],
                "skip_existing": True,
                "instruments": [
                    {"ticker": "RELIANCE.NS", "instrument_type": "stock"},
                    {"ticker": "ALREADY.NS", "instrument_type": "stock"},
                    {"ticker": "NEWCO.NS", "name": "New Co", "instrument_type": "stock"},
                    {"ticker": "^NSEI", "name": "Nifty 50 Index", "instrument_type": "index"},
                ],
            }
        )
    )

    monkeypatch.setattr(ingest_nse, "ensure_stage1_schema", lambda: None)
    monkeypatch.setattr(ingest_nse, "existing_tickers", lambda: {"RELIANCE.NS", "ALREADY.NS"})
    fetched = []
    ingested = []

    def fake_fetch(symbol, start_date, end_date, prices_file, source):
        fetched.append((symbol, prices_file))
        return {
            "symbol": symbol,
            "source": "fake",
            "dates": [],
            "closes": [],
            "adj_closes": [],
            "stats": {"trading_days": 0},
        }

    def fake_ingest(result, **kwargs):
        ingested.append((result["symbol"], kwargs["instrument_type"], kwargs["name"]))
        return {"symbol": result["symbol"]}

    monkeypatch.setattr(ingest_nse, "fetch_history", fake_fetch)
    monkeypatch.setattr(ingest_nse, "ingest_fetch_result", fake_ingest)
    monkeypatch.setattr(sys, "argv", ["ingest_nse.py", "--config", str(config)])

    assert ingest_nse.main() == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["skipped_protected"] == ["RELIANCE.NS"]
    assert payload["skipped_existing"] == ["ALREADY.NS"]
    assert [r["symbol"] for r in payload["results"]] == ["NEWCO.NS", "^NSEI"]
    assert [s for s, _ in fetched] == ["NEWCO.NS", "^NSEI"]
    assert ingested == [
        ("NEWCO.NS", "stock", "New Co"),
        ("^NSEI", "index", "Nifty 50 Index"),
    ]
