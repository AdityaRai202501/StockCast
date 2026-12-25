"""FastAPI bridge for the GBM simulator.

Endpoints:
- GET /health
- GET /symbols
- GET /prices/{ticker}
- GET /forecast/{ticker}
- GET /screener
"""

from __future__ import annotations

from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Literal

import psycopg
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

from backend.api.db import (
    DatabaseUnavailableError,
    PriceEventsNotReadyError,
    check_db,
    get_prices,
    get_recent_adjusted_close_series,
    get_recent_adj_closes,
    get_screener_metrics,
    get_symbol,
    list_symbols,
)
from backend.api.forecast import (
    ENGINE_TIMEOUT_SECONDS,
    MIN_PRICES,
    TRAILING_WINDOW,
    TRADING_DAYS_PER_YEAR,
    EngineError,
    annualized_sigma_from_adj_closes,
    garch_params_from_adj_closes,
    initialize_engines,
    run_garch_engine,
    run_gbm_engine,
)


TAIL_RISK_ASSUMPTIONS_NOTE = (
    "95% VaR is S0 minus the simulated 5th percentile; 95% CVaR is S0 minus the "
    "average of the worst 5% of simulated terminal prices. Positive values are "
    "estimated losses relative to S0 over the selected horizon; these are model "
    "estimates, not a maximum possible loss."
)

GBM_ASSUMPTIONS_NOTE = (
    "Simulated range from a GBM model using trailing 252-day adjusted-close "
    "log-return volatility (annualized, sample stdev, ddof=1). The range starts "
    "from the last available adjusted-close price. Drift is an explicit annualized "
    "input (default 0). This is a statistical range, not a prediction or investment advice. "
    + TAIL_RISK_ASSUMPTIONS_NOTE
)

GARCH_ASSUMPTIONS_NOTE = (
    "Simulated range from a GARCH(1,1) model with Gaussian innovations. "
    "Parameters are estimated by variance-target Gaussian QMLE on trailing 252-day "
    "adjusted-close log returns (same window as GBM). The range starts from the last "
    "available adjusted-close price. Drift is an explicit annualized input (default 0). "
    "This is a statistical range, not a prediction or investment advice. "
    + TAIL_RISK_ASSUMPTIONS_NOTE
)

GARCH_NEAR_GBM_PERSISTENCE_THRESHOLD = 0.01

GARCH_NEAR_GBM_NOTE = (
    f"GARCH persistence (alpha + beta) is below "
    f"{GARCH_NEAR_GBM_PERSISTENCE_THRESHOLD:g}, so the result is nearly the same "
    "as GBM for this window."
)


class HealthDB(BaseModel):
    connected: bool


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    database: HealthDB
    detail: str | None = None


class SymbolOut(BaseModel):
    ticker: str
    exchange: str
    market: str
    currency: str
    name: str | None = None
    instrument_type: Literal["stock", "index"] = "stock"


class SymbolsResponse(BaseModel):
    symbols: list[SymbolOut]


class PricePoint(BaseModel):
    date: str
    close: float
    adj_close: float


class PricesResponse(BaseModel):
    ticker: str
    exchange: str
    market: str
    currency: str
    start: str | None = None
    end: str | None = None
    prices: list[PricePoint]


class ForecastInputs(BaseModel):
    model_config = ConfigDict(extra="allow")

    s0: float
    sigma_annual: float | None = None
    mu_annual: float
    days: int
    sims: int
    seed: int
    trailing_window_trading_days: int = TRAILING_WINDOW
    last_data_date: str
    data_age_days: int
    price_field: str = "adj_close"
    model: Literal["gbm", "garch"] = "gbm"
    omega: float | None = None
    alpha: float | None = None
    beta: float | None = None
    v0: float | None = None
    garch_method: str | None = None


class ForecastPath(BaseModel):
    model_config = ConfigDict(extra="allow")

    days: list[int]
    p05: list[float]
    p25: list[float]
    p50: list[float]
    p75: list[float]
    p95: list[float]


class ForecastSummary(BaseModel):
    model_config = ConfigDict(extra="allow")

    mean: float
    median: float
    p05: float
    p25: float
    p50: float
    p75: float
    p95: float
    worst: float | None = None
    best: float | None = None
    expected_gain: float | None = None
    profit_probability: float | None = None
    var_95: float
    cvar_95: float
    var_95_pct_of_s0: float
    cvar_95_pct_of_s0: float


class ForecastAssumptions(BaseModel):
    model_config = ConfigDict(extra="allow")

    note: str
    garch_near_gbm_note: str | None = None
    trading_days_per_year: float = TRADING_DAYS_PER_YEAR
    dt: float = 1.0 / TRADING_DAYS_PER_YEAR
    price_field: str = "adj_close"
    volatility: str = "annualized sample stdev of trailing 252 daily log adj_close returns (ddof=1)"
    drift: str = "annualized GBM drift input mu (default 0.0)"
    warnings: list[str] | None = None
    excluded_return_dates: list[str] | None = None


class ForecastResponse(BaseModel):
    ticker: str
    exchange: str
    market: str
    currency: str
    model: Literal["gbm", "garch"]
    inputs: ForecastInputs
    forecast: ForecastPath
    summary: ForecastSummary
    assumptions: ForecastAssumptions


from contextlib import asynccontextmanager


@asynccontextmanager
async def lifespan(_app: FastAPI):
    initialize_engines()
    yield


app = FastAPI(title="StockCast API", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=r"^http://(localhost|127\.0\.0\.1)(:\d+)?$",
    allow_credentials=False,
    allow_methods=["GET", "OPTIONS"],
    allow_headers=["*"],
)

ROOT_DIR = Path(__file__).resolve().parents[2]
FRONTEND_DIR = ROOT_DIR / "frontend"

# Serve only the frontend folder (never project root / RESULTS.md / .env).
app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    return FileResponse(FRONTEND_DIR / "index.html")


def _db_http_error(exc: DatabaseUnavailableError) -> HTTPException:
    return HTTPException(status_code=503, detail=str(exc))


def _price_events_http_error(exc: PriceEventsNotReadyError) -> HTTPException:
    return HTTPException(status_code=503, detail=str(exc))


def _normalize_ticker(ticker: str) -> str:
    normalized = ticker.strip().upper()
    if not normalized:
        raise HTTPException(status_code=404, detail="Ticker not found")
    return normalized


def _parse_iso_date(value: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"Invalid date '{value}'; expected YYYY-MM-DD") from exc


def _get_symbol_or_404(ticker: str) -> dict[str, Any]:
    normalized = _normalize_ticker(ticker)
    try:
        symbol = get_symbol(normalized)
    except DatabaseUnavailableError as exc:
        raise _db_http_error(exc) from exc
    if symbol is None:
        raise HTTPException(status_code=404, detail=f"Ticker not found: {normalized}")
    return symbol


@app.get("/health", response_model=HealthResponse, responses={503: {"model": HealthResponse}})
def health() -> HealthResponse | Any:
    try:
        check_db()
    except DatabaseUnavailableError as exc:
        return JSONResponse(
            status_code=503,
            content=HealthResponse(
                status="degraded",
                database=HealthDB(connected=False),
                detail=str(exc),
            ).model_dump(),
        )
    return HealthResponse(status="ok", database=HealthDB(connected=True))




@app.get("/symbols", response_model=SymbolsResponse)
def symbols() -> SymbolsResponse:
    try:
        rows = list_symbols()
    except DatabaseUnavailableError as exc:
        raise _db_http_error(exc) from exc
    return SymbolsResponse(symbols=[SymbolOut(**row) for row in rows])


@app.get("/prices/{ticker}", response_model=PricesResponse)
def prices(
    ticker: str,
    start: str | None = Query(default=None, description="Inclusive start date YYYY-MM-DD"),
    end: str | None = Query(default=None, description="Inclusive end date YYYY-MM-DD"),
) -> PricesResponse:
    symbol = _get_symbol_or_404(ticker)
    start_date = _parse_iso_date(start) if start is not None else None
    end_date = _parse_iso_date(end) if end is not None else None
    if start_date and end_date and start_date > end_date:
        raise HTTPException(status_code=400, detail="start must be on or before end")

    try:
        rows = get_prices(int(symbol["id"]), start=start_date, end=end_date)
    except PriceEventsNotReadyError as exc:
        raise _price_events_http_error(exc) from exc
    except DatabaseUnavailableError as exc:
        raise _db_http_error(exc) from exc

    return PricesResponse(
        ticker=symbol["ticker"],
        exchange=symbol["exchange"],
        market=symbol["market"],
        currency=symbol["currency"],
        start=start_date.isoformat() if start_date else None,
        end=end_date.isoformat() if end_date else None,
        prices=[PricePoint(**row) for row in rows],
    )


@app.get("/forecast/{ticker}", response_model=ForecastResponse)
def forecast(
    ticker: str,
    days: int = Query(default=20, ge=1, le=60),
    sims: int = Query(default=10_000, ge=1_000, le=50_000),
    mu: float = Query(default=0.0, ge=-1.0, le=1.0),
    seed: int = Query(default=42, ge=0, le=4_294_967_295),
    model: Literal["gbm", "garch"] = Query(default="gbm", description="Simulation model"),
) -> ForecastResponse:
    symbol = _get_symbol_or_404(ticker)
    if symbol.get("instrument_type") == "index":
        raise HTTPException(
            status_code=400,
            detail=f"Forecasts are only available for stocks; {symbol['ticker']} is an index, not a stock.",
        )

    try:
        recent_series = get_recent_adjusted_close_series(int(symbol["id"]), MIN_PRICES)
        recent = recent_series["prices"]
    except PriceEventsNotReadyError as exc:
        raise _price_events_http_error(exc) from exc
    except DatabaseUnavailableError as exc:
        raise _db_http_error(exc) from exc

    if len(recent) < MIN_PRICES:
        raise HTTPException(
            status_code=400,
            detail=(
                f"Ticker {symbol['ticker']} has insufficient price history: need at least "
                f"{MIN_PRICES} adjusted-close prices for a {TRAILING_WINDOW}-return trailing window, "
                f"found {len(recent)}"
            ),
        )

    adj_closes = [float(row["adj_close"]) for row in recent]
    dates = [str(row["date"]) for row in recent]
    excluded_return_dates = list(recent_series.get("excluded_return_dates", []))
    price_event_warnings = list(recent_series.get("warnings", []))
    last_data_date = str(recent[-1]["date"])
    s0 = adj_closes[-1]

    try:
        last_date_obj = date.fromisoformat(last_data_date)
    except ValueError:
        last_date_obj = datetime.now(timezone.utc).date()
    data_age_days = max(0, (datetime.now(timezone.utc).date() - last_date_obj).days)

    try:
        if model == "garch":
            garch = garch_params_from_adj_closes(adj_closes, mu=float(mu), dates=dates, excluded_return_end_dates=excluded_return_dates)
            sigma = float(garch["sigma_annual_from_v0"])
            engine_payload = run_garch_engine(
                s0=s0,
                mu=float(mu),
                omega=float(garch["omega"]),
                alpha=float(garch["alpha"]),
                beta=float(garch["beta"]),
                v0=float(garch["v0"]),
                days=int(days),
                sims=int(sims),
                seed=int(seed),
                timeout_seconds=ENGINE_TIMEOUT_SECONDS,
            )
            assumptions_note = GARCH_ASSUMPTIONS_NOTE
            if excluded_return_dates:
                assumptions_note += " One or more return observations were excluded from the trailing window due to a documented price event (for example a demerger/non-comparable date); see warnings."
            garch_persistence = float(garch["alpha"]) + float(garch["beta"])
            near_gbm_note = (
                GARCH_NEAR_GBM_NOTE
                if garch_persistence < GARCH_NEAR_GBM_PERSISTENCE_THRESHOLD
                else None
            )
            assumptions = ForecastAssumptions(
                note=assumptions_note,
                garch_near_gbm_note=near_gbm_note,
                volatility="GARCH(1,1) conditional variance from variance-target Gaussian QMLE on trailing 252 daily log adj_close returns (after any documented return exclusions)",
                drift="annualized drift input mu (default 0.0); GARCH mean uses mu*dt - 0.5*h_t",
                warnings=price_event_warnings or None,
                excluded_return_dates=excluded_return_dates or None,
            )
            inputs = ForecastInputs(
                s0=s0,
                sigma_annual=sigma,
                mu_annual=float(mu),
                days=int(days),
                sims=int(sims),
                seed=int(seed),
                trailing_window_trading_days=TRAILING_WINDOW,
                last_data_date=last_data_date,
                data_age_days=data_age_days,
                price_field="adj_close",
                model="garch",
                omega=float(garch["omega"]),
                alpha=float(garch["alpha"]),
                beta=float(garch["beta"]),
                v0=float(garch["v0"]),
                garch_method=str(garch["method"]),
            )
        else:
            sigma = annualized_sigma_from_adj_closes(adj_closes, dates=dates, excluded_return_end_dates=excluded_return_dates)
            engine_payload = run_gbm_engine(
                s0=s0,
                mu=float(mu),
                sigma=sigma,
                days=int(days),
                sims=int(sims),
                seed=int(seed),
                timeout_seconds=ENGINE_TIMEOUT_SECONDS,
            )
            note = GBM_ASSUMPTIONS_NOTE
            if excluded_return_dates:
                note += " One or more return observations were excluded from the trailing window due to a documented price event (for example a demerger/non-comparable date); see warnings."
            assumptions = ForecastAssumptions(
                note=note,
                warnings=price_event_warnings or None,
                excluded_return_dates=excluded_return_dates or None,
            )
            inputs = ForecastInputs(
                s0=s0,
                sigma_annual=sigma,
                mu_annual=float(mu),
                days=int(days),
                sims=int(sims),
                seed=int(seed),
                trailing_window_trading_days=TRAILING_WINDOW,
                last_data_date=last_data_date,
                data_age_days=data_age_days,
                price_field="adj_close",
                model="gbm",
            )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except EngineError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    forecast_payload = engine_payload.get("forecast")
    summary_payload = engine_payload.get("summary")
    if not isinstance(forecast_payload, dict) or not isinstance(summary_payload, dict):
        raise HTTPException(status_code=502, detail="forecast engine returned an invalid response")

    return ForecastResponse(
        ticker=symbol["ticker"],
        exchange=symbol["exchange"],
        market=symbol["market"],
        currency=symbol["currency"],
        model=model,
        inputs=inputs,
        forecast=ForecastPath(**forecast_payload),
        summary=ForecastSummary(**summary_payload),
        assumptions=assumptions,
    )


@app.get("/screener")
def screener() -> dict[str, Any]:
    try:
        rows = get_screener_metrics()
    except DatabaseUnavailableError as exc:
        raise _db_http_error(exc) from exc
    except PriceEventsNotReadyError as exc:
        raise _price_events_http_error(exc) from exc
    return {"metrics": rows}
