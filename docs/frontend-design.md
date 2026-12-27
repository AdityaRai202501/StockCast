# StockCast Frontend Design (Implemented Dashboard)

**Status:** Current implemented frontend documentation, verified 2026-12-27.
**Design source of truth:** `DESIGN_GUIDELINES.md` (Weather Forecast dark direction; approved Penpot weather design).
**Historical note:** earlier versions of this file documented a light Mineral Ivory default (plus older Graphite/Teal, Tokyo Night and Light Paper variants) with Newsreader / IBM Plex Sans / IBM Plex Mono typography. That direction is **superseded and no longer present in the code**. The current approved design is the dark Weather Forecast direction described below; do not reintroduce the older palettes as theme options.

## Purpose

StockCast is a **statistical simulation tool, not investment advice**. The dashboard lets a user:

- pick a stock ticker and compare 50 Nifty 50 constituents in a risk map or full screener table,
- view adjusted-close price history over a chosen interval,
- run a simulation (GBM default, optional GARCH(1,1)) to see a **range of possible prices** over the next N trading days, with plain-language explanations, assumptions, 95% VaR/CVaR model estimates and historical backtest context.

The UI must communicate uncertainty and assumptions clearly. It must **never** use buy/sell/target wording and must **not** use red/green "good/bad" colouring.

## Design sources

- **Approved specification:** `DESIGN_GUIDELINES.md` (single source of truth).
- **Penpot template:** live Penpot file `New File 2` (design reference only; not stored as repo code).
- **Implemented dashboard:** `frontend/` (`index.html`, `style.css`, `js/api.js`, `js/charts.js`, `js/app.js`), served by FastAPI from `/` and `/static`.

## Visual direction

Dark Weather Forecast direction, not a trading terminal: near-black `#020305` canvas, transparent cards/tiles/notes, vivid orange `#FF4E1B` accent, `#EDF0F5` primary text. An invisible layout grid holds 24 px between sections and columns. Only selects and buttons are pill-shaped. Editorial serif titles pair with a clean body face and monospaced figures. Semantic colours only; no profit/loss colour language.

## Colour tokens (implemented in `frontend/style.css`)

| Token | Value | Role |
|---|---|---|
| `--color-canvas` | `#020305` | Page background |
| `--color-card` | `transparent` | Cards / panels / tiles / notes |
| `--color-inset` | `transparent` | Inset surfaces |
| `--color-text` | `#EDF0F5` | Primary text, historical price line, CVaR marker |
| `--color-text-secondary` | `#C3C9D2` | Supporting body text |
| `--color-text-muted` | `#A7ADB7` | Metadata / labels |
| `--color-accent` | `#FF4E1B` | Primary actions, active controls, forecast median, risk bars |
| `--color-on-accent` | `#020305` | Text on accent fill |
| `--color-border` | `#59534A` | Dividers / boundaries |
| `--chart-grid` | `rgba(237, 240, 245, 0.06)` | Chart gridlines |
| `--color-history` | `#EDF0F5` | Historical adjusted-close line |
| `--color-median` | `#FF4E1B` | Forecast median line |
| `--band-90` | `rgba(255, 78, 27, 0.20)` | Outer 90% range fill |
| `--band-50` | `rgba(255, 78, 27, 0.40)` | Inner 50% range fill |
| `--band-edge-90` | `rgba(255, 78, 27, 0.55)` | 90% boundary lines |
| `--band-edge-50` | `rgba(255, 78, 27, 0.75)` | 50% boundary lines |

Risk-map VaR bars use solid or ≥60% opacity orange (`tier-1`/`tier-2`/`tier-3`) with a thin `#EDF0F5` CVaR marker. Selection and status never depend on colour alone (text labels, borders, weight, positions and markers are used).

## Typography

Self-hosted woff2 fonts, no external CDN dependency. Versions, sources and licences are recorded in `frontend/vendor/fonts/FONTS_VERSION.txt`; SIL OFL 1.1 licences are included (`OFL-PlayfairDisplay.txt`, `OFL-Lato.txt`, `OFL-IBMPlex.txt`, plus older font licences retained for reference).

| Typeface | Version | Use |
|---|---|---|
| Playfair Display | v40 | Brand name, page titles, stock name, outlook/section headlines (24 px and above) |
| Lato | v25 | Body text, labels, buttons, navigation |
| IBM Plex Mono | v23 | Figures (including `₹`, covered by latin-ext), percentages, dates, tickers, axis ticks |

System-font fallbacks are defined in `frontend/style.css` and `frontend/js/charts.js`. Legacy Newsreader, IBM Plex Sans and Inter files remain in `frontend/vendor/fonts/` for prior implementation reference only and are not used by the dashboard.

Rules:
- Body text is at least 14 px; interactive buttons are at least 40 px high.
- UI numeric values use `font-variant-numeric: tabular-nums`.
- Forecast chart/tooltip values use 2 decimals and the API-provided currency code, never a hard-coded currency.
- Text lines in explanatory panels stay readable (≤ ~80 characters in the Method view).

## Spacing, shape and layout

- Spacing scale: **4 / 8 / 16 / 24 / 32 px** (`--space-1`..`--space-5`).
- Invisible layout grid: **24 px** between sections and columns; page max-width 1600 px.
- Radii: 12 px layout grid, 8 px inner elements, 999 px pill for selects and buttons only.
- Transparent layout: cards, tiles, notes and panels have no fill or heavy shadow; structure comes from alignment, spacing and hairline dividers.
- Visible keyboard focus ring; responsive down to a single-column mobile layout with stacked controls and readable chart labels.

## Dashboard views and information architecture (implemented)

A masthead nav (`Stock`, `Screener`, `Method`) switches views via `#stock`, `#screener`, `#method`. The masthead also includes the brand block, quick ticker search (filters ticker options in Stock view and the ticker filter in Screener view), and the header data date (`#header-data-date`). A Stock-view-only data-age banner surfaces stale-data warnings from API responses.

### Stock view

Top section: two equal columns aligned at the top.

- **Left column:** `#controls-panel` (STOCK eyebrow, ticker select, `1M/6M/1Y/5Y` history buttons with `1Y` default, stock name, last stored close, note "last stored close · not a live quote", global status) above `#forecast-controls-panel` (outlook headline and one-sentence copy, "Likely range · 9 of 10 simulations" and "Bad-case loss · N days" figures, day chips `5/10/20/30`, model select `GBM (default benchmark)` / `GARCH(1,1) — variance-target QMLE (optional)`, trading-days input `1–60` default `20`, "Run forecast" button, status line and neutral field hint). `#outlook-var-label` follows the displayed forecast days.
- **Right column:** `#stock-summary-section` ("The numbers behind the range") with four plain-language metric tiles and `i` info marks — annualised volatility, bad-case 20-day model loss (VaR 95%), beta vs Nifty 50, 1-year return — each with a short explanation and technical term line; a reliability mini (`9/10 overall · 8/10 in 2026` plus a "See the maths ▾" Method link); `#screener-maths` expandable details with all stored metrics and footnotes; and a separate "Unavailable values & event notes" block. Unavailable values display "—" / "Not available" (never a partial number), with the API reason in `title` tooltips and in the readable notes block.

Full-width below:

1. **Price history & model range** (`#prices-panel`): one combined Chart.js canvas showing observed daily adjusted closes, a divider at the last stored price, and the simulated fan to the right; plain legend (`Price history`, `Model median`, `Likely range (9 of 10)`), status line, and footer notes explaining the different time scales, seed 42 and "median is a model output, not a target price".
2. **Two-column details grid:** "How reliable is this?" (`#summary-panel`: plain-language summary, `9/10 overall`, `8/10 2026`, Method link, near-GBM note when applicable, `#forecast-maths` expandable details with `S0`/sigma/mu/days/sims/last-data-date and 95% VaR/CVaR tail-risk estimates plus neutral wording) and "What this model cannot tell you" (`#assumptions-panel`: data-age warning, "Full assumptions" expandable details with API assumptions text, and a limitations list).
3. **Company updates (external):** official NSE announcement links derived from the selected symbol (symbol without `.NS`, special characters URL-encoded). StockCast does not rewrite or summarise filings; NSE pages may change.

Method links (`href="#method"`) in the reliability mini and reliability card are unchanged.

### Screener view

`#screener-section` with two tabs: **Risk map** (default) and **Full table ▸**, plus shared filters (ticker search, max volatility %, max beta, min 1Y return %, Clear filters), result count and as-of date.

- **Risk map:** all 50 stocks, one row each with ticker, VaR bar + VaR percentage on the same line, thin CVaR marker, and plain numbers for "Avg. worst 1 in 20 (CVaR)", swings/yr, beta and 1Y return. Shared scale is the largest CVaR across all 50 stocks (unchanged by filtering); VaR bar length is proportional to VaR and never clamps the CVaR marker. Solid or ≥60% opacity orange bars; thin `#EDF0F5` CVaR tick. Default sort is VaR high→low; every column header sorts. Legend includes the white tick = average of the worst 1 in 20 (CVaR), and the wording "bad-case 20-day loss" is used (not "bad-day loss"). Clicking or keyboard-activating a row selects that ticker and opens its Stock view.
- **Full table:** nine sortable columns (ticker, 1M/1Y/5Y returns, annualised volatility, 1Y max drawdown, beta vs Nifty 50, 20d VaR 95%, 20d CVaR 95%). "Not available" always sorts last, shows in cell tooltips and in a separate unavailable-values notes block; horizontal scrolling is contained to the table.

### Method view

From **1200 px up**, one 2-column grid with 24 px column gap: row 1 block `01 Backtest on past data` left / block `02 Optional GARCH comparison` right; row 2 block `03 GBM vs Merton (same 920 dates)` left / block `04 Limitations` right. Both right-column blocks share the same x position and pair tops align exactly. The block 03 table and footnote fit the left column without horizontal scrolling; the full-width disclaimer sits below the grid. **Below 1200 px**, blocks stack `01 → 02 → 03 → 04` in one column. All original figures from `RESULTS.md`, `GARCH_RESULTS.md` and `MERTON_RESULTS.md` are preserved; explanatory text lines stay ≤ ~80 characters. Expandable `<details>` blocks ("See the maths") sit inside their blocks without changing the Method links.

Dedicated market/exchange selector and company profiles are **not implemented** (future enhancements). The ticker dropdown shows market/currency in each option label.

## Chart design

### Combined price history and forecast chart

- Line chart (Chart.js 4.6.3) of `adj_close` from `/prices/{ticker}?start=&end=`, joined to simulated `p05/p25/p50/p75/p95` from `/forecast/{ticker}`.
- X-axis: trading days / dates with a vertical divider and "last stored price" label where history ends and the fan begins; Y-axis: `Adjusted close price (<currency>)` with API-provided currency.
- Visual layers: 90% band fill (`--band-90`) with subtle `p05`/`p95` edges; 50% band fill (`--band-50`) with `p25`/`p75` edges; median (`p50`) solid orange line (`--color-median`); history line in `#EDF0F5`.
- Plain legend limited to `Price history`, `Model median`, `Likely range (9 of 10)`.
- Tooltip labels: `Trading day <n>`, `Median: <currency> <value>`, `50% range: <currency> <p25> to <currency> <p75>`, `90% range: <currency> <p05> to <currency> <p95>`, 2 decimals.
- `animation: false` in Chart.js; reveal motion is drawn by the custom plot-area reveal below.

## Animation and interaction behavior (implemented 2026-12-24, refined 2026-12-27)

### Chart plot reveal (`frontend/js/charts.js`)

- The finished chart is rendered **once** and kept as an off-screen full-canvas snapshot (lines, fills, fan shading, range edges, "last stored price" divider and label).
- Each animation frame redraws the axes plus only the revealed portion of the plot-area copy. No clip hook requiring Chart.js to redraw every frame, no `chart.update()` per frame, and one animation loop at a time.
- Constants: `REVEAL_HISTORY_MS = 800`, `REVEAL_FORECAST_MS = 700`, `easeOutQuad`.
- **History:** 800 ms ease-out on ticker or interval change.
- **Forecast:** 700 ms from the divider only when a new forecast is drawn.
- **Interval change while a forecast is shown:** history reveals left→join, then forecast reveals join→right.
- Axes are visible throughout; values and scales do not change during the reveal.
- No animation on hover, resize, view switch, or `prefers-reduced-motion`; a new selection cancels with no leftover clip. An interaction guard finishes an in-progress reveal immediately only when a reveal is running.

### Ticker-change value fade (`frontend/js/app.js`)

- On ticker change, stock-dependent values (name, price, price note, four figures and their explanations, outlook headline/copy, range, losses and terms) fade out ~120 ms, swap, then fade in 250 ms with the four figures staggered by 50 ms each and at most a 4 px rise.
- Opacity and transform only, so layout does not jump. Old values stay under the old name while fading out; new values never appear under a mismatched name. While new data is in flight, placeholders or "—" / a loading note are shown.
- `state.stockTransitionToken` cancels mid-fade animations and ignores late fade promises; `AbortController` + request IDs ignore late API responses; `pulseValue` is suppressed on fade targets during the transition window.
- `aria-hidden` is applied during the fade and removed once settled, so screen readers hear the final values once rather than each intermediate step.
- Works alongside the chart reveal; skipped entirely under `prefers-reduced-motion`.
- Constants: `STOCK_FADE_OUT_MS = 120`, `STOCK_FADE_IN_MS = 250`, `STOCK_FADE_STAGGER_MS = 50`, `STOCK_FADE_RISE_PX = 4`.

### Expand-in-place detail controls

- Native `<details>/<summary>` markup is preserved for `#screener-maths`, `#forecast-maths`, `.full-assumptions` and Method "See the maths" blocks.
- `initAnimatedDetails()` wraps non-summary content and animates height and opacity (~250 ms ease-out, no delay) via the Web Animations API where CSS cannot; CSS handles arrow rotation and closed visibility.
- Mid-animation reversal is clean with no stuck height; keyboard `Enter`/`Space` work; no animation under `prefers-reduced-motion`. Method links are unchanged.

### Initial load

Both chart wrappers start hidden and no chart is rendered on page load. The ticker dropdown starts on a disabled placeholder; no ticker is auto-selected and no prices are auto-loaded. Initial load, forecast fan chart, model change, resizes and error/empty/stale responses stay unanimated.

## Content and trust rules

- Exact disclaimer: **"Statistical simulation tool, not investment advice."**
- Show model assumptions and that the range starts from the **last available stored price**, not a live quote.
- Show last available data date and data age (`last_data_date`, `data_age_days`) after forecast runs.
- Show fixed-seed note (default seed 42): identical inputs produce the same simulated range.
- Show backtest context as historical calibration, not a guarantee.
- Show 95% VaR and 95% CVaR from `/forecast/{ticker}` labelled as model estimates, formatted as `<currency> <amount> (<pct>% of S0)`. Positive values indicate estimated loss relative to `S0`; these are not a maximum possible loss.
- No buy/sell calls, no target prices, no "good/bad" red-green semantics.
- GBM is the default benchmark; GARCH(1,1) is optional and never presented as superior.

## Tail-risk display

- **Source fields:** `summary.var_95`, `summary.cvar_95`, `summary.var_95_pct_of_s0`, `summary.cvar_95_pct_of_s0` and `currency` from `/forecast/{ticker}` (same fields for GBM and GARCH).
- **Location:** `#forecast-maths` expandable details in the Stock-view summary panel, in a neutral "Tail-risk estimates (95% of S0)" block; the headline outlook also shows bad-case 20-day VaR and CVaR.
- **Format:** `95% VaR (model estimate)` and `95% CVaR (model estimate, average of worst 5%)`; values rendered with IBM Plex Mono/tabular numerals and `textContent` only.
- **State:** reset to a dash when the forecast view is cleared on ticker/model change, error or initial load.
- **Wording:** "Positive values indicate estimated loss relative to the last available price. These are model estimates, not a maximum possible loss." No red/green profit-loss colouring.
- **Near-GBM note:** when a GARCH run has `alpha + beta < 0.01`, `assumptions.garch_near_gbm_note` is shown in `#garch-near-gbm-note` (`textContent` only): "GARCH persistence (alpha + beta) is below 0.01, so the result is nearly the same as GBM for this window." Hidden by default, for GBM, and for fits at or above the threshold; cleared when the forecast view resets.

## Backtest context shown in UI

Static figures (source/date labeled in UI):
- Source: `RESULTS.md` (GBM Engine Results, run date 2026-12-22)
- 10 NSE stocks, 20 trading-day horizon, 5-day step, 1,930 origins (2021-12-01 to 2026-11-30), 10,000 simulations/origin, drift 0.0, trailing 252-day adjusted-close volatility (no lookahead)
- 90% band coverage: **90.2073%** (1,741/1,930)
- 50% band coverage: **51.4508%**
- Tails: 72 below p05 (3.7306%), 117 above p95 (6.0622%)
- Median MAPE **4.7336%** vs no-change baseline **4.7264%** (median did not beat the baseline)
- 2026 coverage reported separately: **83.41%** (410 origins; partial-year sample, not used for tuning)
- Interval score: **26.6235%** of S0 (GBM baseline)
- GARCH comparison: GARCH(1,1) did not improve on GBM under the pre-fixed criterion; source `GARCH_RESULTS.md` (run date 2026-12-22).
- Merton comparison (Method block 03): 920 aligned later origins; Merton passed 1 of 3 fixed criteria; source `MERTON_RESULTS.md` (not integrated into the API/dashboard).

## Screener metrics display

- **Source:** one cached `GET /screener` request on page init (`api.getScreener()`); no refetch on ticker changes. The Stock-view panel shows only the row matching the ticker selector, with `as_of_date` in `#screener-meta`.
- **Rows:** 1M/1Y/5Y returns (percentage, actual `start_date` as inline hint), annualized volatility (252d), 1Y max drawdown (fixed window, with `start_date`), beta vs Nifty 50 (252d, 3 decimals), 20d 95% VaR and CVaR (GBM model estimates, `% of S0` plus `<currency> <amount> estimated loss`). VaR/CVaR values match the default `/forecast` GBM run (20d, 10,000 sims, seed 42, drift 0).
- **Unavailable values:** any `null`/non-finite metric renders exactly "Not available" (muted italic, never a partial number; "—" in compact tiles/tables). The API `reason` appears in `title` tooltips and in the "Unavailable values & event notes" block. Event `note` values (e.g. demerger return exclusion) are listed in the same block.
- **States:** loading and empty/error/503 status with migration/compute guidance from the API; ticker/model/price failures do not disturb the screener panel and vice versa. Content is hidden until a ticker with a stored row is selected.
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
- Playfair Display v40, Lato v25 and IBM Plex Mono v23 self-hosted in `frontend/vendor/fonts/` (`FONTS_VERSION.txt` + OFL licences).
- API values are rendered using `textContent` (no `innerHTML`/`outerHTML` sinks).
- Served by FastAPI from `frontend/` only (`/` and `/static`); project root, `.env` and docs are not exposed. Static JS/CSS links use `?v=9` cache-busting.
- Forecast model is user-selectable (`gbm` default, `garch` optional) and passed as `model` to `/forecast`.

## Files

```text
frontend/
  index.html                 # Three views (Stock, Screener, Method); chart wrapper hidden initially
  style.css                  # Weather Forecast tokens, transparent layout, pills, animations
  js/
    api.js                   # API requests (/symbols, /prices, /forecast, /screener)
    charts.js                # Chart.js setup, combined chart, plot-area reveal snapshot
    app.js                   # UI logic/state/events, risk map, ticker fade, details animation
  vendor/
    chart.umd.min.js         # Vendored Chart.js 4.6.3
    VERSION.txt              # Chart.js version/checksums
    fonts/
      FONTS_VERSION.txt      # Font versions, sources, licences
      playfair-display.css, lato.css, ibm-plex-mono.css + woff2
      OFL-PlayfairDisplay.txt, OFL-Lato.txt, OFL-IBMPlex.txt
      newsreader.css, ibm-plex-sans.css, inter/  # Prior implementation reference, unused
```
