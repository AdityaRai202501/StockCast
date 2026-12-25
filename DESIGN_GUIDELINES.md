# StockCast Design Guidelines

## 1. Document Overview

**File:** `DESIGN_GUIDELINES.md` (project root)  
**Status:** Design specification / single source of truth for frontend visual and UX direction.  
**Scope:** Visual design, UI/UX principles, component styling, layout, typography, colour system, chart design, responsive behaviour, accessibility, UI states, and implementation constraints for the StockCast dashboard.

### Purpose

This document defines the approved design direction for StockCast’s frontend. It is intended to be detailed enough for another AI coding agent or developer to implement the redesign without rediscovering the visual direction.

### How to use this document

- Treat this as the **design source of truth** for future frontend UI work.
- Read existing project context before implementing: `PROJECT_CONTEXT.md`, `docs/frontend-design.md`, and the current `frontend/` files.
- Distinguish **implemented behaviour** (current code) from **design requirements / future enhancements** (target state in this document).
- Do not invent features, APIs, or statistical results.

### Current implementation snapshot (verified 2026-12-24)

The approved Mineral Ivory direction below is **implemented** in the local dashboard (plain HTML/CSS/JS + Chart.js, served by FastAPI):

- Files: `frontend/index.html`, `frontend/style.css`, `frontend/js/api.js`, `frontend/js/charts.js`, `frontend/js/app.js`.
- Chart.js 4.6.3 vendored locally (`frontend/vendor/chart.umd.min.js`, version/checksum in `frontend/vendor/VERSION.txt`).
- Self-hosted Newsreader v26, IBM Plex Sans v23, IBM Plex Mono v23 (`frontend/vendor/fonts/`, versions/sources in `FONTS_VERSION.txt`, OFL licences included). Legacy Inter files remain in `frontend/vendor/fonts/inter/` for reference but are not used.
- Mineral Ivory tokens are implemented in `frontend/style.css`; previous Graphite/Teal, Tokyo Night and Light Paper themes are **historical only** and no longer in the UI.
- Chart reveal and animation behavior: both chart wrappers start `hidden` (`#prices-chart-wrap`, `#forecast-chart-wrap`); the ticker dropdown starts at a disabled "Select a ticker" placeholder with no auto-selection/auto-load. `revealChartCanvas()` in `frontend/js/charts.js` unhides and resizes a chart when non-empty data arrives. The historical chart animates once (420 ms `easeOutQuart`) on user-driven ticker selection and interval changes (`1M/6M/1Y/5Y`) only, and is disabled under `prefers-reduced-motion`. Initial load, forecast chart, model change, resizes, error/empty/stale responses remain unanimated.
- Functionality to preserve: historical price retrieval, GBM default and optional GARCH(1,1) simulations, forecast percentile data, API currency formatting, fixed-seed reproducibility, data-age information, backtest context, 95% VaR/CVaR model estimates, loading/error/empty states (404/422/503/network), stale-request protection, and existing API contracts.
- Tail-risk display (implemented 2026-12-24): the Summary panel shows 95% VaR and 95% CVaR per forecast as `<currency> <amount> (<pct>% of S0)`, labelled model estimates, with a note that positive values indicate estimated loss and are not a maximum possible loss.
- Safe rendering is required: API-provided values are rendered with `textContent` (no `innerHTML` for API data).

---

## 2. Product Identity and Design Direction

### Product identity

**Technical quantitative research dashboard.**

StockCast presents historical prices and simulated price ranges as analytical research outputs. The interface should feel measured, inspectable, and trustworthy.

### Approved design direction

| Dimension | Approved direction |
|---|---|
| Primary palette | Mineral Ivory |
| Typography | Editorial typography combined with technical data typography |
| Layout | Analytical dashboard |
| Visual character | Minimal, precise, calm, structured, data-focused |

The interface should combine the **visual discipline of an editorial research publication** with the **usability of a modern technical analytics dashboard**.

### It must look like

- A research instrument for exploring price history and simulation ranges.
- A calm, structured workspace where charts, assumptions, and validation context are easy to inspect.
- A technical product with editorial clarity: strong hierarchy, careful spacing, readable data.

### It must NOT look like

- A conventional stock trading terminal.
- A generic fintech dashboard.
- A cryptocurrency trading platform.
- A neon-themed developer dashboard.
- A publication-style article or report website.

### Design intent

- Prioritise evidence and uncertainty over excitement.
- Make model assumptions and data limitations visible at the point of interpretation.
- Keep the UI quiet enough that the charts and numbers carry the meaning.

---

## 3. Design Principles

1. **Data first.** Charts, ranges, inputs, and assumptions are the primary content.
2. **Calm precision.** Use restrained color, stable alignment, and clear hierarchy.
3. **Editorial + technical.** Editorial typography gives structure; technical typography gives data clarity.
4. **Honest uncertainty.** Simulated ranges are possibilities, not predictions or advice.
5. **No persuasion.** No buy/sell cues, no targets, no performance hype.
6. **Consistent semantics.** Colors and components communicate meaning consistently across the UI.
7. **Accessible by default.** Contrast, keyboard focus, labels, and non-color cues are required.
8. **Incremental change.** Redesign should preserve existing working behavior and API contracts.

---

## 4. Colour System

### 4.1 Mineral Ivory (approved primary palette)

The Mineral Ivory palette is the approved light/primary design direction. Use semantic tokens; do not hard-code ad hoc colors in components.

#### Primary palette tokens

| Token | Hex | Purpose |
|---|---|---|
| `Canvas` | `#F1EEE5` | Main background |
| `Surface` | `#FAF9F5` | Primary panels |
| `Surface Muted` | `#E7E3D9` | Secondary surfaces and inputs |
| `Border` | `#D1CCC0` | Dividers and boundaries |
| `Ink` | `#242A30` | Primary text |
| `Ink Secondary` | `#555C62` | Supporting text |
| `Ink Muted` | `#737B80` | Metadata and labels |
| `Accent` | `#315C70` | Primary actions and active controls |
| `Accent Secondary` | `#527E8D` | Secondary chart elements |
| `Median` | `#242A30` | Forecast median |
| `Warning` | `#8A641F` | Warnings and stale data |
| `Error` | `#A34442` | Error messages |
| `Focus` | `#315C70` | Keyboard focus indicator |

#### CSS token mapping (design requirement)

When implemented, map the approved tokens to CSS variables (names may be finalized during implementation, but meanings must remain stable). Recommended mapping:

```css
:root {
  --color-canvas: #F1EEE5;
  --color-surface: #FAF9F5;
  --color-surface-muted: #E7E3D9;
  --color-border: #D1CCC0;
  --color-ink: #242A30;
  --color-ink-secondary: #555C62;
  --color-ink-muted: #737B80;
  --color-accent: #315C70;
  --color-accent-secondary: #527E8D;
  --color-median: #242A30;
  --color-warning: #8A641F;
  --color-error: #A34442;
  --color-focus: #315C70;
}
```

### 4.2 Chart colours

Chart colors must be semantic and readable without relying on color alone. Use labels, legend entries, line styles/opacity differences, and tooltips.

| Chart element | Visual treatment | Token / guidance |
|---|---|---|
| 90% prediction interval (`p05`–`p95`) | Very light translucent mineral blue fill | Derived from `Accent` with low opacity; clearly visible on `Surface` |
| 50% prediction interval (`p25`–`p75`) | Stronger translucent blue-grey fill | Derived from `Accent`/`Accent Secondary` with higher opacity than 90% band |
| Median (`p50`) | Solid graphite ink line | `Median` (`#242A30`) |
| Historical price | Muted mineral blue or slate line | `Accent` or `Accent Secondary` (restrained; not neon) |
| Gridlines | Subtle horizontal lines | `Border` or lighter tint; low visual weight |
| Axes/labels | Secondary text | `Ink Secondary` / `Ink Muted` as appropriate |

#### Chart readability rules

- The 90% band must remain visible against the chart surface.
- The 50% band must be visually distinguishable from the 90% band.
- The median must be the clearest forecast line.
- Historical and forecast regions must be visually distinguishable (e.g., subtle divider/marker at last available price/day 0).
- Do not use red/green to encode gain/loss or good/bad outcomes.
- Do not add unnecessary indicators (moving averages, buy/sell markers, signal arrows).

### 4.3 Dark theme (future secondary theme)

Dark mode is a **future secondary theme** (design requirement, not currently implemented).

Guidelines:
- Use **deep brown-charcoal backgrounds**.
- Use **warm off-white text**.
- Use **muted stone borders**.
- Use **softened mineral-blue accents**.
- Design dark mode **independently** while preserving the same hierarchy and chart semantics.
- Do **not** simply invert the ivory palette.
- Maintain the same meaning for percentile bands, median, warnings, errors, and focus.

Do **not** reintroduce the previous Graphite/Teal, Tokyo Night, or Light Paper themes as design options.

### 4.4 Colour usage rules

- Use `Accent` only for primary actions, active selections, focus, and key chart emphasis.
- Use `Warning` and `Error` semantically (data age/service/input issues), never for price up/down.
- Keep large areas calm (`Canvas`/`Surface`); avoid saturated blocks.
- Ensure text contrast is accessible (WCAG AA target: at least 4.5:1 for normal text).

---

## 5. Typography System

### 5.1 Typeface roles

Use three typefaces with clear roles.

| Typeface | Purpose |
|---|---|
| Newsreader | Brand identity, major headings and editorial titles |
| IBM Plex Sans | Navigation, controls, labels and body text |
| IBM Plex Mono | Prices, percentages, dates, statistical values and ticker symbols |

### 5.2 Type scale

| Element | Size / Line Height | Weight |
|---|---:|---:|
| Dashboard title | 34 / 42 px | 500 |
| Section title | 22 / 30 px | 500 |
| Panel heading | 17 / 24 px | 600 |
| Body | 14 / 22 px | 400 |
| Field label | 12 / 16 px | 500 |
| Large metric | 30 / 38 px | 500 |
| Data value | 13 / 20 px | 400 |

### 5.3 Typography rules

- Use **tabular numerals** for financial and statistical values (`font-variant-numeric: tabular-nums`).
- Use monospaced fonts **selectively** (data values, tickers, dates, percentages, ranges), not for all UI text.
- Maintain strong typographic hierarchy through size, weight, spacing, and color (not decoration).
- Avoid excessive uppercase text. Labels should be sentence case unless a small metadata context genuinely requires otherwise.
- Keep line lengths readable in explanatory panels.
- Use `Ink` for primary content, `Ink Secondary` for support text, `Ink Muted` for metadata.

### 5.4 Font implementation requirements (before implementation)

- Self-host fonts (no external font CDN dependency).
- Document exact font versions, source, checksums, and licences before implementation.
- Include licence files in the vendor font directory.
- Preserve fallbacks for system fonts if font files fail to load.

**Implementation status (2026-12-24):** implemented. Newsreader v26, IBM Plex Sans v23 and IBM Plex Mono v23 are self-hosted as woff2 in `frontend/vendor/fonts/`, with local CSS (`newsreader.css`, `ibm-plex-sans.css`, `ibm-plex-mono.css`), OFL licences and `FONTS_VERSION.txt`. System fallbacks are defined in `frontend/style.css` and `frontend/js/charts.js`.

---

## 6. Spacing and Layout

### 6.1 Layout system

- Use an analytical dashboard layout (not a marketing page or article).
- Desktop grid: **12 columns**.
- Maximum content width: **around 1440 px**.
- Main gutters: **around 24 px**.
- Internal panel spacing: **around 16 px**.
- Compact control spacing: **around 8 px**.
- Charts must receive the highest visual priority.
- Avoid excessive floating cards and shadows.

### 6.2 Spacing scale

Use a consistent spacing scale:

| Token / step | Value | Typical use |
|---:|---:|---|
| `space-1` | 4 px | Tight icon/label gaps |
| `space-2` | 8 px | Compact control spacing |
| `space-3` | 16 px | Internal panel spacing |
| `space-4` | 24 px | Main gutters / section spacing |
| `space-5` | 32 px | Major section separation |

### 6.3 Borders and radii

| Element | Radius / border treatment |
|---|---|
| Controls | 6 px radius |
| Panels | 8 px radius |
| Dividers/boundaries | 1 px subtle border (`Border`) |

- Prefer subtle borders and dividers.
- Avoid unnecessary shadows and decorative effects.
- Use shadow only if needed for separation; default should be border + surface contrast.

### 6.4 Visual alignment

- Align labels, inputs, chart edges, and metric columns to the grid.
- Keep numeric values right-aligned or consistently tabulated in metric rows.
- Maintain consistent panel padding and heading spacing.

---

## 7. Dashboard Information Architecture

### 7.1 Main dashboard hierarchy

The dashboard should follow this hierarchy (top to bottom):

1. **Masthead and navigation**
2. **Equity selection and simulation configuration**
3. **Historical adjusted-close price chart**
4. **Simulated price range fan chart**
5. **Supporting statistics**
6. **Model assumptions**
7. **Historical backtest and validation context**

### 7.2 Section responsibilities

| Section | Purpose | Key content |
|---|---|---|
| Masthead and navigation | Product identity and context | StockCast name, research-dashboard framing, disclaimer |
| Equity/configuration | User inputs for analysis | Ticker, market/exchange (when available), model, interval, horizon, run action |
| Historical chart | Observed data context | Adjusted close history, date axis, currency-labeled y-axis |
| Forecast fan chart | Simulation output | p05/p25/p50/p75/p95 range, median, forecast start marker |
| Supporting statistics | Plain-language and numeric summary | Starting price, ending-range summary, median, 95% VaR/CVaR model estimates, key inputs |
| Model assumptions | Trust and interpretation | Model selected, drift/volatility assumptions, fixed seed, last price/data-age note |
| Backtest/validation | Historical calibration context | Existing GBM backtest metrics, GARCH comparison note, source/date |

### 7.3 Current implementation mapping (verified)

| Target section | Current implementation |
|---|---|
| Masthead/navigation | Header with StockCast name/title/disclaimer/model badge (no full nav bar) |
| Equity/configuration | Ticker select, interval buttons, model select, days input, run button |
| Historical chart | Price history chart panel (`/prices/{ticker}`) |
| Forecast fan chart | Simulated range chart panel (`/forecast/{ticker}`) |
| Supporting statistics | Plain-language summary + details list + 95% VaR/CVaR model-estimate rows |
| Model assumptions | Data-age warning + assumptions box |
| Stock summary (selected ticker) | Selected-ticker label/value rows below configuration, auto-shown on ticker selection (no forecast click) |
| Screener | Lower section: filters + sortable table of all 50 stocks/8 metrics; row click selects ticker and scrolls to summary |
| Backtest/validation | Static backtest context card/text |

Items not currently implemented as full UI components (e.g., dedicated market/exchange selector, full navigation) are **design requirements / future enhancements** and must not be assumed present.

---

## 8. Component Guidelines

Every interactive component must define these states:

- **Default**
- **Hover**
- **Active/selected**
- **Disabled**
- **Keyboard focus**

Selection and status must never depend on colour alone. Use text, border weight, icon/marker, position, or shape in addition to color.

### 8.1 Component specifications

| Component | Purpose | Appearance (design requirement) | Behavior / content | States / notes |
|---|---|---|---|---|
| Masthead and navigation | Product identity and top-level orientation | Minimal top bar on `Canvas`/`Surface`; strong title hierarchy; no heavy shadow | Shows StockCast identity, dashboard title/context, disclaimer. Navigation links only if implemented; do not invent routes | Focus visible on links/controls; current implementation has header but no full nav menu |
| Primary button | Main action (run simulation) | Accent-filled (`Accent`), Ink/light text as appropriate for contrast, 6px radius, subtle border | Label: “Run forecast” (or equivalent clear action) | Hover darkens/tints slightly; active pressed state; disabled muted with reduced emphasis but readable; focus ring visible |
| Secondary button | Secondary actions/filters | `Surface Muted` or `Surface` with `Border`; Accent used for active state | Used for non-primary actions | Same 5 states; avoid competing with primary action |
| Ticker selector | Choose equity ticker | Input surface (`Surface Muted`), 1px border, 6px radius, label above | Populated from `/symbols`; starts on a disabled "Select a ticker" placeholder (no auto-selection or initial price load); shows selected ticker clearly | Default/hover/focus/disabled/error; empty/loading states must be clear |
| Market and exchange selector | Scope symbol universe | Same visual style as selector controls | Filters/selects market/exchange when data supports it | **Future enhancement** if not present; current implementation shows market/currency in ticker labels, not a separate selector |
| Model selector | Choose simulation model | Same selector styling; clear default label | Options: GBM (default benchmark), GARCH(1,1) optional. No “superior/recommended” claim for GARCH | Selected value visible; changing model invalidates stale forecast view until rerun (current behavior) |
| Historical interval selector | Set history range | Segmented buttons or compact button group | `1M`, `6M`, `1Y`, `5Y` (current) | Selected state uses border/weight/fill plus color; keyboard focus on each button |
| Forecast horizon input | Set simulation horizon | Numeric input with label and helper text | Trading days; current valid range 1–60, default 20 | Invalid input shows 422/validation message; disabled/loading handled without layout jump |
| Metric displays | Show key values | Structured label/value rows or metric blocks; tabular numerals | Starting price, last data date, volatility/drift/model inputs, range summary, 95% VaR/CVaR (labelled model estimates; positive = estimated loss; not a maximum loss) | Values use IBM Plex Mono in redesign; no color-only status meaning |
| Chart panels | Contain charts and chart metadata | `Surface` panel, subtle border, 8px radius, clear heading/subtitle | Includes title, context, chart, legend/notes | Loading/empty/error states inside panel area; chart remains primary |
| Chart legends | Identify series/bands | Compact legend with swatches/line sample + labels | Forecast legend limited to `90% range`, `50% range`, `Median` | Must not rely on color alone (labels required); swatches distinguish fill/line |
| Chart tooltips | Show point/range details | Small `Surface`/`Surface Muted` tooltip, border, compact spacing | Trading day, median, 50% interval, 90% interval; 2 decimals; API currency | Readable on all themes; no interactive clutter |
| Assumptions section | Explain model/input assumptions | Text panel/subpanel with clear heading and muted body text | Model name, volatility/drift assumptions, seed, last available price, data-age context | Must update with selected model/response; visible without scrolling past chart on desktop when possible |
| Data-age warnings | Flag stale/non-live data | Warning banner/panel using `Warning` semantic styling and icon/marker | Last available data date and age in days; forecast starts from last available price | Warning icon/label required (not color only); visible near assumptions/summary |
| Backtest validation section | Historical calibration context | Structured panel with source/date and metrics table/list | Existing GBM backtest metrics + GARCH note; historical calibration only | Include source (`RESULTS.md`/`GARCH_RESULTS.md`) and run date |
| Screener metrics (selected ticker) | Show pre-computed per-stock statistics | Structured label/value rows with tabular mono numerals; muted italic "Not available" for null values; readable notes block plus `title` tooltips | `GET /screener` cached once; 1M/1Y/5Y calendar returns with actual start date, 252d annualized volatility, fixed 1Y max drawdown, beta vs Nifty 50, 20d 95% GBM VaR/CVaR (% of S0 and absolute estimated loss) | Never show a partial number as complete; reasons/notes always readable, not tooltip-only; no red/green good-bad colouring |
| Loading indicators | Show in-progress work | Subtle spinner/skeleton/text status; calm motion only | Loading symbols/prices/forecast/screener | Must not block unrelated UI unnecessarily; stale responses ignored |
| Error and empty states | Explain missing/unavailable data | Clear message block with semantic icon/marker and next-step text | 404/422/503/network/empty cases | Never blame user harshly; keep factual and actionable |

### 8.2 Control behavior rules

- **Default:** clearly visible boundary and label.
- **Hover:** subtle background/border change; no dramatic animation.
- **Active/selected:** visible border/fill/weight change and text label; selected interval/model must be obvious without color.
- **Disabled:** reduced contrast/opacity but still legible; no pointer confusion.
- **Keyboard focus:** always show `Focus` ring/outline with sufficient contrast.

---

## 9. Chart Design Guidelines

StockCast has two major chart types. Both must prioritize readability and honest context.

### 9.1 Historical price chart

**Purpose:** show observed adjusted-close history for the selected ticker.

**Current implementation (verified):** line chart of adjusted close from `/prices/{ticker}`, interval buttons 1M/6M/1Y/5Y (1Y default), y-axis includes API-provided currency. The wrapper is hidden until a ticker is selected and data loads (`revealChartCanvas`); Chart.js animation (420 ms `easeOutQuart`) is enabled only for ticker selection and interval changes, and skipped under `prefers-reduced-motion`. No chart is shown on initial load; errors and empty responses hide the chart again.

**Design requirements:**

- Display adjusted-close price history.
- Use a restrained mineral-blue or slate line (`Accent` or `Accent Secondary`).
- Use subtle horizontal gridlines.
- Show dates on the X-axis.
- Show adjusted-close price and API-provided currency on the Y-axis.
- Avoid unnecessary visual indicators.
- No volume bars, no candlesticks, no buy/sell markers, no moving averages unless explicitly added later with evidence and documentation.

### 9.2 Forecast fan chart

**Purpose:** show simulated price-range outcomes over a selected trading-day horizon.

**Current implementation (verified):** Chart.js fan chart from `/forecast/{ticker}` with `p05/p25/p50/p75/p95`, legend limited to 90%/50%/Median, tooltip shows day/median/50%/90%, y-axis uses API-provided currency, x-axis labeled as trading days after last available price.

**Preserve all five percentiles:**

- `p05`
- `p25`
- `p50`
- `p75`
- `p95`

**Visual hierarchy:**

| Element | Percentiles | Visual treatment |
|---|---|---|
| 90% interval | `p05`–`p95` | Very light translucent mineral-blue fill + subtle boundary |
| 50% interval | `p25`–`p75` | Stronger translucent blue-grey fill + subtle boundary |
| Median | `p50` | Solid graphite ink line (`Median`) |

**Requirements:**

- Display the 90% and 50% bands with distinct translucent fills.
- Display the median as a solid graphite line.
- Mark the transition from historical observation to forecast (day 0 / last available price).
- Clearly label the X-axis as **trading days after the last available price**.
- Use API-provided currency on values/axis.
- Keep the legend limited to **90% range, 50% range, Median**.
- Tooltips must display trading day, median, 50% interval, and 90% interval.
- Format values to **two decimal places**.

### 9.3 Chart interaction and accessibility

- Tooltip content must be plain-language and factual.
- Do not rely on hover alone for critical values; summary metrics must be available in text.
- Use sufficient contrast for lines, labels, and gridlines.
- Keep animation minimal or none; avoid distracting motion. Current behavior (implemented 2026-12-24): a single 420 ms `easeOutQuart` transition on the historical chart only, triggered by ticker selection and interval changes; disabled under `prefers-reduced-motion`. Initial load, forecast chart, model change, resizes and error/empty/stale updates are instant.
- Maintain responsive chart sizing without clipping labels or legend (hidden wrappers are revealed and resized before their first data update).

---

## 10. Statistical Trust and Content Rules

This section is mandatory. StockCast is a **statistical simulation platform, NOT an investment-advisory application**.

The UI must always preserve these rules:

1. Display the disclaimer:
   **"Statistical simulation tool, not investment advice."**
2. Never display buy/sell recommendations.
3. Never display target prices.
4. Never imply that simulated prices are guaranteed.
5. Clearly distinguish historical observations from simulated outcomes.
6. State that the forecast begins from the last available price, not a live quote.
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
- “simulated range”
- “model assumptions”
- “historical calibration”
- “last available price”
- “may end below / above” (probabilistic, neutral)

Avoid language like:
- “buy”, “sell”, “strong buy”, “target”
- “will reach”, “guaranteed”, “safe”, “undervalued/overvalued” (unless backed by a documented, approved model outside current scope)
- “bullish/bearish” styling cues based on red/green

---

## 11. Existing Model and Backtest Context

### 11.1 Model context (existing, verified)

- **GBM is the current default model.**
- **GARCH(1,1) is optional** and must not be presented as a superior model.
- Model decision (2026-12-22, recorded in project docs): GBM remains default/benchmark; GARCH(1,1) is optional and not adopted because neither full nor variance-target QMLE improved on GBM under the pre-fixed criterion.
- Existing API/dashboard support (current implementation): forecast endpoint accepts `model=gbm` (default) and `model=garch` (optional). This capability does not change the adoption decision.

### 11.2 Existing GBM backtest information (use accurately)

Use the following existing GBM backtest information:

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

Additional existing context (from `RESULTS.md`, keep factual): tails were 72 below p05 (3.7306%) and 117 above p95 (6.0622%); 2026 coverage reported separately was 83.4% (partial-year sample, not used for tuning).

### 11.3 Required interpretation

- Clearly explain that the **median forecast did not outperform the no-change baseline on MAPE** (4.7336% vs 4.7264%).
- Document that **GARCH did not improve on GBM under the project's pre-fixed evaluation criterion**.
- Present these as historical calibration/validation results, not live performance guarantees.
- Do not silently change these figures or imply that they represent live performance.

### 11.4 Tail-risk additions (2026-12-24)

- The `/forecast/{ticker}` response includes `summary.var_95`, `summary.cvar_95`, `summary.var_95_pct_of_s0` and `summary.cvar_95_pct_of_s0` for both GBM and GARCH(1,1). The Summary panel displays them as model estimates, positive = estimated loss, not a maximum possible loss.
- Historical VaR breach checks on the same 1,930 origins: GBM 72 (3.7306%), GARCH full QMLE 83 (4.3005%), GARCH variance-target QMLE 85 (4.4041%); pooled non-overlapping Kupiec p-values 0.158185, 0.753518 and 0.753518. Descriptive mean realised loss vs mean predicted CVaR on breach days: 12.4537% vs 11.0677% of `S0` (GBM), 11.9267% vs 10.8822% (full), 12.0531% vs 11.1881% (VT).
- A compact Summary-panel note (`#garch-near-gbm-note`, `textContent` only) is shown for GARCH runs when `alpha + beta < 0.01` (`GARCH_NEAR_GBM_PERSISTENCE_THRESHOLD` in `backend/api/app.py`): “GARCH persistence (alpha + beta) is below 0.01, so the result is nearly the same as GBM for this window.” Hidden for GBM and for fits at or above the threshold; cleared when the forecast view resets.
- Sources: `RESULTS.md` Section 5 and `GARCH_RESULTS.md` Section 6. These do not change the fixed GBM benchmark decision.

---

## 12. Responsive Design

Documented responsive behaviour is a design requirement; current implementation already has basic responsive behavior and should be preserved/improved incrementally.

### Desktop

- Full dashboard navigation (future when navigation exists).
- Horizontal configuration controls.
- Wide charts.
- Supporting information in two columns.
- Charts receive most visual space.

### Tablet

- Reduced navigation.
- Stacked configuration groups when necessary.
- Charts retain readable axes and tooltips.
- Controls wrap without crowding or overlap.

### Mobile

- Single-column layout.
- Stacked controls.
- Readable chart labels.
- Touch targets at least 44 px.
- Dense metadata may scroll horizontally when appropriate.

### Responsive rules

- Do not hide critical assumptions, disclaimer, or data-age warnings on small screens.
- Keep chart legends readable; wrap below chart when needed.
- Preserve numeric readability (tabular numerals, adequate font size).
- Avoid horizontal page scroll except localized cases (e.g., dense table/metadata row).

---

## 13. Accessibility

- Meet WCAG AA contrast target for normal text (4.5:1 minimum).
- Keyboard focus must always be visible (`Focus` token).
- All form controls must have visible labels.
- Status messages should use appropriate live/semantic markup where practical (`role="status"` / `aria-live` already used in current implementation).
- Do not use color alone for selection, error, warning, or chart meaning.
- Touch targets: minimum 44x44 px.
- Use semantic HTML structure (headings, labels, lists, tables/definition lists as appropriate).
- Tooltips must not be the only location for essential information.
- Respect reduced-motion preferences: implemented via `prefers-reduced-motion` check in `frontend/js/charts.js`, which disables the historical chart animation.

---

## 14. UI States and Error Handling

### 14.1 Required UI states

| Area | States to support |
|---|---|
| Symbols/ticker loading | Loading, loaded, empty, error |
| Price history | Loading, loaded, empty/no data, error |
| Forecast | Idle (not run), loading, loaded, invalid input, error |
| Assumptions/data age | Not loaded, loaded, stale-data warning |
| Global/data service | Healthy, unavailable |

### 14.2 Existing error states (must remain intact)

| State | Current/expected behavior |
|---|---|
| 404 | Ticker not found (clear message) |
| 422 | Invalid input (clear validation message) |
| 503 | Database or service unavailable |
| Network failure | Network/request failure message |
| Empty/no-data state | No symbols / no price data / no forecast run yet |

### 14.3 State design rules

- Messages must be factual, specific, and neutral.
- Keep error messages near the affected control/panel when possible.
- Do not clear the entire page on a partial failure; preserve useful context.
- Loading states should indicate what is loading (symbols, prices, forecast).
- Stale-request protection must remain: older responses must not overwrite newer user selections.
- **Initial/reveal state (implemented):** both chart wrappers start hidden and no chart is rendered on page load. The historical chart is revealed when a ticker is selected and price rows arrive; the forecast chart is revealed only after a successful forecast run. Empty, error, ticker-change and model-change states hide the affected chart and show factual status text.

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
- The redesign should be incremental and preserve existing working code.
- Continue using safe rendering practices for API-provided data, including `textContent`.
- Do not use `innerHTML` for API-provided values.
- Keep API contracts unchanged.
- Preserve existing endpoints and data flow used by the dashboard (`/health`, `/symbols`, `/prices/{ticker}`, `/forecast/{ticker}`, `/screener`).
- Keep Chart.js vendored locally (no CDN dependency requirement for core chart runtime).
- Self-host fonts and document versions/licences (done: `frontend/vendor/fonts/FONTS_VERSION.txt`).

### Implementation note (current)

The current implementation serves `frontend/` via FastAPI static mount (`/static`) and index route (`/`); project root, `.env` and docs are not exposed. Assets use `?v=6` cache-busting to avoid stale cached JS/CSS. Design updates must not expose sensitive files or change backend API behavior.

---

## 16. Design Anti-Patterns

### Do

- Prioritise data readability.
- Use restrained colours.
- Maintain consistent spacing.
- Use editorial typography with a clear hierarchy.
- Keep charts visually dominant.
- Make assumptions and uncertainty visible.
- Use clear labels and units.
- Maintain accessible contrast and keyboard focus.

### Avoid

- Neon colours.
- Gradients.
- Glassmorphism.
- Excessive shadows.
- Excessively rounded cards.
- Unnecessary animations.
- Red/green profit/loss styling.
- Decorative financial indicators.
- Unnecessary charts or metrics.
- Trading-terminal visual conventions.
- Generic fintech templates.
- Inconsistent typography.

---

## 17. Implementation Roadmap (status: implemented 2026-12-24)

Phases 1–4 below are implemented in `frontend/`; Phase 5 checks were run on the local dashboard and API. This roadmap does not authorize additional code changes by itself.

### Phase 1 — Token and typography foundation (done)

- Mineral Ivory CSS tokens and semantic aliases added in `frontend/style.css`.
- Newsreader v26, IBM Plex Sans v23, IBM Plex Mono v23 vendored as woff2 with local CSS, OFL licences and version/source records in `frontend/vendor/fonts/FONTS_VERSION.txt`.
- Inter-only typography replaced with the approved type scale; existing layout structure and functionality preserved.

### Phase 2 — Component restyle (done)

- Masthead, controls, buttons, inputs, panels, statuses, and metric rows restyled with Mineral Ivory tokens.
- Existing control IDs/JS hooks preserved; interactive states (default/hover/active/disabled/focus) implemented.

### Phase 3 — Chart visual alignment and animation (done)

- Chart palette aligned to Mineral Ivory chart semantics in `frontend/js/charts.js`.
- All five percentiles, legend limits, tooltip fields, currency formatting, and fixed-seed/data-age behavior preserved.
- Both chart wrappers hidden initially; historical chart animates only on ticker selection and interval changes, respecting `prefers-reduced-motion`; forecast chart remains instant.

### Phase 4 — Content/trust polish (done)

- Copy uses neutral, non-advisory language with exact disclaimer, assumptions, data-age, seed, and backtest context.
- GARCH is labeled optional and not superior; GBM is the default benchmark.

### Phase 5 — Responsive/accessibility QA (done locally)

- Desktop/tablet/mobile layouts and keyboard focus checked in a local browser.
- 404/422/503/network/empty/stale-request behavior preserved; `.venv/bin/python -m pytest -q` → 23 passed (1 upstream Starlette deprecation warning).

---

## 18. Future Design Considerations

- **Dark theme (future secondary):** deep brown-charcoal backgrounds, warm off-white text, muted stone borders, softened mineral-blue accents; designed independently (not inverted).
- **Market/exchange selector:** add when multi-market UX/data flow is ready (currently not a separate control).
- **Masthead navigation:** only if real destinations exist (avoid placeholder nav).
- **Additional metrics:** beta and other screener stats only when computed by backend and documented; no decorative metrics. Sections 02/08 now show backend-computed beta, returns, volatility, drawdown and model-estimated VaR/CVaR (documented in `docs/frontend-design.md`); VaR and CVaR are model estimates (documented in `PROJECT_CONTEXT.md`, `RESULTS.md` and `GARCH_RESULTS.md`).
- **Comparison views:** may be considered later, but must preserve chart readability and non-advisory framing.
- **Font packaging:** done for the current set (`frontend/vendor/fonts/FONTS_VERSION.txt`, OFL licences); future additional subsets must follow the same version/licence record practice.
- **Design QA checklist:** add visual regression/manual checklist for chart semantics, states, and responsive behavior for future UI changes.

### Related documents

- `PROJECT_CONTEXT.md` — project goals, constraints, model decisions, and status.
- `docs/frontend-design.md` — implemented Mineral Ivory frontend design documentation (historical Theme A/B/C tables superseded by this document).
- `RESULTS.md` — GBM backtest results (source for backtest figures).
- `GARCH_RESULTS.md` — GARCH comparison results and decision context.
