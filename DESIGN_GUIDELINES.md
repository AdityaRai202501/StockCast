# StockCast Design Guidelines

## 1. Document Overview

**File:** `DESIGN_GUIDELINES.md` (project root)
**Status:** Design specification / single source of truth for frontend visual and UX direction.
**Scope:** Visual design, UI/UX principles, component styling, layout, typography, colour system, chart design, view architecture, motion, responsive behaviour, accessibility, UI states, and implementation constraints for the StockCast dashboard.

### Purpose

This document defines the approved design direction for StockCast's frontend. It is detailed enough for another AI coding agent or developer to implement or extend the dashboard without rediscovering the visual direction.

### How to use this document

- Treat this as the **design source of truth** for future frontend UI work.
- Read existing project context before implementing: `PROJECT_CONTEXT.md`, `docs/frontend-design.md`, and the current `frontend/` files.
- Distinguish **implemented behaviour** (current code) from **design requirements / future enhancements** (target state in this document).
- Do not invent features, APIs, or statistical results.

### Current implementation snapshot (verified 2026-12-27)

The approved Weather Forecast direction below is **implemented** in the local dashboard (plain HTML/CSS/JS + Chart.js, served by FastAPI):

- Files: `frontend/index.html`, `frontend/style.css`, `frontend/js/api.js`, `frontend/js/charts.js`, `frontend/js/app.js`.
- Chart.js 4.6.3 vendored locally (`frontend/vendor/chart.umd.min.js`, version/checksum in `frontend/vendor/VERSION.txt`).
- Self-hosted Playfair Display v40, Lato v25, IBM Plex Mono v23 (`frontend/vendor/fonts/`, versions/sources in `FONTS_VERSION.txt`, OFL licences included). Older Newsreader / IBM Plex Sans / Inter files remain for prior implementation reference only and are not used.
- Three views (`Stock`, `Screener`, `Method`) selected via masthead nav links `#stock`, `#screener`, `#method`.
- Weather Forecast tokens are implemented in `frontend/style.css`: `#020305` canvas, transparent cards/tiles/notes, `#FF4E1B` accent, `#EDF0F5` primary text, 24 px invisible layout grid, pill-shaped selects/buttons only. The older Mineral Ivory design and earlier Graphite/Teal, Tokyo Night and Light Paper themes are **historical only** and no longer in the UI.
- Motion: plot-area chart reveal from an off-screen full-canvas snapshot (800 ms history, 700 ms forecast, `easeOutQuad`), ticker-change value fade (120 ms out / 250 ms in, 50 ms figure stagger, ≤4 px rise), and ~250 ms expand-in-place `<details>` height/opacity animation; all disabled under `prefers-reduced-motion`. Chart.js animation is off.
- Functionality to preserve: historical price retrieval, GBM default and optional GARCH(1,1) simulations, forecast percentile data, API currency formatting, fixed-seed reproducibility, data-age information, backtest context, 95% VaR/CVaR model estimates, 50-stock screener metrics and risk map, loading/error/empty states (404/422/503/network), stale-request protection, and existing API contracts.
- Safe rendering is required: API-provided values are rendered with `textContent` (no `innerHTML` for API data).

---

## 2. Product Identity and Design Direction

### Product identity

**Technical quantitative research dashboard, framed like a weather forecast for stocks.**

StockCast presents historical prices and simulated price ranges as analytical research outputs. The interface should feel measured, inspectable, and trustworthy while using the familiar visual language of a weather forecast (outlook, likely range, bad-case loss).

### Approved design direction

| Dimension | Approved direction |
|---|---|
| Primary palette | Dark Weather Forecast (`#020305` canvas, `#FF4E1B` accent, `#EDF0F5` text) |
| Typography | Editorial serif titles + clean body face + monospaced figures |
| Layout | Analytical dashboard with an invisible 24 px layout grid and transparent cards |
| Visual character | Minimal, precise, calm, structured, data-focused, high-contrast dark |

The interface should combine the **visual discipline of an editorial research publication** with the **usability of a modern technical analytics dashboard**.

### It must look like

- A research instrument for exploring price history and simulation ranges.
- A calm, structured, dark workspace where charts, assumptions, and validation context are easy to inspect.
- A weather-style outlook with clear ranges and plain-language explanations, backed by visible numbers.

### It must NOT look like

- A conventional stock trading terminal.
- A generic fintech dashboard.
- A cryptocurrency trading platform.
- A neon-themed developer dashboard or a glassmorphism showcase.
- A publication-style article or report website.

### Design intent

- Prioritise evidence and uncertainty over excitement.
- Make model assumptions and data limitations visible at the point of interpretation.
- Keep the UI quiet enough that the charts and numbers carry the meaning; the orange accent is reserved for emphasis and primary actions.

---

## 3. Design Principles

1. **Data first.** Charts, ranges, inputs, and assumptions are the primary content.
2. **Calm precision.** Use restrained colour, stable alignment, and clear hierarchy.
3. **Editorial + technical.** Playfair Display gives structure; Lato and IBM Plex Mono give data clarity.
4. **Honest uncertainty.** Simulated ranges are possibilities, not predictions or advice.
5. **No persuasion.** No buy/sell cues, no targets, no performance hype.
6. **Consistent semantics.** Colours and components communicate meaning consistently across the UI; selection and status never rely on colour alone.
7. **Accessible by default.** Contrast, keyboard focus, labels, touch targets, and non-colour cues are required.
8. **Incremental change.** Redesign preserves existing working behavior and API contracts.

---

## 4. Colour System

### 4.1 Weather Forecast (approved primary palette)

The Weather Forecast dark palette is the approved design direction. Use semantic tokens; do not hard-code ad hoc colours in components.

| Token | Hex / value | Purpose |
|---|---|---|
| `Canvas` | `#020305` | Main background |
| `Card` / `Inset` | `transparent` | Panels, tiles and inset notes (no fill, no heavy shadow) |
| `Text` | `#EDF0F5` | Primary text, historical price line, CVaR marker |
| `Text Secondary` | `#C3C9D2` | Supporting body text |
| `Text Muted` | `#A7ADB7` | Metadata and labels |
| `Accent` | `#FF4E1B` | Primary actions, active controls, forecast median, risk bars |
| `On Accent` | `#020305` | Text on accent fill |
| `Border` | `#59534A` | Dividers and boundaries |
| `Chart Grid` | `rgba(237, 240, 245, 0.06)` | Chart gridlines |

#### CSS token mapping (implemented)

```css
:root {
  --color-canvas: #020305;
  --color-card: transparent;
  --color-inset: transparent;
  --color-text: #EDF0F5;
  --color-text-secondary: #C3C9D2;
  --color-text-muted: #A7ADB7;
  --color-accent: #FF4E1B;
  --color-on-accent: #020305;
  --color-border: #59534A;
  --chart-grid: rgba(237, 240, 245, 0.06);
  --color-history: #EDF0F5;
  --color-median: #FF4E1B;
  --band-90: rgba(255, 78, 27, 0.20);
  --band-50: rgba(255, 78, 27, 0.40);
  --band-edge-90: rgba(255, 78, 27, 0.55);
  --band-edge-50: rgba(255, 78, 27, 0.75);
}
```

### 4.2 Chart colours

Chart colours must be semantic and readable without relying on colour alone. Use labels, legend entries, line styles/opacity differences, and tooltips.

| Chart element | Visual treatment | Token / guidance |
|---|---|---|
| 90% prediction interval (`p05`–`p95`) | Translucent orange fill + subtle boundary | `--band-90`, `--band-edge-90` |
| 50% prediction interval (`p25`–`p75`) | Stronger translucent orange fill + boundary | `--band-50`, `--band-edge-50` |
| Median (`p50`) | Solid orange line | `--color-median` (`#FF4E1B`) |
| Historical price | Solid white line | `--color-history` (`#EDF0F5`) |
| Gridlines | Subtle horizontal lines | `--chart-grid` |
| Axes/labels | Secondary / muted text | `--color-text-secondary` / `--color-text-muted` |
| Join divider & "last stored price" label | Neutral mark at day 0 | `--color-text-muted` |

#### Chart readability rules

- The 90% and 50% bands must remain visually distinct against the `#020305` canvas.
- The median must be the clearest forecast line.
- Historical and forecast regions must be visually distinguishable via the divider/label at the last available price.
- Do **not** use red/green to encode gain/loss or good/bad outcomes.
- Do **not** add unnecessary indicators (moving averages, buy/sell markers, signal arrows).

### 4.3 Colour usage rules

- Use `Accent` only for primary actions, active selections, focus, forecast median and key chart/risk emphasis.
- Keep large areas calm (`Canvas` + transparent cards); avoid saturated blocks and gradients.
- Risk-map bars are solid or ≥60% opacity orange on one shared scale; the CVaR tick is thin `#EDF0F5` so position, number and opacity carry the meaning.
- Ensure text contrast is accessible (WCAG AA target: at least 4.5:1 for normal text).
- Do **not** reintroduce the previous Mineral Ivory, Graphite/Teal, Tokyo Night or Light Paper palettes as design options.

---

## 5. Typography System

### 5.1 Typeface roles

Use three typefaces with clear roles.

| Typeface | Purpose |
|---|---|
| Playfair Display | Brand identity, page titles, stock name, outlook and section headlines (24 px and above) |
| Lato | Navigation, controls, labels and body text |
| IBM Plex Mono | Prices, percentages, dates, statistical values and ticker symbols (including `₹` via latin-ext) |

### 5.2 Type scale

| Element | Size / Line Height | Weight |
|---|---:|---:|
| Page heading (serif) | 32 / 40 px | 700 |
| Section heading (serif) | 24 / 30 px | 700 |
| Brand name | 24 / 30 px | 700 |
| Outlook headline (serif) | 24 / 32 px | 700 |
| Body | 14 / 22 px | 400 |
| Field label | 12–14 / 18 px | 400–700 |
| Large figure | 28–32 / 36 px | 500 |
| Data value | 14–18 px | 400–700 |

Body text must be at least **14 px**; buttons must be at least **40 px** high.

### 5.3 Typography rules

- Use **tabular numerals** for financial and statistical values (`font-variant-numeric: tabular-nums`).
- Use monospaced fonts selectively (data values, tickers, dates, percentages, ranges), not for all UI text.
- Maintain strong typographic hierarchy through size, weight, spacing, and colour (not decoration).
- Keep line lengths readable in explanatory panels (≤ ~80 characters in the Method view).
- Use `Text` for primary content, `Text Secondary` for support text, `Text Muted` for metadata.

### 5.4 Font implementation (implemented)

Self-hosted woff2 fonts with no external CDN dependency. Version, source and licence records are in `frontend/vendor/fonts/FONTS_VERSION.txt`; SIL OFL 1.1 licences are included (`OFL-PlayfairDisplay.txt`, `OFL-Lato.txt`, `OFL-IBMPlex.txt`). System-font fallbacks are defined in `frontend/style.css` and `frontend/js/charts.js`. Legacy Newsreader, IBM Plex Sans and Inter files remain for prior implementation reference only.

---

## 6. Spacing and Layout

### 6.1 Layout system

- Analytical dashboard layout (not a marketing page or article).
- Invisible layout grid: **24 px** between sections and columns.
- Maximum content width: **1600 px**.
- Stock view top: two equal columns (`#controls-panel` + `#forecast-controls-panel` left, `#stock-summary-section` right), aligned at the top; combined chart full width below.
- Method view from **1200 px up**: one 2-column grid with 24 px column gap (01 left / 02 right; 03 left / 04 Limitations right), right blocks sharing the same x and row tops aligned; below 1200 px stack 01 → 02 → 03 → 04.
- Charts receive high visual priority; avoid floating cards and shadows.

### 6.2 Spacing scale

| Token / step | Value | Typical use |
|---|---:|---|
| `space-1` | 4 px | Tight icon/label gaps |
| `space-2` | 8 px | Compact control spacing |
| `space-3` | 16 px | Internal panel spacing |
| `space-4` | 24 px | Main gutters / section spacing |
| `space-5` | 32 px | Major section separation |

### 6.3 Borders and radii

| Element | Radius / border treatment |
|---|---|
| Layout grid / panels | 12 px, transparent |
| Inner elements / tiles | 8 px, transparent |
| Selects and buttons | 999 px (pill) |
| Dividers/boundaries | 1 px subtle border (`--color-border`) |

Only selects and buttons are pill-shaped. Avoid shadows and decorative effects; structure comes from alignment, spacing and hairline dividers.

### 6.4 Visual alignment

- Align labels, inputs, chart edges, and metric columns to the grid.
- Keep numeric values consistently tabulated in metric rows.
- Pair tops must align exactly in two-row grids (Stock top and Method).

---

## 7. Dashboard Information Architecture

### 7.1 Views

| View | Hash | Purpose |
|---|---|---|
| Stock | `#stock` | Ticker selection, outlook, stock summary metrics, combined history + forecast chart, reliability, assumptions, external company updates |
| Screener | `#screener` | Risk map (default) and full sortable metrics table for all 50 stocks with filters |
| Method | `#method` | Plain-language backtest context, GARCH and Merton comparisons, limitations, disclaimer |

The masthead holds the `StockCast` brand, view nav, quick ticker search (filters ticker options in Stock view and the ticker filter in Screener view), and header data date.

### 7.2 Stock view hierarchy

1. **Top grid (two equal columns):**
   - Left: `STOCK` controls (ticker select, `1M/6M/1Y/5Y` interval buttons, stock name, last stored close, note/status) above `FORECAST CONTROLS` (outlook headline/copy, likely range, bad-case loss with `#outlook-var-label` following displayed forecast days, day chips `5/10/20/30`, model select, trading-days input, "Run forecast" button, status and field hint).
   - Right: "The numbers behind the range" (`#stock-summary-section`) with four plain-language metric tiles (volatility, VaR 95% bad-case loss, beta vs Nifty 50, 1Y return), info marks, reliability mini with Method link, `#screener-maths` expandable stored metrics and footnotes, and a separate "Unavailable values & event notes" block.
2. **Price history & model range** (`#prices-panel`): one combined chart of adjusted closes + simulated `p05/p25/p50/p75/p95`, divider at last stored price, plain legend, status line, footnotes (different time scales, seed 42, median is a model output).
3. **Two-column details grid:** "How reliable is this?" (plain-language summary, `9/10` overall / `8/10` in 2026, Method link, near-GBM note, `#forecast-maths` expandable inputs and 95% VaR/CVaR tail-risk estimates) and "What this model cannot tell you" (data-age warning, "Full assumptions" expandable details, limitations list).
4. **Company updates (external):** official NSE announcement links derived from the selected symbol; StockCast does not rewrite or summarise filings.

### 7.3 Screener view

- Tabs: **Risk map** (default) and **Full table ▸**; shared filters (ticker search, max volatility %, max beta, min 1Y return %, Clear filters), count and as-of date.
- **Risk map:** all 50 stocks; one VaR bar per row (length ∝ VaR on a shared scale equal to the largest CVaR across all 50 stocks, unchanged by filtering) plus a thin `#EDF0F5` CVaR marker, VaR number on the same line as bar/ticker, and plain CVaR / swings / beta / 1Y return numbers. Default sort VaR high→low; all columns sortable via headers. Legend includes the white tick = average of the worst 1 in 20 (CVaR); copy uses "bad-case 20-day loss" and omits any "No red/green good-bad colour..." sentence. Clicking/keyboard-activating a row opens that stock's Stock view.
- **Full table:** nine sortable columns; "Not available" always sorts last, shows in cell tooltips and a separate unavailable-values block; horizontal scroll contained to the table.

### 7.4 Method view

From 1200 px up, one 2-column grid with 24 px column gap: `01 Backtest on past data` left / `02 Optional GARCH comparison` right; `03 GBM vs Merton (same 920 dates)` left / `04 Limitations` right. Right-block x positions match and row tops align exactly. Block 03's table and footnote fit the left column without horizontal scrolling; the full-width disclaimer sits below the grid. Below 1200 px, blocks stack `01 → 02 → 03 → 04`. Text lines stay ≤ ~80 characters and all documented figures from `RESULTS.md`, `GARCH_RESULTS.md` and `MERTON_RESULTS.md` are preserved. Method links (`href="#method"`) in the Stock view are unchanged.

### 7.5 Items not implemented

Dedicated market/exchange selector, company profiles, and full masthead navigation beyond the three view links are **future enhancements** and must not be assumed present.

---

## 8. Component Guidelines

Every interactive component must define: **Default**, **Hover**, **Active/selected**, **Disabled**, and **Keyboard focus**. Selection and status must never depend on colour alone.

### 8.1 Component specifications

| Component | Purpose | Appearance | Behavior / content | States / notes |
|---|---|---|---|---|
| Masthead & view nav | Product identity and view switching | Transparent, serif brand name, pill nav links, quick search, header data date | `Stock` / `Screener` / `Method` links (`#stock`, `#screener`, `#method`); quick search filters ticker options or screener ticker field | Focus visible on links/controls |
| Primary button | Run simulation | Accent-filled (`#FF4E1B`), `#020305` text, pill | Label "Run forecast" | Hover/active/disabled/focus; ≥40 px high |
| Secondary button | Filters / tab actions | Transparent with `Border`, pill | "Clear filters", risk-map / full-table tab pills | Active state uses text/weight/aria-selected in addition to accent |
| Ticker selector | Choose equity ticker | Pill select, transparent, subtle border, label above | Populated from `/symbols`; disabled placeholder on load; market/currency in option labels | Default/hover/focus/disabled/error |
| Model selector | Choose simulation model | Same pill selector styling | `GBM (default benchmark)`, `GARCH(1,1) — variance-target QMLE (optional)`; no "superior" claim | Changing model invalidates stale forecast view until rerun |
| Interval / day chips | Set history range and horizon | Pill button groups with `aria-pressed` and `.is-active` | Intervals `1M/6M/1Y/5Y` (1Y default); day chips `5/10/20/30` | Selected state obvious without colour |
| Forecast horizon input | Custom horizon | Numeric input, label `Trading days (1–60)`, default 20 | Invalid input shows 422/validation message | Disabled/loading handled without layout jump |
| Identity / metric displays | Show key values | Serif stock name, mono tabular figures, transparent tiles with `i` info marks | Last stored close, four metric tiles with plain-language copy and technical term, outlook range and bad-case loss | "—" / "Not available" for missing values; no color-only status |
| Chart panel | Contain combined chart | Transparent, 12 px grid, plain legend, status line, footnotes | History + forecast fan, divider at last stored price | Loading/empty/error states; chart remains primary |
| Risk map | Compare 50 stocks | One row per ticker, orange VaR bar + white CVaR tick, plain numbers | Shared CVaR scale; default VaR desc; sortable headers; row opens Stock view | Position + number + opacity carry meaning; no red/green |
| Expand-in-place details | Show maths / assumptions | Native `<details>/<summary>` with rotating arrow and hint | `#screener-maths`, `#forecast-maths`, `.full-assumptions`, Method "See the maths" blocks | ~250 ms height/opacity animation; reduced-motion instant |
| Tail-risk block | Explain 95% VaR/CVaR | Neutral list rows, mono tabular values | `<currency> <amount> (<pct>% of S0)`, positive = estimated loss, not a maximum | Rendered via `textContent` |
| Data-age warnings | Flag stale/non-live data | Warning banner / `i` indicator + factual text | Last available data date and age; forecast starts from last stored price | Text/marker required, not colour only |
| Loading indicators | Show in-progress work | Subtle text/sweep status, calm motion | Loading symbols/prices/forecast/screener | Stale responses ignored |
| Error and empty states | Explain missing/unavailable data | Clear factual message block | 404/422/503/network/empty | Never blame user harshly; actionable |

### 8.2 Control behavior rules

- **Default:** clearly visible boundary and label.
- **Hover:** subtle background/border change; no dramatic animation.
- **Active/selected:** visible border/fill/weight change and text/`aria-pressed`/`aria-selected`; never colour alone.
- **Disabled:** reduced contrast/opacity but still legible.
- **Keyboard focus:** always show a visible focus ring with sufficient contrast.

---

## 9. Chart Design Guidelines

### 9.1 Combined historical price and forecast chart

**Purpose:** show observed adjusted-close history and the simulated range in one view, with the boundary between them clearly marked.

**Implementation (verified):** Chart.js 4.6.3 line chart of `adj_close` from `/prices/{ticker}` (intervals `1M/6M/1Y/5Y`, `1Y` default) joined to `p05/p25/p50/p75/p95` from `/forecast/{ticker}`; vertical divider and "last stored price" label at day 0; y-axis includes API-provided currency. Plain legend limited to `Price history`, `Model median`, `Likely range (9 of 10)`; tooltips show trading day, median, 50% interval and 90% interval with 2 decimals.

**Requirements:**

- Display adjusted-close price history with a restrained white line (`#EDF0F5`) and subtle horizontal gridlines.
- Preserve all five percentiles: `p05`, `p25`, `p50`, `p75`, `p95`.
- 90% band (`p05`–`p95`): translucent orange fill + subtle boundary; 50% band (`p25`–`p75`): stronger translucent orange fill + boundary; median (`p50`): solid orange line.
- Mark the transition from historical observation to forecast (day 0 / last available stored price).
- Clearly label the X-axis as trading days after the last available price and use API-provided currency on values/axis.
- Keep the legend limited to three keys; tooltips display trading day, median, 50% interval and 90% interval to 2 decimals.
- No volume bars, candlesticks, buy/sell markers, moving averages or extra indicators.

### 9.2 Reveal and motion

- Chart.js animation is **off** (`animation: false`). The finished chart is rendered once and kept as an off-screen full-canvas snapshot (lines, fills, fan shading, range edges, divider and label).
- Each frame redraws the axes plus only the revealed plot-area portion from that snapshot. No clip hook requiring Chart.js redraw per frame, no `chart.update()` per frame, one animation loop at a time.
- Constants in `frontend/js/charts.js`: `REVEAL_HISTORY_MS = 800`, `REVEAL_FORECAST_MS = 700`, `easeOutQuad`.
- History reveals 800 ms ease-out on stock/interval change; forecast reveals 700 ms from the divider only when a new forecast is drawn; interval change while a forecast is shown reveals history left→join, then forecast join→right.
- Axes stay visible throughout; values and scales do not change. No animation on hover, resize, view switch or `prefers-reduced-motion`; a new selection cancels with no leftover clip. An interaction guard finishes an in-progress reveal immediately only when a reveal is running.

### 9.3 Chart interaction and accessibility

- Tooltip content must be plain-language and factual.
- Do not rely on hover alone for critical values; summary metrics must be available in text.
- Use sufficient contrast for lines, labels, and gridlines.
- Maintain responsive chart sizing without clipping labels or legend (hidden wrappers are revealed and resized before their first data update).

---

## 10. Statistical Trust and Content Rules

This section is mandatory. StockCast is a **statistical simulation platform, NOT an investment-advisory application**.

The UI must always preserve these rules:

1. Display the disclaimer: **"Statistical simulation tool, not investment advice."**
2. Never display buy/sell recommendations.
3. Never display target prices.
4. Never imply that simulated prices are guaranteed.
5. Clearly distinguish historical observations from simulated outcomes.
6. State that the forecast begins from the last available stored price, not a live quote.
7. Display the last available data date.
8. Display data age in days.
9. Explain the selected model and its assumptions.
10. Disclose the fixed random seed (default seed 42).
11. Explain that identical inputs produce the same simulated range.
12. Present backtest results as historical calibration, not a guarantee.
13. Never use red/green good/bad semantics.
14. Use neutral, factual language throughout the interface.

### Copy guidance

Use language like:
- "simulated range", "likely range (9 of 10 simulations)"
- "model assumptions", "historical calibration", "last stored price"
- "bad-case loss", "Avg. worst 1 in 20 (CVaR)"
- "may end below / above" (probabilistic, neutral)

Avoid language like:
- "buy", "sell", "strong buy", "target", "bad-day loss" (use "bad-case 20-day loss")
- "will reach", "guaranteed", "safe", "undervalued/overvalued"
- "bullish/bearish" styling cues based on red/green

---

## 11. Existing Model and Backtest Context

### 11.1 Model context (existing, verified)

- **GBM is the current default model and benchmark.**
- **GARCH(1,1) is optional** and must not be presented as a superior model.
- Model decision (2026-12-22): GBM remains default; neither full nor variance-target QMLE improved on GBM under the pre-fixed criterion.
- Model decision (2026-12-25): Merton jump-diffusion is optional and not adopted; it passed only 1 of 3 pre-fixed criteria and is **not integrated into the API/dashboard** (Method block 03 documents the comparison from `MERTON_RESULTS.md`).
- API/dashboard forecast supports `model=gbm` (default) and `model=garch` (optional). This does not change the adoption decisions.

### 11.2 Existing GBM backtest information (use accurately)

| Metric | Value |
|---|---|
| Universe | 10 NSE stocks |
| Horizon | 20 trading days |
| Step | 5 days |
| Backtest origins | 1,930 |
| Simulations per origin | 10,000 |
| Period | 2021-12-01 to 2026-11-30 |
| 90% interval coverage | 90.2073% |
| 50% interval coverage | 51.4508% |
| Median MAPE | 4.7336% |
| No-change MAPE | 4.7264% |
| Interval score (% of S0) | 26.6235% |

Additional existing context (from `RESULTS.md`, keep factual): tails were 72 below p05 (3.7306%) and 117 above p95 (6.0622%); 2026 coverage reported separately was 83.41% (410 origins, partial-year sample, not used for tuning).

### 11.3 Required interpretation

- Clearly explain that the **median forecast did not outperform the no-change baseline on MAPE** (4.7336% vs 4.7264%).
- Document that **GARCH did not improve on GBM** under the pre-fixed criterion, and **Merton did not beat GBM** on the 920 aligned later origins.
- Present these as historical calibration/validation results, not live performance guarantees.
- Do not silently change these figures or imply that they represent live performance.

### 11.4 Tail-risk additions

- `/forecast/{ticker}` includes `summary.var_95`, `summary.cvar_95`, `summary.var_95_pct_of_s0` and `summary.cvar_95_pct_of_s0` for both GBM and GARCH(1,1). The Stock-view outlook and `#forecast-maths` tail-risk block display them as model estimates, positive = estimated loss, not a maximum possible loss.
- Historical VaR breach checks on the same 1,930 origins: GBM 72 (3.7306%), GARCH full QMLE 83 (4.3005%), GARCH variance-target QMLE 85 (4.4041%); pooled non-overlapping Kupiec p-values 0.158185, 0.753518 and 0.753518. Descriptive mean realised loss vs mean predicted CVaR on breach days: 12.4537% vs 11.0677% of `S0` (GBM), 11.9267% vs 10.8822% (full), 12.0531% vs 11.1881% (VT).
- A compact note (`#garch-near-gbm-note`, `textContent` only) is shown for GARCH runs when `alpha + beta < 0.01` (`GARCH_NEAR_GBM_PERSISTENCE_THRESHOLD` in `backend/api/app.py`): "GARCH persistence (alpha + beta) is below 0.01, so the result is nearly the same as GBM for this window." Hidden for GBM and for fits at or above the threshold; cleared when the forecast view resets.
- Sources: `RESULTS.md` Section 5 and `GARCH_RESULTS.md` Section 6. These do not change the fixed GBM benchmark decision.

---

## 12. Responsive Design

### Desktop (≥1200 px)

- Three-view masthead nav; horizontal configuration controls; two-column Stock top and details grids; two-column Method grid with 24 px gap and aligned row tops; wide combined chart; risk map with all columns.

### Tablet

- Stock top and details grids collapse as needed; controls wrap without crowding or overlap; charts retain readable axes and tooltips.
- Method blocks stack `01 → 02 → 03 → 04` below 1200 px.

### Mobile

- Single-column layout and stacked controls.
- Readable chart labels; touch targets at least 44 px (buttons at least 40 px high).
- Dense tables/risk map may scroll horizontally in their own containers, never the page.

### Responsive rules

- Do not hide critical assumptions, disclaimer, or data-age warnings on small screens.
- Keep chart legends readable; wrap below chart when needed.
- Preserve numeric readability (tabular numerals, adequate font size).
- Avoid horizontal page scroll except localized cases (dense table/risk map).

---

## 13. Accessibility

- Meet WCAG AA contrast target for normal text (4.5:1 minimum).
- Keyboard focus must always be visible (`--color-accent` focus ring).
- All form controls must have visible or screen-reader labels.
- Status messages use `role="status"` / `aria-live="polite"` where practical; status never depends on colour alone.
- Touch targets: minimum 44 × 44 px (buttons ≥40 px high).
- Use semantic HTML structure (headings, labels, lists, tables/definition lists, native `<details>/<summary>`, tablist/tabpanel).
- Tooltips must not be the only location for essential information.
- Risk-map rows and screener rows are keyboard-activatable buttons that open the stock view.
- Respect `prefers-reduced-motion`: disables chart plot reveal, ticker-change value fade, and details height/opacity animation.
- Ticker fade hides intermediate values with `aria-hidden` and removes it once settled, so screen readers hear final values once.

---

## 14. UI States and Error Handling

### 14.1 Required UI states

| Area | States to support |
|---|---|
| Symbols/ticker loading | Loading, loaded, empty, error |
| Price history | Loading, loaded, empty/no data, error |
| Forecast | Idle (not run), loading, loaded, invalid input, error |
| Assumptions/data age | Not loaded, loaded, stale-data warning |
| Screener / risk map | Loading, loaded, filtered empty, unavailable metrics, error |
| Global/data service | Healthy, unavailable |

### 14.2 Existing error states (must remain intact)

| State | Current/expected behavior |
|---|---|
| 404 | Ticker not found (clear message) |
| 422 | Invalid input (clear validation message) |
| 503 | Database or service unavailable |
| Network failure | Network/request failure message |
| Empty/no-data state | No symbols / no price data / no forecast run yet / no stored screener metrics |

### 14.3 State design rules

- Messages must be factual, specific, and neutral.
- Keep error messages near the affected control/panel when possible.
- Do not clear the entire page on a partial failure; preserve useful context.
- Loading states should indicate what is loading (symbols, prices, forecast, screener).
- Stale-request protection must remain: `AbortController` + request IDs and `stockTransitionToken` ensure older responses and fades cannot overwrite newer user selections.
- **Initial/reveal state:** both chart wrappers start hidden and no chart is rendered on page load; the historical + forecast chart is revealed when a ticker is selected and price rows arrive. Empty, error, ticker-change and model-change states hide the affected chart and show factual status text.

---

## 15. Technical Constraints

The approved frontend architecture remains:

- **Plain HTML**
- **CSS**
- **JavaScript**
- **Chart.js**
- **FastAPI serving the frontend**

### Constraints

- Do not propose a framework migration or new build system as part of this design specification.
- Design updates should be incremental and preserve existing working code.
- Continue using safe rendering practices for API-provided data, including `textContent`.
- Do not use `innerHTML` for API-provided values.
- Keep API contracts unchanged: `/health`, `/symbols`, `/prices/{ticker}`, `/forecast/{ticker}`, `/screener`.
- Keep Chart.js vendored locally (no CDN dependency for the chart runtime).
- Self-host fonts and document versions/licences (`frontend/vendor/fonts/FONTS_VERSION.txt`).
- No API/engine changes or backtest reruns are authorized by a UI design update.

### Implementation note (current)

The current implementation serves `frontend/` via a FastAPI static mount (`/static`) and index route (`/`); project root, `.env` and docs are not exposed. Assets use `?v=9` cache-busting to avoid stale cached JS/CSS. Design updates must not expose sensitive files or change backend API behavior.

---

## 16. Design Anti-Patterns

### Do

- Prioritise data readability.
- Use restrained colours and transparent surfaces.
- Maintain consistent 24 px grid alignment.
- Use editorial serif titles with a clear hierarchy.
- Keep charts visually dominant.
- Make assumptions and uncertainty visible.
- Use clear labels and units.
- Maintain accessible contrast and keyboard focus.

### Avoid

- Gradients, glassmorphism and excessive shadows.
- Excessively rounded cards (only selects and buttons are pills).
- Unnecessary animations; Chart.js per-frame `update()` calls.
- Red/green profit/loss styling; "good/bad" colour semantics.
- Decorative financial indicators.
- Unnecessary charts or metrics.
- Trading-terminal visual conventions and generic fintech templates.
- Inconsistent typography or reintroduced legacy palettes.

---

## 17. Implementation Roadmap (status: implemented 2026-12-27)

Phases 1–4 below are implemented in `frontend/`; Phase 5 checks were run on the local dashboard and API. This roadmap does not authorize additional code changes by itself.

### Phase 1 — Weather Forecast foundation (done)

- Dark tokens (`#020305` canvas, `#FF4E1B` accent, `#EDF0F5` text), transparent surfaces, 24 px invisible grid, pill selects/buttons added in `frontend/style.css`.
- Playfair Display v40, Lato v25, IBM Plex Mono v23 vendored as woff2 with local CSS, OFL licences and version/source records in `frontend/vendor/fonts/FONTS_VERSION.txt`.

### Phase 2 — Three views and component alignment (done)

- Masthead nav and `Stock`, `Screener`, `Method` views; two-column Stock top and details grids; Method two-column grid at ≥1200 px with aligned row tops and non-scrolling block 03 table.
- Metric tiles, plain-language copy, info marks, expand-in-place native `<details>` controls and Method links preserved.

### Phase 3 — Combined chart and motion (done)

- Combined adjusted-close + forecast fan chart with 90%/50% bands, median, divider at last stored price, plain legend and tooltips; all five percentiles, currency formatting and fixed-seed/data-age behavior preserved.
- Plot-area reveal from an off-screen snapshot (800 ms history / 700 ms forecast), ticker-change value fade (120 ms out / 250 ms in, 50 ms stagger, ≤4 px rise), and ~250 ms details animation; all respect `prefers-reduced-motion`.

### Phase 4 — Screener, risk map and trust polish (done)

- 50-stock risk map (shared CVaR scale, one VaR bar + thin CVaR tick per row, default VaR desc, sortable headers), full metrics table, filters and unavailable-reasons notes.
- Neutral, non-advisory language with exact disclaimer, assumptions, data-age, seed, tail-risk estimates and backtest context; GBM default, GARCH and Merton optional/not adopted.

### Phase 5 — Responsive/accessibility QA (done locally)

- Desktop, 1280 px, 1100 px and mobile layouts, keyboard focus, details reverse and reduced-motion checked in a local browser.
- 404/422/503/network/empty/stale-request behavior preserved; `.venv/bin/python -m pytest -q` → 41 passed (1 upstream Starlette deprecation warning).

---

## 18. Future Design Considerations

- **Market/exchange selector:** add when multi-market UX/data flow is ready (currently not a separate control).
- **Company profiles and filings summaries:** only with sourced, documented data; current external NSE links are not rewritten or summarised.
- **Additional metrics:** beta and other screener stats are computed by the backend and documented in `docs/frontend-design.md`; VaR and CVaR are model estimates (documented in `PROJECT_CONTEXT.md`, `RESULTS.md` and `GARCH_RESULTS.md`).
- **Comparison views:** may be considered later, but must preserve chart readability and non-advisory framing.
- **Design QA checklist:** add visual regression/manual checklist for chart semantics, states, and responsive behavior for future UI changes.

### Related documents

- `PROJECT_CONTEXT.md` — project goals, constraints, model decisions, and status.
- `docs/frontend-design.md` — implemented Weather Forecast frontend design documentation (historical Mineral Ivory tables superseded by this document).
- `RESULTS.md` — GBM verification and backtest results (source for backtest figures).
- `GARCH_RESULTS.md` — GARCH comparison results and decision context.
- `MERTON_RESULTS.md` — Merton jump-diffusion verification and comparison results.
