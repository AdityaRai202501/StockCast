from __future__ import annotations

import ast
import csv
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCREENER_CONFIG = ROOT / "backend/config/nifty50_screener.json"
BACKTEST_CONFIG = ROOT / "backend/config/backtest_universe_nse10.json"
ORIGINAL_10 = [
    "RELIANCE.NS", "TCS.NS", "INFY.NS", "ITC.NS", "TATASTEEL.NS",
    "HDFCBANK.NS", "ICICIBANK.NS", "MARUTI.NS", "SUNPHARMA.NS", "BHARTIARTL.NS",
]


def test_official_constituent_snapshot_matches_recorded_source():
    config = json.loads(SCREENER_CONFIG.read_text())
    source = config["source"]
    assert source["url"].startswith("https://")
    assert source["retrieved_at_utc"]
    snapshot = ROOT / source["snapshot_file"]
    raw = snapshot.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == source["sha256"]
    with snapshot.open(newline="") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 50
    symbols = [r["Symbol"] for r in rows]
    assert len(set(symbols)) == 50
    assert config["start_date"] == "2021-12-01"
    assert config["end_date"] == "2026-11-30"


def test_screener_config_maps_all_constituents_plus_index():
    config = json.loads(SCREENER_CONFIG.read_text())
    with (ROOT / config["source"]["snapshot_file"]).open(newline="") as f:
        official = list(csv.DictReader(f))
    instruments = config["instruments"]
    stocks = [i for i in instruments if i["instrument_type"] == "stock"]
    indices = [i for i in instruments if i["instrument_type"] == "index"]
    assert [i["nse_symbol"] for i in stocks] == [r["Symbol"] for r in official]
    assert [i["ticker"] for i in stocks] == [f"{r['Symbol']}.NS" for r in official]
    assert [i["ticker"] for i in indices] == ["^NSEI"]
    assert len(instruments) == 51
    assert set(config["protected_tickers"]) == set(ORIGINAL_10)
    assert config["skip_existing"] is True


def test_backtest_universe_is_fixed_original_10_and_scripts_default_to_it():
    config = json.loads(BACKTEST_CONFIG.read_text())
    assert config["symbols"] == ORIGINAL_10
    assert "^NSEI" not in config["symbols"]
    assert config["start_date"] == "2021-12-01"
    assert config["end_date"] == "2026-11-30"

    for script in ("scripts/backtest_gbm.py", "scripts/backtest_garch.py"):
        tree = ast.parse((ROOT / script).read_text())
        defaults = [
            kw.value.value
            for node in ast.walk(tree)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "add_argument"
            and any(isinstance(a, ast.Constant) and a.value == "--config" for a in node.args)
            for kw in node.keywords
            if kw.arg == "default" and isinstance(kw.value, ast.Constant)
        ]
        assert defaults == ["backend/config/backtest_universe_nse10.json"], script
