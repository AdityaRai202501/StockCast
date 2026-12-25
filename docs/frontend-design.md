# StockCast Frontend Design (Implemented Dashboard)

**Status:** Current implemented frontend documentation, verified 2026-12-24.  
**Design source of truth:** `DESIGN_GUIDELINES.md` (Mineral Ivory, editorial + technical typography, analytical dashboard).  
**Historical note:** earlier versions of this file documented a dark Graphite/Teal default with Tokyo Night and Light Paper theme variants and Inter typography. Those themes are **superseded and no longer present in the code**; `DESIGN_GUIDELINES.md` explicitly forbids reintroducing them. A future dark theme must be designed independently.

## Purpose

StockCast is a **statistical simulation tool, not investment advice**. The dashboard lets a user:

- pick a stock ticker,
- view adjusted-close price history over a chosen interval,
- run a simulation (GBM default, optional GARCH(1,1)) to see a **range of possible prices** over the next N trading days, with assumptions, 95% VaR/CVaR model estimates and historical backtest context.

The UI must communicate uncertainty and assumptions clearly. It must **never** use buy/sell/target wording and must **not** use red/green "good/bad" colouring.

## Design sources

- **Approved specification:** `DESIGN_GUIDELINES.md` (single source of truth).
- **Penpot template:** live Penpot file `New File 2`, pages `Tokens`, `Components`, `Screens`, `Theme variants` (design reference only; not stored as repo code).
- **Implemented dashboard:** `frontend/` (`index.html`, `style.css`, `js/api.js`, `js/charts.js`, `js/app.js`), served by FastAPI from `/` and `/static`.

## Visual direction

Mineral Ivory; clean, restrained analytical dashboard (not a trading terminal). Emphasis on readable numbers, clear chart ranges, and visible assumptions/warnings. Semantic colours only (warning/error); no profit/loss colour language.

## Colour tokens (implemented in `frontend/style.css`)

| Token | Value | Role |
|---|---|---|
| `--color-canvas` | `#F1EEE5` | Page background |
| `--color-surface` | `#FAF9F5` | Primary panels |
| `--color-surface-muted` | `#E7E3D9` | Secondary surfaces / inputs |
| `--color-border` | `#D1CCC0` | Dividers / boundaries |
| `--color-ink` | `#242A30` | Primary text |
| `--color-ink-secondary` | `#555C62` | Supporting text |
| `--color-ink-muted` | `#737B80` | Metadata / labels |
| `--color-accent` | `#315C70` | Primary action / active controls |
| `--color-accent-secondary` | `#527E8D` | Secondary chart elements |
| `--color-median` | `#242A30` | Forecast median line |
| `--color-warning` | `#8A641F` | Warnings / stale data |
| `--color-error` | `#A34442` | Error messages |
| `--color-focus` | `#315C70` | Keyboard focus indicator |
| `--color-chart-historical` | `#315C70` | Historical adjusted-close line |
| `--color-chart-grid` | `#D9D5CB` | Chart gridlines |
| `--color-band-90` | `rgba(49, 92, 112, 0.10)` | Outer 90% range fill |
| `--color-band-50` | `rgba(49, 92, 112, 0.20)` | Inner 50% range fill |
| `--color-band-edge-90` | `rgba(49, 92, 112, 0.45)` | 90% boundary lines |
| `--color-band-edge-50` | `rgba(49, 92, 112, 0.55)` | 50% boundary lines |

Selection and status never depend on colour alone (text labels, borders, weight, positions and markers are used).

## Typography

Self-hosted woff2 fonts, no external CDN dependency. Versions, sources and licences are recorded in `frontend/vendor/fonts/FONTS_VERSION.txt`; SIL OFL 1.1 licences are in `OFL-Newsreader.txt` and `OFL-IBMPlex.txt`.

| Typeface | Version | Use |
|---|---|---|
| Newsreader | v26 | Brand identity, major headings, editorial titles |
| IBM Plex Sans | v23 | Controls, labels, body text, chart titles |
| IBM Plex Mono | v23 | Prices, percentages, dates, statistical values, tickers, axis ticks |

System-font fallbacks are defined in `frontend/style.css` and `frontend/js/charts.js`. Legacy Inter files in `frontend/vendor/fonts/inter/` are retained for reference only and are not used by the dashboard.

Number formatting:
- UI numeric values use `font-variant-numeric: tabular-nums`.
- Forecast chart/tooltip values use 2 decimals and the API-provided currency code (e.g. `INR 1,381.00`), never a hard-coded currency.

## Spacing, shape and layout

- Spacing scale: **4 / 8 / 16 / 24 / 32 px** (`--space-1`..`--space-5`).
- Radii: controls 6 px, panels 8 px.
- Visible keyboard focus ring using `--color-focus`.
- Analytical dashboard layout, responsive down to a single-column mobile layout with stacked controls and readable chart labels.

## Dashboard information architecture (implemented)

Top to bottom:

1. **Masthead** — StockCast name, "Quantitative research dashboard", page title, exact disclaimer "Statistical simulation tool, not investment advice.", default model badge (`GBM`) and engine label (`C++ Monte Carlo`).
2. **01 Configuration** — ticker dropdown, historical interval buttons (`1M/6M/1Y/5Y`, `1Y` default active), simulation model selector (`GBM (default benchmark)`, `GARCH(1,1) — variance-target QMLE (optional)`), forecast horizon input (`1–60`, default `20`), "Run forecast" button, global status line.
3. **02 Historical adjusted close** — adjusted close line chart for selected ticker/interval; metadata pill and status line.
4. **03 Simulated price range** — forecast fan chart (`p05/p25/p50/p75/p95`), metadata pill, status line, fixed-seed note, neutral "median is a model output, not a target price" note.
5. **04 Summary and inputs + 05 Model assumptions** — plain-language summary, `S0`/sigma/mu/days/sims/last-data-date list, 95% VaR/CVaR model-estimate rows, data-age warning, API assumptions text, interpretation notes.
6. **02 Stock summary** (below Configuration, hidden until a ticker is selected) — selected-ticker panel auto-rendered from one cached `GET /screener` call (no forecast run needed), showing as-of date, 1M/1Y/5Y returns (with actual start date), annualized volatility (252d), 1Y max drawdown, beta vs Nifty 50 (252d), and 20d 95% GBM VaR/CVaR estimates (% of S0 and absolute estimated loss). Unavailable metrics display "Not available" (never a partial number), with the API reason in a `title` tooltip and in a readable "Unavailable reasons & event notes" block.
7. **03–07** — historical chart, simulated range, forecast summary and inputs, model assumptions, and historical backtest/validation context (renumbered; "Summary and inputs" renamed "Forecast summary and inputs").
8. **08 Screener** — its own lower section with filters (ticker search, max volatility, max beta, min 1Y return) and a table of all 50 stocks/all 8 metrics. Every column sorts; "Not available" always sorts last. A stock with an unavailable value fails an active numeric filter; the count shows how many were hidden for that reason. Clicking/keyboard-activating a row selects that ticker, updates summary/charts, and scrolls to the stock summary. Sticky header and ticker column; horizontal scroll contained to the table. As-of date and unavailable reasons shown.

Dedicated market/exchange selector and full masthead navigation are **not implemented** (future enhancements). The ticker dropdown shows market/currency in each option label.

## Chart reveal and animation behavior (implemented 2026-12-24)

Approved user requirement: *"initially there must be no chart but the animation changes with the time interval also."*

- **Initial load:** both chart wrappers (`#prices-chart-wrap`, `#forecast-chart-wrap`) are `hidden`. The ticker dropdown starts on a disabled "Select a ticker" placeholder; no ticker is auto-selected and no prices are auto-loaded.
- **Reveal:** `revealChartCanvas()` in `frontend/js/charts.js` unhides the wrapper and calls `chart.resize()` whenever non-empty data is passed, so Chart.js measures the canvas correctly.
- **Historical chart animation:** a restrained one-shot animation (420 ms, `easeOutQuart`) runs only on user-driven ticker selection and interval button clicks (`1M/6M/1Y/5Y`). On ticker change the old chart is cleared/hidden first; on interval change the current line stays visible so the transition animates between ranges. `chart.config.options.animation` is restored to `false` immediately after starting the update so resizes and later updates stay instant.
- **No animation:** initial load, forecast fan chart, model change, resizing, and error/empty/stale responses.
- **Reduced motion:** `prefers-reduced-motion: reduce` disables the historical chart animation.

## Components

- **Primary button:** "Run forecast" (accent fill), disabled while a forecast is running.
- **Interval button group:** `1M`, `6M`, `1Y`, `5Y` with `aria-pressed` and `.is-active`.
- **Dropdowns:** ticker (from `/symbols`, initial disabled "Select a ticker" placeholder) and simulation model (GBM default / GARCH(1,1) optional).
- **Number input:** forecast trading days, `1–60`, default `20`; Enter also runs the forecast.
- **Status messages:** `info`, `error`, `success` variants using `role="status"` / `aria-live="polite"`.
- **Cards/panels:** subtle border + surface contrast, no heavy shadows.

## Chart design

### Price history chart
- Line chart (Chart.js 4.6.3) of `adj_close` from `/prices/{ticker}?start=&end=`.
- X-axis: date; Y-axis: `Adjusted close price (<currency>)` with API-provided currency.
- Restrained mineral-blue line, subtle horizontal gridlines, no volume/candlesticks/moving averages/signals.
- Reveal and animation behavior as described above.

### Forecast fan chart
- Line chart with filled bands from `/forecast/{ticker}` (`p05`, `p25`, `p50`, `p75`, `p95`).
- X-axis: `Trading days after last available price (day 0)`; Y-axis: `Adjusted close price (<currency>)`.
- Visual layers: 90% band fill (`band-90`) with subtle `p05`/`p95` edges; 50% band fill (`band-50`) with `p25`/`p75` edges; median (`p50`) solid ink line.
- Legend limited to `90% range`, `50% range`, `Median` (helper boundary datasets hidden from legend and tooltip).
- Tooltip labels: `Trading day <n>`, `Median: <currency> <value>`, `50% range: <currency> <p25> to <currency> <p75>`, `90% range: <currency> <p05> to <currency> <p95>`, 2 decimals.
- `animation: false` (instant reveal after a forecast run).

## Content and trust rules

- Exact disclaimer: **"Statistical simulation tool, not investment advice."**
- Show model assumptions and that the range starts from the **last available stored price**, not a live quote.
- Show last available data date and data age (`last_data_date`, `data_age_days`) after forecast runs.
- Show fixed-seed note (default seed 42): identical inputs produce the same simulated range.
- Show backtest context as historical calibration, not a guarantee.
- Show 95% VaR and 95% CVaR from `/forecast/{ticker}` labelled as model estimates, formatted as `<currency> <amount> (<pct>% of S0)`. Positive values indicate estimated loss relative to `S0`; these are not a maximum possible loss.
- No buy/sell calls, no target prices, no "good/bad" red-green semantics.
- GBM is the default benchmark; GARCH(1,1) is optional and never presented as superior.

## Tail-risk display (implemented 2026-12-24)

- **Source fields:** `summary.var_95`, `summary.cvar_95`, `summary.var_95_pct_of_s0`, `summary.cvar_95_pct_of_s0` and `currency` from `/forecast/{ticker}` (same fields for GBM and GARCH).
- **Location:** Summary and inputs panel, below the starting-price/input rows, in a neutral "Tail-risk estimates (95% of S0)" block.
- **Format:** `95% VaR (model estimate)` and `95% CVaR (model estimate, average of worst 5%)`; values rendered with IBM Plex Mono/tabular numerals and `textContent` only.
- **State:** reset to a dash when the forecast view is cleared on ticker/model change, error or initial load.
- **Wording:** "Positive values indicate estimated loss relative to the last available price. These are model estimates, not a maximum possible loss." No red/green profit-loss colouring.
- **Near-GBM note:** when a GARCH run has `alpha + beta < 0.01`, `assumptions.garch_near_gbm_note` is shown in the Summary panel (`#garch-near-gbm-note`, `textContent` only): "GARCH persistence (alpha + beta) is below 0.01, so the result is nearly the same as GBM for this window." Hidden by default, for GBM, and for fits at or above the threshold; cleared when the forecast view resets.

## Backtest context shown in UI

Static text (source/date labeled in UI):
- Source: `RESULTS.md` (GBM Engine Results, run date 2026-12-22)
- 10 NSE stocks, 20 trading-day horizon, 5-day step, 1,930 origins (2021-12-01 to 2026-11-30), 10,000 simulations/origin, drift 0.0, trailing 252-day adjusted-close volatility (no lookahead)
- 90% band coverage: **90.2073%** (1,741/1,930)
- 50% band coverage: **51.4508%**
- Tails: 72 below p05 (3.7306%), 117 above p95 (6.0622%)
- Median MAPE **4.7336%** vs no-change baseline **4.7264%** (median did not beat the baseline)
- 2026 coverage reported separately: **83.4%** (83.4146%, 410 origins; partial-year sample, not used for tuning)
- GARCH comparison: GARCH(1,1) did not improve on GBM under the pre-fixed criterion (source: `GARCH_RESULTS.md`, run date 2026-12-22)

## Screener metrics display (implemented 2026-12-25)

- **Source:** one cached `GET /screener` request on page init (`api.getScreener()`); no refetch on ticker changes. The panel shows only the row matching the ticker selector, with `as_of_date` in `#screener-meta`.
- **Rows:** 1M/1Y/5Y returns (percentage, actual `start_date` as inline hint), annualized volatility (252d), 1Y max drawdown (fixed window, with `start_date`), beta vs Nifty 50 (252d, 3 decimals), 20d 95% VaR and CVaR (GBM model estimates, `% of S0` plus `<currency> <amount> estimated loss`). VaR/CVaR values match the default `/forecast` GBM run (20d, 10,000 sims, seed 42, drift 0).
- **Unavailable values:** any `null`/non-finite metric renders exactly "Not available" (muted italic, never a partial number). The API `reason` appears in `title` tooltips on the label and value and in the "Unavailable reasons & event notes" block. Event `note` values (e.g. demerger return exclusion) are listed in the same block.
- **States:** loading and empty/error/503 status in `#screener-status` with migration/compute guidance from the API detail; ticker/model/price failures do not disturb the screener panel and vice versa. Content is hidden until a ticker with a stored row is selected.
- **Rendering:** all API values are inserted via `createElement` and `textContent` (no `innerHTML`), consistent with the rest of the dashboard; no red/green good-bad colouring.

## States (implemented)

- **Loading:** status messages for symbols, price history, forecast and screener metrics.
- **404:** ticker not found.
- **422 / invalid input:** clear validation message (including client-side days check).
- **503:** database or service unavailable (including migration guidance for missing `price_events`/`screener_metrics`).
- **Network failure:** network/request failure message.
- **Empty/no data:** no symbols / no price data / no forecast run yet / no stored screener metrics.
- **Stale request protection:** `AbortController` + request IDs; old price/forecast responses are ignored after ticker/interval/model changes; stale API values are never rendered.
- **Error/empty chart state:** affected chart wrapper is hidden and factual status text is shown; other panels keep their useful context.

## Implementation notes (frontend)

- Plain HTML/CSS/JS only (no React/bundler/npm build).
- Chart.js 4.6.3 vendored locally in `frontend/vendor/` (`VERSION.txt` records version and checksums).
- Newsreader, IBM Plex Sans and IBM Plex Mono self-hosted in `frontend/vendor/fonts/` (`FONTS_VERSION.txt` + OFL licences).
- API values are rendered using `textContent` (no `innerHTML`/`outerHTML` sinks).
- Served by FastAPI from `frontend/` only (`/` and `/static`); project root, `.env` and docs are not exposed. Static JS/CSS links use `?v=6` cache-busting.
- Forecast model is user-selectable (`gbm` default, `garch` optional) and passed as `model` to `/forecast`.

## Files

```text
frontend/
  index.html                 # Page structure (both chart wrappers hidden initially)
  style.css                  # Mineral Ivory tokens, layout, components
  js/
    api.js                   # API requests (/symbols, /prices, /forecast, /screener)
    charts.js                # Chart.js setup, revealChartCanvas, historical-only animation
    app.js                   # UI logic/state/events, safe text updates
  vendor/
    chart.umd.min.js         # Vendored Chart.js 4.6.3
    VERSION.txt              # Chart.js version/checksums
    fonts/
      FONTS_VERSION.txt      # Font versions, sources, licences
      newsreader.css, ibm-plex-sans.css, ibm-plex-mono.css + woff2
      OFL-Newsreader.txt, OFL-IBMPlex.txt
      inter/                 # Legacy Inter files (reference only, unused)
```
