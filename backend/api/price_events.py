"""Shared price-event adjustments for read paths (screener/forecast/VaR/CVaR).

This module is additive: it never mutates stored DB rows or CSV files.
Backtests intentionally do NOT use these helpers.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any, Iterable

import numpy as np


@dataclass(frozen=True)
class PriceEvent:
    ticker: str
    event_date: date
    type: str
    factor: float | None
    action: str
    source_url: str | None = None
    note: str | None = None


class PriceEventsUnavailableError(RuntimeError):
    """Raised when the additive price_events table is missing or empty."""


def _parse_date(value: Any) -> date:
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value))


def _coerce_row(row: dict[str, Any]) -> dict[str, Any]:
    out = dict(row)
    out["date"] = _parse_date(out["date"]).isoformat()
    out["adj_close"] = float(out["adj_close"])
    if "close" in out and out["close"] is not None:
        out["close"] = float(out["close"])
    return out


def load_price_events(conn) -> list[PriceEvent]:
    """Load all price events.

    Fails clearly when the additive table is missing or empty so read paths do
    not silently use unadjusted data.
    """
    with conn.cursor() as cur:
        cur.execute("SELECT to_regclass('public.price_events')")
        exists = cur.fetchone()[0]
        if exists is None:
            raise PriceEventsUnavailableError(
                "price_events table is missing; run `python -m backend.db.migrate` before using read APIs"
            )
        cur.execute(
            """
            SELECT ticker, event_date, type, factor, action, source_url, note
            FROM price_events
            ORDER BY ticker, event_date
            """
        )
        rows = cur.fetchall()
    if not rows:
        raise PriceEventsUnavailableError(
            "price_events table is empty; run `python -m backend.db.migrate` to seed required read-path events"
        )
    events: list[PriceEvent] = []
    for row in rows:
        events.append(
            PriceEvent(
                ticker=str(row[0]).upper(),
                event_date=_parse_date(row[1]),
                type=str(row[2]),
                factor=float(row[3]) if row[3] is not None else None,
                action=str(row[4]),
                source_url=row[5],
                note=row[6],
            )
        )
    return events


def events_for_ticker(events: Iterable[PriceEvent], ticker: str) -> list[PriceEvent]:
    t = ticker.upper()
    return [e for e in events if e.ticker.upper() in (t, '*', 'ALL')]


def apply_price_events(
    ticker: str,
    rows: list[dict[str, Any]],
    events: Iterable[PriceEvent],
) -> dict[str, Any]:
    """Apply additive read-time events to price rows.

    Returns dict with:
      - prices: adjusted rows (same shape, ascending date)
      - warnings: human-readable notes for UI/logs
      - excluded_return_dates: ISO dates whose return (from previous row) was excluded
      - not_comparable_window: bool
    """
    ticker_events = events_for_ticker(events, ticker)
    adjusted: list[dict[str, Any]] = []
    warnings: list[str] = []
    excluded_return_dates: set[str] = set()
    not_comparable_window = False

    skip_dates = {
        e.event_date.isoformat()
        for e in ticker_events
        if e.action == "skip_row"
    }
    scale_before = [
        e for e in ticker_events
        if e.action == "scale_before_date" and e.factor is not None
    ]
    exclude_return = {
        e.event_date.isoformat()
        for e in ticker_events
        if e.action in ("exclude_return", "exclude_return_on_date")
    }
    not_comparable = {
        e.event_date.isoformat()
        for e in ticker_events
        if e.action in ("not_comparable", "not_comparable_window")
    }

    for e in ticker_events:
        if e.action == "skip_row":
            warnings.append(
                f"Excluded {ticker.upper()} {e.event_date.isoformat()} row from read path ({e.type})."
            )
        elif e.action == "scale_before_date" and e.factor is not None:
            warnings.append(
                f"Applied read-time scale to {ticker.upper()} prices before {e.event_date.isoformat()} "
                f"(divide by {e.factor:g}) due to {e.type}."
            )

    for row in rows:
        r = _coerce_row(row)
        d = r["date"]
        if d in skip_dates:
            continue
        for e in scale_before:
            if _parse_date(d) < e.event_date:
                r["adj_close"] = float(r["adj_close"]) / float(e.factor)
                if "close" in r and r["close"] is not None:
                    r["close"] = float(r["close"]) / float(e.factor)
        adjusted.append(r)

    # Determine return exclusions / comparability over the returned window.
    if len(adjusted) >= 2:
        dates = [r["date"] for r in adjusted]
        date_set = set(dates)
        for d in sorted(exclude_return | not_comparable):
            if d in date_set:
                # The return into this date spans the event; exclude that one return.
                idx = dates.index(d)
                if idx > 0:
                    excluded_return_dates.add(d)
                    not_comparable_window = not_comparable_window or d in not_comparable
                    warnings.append(
                        f"Excluded {ticker.upper()} return ending {d} from model window ({'demerger/not comparable' if d in not_comparable else 'event'})."
                    )
                elif d in not_comparable:
                    # Event at window edge still marks comparability concern.
                    not_comparable_window = True

    # de-dup warnings preserving order
    seen = set()
    uniq_warnings = []
    for w in warnings:
        if w not in seen:
            uniq_warnings.append(w)
            seen.add(w)

    return {
        "prices": adjusted,
        "warnings": uniq_warnings,
        "excluded_return_dates": sorted(excluded_return_dates),
        "not_comparable_window": not_comparable_window,
    }


def filter_returns_for_window(
    dates: list[str],
    log_returns: np.ndarray,
    excluded_return_end_dates: Iterable[str],
) -> tuple[np.ndarray, list[str]]:
    """Drop returns whose end date is excluded.

    log_returns[i] corresponds to dates[i] -> dates[i+1], so end date is dates[i+1].
    """
    excluded = set(excluded_return_end_dates)
    if not excluded:
        return log_returns, []
    keep_mask = []
    dropped: list[str] = []
    for i in range(len(log_returns)):
        end_date = dates[i + 1]
        if end_date in excluded:
            keep_mask.append(False)
            dropped.append(end_date)
        else:
            keep_mask.append(True)
    mask = np.array(keep_mask, dtype=bool)
    return log_returns[mask], dropped
