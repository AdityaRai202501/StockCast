/*
  StockCast dashboard - page logic (Weather Forecast direction)
  What this file does:
  - Loads symbols, price history, forecast results and screener metrics from the API.
  - Updates charts and text on the page using safe DOM text updates.
  - Handles loading/error/empty states and ignores stale (old) requests.
*/

(function () {
  "use strict";

  var api = window.StockCastAPI;
  var chartsLib = window.StockCastCharts;

  // DOM elements
  var tickerSelect = document.getElementById("ticker-select");
  var modelSelect = document.getElementById("model-select");
  var daysInput = document.getElementById("days-input");
  var runForecastBtn = document.getElementById("run-forecast-btn");
  var intervalButtons = Array.prototype.slice.call(document.querySelectorAll(".interval-btn"));
  var dayButtons = Array.prototype.slice.call(document.querySelectorAll(".day-chip"));

  var globalStatus = document.getElementById("global-status");
  var pricesStatus = document.getElementById("prices-status");
  var forecastStatus = document.getElementById("forecast-status");
  var pricesMeta = document.getElementById("prices-meta");
  var forecastMeta = document.getElementById("forecast-meta");
  var pricesChartWrap = document.getElementById("prices-chart-wrap");
  var forecastChartWrap = document.getElementById("forecast-chart-wrap");
  var summaryText = document.getElementById("summary-text");
  var garchNearGbmNote = document.getElementById("garch-near-gbm-note");
  var assumptionsText = document.getElementById("assumptions-text");
  var dataAgeWarning = document.getElementById("data-age-warning");

  var stockNameEl = document.getElementById("stock-name");
  var lastPriceEl = document.getElementById("last-price");
  var lastPriceNoteEl = document.getElementById("last-price-note");
  var headerDataDate = document.getElementById("header-data-date");
  var quickSearch = document.getElementById("quick-search");
  var forecastStartTag = document.getElementById("forecast-start-tag");

  var outlookEyebrow = document.getElementById("outlook-eyebrow");
  var outlookHeadline = document.getElementById("outlook-headline");
  var outlookCopy = document.getElementById("outlook-copy");
  var outlookRange = document.getElementById("outlook-range");
  var outlookVarLabel = document.getElementById("outlook-var-label");
  var outlookVar = document.getElementById("outlook-var");
  var outlookCvar = document.getElementById("outlook-cvar");

  var tileVolatility = document.getElementById("tile-volatility");
  var tileVolatilityCopy = document.getElementById("tile-volatility-copy");
  var tileVar = document.getElementById("tile-var");
  var tileVarCopy = document.getElementById("tile-var-copy");
  var tileCvarTerm = document.getElementById("tile-cvar-term");
  var tileBeta = document.getElementById("tile-beta");
  var tileBetaCopy = document.getElementById("tile-beta-copy");
  var tileReturn = document.getElementById("tile-return");

  var detailS0 = document.getElementById("detail-s0");
  var detailSigma = document.getElementById("detail-sigma");
  var detailMu = document.getElementById("detail-mu");
  var detailDays = document.getElementById("detail-days");
  var detailSims = document.getElementById("detail-sims");
  var detailLastDate = document.getElementById("detail-last-date");
  var detailVar95 = document.getElementById("detail-var-95");
  var detailCvar95 = document.getElementById("detail-cvar-95");

  var reliabilityTestedSummary = document.getElementById("reliability-tested-summary");
  var reliabilityTestedCard = document.getElementById("reliability-tested-card");

  var stockSummarySection = document.getElementById("stock-summary-section");
  var screenerMeta = document.getElementById("screener-meta");
  var screenerStatus = document.getElementById("screener-status");
  var screenerContent = document.getElementById("screener-content");
  var screenerDetails = document.getElementById("screener-details");
  var screenerNotesBlock = document.getElementById("screener-notes-block");
  var screenerNotesList = document.getElementById("screener-notes-list");

  var screenerTableMeta = document.getElementById("screener-table-meta");
  var screenerTableStatus = document.getElementById("screener-table-status");
  var screenerTableBody = document.getElementById("screener-table-body");
  var screenerTableCount = document.getElementById("screener-table-count");
  var screenerTableNotesBlock = document.getElementById("screener-table-notes-block");
  var screenerTableNotes = document.getElementById("screener-table-notes");
  var screenerFilterTicker = document.getElementById("screener-filter-ticker");
  var screenerFilterVol = document.getElementById("screener-filter-vol");
  var screenerFilterBeta = document.getElementById("screener-filter-beta");
  var screenerFilterRet1y = document.getElementById("screener-filter-ret1y");
  var screenerClearFiltersBtn = document.getElementById("screener-clear-filters");
  var screenerSortButtons = Array.prototype.slice.call(document.querySelectorAll(".screener-sort-btn"));
  var riskMapSortButtons = Array.prototype.slice.call(document.querySelectorAll(".risk-map-head .screener-sort-btn"));

  var tabRiskMap = document.getElementById("tab-risk-map");
  var tabFullTable = document.getElementById("tab-full-table");
  var riskMapPanel = document.getElementById("risk-map-panel");
  var fullTablePanel = document.getElementById("full-table-panel");
  var riskMapBody = document.getElementById("risk-map-body");
  var riskMapFullTableLink = document.getElementById("risk-map-full-table-link");

  // Charts
  var priceChart = chartsLib.createPriceChart(document.getElementById("prices-chart"));
  // Forecast is rendered as an overlay on the main price chart.
  var forecastChart = priceChart;

  // Fixed backtest universe (matches backend/config/backtest_universe_nse10.json).
  var TESTED_RELIABILITY_STOCKS = [
    "RELIANCE.NS", "TCS.NS", "INFY.NS", "ITC.NS", "TATASTEEL.NS",
    "HDFCBANK.NS", "ICICIBANK.NS", "MARUTI.NS", "SUNPHARMA.NS", "BHARTIARTL.NS"
  ];
  var TESTED_RELIABILITY_DAYS = 20;
  var TESTED_RELIABILITY_MODEL = "gbm";

  // Simple state. Request IDs let us ignore stale responses.
  var riskSortKey = "var_95_20d_pct";
  var riskSortDir = "desc";

  var state = {
    selectedInterval: "1Y",
    latestPriceDate: null,
    latestPriceValue: null,
    latestCurrency: "",
    latestPriceTicker: "",
    pricesRequestId: 0,
    forecastRequestId: 0,
    pricesController: null,
    forecastController: null,
    screenerRows: null,
    screenerLoaded: false,
    screenerSortKey: "ticker",
    screenerSortDir: "asc",
    selectedTicker: "",
    screenerTab: "risk-map",
    stockTransitionToken: 0,
    stockTransitionAnims: [],
    stockTransitionUntil: 0,
    stockDisplayTicker: null
  };

  function setText(element, text) {
    if (element) element.textContent = text;
  }

  function setStatus(element, message, kind, loading) {
    if (!element) return;
    element.className = "status" + (kind ? " status-" + kind : "") + (loading ? " is-loading" : "");
    setText(element, message || "");
  }

  function clearStatus(element) {
    if (!element) return;
    element.className = "status";
    setText(element, "");
  }

  function setChartLoading(wrap, loading) {
    if (wrap) {
      wrap.classList.toggle("is-loading", Boolean(loading));
    }
  }

  function prefersReducedMotion() {
    return Boolean(window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches);
  }

  // Stock-switch transition timings (ms). Keep in one place.
  var STOCK_FADE_OUT_MS = 120;
  var STOCK_FADE_IN_MS = 250;
  var STOCK_FADE_STAGGER_MS = 50;
  var STOCK_FADE_RISE_PX = 4;

  function stockValueTargets() {
    return [
      { el: stockNameEl, stagger: 0 },
      { el: lastPriceEl, stagger: 0 },
      { el: lastPriceNoteEl, stagger: 0 },
      { el: tileVolatility, stagger: 0 },
      { el: tileVolatilityCopy, stagger: 0 },
      { el: tileVar, stagger: 1 },
      { el: tileVarCopy, stagger: 1 },
      { el: tileCvarTerm, stagger: 1 },
      { el: tileBeta, stagger: 2 },
      { el: tileBetaCopy, stagger: 2 },
      { el: tileReturn, stagger: 3 },
      { el: outlookEyebrow, stagger: 0 },
      { el: outlookHeadline, stagger: 0 },
      { el: outlookCopy, stagger: 0 },
      { el: outlookRange, stagger: 0 },
      { el: outlookVarLabel, stagger: 0 },
      { el: outlookVar, stagger: 0 },
      { el: outlookCvar, stagger: 0 },
      { el: forecastStartTag, stagger: 0 }
    ].filter(function (item) { return !!item.el; });
  }

  function cancelStockValueTransition() {
    state.stockTransitionToken += 1;
    var anims = state.stockTransitionAnims || [];
    anims.forEach(function (anim) {
      try { anim.cancel(); } catch (e) {}
    });
    state.stockTransitionAnims = [];
    stockValueTargets().forEach(function (item) {
      item.el.style.opacity = "";
      item.el.style.transform = "";
      item.el.style.willChange = "";
      item.el.removeAttribute("aria-hidden");
    });
    return state.stockTransitionToken;
  }

  function finishStockValueTransition(token) {
    if (token !== state.stockTransitionToken) return;
    var anims = state.stockTransitionAnims || [];
    anims.forEach(function (anim) {
      try { anim.cancel(); } catch (e) {}
    });
    state.stockTransitionAnims = [];
    stockValueTargets().forEach(function (item) {
      item.el.style.opacity = "";
      item.el.style.transform = "";
      item.el.style.willChange = "";
      item.el.removeAttribute("aria-hidden");
    });
  }

  function fadeSwapStockValues(applyValues) {
    var targets = stockValueTargets();
    if (prefersReducedMotion() || typeof Element === "undefined" || !Element.prototype.animate) {
      var token = cancelStockValueTransition();
      applyValues();
      if (token === state.stockTransitionToken) cancelStockValueTransition();
      return Promise.resolve();
    }

    // Capture current opacity before canceling any in-flight fade so an
    // interrupted transition fades out smoothly from where it stands.
    var startOpacities = targets.map(function (item) {
      try {
        var op = parseFloat(window.getComputedStyle(item.el).opacity);
        return isFinite(op) ? op : 1;
      } catch (e) {
        return 1;
      }
    });

    var token = cancelStockValueTransition();
    state.stockTransitionUntil = performance.now() +
      STOCK_FADE_OUT_MS + STOCK_FADE_IN_MS + 3 * STOCK_FADE_STAGGER_MS + 150;
    var outAnims = [];

    // Screen readers see the settled value once: hide intermediate faded states.
    targets.forEach(function (item) { item.el.setAttribute("aria-hidden", "true"); });

    targets.forEach(function (item, index) {
      var el = item.el;
      el.style.willChange = "opacity";
      var anim = el.animate([
        { opacity: startOpacities[index] },
        { opacity: 0 }
      ], { duration: STOCK_FADE_OUT_MS, easing: "ease-out", fill: "forwards" });
      outAnims.push(anim);
      state.stockTransitionAnims.push(anim);
    });

    return Promise.all(outAnims.map(function (anim) {
      return anim.finished.catch(function () { return null; });
    })).then(function () {
      if (token !== state.stockTransitionToken) return;

      // Swap only after old values have faded out.
      applyValues();
      if (token !== state.stockTransitionToken) return;

      // Drop the fade-out fill animations once the new values are in place.
      outAnims.forEach(function (anim) {
        try { anim.cancel(); } catch (e) {}
      });
      state.stockTransitionAnims = [];

      var inAnims = [];
      targets.forEach(function (item) {
        if (token !== state.stockTransitionToken) return;
        var el = item.el;
        var delay = (item.stagger || 0) * STOCK_FADE_STAGGER_MS;
        el.style.willChange = "opacity, transform";
        var anim = el.animate([
          { opacity: 0, transform: "translateY(" + STOCK_FADE_RISE_PX + "px)" },
          { opacity: 1, transform: "translateY(0px)" }
        ], { duration: STOCK_FADE_IN_MS, delay: delay, easing: "ease-out", fill: "both" });
        inAnims.push(anim);
        state.stockTransitionAnims.push(anim);
      });

      return Promise.all(inAnims.map(function (anim) {
        return anim.finished.catch(function () { return null; });
      })).then(function () {
        finishStockValueTransition(token);
        targets.forEach(function (item) { item.el.removeAttribute("aria-hidden"); });
      });
    });
  }

  // Re-trigger a subtle fade/slide when a displayed figure changes.
  function pulseValue(element) {
    if (!element || prefersReducedMotion()) return;
    // Stock-switch transitions own their own opacity animation, including when
    // an async price response lands just after the fade finishes.
    if (state.stockTransitionAnims && state.stockTransitionAnims.length > 0) return;
    if (performance.now() < (state.stockTransitionUntil || 0) &&
        stockValueTargets().some(function (item) { return item.el === element; })) return;
    element.classList.remove("is-fresh");
    void element.offsetWidth;
    element.classList.add("is-fresh");
  }

  function hideChart(wrap) {
    if (wrap) {
      wrap.hidden = true;
      setChartLoading(wrap, false);
    }
  }

  function isFiniteNumber(value) {
    return typeof value === "number" && isFinite(value);
  }

  function formatNumber(value, digits) {
    if (!isFiniteNumber(value)) {
      return "-";
    }
    return value.toLocaleString(undefined, {
      minimumFractionDigits: digits,
      maximumFractionDigits: digits
    });
  }

  function formatPercent(value, digits) {
    if (typeof value !== "number" || !isFinite(value)) {
      return "-";
    }
    return (value * 100).toFixed(digits) + "%";
  }

  function currencyPrefix(currency) {
    var code = (currency || "").trim();
    if (!code || code === "INR" || code === "₹") return "₹";
    return code + " ";
  }

  function formatCurrency(value, currency, digits) {
    if (!isFiniteNumber(value)) return "—";
    var digitsUsed = typeof digits === "number" ? digits : 2;
    return currencyPrefix(currency) + value.toLocaleString("en-IN", {
      minimumFractionDigits: digitsUsed,
      maximumFractionDigits: digitsUsed
    });
  }

  function formatCurrencyRange(low, high, currency) {
    if (!isFiniteNumber(low) || !isFiniteNumber(high)) return "—";
    var prefix = currencyPrefix(currency);
    return prefix + low.toLocaleString("en-IN", { maximumFractionDigits: 0 }) +
      "–" + prefix + high.toLocaleString("en-IN", { maximumFractionDigits: 0 });
  }

  function formatDisplayDate(iso) {
    if (!iso || typeof iso !== "string") return "date unavailable";
    var parts = iso.split("-");
    if (parts.length !== 3) return iso;
    var months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
    var month = months[Number(parts[1]) - 1];
    if (!month) return iso;
    return Number(parts[2]) + " " + month + " " + parts[0];
  }

  function setHeaderDataDate(iso) {
    if (!iso) return;
    setText(headerDataDate, "Data: " + formatDisplayDate(iso));
  }

  // Engine tail-risk fields: amount in API currency and percent of S0.
  function formatTailRisk(amount, pctOfS0, currency) {
    if (typeof amount !== "number" || !isFinite(amount) ||
        typeof pctOfS0 !== "number" || !isFinite(pctOfS0)) {
      return "-";
    }
    return formatCurrency(amount, currency, 2) + " (" + formatNumber(pctOfS0, 2) + "% of S0)";
  }

  function toIsoDate(dateObj) {
    var year = dateObj.getUTCFullYear();
    var month = String(dateObj.getUTCMonth() + 1).padStart(2, "0");
    var day = String(dateObj.getUTCDate()).padStart(2, "0");
    return year + "-" + month + "-" + day;
  }

  // Subtract an interval from an ISO date (YYYY-MM-DD) using UTC dates.
  function subtractInterval(isoDate, interval) {
    var parts = isoDate.split("-");
    var d = new Date(Date.UTC(Number(parts[0]), Number(parts[1]) - 1, Number(parts[2])));
    if (interval === "1M") {
      d.setUTCMonth(d.getUTCMonth() - 1);
    } else if (interval === "6M") {
      d.setUTCMonth(d.getUTCMonth() - 6);
    } else if (interval === "1Y") {
      d.setUTCFullYear(d.getUTCFullYear() - 1);
    } else if (interval === "5Y") {
      d.setUTCFullYear(d.getUTCFullYear() - 5);
    }
    return toIsoDate(d);
  }

  function selectedTicker() {
    return tickerSelect.value;
  }

  function renderReliabilityTested() {
    var ticker = selectedTicker();
    var model = String(modelSelect ? modelSelect.value : "").toLowerCase();
    var days = Number(daysInput ? daysInput.value : NaN);
    var isTested = TESTED_RELIABILITY_STOCKS.indexOf(ticker) !== -1 &&
      model === TESTED_RELIABILITY_MODEL &&
      days === TESTED_RELIABILITY_DAYS;
    var text = "Tested with GBM on 10 stocks, 20 days ahead" +
      (isTested ? "" : ". This run was not tested");
    [reliabilityTestedSummary, reliabilityTestedCard].forEach(function (el) {
      if (!el) return;
      el.textContent = text;
      el.classList.toggle("is-untested", !isTested);
    });
  }

  function setIntervalButtons(activeInterval) {
    state.selectedInterval = activeInterval;
    intervalButtons.forEach(function (button) {
      var isActive = button.getAttribute("data-interval") === activeInterval;
      button.classList.toggle("is-active", isActive);
      button.setAttribute("aria-pressed", isActive ? "true" : "false");
    });
  }

  function setDayButtons(activeDays) {
    dayButtons.forEach(function (button) {
      var isActive = Number(button.getAttribute("data-days")) === Number(activeDays);
      button.classList.toggle("is-active", isActive);
      button.setAttribute("aria-pressed", isActive ? "true" : "false");
    });
  }

  function setOutlookVarLabel(days) {
    setText(outlookVarLabel, "BAD-CASE LOSS · " + String(days || "20") + " DAYS");
  }

  function clearOutlook(message) {
    var days = String(daysInput ? daysInput.value : "20");
    setText(outlookEyebrow, "OUTLOOK · " + days + " TRADING DAYS");
    setText(outlookHeadline, "Run a forecast to see the range");
    setText(outlookCopy, message || "Choose a stock and run a simulation to see its simulated range.");
    setText(outlookRange, "—");
    setOutlookVarLabel(days);
    setText(outlookVar, "—");
    setText(outlookCvar, "VaR / CVaR · model estimate");
    setText(forecastStartTag, "+" + days + " trading days");
  }

  function clearForecastView(message, skipOutlook) {
    chartsLib.updateForecastChart(priceChart, [], [], [], [], [], [], "");
    if (forecastChartWrap) hideChart(forecastChartWrap);
    setText(forecastMeta, "No forecast run yet");
    setText(summaryText, message || "Run a forecast to see a summary.");
    setText(garchNearGbmNote, "");
    garchNearGbmNote.hidden = true;
    setText(detailS0, "-");
    setText(detailSigma, "-");
    setText(detailMu, "-");
    setText(detailDays, "-");
    setText(detailSims, "-");
    setText(detailLastDate, "-");
    setText(detailVar95, "-");
    setText(detailCvar95, "-");
    setText(assumptionsText, "Run a forecast to load the API assumptions for this run.");
    setText(dataAgeWarning, "No forecast loaded yet. The forecast range starts from the last available stored price when you run it (not a live quote).");
    var banner = document.getElementById("data-age-banner");
    if (banner) banner.hidden = true;
    if (!skipOutlook) clearOutlook(message);
  }

  function showError(targetStatusElement, error, contextLabel) {
    if (error && error.name === "AbortError") {
      return; // Old request canceled on purpose.
    }
    var status = error && typeof error.status === "number" ? error.status : 0;
    var message = error && error.message ? error.message : "Something went wrong.";

    if (status === 404) {
      setStatus(targetStatusElement, contextLabel + ": ticker not found (404).", "error");
      return;
    }
    if (status === 422) {
      setStatus(targetStatusElement, contextLabel + ": invalid input (422). " + message, "error");
      return;
    }
    if (status === 503) {
      setStatus(targetStatusElement, contextLabel + ": service unavailable (503). " + message, "error");
      return;
    }
    if (status === 0) {
      setStatus(targetStatusElement, contextLabel + ": network error. " + message, "error");
      return;
    }
    setStatus(targetStatusElement, contextLabel + ": " + message, "error");
  }

  function resetPricesView() {
    chartsLib.updatePriceChart(priceChart, [], []);
    hideChart(pricesChartWrap);
    setText(pricesMeta, "No data loaded yet");
    setStatus(pricesStatus, "Select a ticker to load price history.", "info");
    if (state.stockDisplayTicker !== "__pending__") {
      setText(lastPriceEl, "—");
      setText(lastPriceNoteEl, "last stored close · not a live quote");
    }
  }

  function applyPlaceholderStockValues(ticker) {
    // Immediately clear stock-dependent values so one stock's numbers never
    // appear under another stock's name while new data is still in flight.
    if (state.latestPriceTicker !== ticker) {
      state.latestPriceValue = null;
      state.latestPriceDate = null;
      state.latestCurrency = "";
      state.latestPriceTicker = "";
    }
    state.stockDisplayTicker = ticker || null;
    setText(stockNameEl, ticker || "Select a stock");
    setText(lastPriceEl, "—");
    setText(lastPriceNoteEl, ticker ? ticker + " · NSE · loading last stored close" : "last stored close · not a live quote");
    [tileVolatility, tileVar, tileBeta, tileReturn].forEach(function (el) { setText(el, "—"); });
    setText(tileCvarTerm, "Value at Risk (95%) · model estimate");
    setText(tileVolatilityCopy, "Typical yearly price movement from stored prices.");
    setText(tileVarCopy, "In 1 out of 20 simulations, the 20-day loss was at least this much.");
    setText(tileBetaCopy, "Comparison with the Nifty 50 in the stored period.");
    clearOutlook("Loading " + (ticker || "stock") + " — run a forecast to see a summary.");
  }

  function renderIdentity(ticker) {
    if (state.stockDisplayTicker && state.stockDisplayTicker !== ticker) return;
    setText(stockNameEl, ticker || "Select a stock");
    if (!ticker) {
      setText(lastPriceEl, "—");
      setText(lastPriceNoteEl, "last stored close · not a live quote");
      return;
    }
    if (isFiniteNumber(state.latestPriceValue)) {
      setText(lastPriceEl, formatCurrency(state.latestPriceValue, state.latestCurrency, 2));
      setText(lastPriceNoteEl, ticker + " · NSE · last stored close" + (state.latestPriceDate ? " · " + formatDisplayDate(state.latestPriceDate) : ""));
    } else {
      setText(lastPriceEl, "—");
      setText(lastPriceNoteEl, ticker + " · NSE · last stored close · not a live quote");
    }
  }

  async function loadSymbols() {
    setStatus(globalStatus, "Loading symbols...", "info", true);
    setText(tickerSelect, "");
    var loadingOption = document.createElement("option");
    loadingOption.value = "";
    loadingOption.textContent = "Loading symbols...";
    tickerSelect.appendChild(loadingOption);

    try {
      var data = await api.getSymbols();
      var symbols = Array.isArray(data.symbols) ? data.symbols : [];

      setText(tickerSelect, "");
      var placeholder = document.createElement("option");
      placeholder.value = "";
      placeholder.textContent = "Select a ticker";
      placeholder.disabled = true;
      placeholder.selected = true;
      tickerSelect.appendChild(placeholder);

      if (symbols.length === 0) {
        setStatus(globalStatus, "No symbols found in the database.", "error");
        resetPricesView();
        clearForecastView("No symbol selected.");
        return;
      }

      // Indices are stored in the database but are not selectable stock tickers.
      var stockSymbols = symbols.filter(function (symbol) {
        return symbol.instrument_type !== "index";
      });

      stockSymbols.forEach(function (symbol) {
        var option = document.createElement("option");
        option.value = symbol.ticker;
        option.textContent = symbol.ticker + " (" + symbol.market + "/" + symbol.currency + ")";
        tickerSelect.appendChild(option);
      });

      clearStatus(globalStatus);
      renderReliabilityTested();
      resetPricesView();
      clearForecastView("Run a forecast to see a summary.");
    } catch (error) {
      setText(tickerSelect, "");
      var errorOption = document.createElement("option");
      errorOption.value = "";
      errorOption.textContent = "Could not load symbols";
      tickerSelect.appendChild(errorOption);
      showError(globalStatus, error, "Loading symbols");
      resetPricesView();
    }
  }

  async function loadPricesForSelectedInterval(animateHistory, clearBeforeLoad) {
    var ticker = selectedTicker();
    state.selectedTicker = ticker || "";
    renderIdentity(ticker);
    renderAnnouncementsLinks(ticker);
    renderScreener();

    if (!ticker) {
      resetPricesView();
      hideStockSummary();
      state.latestPriceDate = null;
      state.latestPriceValue = null;
      setStatus(globalStatus, "Select a ticker to load stored prices.", "info");
      return;
    }

    // Cancel previous in-flight price request.
    if (state.pricesController) {
      state.pricesController.abort();
    }
    state.pricesController = new AbortController();
    var requestId = state.pricesRequestId + 1;
    state.pricesRequestId = requestId;

    if (clearBeforeLoad) {
      chartsLib.updatePriceChart(priceChart, [], []);
      if (pricesChartWrap) pricesChartWrap.hidden = false;
    } else {
      if (pricesChartWrap) pricesChartWrap.hidden = false;
    }
    setChartLoading(pricesChartWrap, true);

    setStatus(pricesStatus, "Loading price history for " + ticker + "...", "info", true);

    try {
      // First fetch full range for the ticker to find the latest available date.
      var fullData = await api.getPrices(ticker, null, null, { signal: state.pricesController.signal });
      if (requestId !== state.pricesRequestId || ticker !== selectedTicker()) {
        return; // Stale response.
      }

      var allPrices = Array.isArray(fullData.prices) ? fullData.prices : [];
      if (allPrices.length === 0) {
        setChartLoading(pricesChartWrap, false);
        resetPricesView();
        setStatus(pricesStatus, "No price data available for " + ticker + ".", "error");
        setText(pricesMeta, ticker + ": no data");
        return;
      }

      var lastDate = allPrices[allPrices.length - 1].date;
      state.latestPriceDate = lastDate;
      state.latestPriceValue = allPrices[allPrices.length - 1].adj_close;
      state.latestCurrency = fullData.currency || "";
      state.latestPriceTicker = ticker;
      setHeaderDataDate(lastDate);
      renderIdentity(ticker);

      var startDate = subtractInterval(lastDate, state.selectedInterval);
      var rangeData = await api.getPrices(ticker, startDate, lastDate, { signal: state.pricesController.signal });
      if (requestId !== state.pricesRequestId || ticker !== selectedTicker()) {
        return; // Stale response.
      }

      var prices = Array.isArray(rangeData.prices) ? rangeData.prices : [];
      if (prices.length === 0) {
        setChartLoading(pricesChartWrap, false);
        resetPricesView();
        setStatus(pricesStatus, "No price data found for " + ticker + " in the selected interval.", "error");
        setText(pricesMeta, ticker + " | " + state.selectedInterval + " | no rows");
        return;
      }

      var labels = prices.map(function (row) { return row.date; });
      var values = prices.map(function (row) { return row.adj_close; });
      chartsLib.updatePriceChart(priceChart, labels, values, rangeData.currency || "", animateHistory);

      setText(
        pricesMeta,
        ticker + " | " + state.selectedInterval + " | " + prices[0].date + " to " + prices[prices.length - 1].date
      );
      setChartLoading(pricesChartWrap, false);
      clearStatus(pricesStatus);
      pulseValue(lastPriceEl);
    } catch (error) {
      if (requestId !== state.pricesRequestId) {
        return; // Ignore stale/canceled request.
      }
      setChartLoading(pricesChartWrap, false);
      resetPricesView();
      showError(pricesStatus, error, "Loading prices");
      setText(pricesMeta, ticker + " | " + state.selectedInterval);
    }
  }

  function validateDaysInput() {
    var raw = daysInput.value;
    var days = Number(raw);
    if (!Number.isInteger(days) || days < 1 || days > 60) {
      return { ok: false, message: "Days must be a whole number between 1 and 60." };
    }
    return { ok: true, value: days };
  }

  async function runForecast() {
    var ticker = selectedTicker();
    if (!ticker) {
      setStatus(forecastStatus, "Select a ticker before running a forecast.", "error");
      return;
    }

    var daysCheck = validateDaysInput();
    if (!daysCheck.ok) {
      setStatus(forecastStatus, daysCheck.message, "error");
      daysInput.focus();
      return;
    }

    if (state.forecastController) {
      state.forecastController.abort();
    }
    state.forecastController = new AbortController();
    var requestId = state.forecastRequestId + 1;
    state.forecastRequestId = requestId;

    runForecastBtn.disabled = true;
    setChartLoading(pricesChartWrap, true);
    setStatus(forecastStatus, "Running forecast for " + ticker + " (" + daysCheck.value + " trading days)...", "info", true);

    try {
      var selectedModel = modelSelect ? modelSelect.value : "gbm";
      var data = await api.getForecast(ticker, daysCheck.value, { signal: state.forecastController.signal, model: selectedModel });
      if (requestId !== state.forecastRequestId || ticker !== selectedTicker()) {
        return; // Stale response.
      }

      setChartLoading(pricesChartWrap, false);
      renderForecast(data);
      clearStatus(forecastStatus);
    } catch (error) {
      if (requestId !== state.forecastRequestId) {
        return; // Ignore stale/canceled request.
      }
      setChartLoading(pricesChartWrap, false);
      showError(forecastStatus, error, "Running forecast");
    } finally {
      if (requestId === state.forecastRequestId) {
        runForecastBtn.disabled = false;
      }
    }
  }

  function renderOutlook(data, summary, inputs, currency, model) {
    var s0 = inputs.s0;
    var p05End = summary.p05;
    var p95End = summary.p95;
    var days = inputs.days;
    var widthPct = isFiniteNumber(s0) && s0 > 0 && isFiniteNumber(p05End) && isFiniteNumber(p95End)
      ? (p95End - p05End) / s0 * 100
      : null;

    var headline = "Simulated range ready";
    var widthWord = "wide";
    if (widthPct !== null) {
      if (widthPct >= 16) {
        headline = "A wide range ahead";
        widthWord = "wide";
      } else if (widthPct >= 8) {
        headline = "A moderate range ahead";
        widthWord = "moderate";
      } else {
        headline = "A narrow range ahead";
        widthWord = "narrow";
      }
    }

    setText(outlookEyebrow, "OUTLOOK · " + String(days) + " TRADING DAYS");
    setText(outlookHeadline, headline);
    setText(
      outlookCopy,
      "In this " + model + " simulation, most simulated endings stayed near the last stored price with a " +
      widthWord + " range — a model outcome, not a promise or advice."
    );
    setText(outlookRange, formatCurrencyRange(p05End, p95End, currency));
    setOutlookVarLabel(days);
    setText(
      outlookVar,
      isFiniteNumber(summary.var_95_pct_of_s0) ? formatNumber(summary.var_95_pct_of_s0, 2) + "%" : "—"
    );
    setText(
      outlookCvar,
      isFiniteNumber(summary.cvar_95_pct_of_s0)
        ? "Avg. worst 1 in 20: " + formatNumber(summary.cvar_95_pct_of_s0, 2) + "% (CVaR)"
        : "CVaR unavailable"
    );
    setText(forecastStartTag, "+" + String(days) + " trading days");
    var outlookBlock = document.getElementById("outlook-block");
    pulseValue(outlookBlock);
    pulseValue(outlookRange);
  }

  function renderForecast(data) {
    var forecast = data.forecast || {};
    var inputs = data.inputs || {};
    var summary = data.summary || {};
    var assumptions = data.assumptions || {};
    var currency = data.currency || "";

    var labels = Array.isArray(forecast.days) ? forecast.days.map(function (d) { return String(d); }) : [];
    chartsLib.updateForecastChart(
      forecastChart,
      labels,
      forecast.p05 || [],
      forecast.p25 || [],
      forecast.p50 || [],
      forecast.p75 || [],
      forecast.p95 || [],
      currency,
      true
    );

    var s0 = inputs.s0;
    var p05End = summary.p05;
    var p95End = summary.p95;
    var p50End = summary.p50;
    var days = inputs.days;
    var lastDate = inputs.last_data_date;
    var dataAgeDays = inputs.data_age_days;
    var model = (data.model || inputs.model || "gbm").toUpperCase();

    setText(
      summaryText,
      "In this " + model + " simulation for " + data.ticker +
      ", 5% of simulated outcomes ended below " + formatNumber(p05End, 2) +
      " and 5% ended above " + formatNumber(p95End, 2) +
      " after " + String(days) + " trading days. " +
      "The median simulated ending price is " + formatNumber(p50End, 2) +
      ". The range starts from the last available stored price (" + formatNumber(s0, 2) + " on " + String(lastDate) + "), not a live quote."
    );

    var nearGbmNote = typeof assumptions.garch_near_gbm_note === "string"
      ? assumptions.garch_near_gbm_note
      : "";
    setText(garchNearGbmNote, nearGbmNote);
    garchNearGbmNote.hidden = nearGbmNote === "";

    setText(detailS0, formatCurrency(s0, currency, 2));
    setText(detailSigma, formatPercent(inputs.sigma_annual, 2) + " (" + formatNumber(inputs.sigma_annual, 6) + " annualized)");
    setText(detailMu, formatPercent(inputs.mu_annual, 2) + " (" + formatNumber(inputs.mu_annual, 6) + " annualized)");
    setText(detailDays, String(days));
    setText(detailSims, formatNumber(inputs.sims, 0));
    setText(detailLastDate, String(lastDate));
    setText(detailVar95, formatTailRisk(summary.var_95, summary.var_95_pct_of_s0, currency));
    setText(detailCvar95, formatTailRisk(summary.cvar_95, summary.cvar_95_pct_of_s0, currency));

    var warningText = "";
    if (Array.isArray(assumptions.warnings) && assumptions.warnings.length > 0) {
      warningText = " Warnings: " + assumptions.warnings.join(" ");
    }
    setText(
      assumptionsText,
      (assumptions.note || "No assumptions text was returned by the API.") +
      " Volatility: " + (assumptions.volatility || "-") +
      ". Drift: " + (assumptions.drift || "-") + "." + warningText
    );

    var ageLabel = (typeof dataAgeDays === "number") ? (String(dataAgeDays) + " day(s)") : "unknown";
    setText(
      dataAgeWarning,
      "Data age: last available stored price date is " + String(lastDate) +
      " (" + ageLabel + " ago). This simulated range starts from that last available price, not from a live market quote."
    );

    setText(
      forecastMeta,
      data.ticker + " | " + model + " | " + String(days) + " trading days | start " + String(lastDate)
    );
    renderOutlook(data, summary, inputs, currency, model);
    pulseValue(lastPriceEl);
    setDayButtons(days);
    setHeaderDataDate(lastDate);
    if (isFiniteNumber(s0)) {
      state.latestPriceValue = s0;
      state.latestCurrency = currency;
      renderIdentity(selectedTicker());
    }
    renderDataAgeBanner(data);
  }

  function appendScreenerRow(label, valueText, hintText, reasonText, unavailable) {
    var row = document.createElement("div");
    row.className = "details-row screener-row";

    var dt = document.createElement("dt");
    var labelSpan = document.createElement("span");
    labelSpan.textContent = label;
    dt.appendChild(labelSpan);
    if (hintText) {
      var hint = document.createElement("span");
      hint.className = "screener-row-hint";
      hint.textContent = hintText;
      dt.appendChild(document.createTextNode(" "));
      dt.appendChild(hint);
    }

    var dd = document.createElement("dd");
    dd.className = "value-mono" + (unavailable ? " screener-unavailable" : "");
    dd.textContent = valueText;
    if (reasonText) {
      dt.title = reasonText;
      dd.title = reasonText;
    }

    row.appendChild(dt);
    row.appendChild(dd);
    screenerDetails.appendChild(row);
  }

  function appendScreenerNote(label, text) {
    var li = document.createElement("li");
    var strong = document.createElement("strong");
    strong.textContent = label + ": ";
    li.appendChild(strong);
    li.appendChild(document.createTextNode(text));
    screenerNotesList.appendChild(li);
  }

  function hideStockSummary() {
    if (stockSummarySection) {
      stockSummarySection.hidden = getCurrentView() !== "stock";
    }
    if (screenerContent) screenerContent.hidden = true;
    setText(screenerMeta, "No ticker selected");
    setStatus(screenerStatus, "Select a stock to see its summary.", "info");
    [tileVolatility, tileVar, tileBeta, tileReturn].forEach(function (el) { setText(el, "—"); });
    setText(tileCvarTerm, "Value at Risk (95%) · model estimate");
    setText(tileVolatilityCopy, "Typical yearly price movement from stored prices.");
    setText(tileVarCopy, "In 1 out of 20 simulations, the 20-day loss was at least this much.");
    setText(tileBetaCopy, "Comparison with the Nifty 50 in the stored period.");
  }

  function showStockSummary() {
    if (stockSummarySection) {
      stockSummarySection.hidden = getCurrentView() !== "stock";
    }
  }

  function resetScreenerView() {
    var ticker = selectedTicker();
    setText(screenerMeta, ticker ? ticker + " | metrics unavailable" : "No ticker selected");
    screenerContent.hidden = true;
    setText(screenerDetails, "");
    setText(screenerNotesList, "");
    screenerNotesBlock.hidden = true;
    [tileVolatility, tileVar, tileBeta, tileReturn].forEach(function (el) { setText(el, "—"); });
    if (!ticker) {
      setStatus(screenerStatus, "Select a stock to see its summary.", "info");
    }
  }

  function renderScreener() {
    var ticker = selectedTicker();
    if (state.stockDisplayTicker && state.stockDisplayTicker !== ticker) {
      return; // Never paint one stock's metrics under another stock's name.
    }
    if (!ticker) {
      hideStockSummary();
      clearStatus(screenerStatus);
      renderScreenerTable();
      return;
    }

    showStockSummary();

    if (!state.screenerLoaded || !Array.isArray(state.screenerRows)) {
      resetScreenerView();
      setText(screenerMeta, ticker + " | loading metrics");
      return;
    }

    var match = null;
    state.screenerRows.forEach(function (row) {
      if (row.ticker === ticker) {
        match = row;
      }
    });
    setText(screenerDetails, "");
    setText(screenerNotesList, "");
    screenerNotesBlock.hidden = true;

    if (!match) {
      setText(screenerMeta, ticker + " | no screener row");
      screenerContent.hidden = true;
      setStatus(screenerStatus, "No pre-computed screener metrics found for " + ticker + ".", "error");
      renderScreenerTable();
      return;
    }

    setText(screenerMeta, ticker + " | as of " + formatDisplayDate(match.as_of_date || "date unavailable"));
    setHeaderDataDate(match.as_of_date);
    screenerContent.hidden = false;
    clearStatus(screenerStatus);

    var noteEntries = [];

    function addReturn(label, ret) {
      ret = ret || {};
      var hasValue = isFiniteNumber(ret.value);
      var hint = hasValue && ret.start_date ? "from " + ret.start_date : "";
      appendScreenerRow(
        label,
        hasValue ? formatNumber(ret.value, 2) + "%" : "Not available",
        hint,
        ret.reason,
        !hasValue
      );
      if (ret.reason) {
        noteEntries.push([label + " not available", ret.reason]);
      }
    }

    addReturn("1M return", match.return_1m);
    addReturn("1Y return", match.return_1y);
    addReturn("5Y return", match.return_5y);

    var vol = match.volatility_ann || {};
    var volHas = isFiniteNumber(vol.value);
    appendScreenerRow(
      "Annualized volatility (252d)",
      volHas ? formatNumber(vol.value, 2) + "%" : "Not available",
      "",
      vol.reason,
      !volHas
    );
    setText(tileVolatility, volHas ? formatNumber(vol.value, 2) + "%" : "—");
    setText(
      tileVolatilityCopy,
      volHas ? "Typical yearly price movement. Bigger number = bigger swings." : (vol.reason || "No volatility estimate available.")
    );
    if (vol.reason) {
      noteEntries.push(["Volatility not available", vol.reason]);
    }
    if (vol.note) {
      noteEntries.push(["Volatility event note", vol.note]);
    }

    var drawdown = match.max_drawdown_1y || {};
    var ddHas = isFiniteNumber(drawdown.value);
    appendScreenerRow(
      "1Y max drawdown",
      ddHas ? formatNumber(drawdown.value, 2) + "%" : "Not available",
      ddHas && drawdown.start_date ? "from " + drawdown.start_date : "",
      drawdown.reason,
      !ddHas
    );
    if (drawdown.reason) {
      noteEntries.push(["1Y max drawdown not available", drawdown.reason]);
    }

    var beta = match.beta_nifty50 || {};
    var betaHas = isFiniteNumber(beta.value);
    appendScreenerRow(
      "Beta vs Nifty 50 (252d)",
      betaHas ? formatNumber(beta.value, 3) : "Not available",
      "",
      beta.reason,
      !betaHas
    );
    setText(tileBeta, betaHas ? formatNumber(beta.value, 3) : "—");
    setText(
      tileBetaCopy,
      !betaHas ? (beta.reason || "No beta estimate available.") :
        beta.value < 0.5 ? "This stock moves much less than the market in the stored period." :
        beta.value < 0.8 ? "This stock moves less than the market in the stored period." :
        beta.value <= 1.2 ? "This stock moves about the same as the market in the stored period." :
        "This stock moves more than the market in the stored period."
    );
    if (beta.reason) {
      noteEntries.push(["Beta not available", beta.reason]);
    }
    if (beta.note) {
      noteEntries.push(["Beta event note", beta.note]);
    }

    var ret1y = match.return_1y || {};
    setText(tileReturn, isFiniteNumber(ret1y.value) ? formatNumber(ret1y.value, 2) + "%" : "—");

    var vc = match.var_cvar_95_20d_gbm || {};
    var currency = match.currency ? String(match.currency) + " " : "";
    function amountHint(amount) {
      return isFiniteNumber(amount) ? currency + formatNumber(amount, 2) + " estimated loss" : "";
    }
    var varMetric = screenerMetric(match, "var_95_20d_pct");
    var varHas = isFiniteNumber(varMetric.value);
    appendScreenerRow(
      "20d 95% VaR (GBM estimate)",
      varHas ? formatNumber(varMetric.value, 2) + "% of S0" : "Not available",
      varHas ? amountHint(vc.var) : "",
      varMetric.reason || vc.reason,
      !varHas
    );
    var cvarMetric = screenerMetric(match, "cvar_95_20d_pct");
    var cvarHas = isFiniteNumber(cvarMetric.value);
    appendScreenerRow(
      "20d 95% CVaR (GBM estimate)",
      cvarHas ? formatNumber(cvarMetric.value, 2) + "% of S0" : "Not available",
      cvarHas ? amountHint(vc.cvar) : "",
      cvarMetric.reason || vc.reason,
      !cvarHas
    );
    setText(tileVar, varHas ? formatNumber(varMetric.value, 2) + "%" : "—");
    setText(
      tileVarCopy,
      varHas ? "In 1 out of 20 simulations, the 20-day loss was at least this much." : (varMetric.reason || vc.reason || "No VaR estimate available.")
    );
    setText(
      tileCvarTerm,
      cvarHas ? "Avg. worst 1 in 20: " + formatNumber(cvarMetric.value, 2) + "% (CVaR)" : "Value at Risk (95%) · model estimate"
    );
    if (vc.reason) {
      noteEntries.push(["VaR/CVaR not available", vc.reason]);
    }
    if (vc.note) {
      noteEntries.push(["VaR/CVaR event note", vc.note]);
    }

    if (noteEntries.length > 0) {
      noteEntries.forEach(function (entry) {
        appendScreenerNote(entry[0], entry[1]);
      });
      screenerNotesBlock.hidden = false;
    }
    [tileVolatility, tileVar, tileBeta, tileReturn].forEach(pulseValue);
    renderScreenerTable();
  }

  function metricValue(metric) {
    if (!metric || !isFiniteNumber(metric.value)) {
      return null;
    }
    return metric.value;
  }

  function metricReason(metric) {
    if (metric && typeof metric.reason === "string" && metric.reason) {
      return metric.reason;
    }
    return "";
  }

  function screenerMetric(row, key) {
    if (!row) return {};
    if (key === "return_1m" || key === "return_1y" || key === "return_5y" ||
        key === "volatility_ann" || key === "max_drawdown_1y" || key === "beta_nifty50") {
      return row[key] || {};
    }
    var vc = row.var_cvar_95_20d_gbm || {};
    if (key === "var_95_20d_pct") {
      return { value: vc.var_pct, reason: vc.reason, note: vc.note };
    }
    if (key === "cvar_95_20d_pct") {
      return { value: vc.cvar_pct, reason: vc.reason, note: vc.note };
    }
    return {};
  }

  function screenerColumnValue(row, key) {
    if (key === "ticker") {
      return row.ticker || "";
    }
    var m = screenerMetric(row, key);
    return isFiniteNumber(m.value) ? m.value : null;
  }

  function screenerColumnReason(row, key) {
    if (key === "ticker") {
      return "";
    }
    return metricReason(screenerMetric(row, key));
  }

  function compareScreenerRows(a, b, keyOverride, dirOverride) {
    var key = keyOverride || state.screenerSortKey;
    var dir = (dirOverride || state.screenerSortDir) === "desc" ? -1 : 1;
    var av = screenerColumnValue(a, key);
    var bv = screenerColumnValue(b, key);
    if (key === "ticker") {
      var at = String(av).toUpperCase();
      var bt = String(bv).toUpperCase();
      if (at < bt) return -1 * dir;
      if (at > bt) return 1 * dir;
      return 0;
    }
    var aMissing = !isFiniteNumber(av);
    var bMissing = !isFiniteNumber(bv);
    if (aMissing && bMissing) {
      return String(a.ticker || "").localeCompare(String(b.ticker || ""));
    }
    if (aMissing) return 1;
    if (bMissing) return -1;
    if (av < bv) return -1 * dir;
    if (av > bv) return 1 * dir;
    return String(a.ticker || "").localeCompare(String(b.ticker || ""));
  }

  function updateSortButtons() {
    screenerSortButtons.forEach(function (btn) {
      var key = btn.getAttribute("data-sort-key");
      var th = btn.parentNode;
      var indicator = btn.querySelector(".sort-indicator");
      var active = key === state.screenerSortKey;
      if (th && th.setAttribute) {
        th.setAttribute("aria-sort", active ? (state.screenerSortDir === "desc" ? "descending" : "ascending") : "none");
      }
      if (indicator) {
        indicator.textContent = active ? (state.screenerSortDir === "desc" ? "↓" : "↑") : "↕";
      }
    });
  }

  function updateRiskMapSortButtons() {
    riskMapSortButtons.forEach(function (btn) {
      var key = btn.getAttribute("data-sort-key");
      var parent = btn.parentNode;
      var indicator = btn.querySelector(".sort-indicator");
      var active = key === riskSortKey;
      if (parent && parent.setAttribute) {
        parent.setAttribute("aria-sort", active ? (riskSortDir === "desc" ? "descending" : "ascending") : "none");
      }
      if (indicator) {
        indicator.textContent = active ? (riskSortDir === "desc" ? "↓" : "↑") : "↕";
      }
    });
  }

  function parseFilterNumber(input) {
    if (!input) return null;
    var raw = String(input.value || "").trim();
    if (raw === "") return null;
    var n = Number(raw);
    return isFinite(n) ? n : null;
  }

  function makeCell(text, className, title) {
    var td = document.createElement("td");
    if (className) td.className = className;
    td.textContent = text;
    if (title) td.title = title;
    return td;
  }

  // Render data-age banner from API forecast inputs
  function renderDataAgeBanner(data) {
    var banner = document.getElementById("data-age-banner");
    var bannerText = document.getElementById("data-age-banner-text");
    var closeBtn = document.querySelector(".data-age-close-btn");
    if (!banner || !bannerText) return;
    if (closeBtn) closeBtn.hidden = true;

    if (!data || !data.inputs) {
      banner.hidden = true;
      return;
    }

    var lastDate = data.inputs.last_data_date;
    var ageDays = data.inputs.data_age_days;

    if (lastDate && isFiniteNumber(ageDays)) {
      var ageText = String(ageDays) + " day(s) old";
      var dateText = "Data as of: " + lastDate;
      bannerText.textContent = dateText + ". " + ageText + ". Forecast range starts from last available stored price, not a live quote.";
      banner.hidden = false;
    } else {
      banner.hidden = true;
    }
  }

  function formatMetricCell(value, digits, suffix) {
    if (!isFiniteNumber(value)) {
      return { text: "Not available", unavailable: true };
    }
    return { text: formatNumber(value, digits) + (suffix || ""), unavailable: false };
  }

  function addTableNote(list, seen, ticker, label, reason) {
    if (!reason) return;
    var key = ticker + "|" + label + "|" + reason;
    if (seen[key]) return;
    seen[key] = true;
    list.push({ ticker: ticker, label: label, reason: reason });
  }

  function renderScreenerTableNotes(notes) {
    if (!screenerTableNotes || !screenerTableNotesBlock) return;
    setText(screenerTableNotes, "");
    if (!notes.length) {
      screenerTableNotesBlock.hidden = true;
      return;
    }

    var groups = [];
    var groupMap = {};
    notes.forEach(function (note) {
      var key = note.label + "||" + note.reason;
      if (!groupMap[key]) {
        groupMap[key] = { label: note.label, reason: note.reason, tickers: [] };
        groups.push(groupMap[key]);
      }
      if (groupMap[key].tickers.indexOf(note.ticker) === -1) {
        groupMap[key].tickers.push(note.ticker);
      }
    });

    var details = document.createElement("details");
    details.className = "screener-notes-details";
    var summary = document.createElement("summary");
    summary.className = "screener-notes-summary";
    summary.textContent = "Unavailable values (" + notes.length + " in current view, " + groups.length + " reason group" + (groups.length === 1 ? "" : "s") + ")";
    details.appendChild(summary);

    var list = document.createElement("ul");
    list.className = "note-list screener-grouped-notes";
    groups.forEach(function (group) {
      var li = document.createElement("li");
      var strong = document.createElement("strong");
      strong.textContent = group.label + ": ";
      li.appendChild(strong);
      li.appendChild(document.createTextNode(group.reason));
      var tickers = document.createElement("div");
      tickers.className = "screener-note-tickers";
      tickers.textContent = "Tickers (" + group.tickers.length + "): " + group.tickers.join(", ");
      li.appendChild(tickers);
      list.appendChild(li);
    });
    details.appendChild(list);
    screenerTableNotes.appendChild(details);
    screenerTableNotesBlock.hidden = false;
  }

  function getFilteredScreenerRows() {
    var rows = Array.isArray(state.screenerRows) ? state.screenerRows.slice() : [];
    if (!state.screenerLoaded) return { filtered: [], hiddenUnavailable: 0, total: rows.length };

    var tickerFilter = screenerFilterTicker ? String(screenerFilterTicker.value || "").trim().toUpperCase() : "";
    var maxVol = parseFilterNumber(screenerFilterVol);
    var maxBeta = parseFilterNumber(screenerFilterBeta);
    var minRet1y = parseFilterNumber(screenerFilterRet1y);

    var hiddenUnavailable = 0;
    var filtered = rows.filter(function (row) {
      if (tickerFilter && String(row.ticker || "").toUpperCase().indexOf(tickerFilter) === -1) {
        return false;
      }
      var vol = metricValue(row.volatility_ann);
      if (maxVol !== null) {
        if (!isFiniteNumber(vol)) { hiddenUnavailable += 1; return false; }
        if (vol > maxVol) return false;
      }
      var beta = metricValue(row.beta_nifty50);
      if (maxBeta !== null) {
        if (!isFiniteNumber(beta)) { hiddenUnavailable += 1; return false; }
        if (beta > maxBeta) return false;
      }
      var ret1y = metricValue(row.return_1y);
      if (minRet1y !== null) {
        if (!isFiniteNumber(ret1y)) { hiddenUnavailable += 1; return false; }
        if (ret1y < minRet1y) return false;
      }
      return true;
    });

    filtered.sort(compareScreenerRows);
    return { filtered: filtered, hiddenUnavailable: hiddenUnavailable, total: rows.length };
  }

  function renderRiskMap(filtered) {
    if (!riskMapBody) return;
    updateRiskMapSortButtons();
    setText(riskMapBody, "");
    if (!filtered.length) {
      var empty = document.createElement("p");
      empty.className = "status status-info";
      empty.textContent = "No stocks match the current filters.";
      riskMapBody.appendChild(empty);
      return;
    }

    // Shared scale: the largest CVaR across all rows. CVaR is at least VaR,
    // so VaR bar widths are computed on the same scale and never clamp the CVaR marker.
    var allRows = Array.isArray(state.screenerRows) ? state.screenerRows : [];
    var maxCvar = 0;
    allRows.forEach(function (row) {
      var cv = screenerColumnValue(row, "cvar_95_20d_pct");
      if (isFiniteNumber(cv) && cv > maxCvar) maxCvar = cv;
    });
    if (!(maxCvar > 0)) {
      maxCvar = 1;
      allRows.forEach(function (row) {
        var vv = screenerColumnValue(row, "var_95_20d_pct");
        if (isFiniteNumber(vv) && vv > maxCvar) maxCvar = vv;
      });
      maxCvar = maxCvar * 1.25;
    }
    var selected = selectedTicker();

    var sorted = filtered.slice().sort(function (a, b) {
      return compareScreenerRows(a, b, riskSortKey, riskSortDir);
    });

    sorted.forEach(function (row) {
      var ticker = row.ticker || "";
      var varVal = screenerColumnValue(row, "var_95_20d_pct");
      var cvarVal = screenerColumnValue(row, "cvar_95_20d_pct");
      var volVal = screenerColumnValue(row, "volatility_ann");
      var betaVal = screenerColumnValue(row, "beta_nifty50");
      var retVal = screenerColumnValue(row, "return_1y");

      var button = document.createElement("button");
      button.type = "button";
      button.className = "risk-row" + (selected && ticker === selected ? " is-selected" : "");
      button.setAttribute("aria-label", ticker + ", 20-day VaR " +
        (isFiniteNumber(varVal) ? formatNumber(varVal, 2) + " percent" : "unavailable") +
        ". Open stock screen.");

      var tickerEl = document.createElement("span");
      tickerEl.className = "risk-ticker";
      tickerEl.textContent = ticker || "—";
      button.appendChild(tickerEl);

      var varCell = document.createElement("span");
      varCell.className = "risk-bar-cell";
      var track = document.createElement("span");
      track.className = "risk-bar-track";
      if (isFiniteNumber(varVal)) {
        var bar = document.createElement("span");
        var tier = varVal < 11 ? "tier-1" : varVal < 13 ? "tier-2" : "tier-3";
        bar.className = "risk-bar " + tier;
        var barWidth = Math.max(0, Math.min(100, (varVal / maxCvar) * 100));
        bar.style.width = prefersReducedMotion() ? barWidth + "%" : "0%";
        if (!prefersReducedMotion()) {
          window.requestAnimationFrame(function () { bar.style.width = barWidth + "%"; });
        }
        track.appendChild(bar);
        if (isFiniteNumber(cvarVal)) {
          var marker = document.createElement("span");
          marker.className = "risk-cvar-marker";
          marker.style.left = Math.max(0, Math.min(100, (cvarVal / maxCvar) * 100)) + "%";
          track.appendChild(marker);
        }
        var num = document.createElement("span");
        num.className = "risk-number";
        num.textContent = formatNumber(varVal, 2) + "%";
        track.appendChild(num);
      } else {
        var missing = document.createElement("span");
        missing.className = "risk-number";
        missing.textContent = "—";
        missing.title = screenerColumnReason(row, "var_95_20d_pct") || "Value unavailable";
        track.appendChild(missing);
      }
      varCell.appendChild(track);
      button.appendChild(varCell);

      var cvarCell = document.createElement("span");
      cvarCell.className = "risk-cvar-cell";
      var cvarNum = document.createElement("span");
      cvarNum.className = "risk-cvar-number";
      cvarNum.textContent = isFiniteNumber(cvarVal) ? formatNumber(cvarVal, 2) + "%" : "—";
      cvarCell.appendChild(cvarNum);
      button.appendChild(cvarCell);

      var volEl = document.createElement("span");
      volEl.className = "risk-num";
      volEl.textContent = isFiniteNumber(volVal) ? formatNumber(volVal, 2) + "%" : "—";
      volEl.title = screenerColumnReason(row, "volatility_ann") || "";
      button.appendChild(volEl);

      var betaEl = document.createElement("span");
      betaEl.className = "risk-num";
      betaEl.textContent = isFiniteNumber(betaVal) ? formatNumber(betaVal, 2) : "—";
      betaEl.title = screenerColumnReason(row, "beta_nifty50") || "";
      button.appendChild(betaEl);

      var retEl = document.createElement("span");
      retEl.className = "risk-num";
      retEl.textContent = isFiniteNumber(retVal) ? (retVal >= 0 ? "+" : "") + formatNumber(retVal, 2) + "%" : "—";
      retEl.title = screenerColumnReason(row, "return_1y") || "";
      button.appendChild(retEl);

      button.addEventListener("click", function () {
        selectTickerFromScreener(ticker, true);
      });

      riskMapBody.appendChild(button);
    });
  }

  function setScreenerTab(tab) {
    state.screenerTab = tab === "table" ? "table" : "risk-map";
    var isRisk = state.screenerTab === "risk-map";
    if (tabRiskMap) {
      tabRiskMap.classList.toggle("is-active", isRisk);
      tabRiskMap.setAttribute("aria-selected", isRisk ? "true" : "false");
      tabRiskMap.tabIndex = isRisk ? 0 : -1;
    }
    if (tabFullTable) {
      tabFullTable.classList.toggle("is-active", !isRisk);
      tabFullTable.setAttribute("aria-selected", !isRisk ? "true" : "false");
      tabFullTable.tabIndex = isRisk ? -1 : 0;
    }
    if (riskMapPanel) riskMapPanel.hidden = !isRisk;
    if (fullTablePanel) fullTablePanel.hidden = isRisk;
  }

  function renderScreenerTable() {
    if (!screenerTableBody || !screenerTableCount) return;
    setText(screenerTableBody, "");
    renderScreenerTableNotes([]);
    updateSortButtons();

    var rows = Array.isArray(state.screenerRows) ? state.screenerRows.slice() : [];
    if (!state.screenerLoaded) {
      setText(screenerTableCount, "Showing 0 of 0 stocks.");
      if (screenerTableMeta) setText(screenerTableMeta, "Metrics not loaded");
      renderRiskMap([]);
      return;
    }
    if (rows.length === 0) {
      setText(screenerTableCount, "Showing 0 of 0 stocks.");
      if (screenerTableMeta) setText(screenerTableMeta, "No stored metrics");
      renderRiskMap([]);
      return;
    }

    if (screenerTableMeta) {
      var asOf = rows[0].as_of_date || "date unavailable";
      setText(screenerTableMeta, rows.length + " stocks | as of " + formatDisplayDate(asOf));
      setHeaderDataDate(asOf);
    }

    var result = getFilteredScreenerRows();
    var filtered = result.filtered;
    var hiddenUnavailable = result.hiddenUnavailable;
    var total = result.total;

    var countText = "Showing " + filtered.length + " of " + total + " stocks.";
    if (hiddenUnavailable > 0) {
      countText += " " + hiddenUnavailable + " hidden by active numeric filters because the value is unavailable.";
    }
    setText(screenerTableCount, countText);

    var notes = [];
    var seenNotes = {};
    var selected = selectedTicker();

    filtered.forEach(function (row) {
      var tr = document.createElement("tr");
      tr.className = "screener-data-row";
      tr.tabIndex = 0;
      tr.setAttribute("data-ticker", row.ticker || "");
      tr.setAttribute("role", "link");
      if (selected && row.ticker === selected) {
        tr.classList.add("is-selected");
        tr.setAttribute("aria-selected", "true");
      } else {
        tr.setAttribute("aria-selected", "false");
      }

      function activate() {
        selectTickerFromScreener(row.ticker);
      }
      tr.addEventListener("click", activate);
      tr.addEventListener("keydown", function (event) {
        if (event.key === "Enter" || event.key === " ") {
          event.preventDefault();
          activate();
        }
      });

      var tickerTd = document.createElement("td");
      tickerTd.className = "ticker-col";
      tickerTd.textContent = row.ticker || "";
      tr.appendChild(tickerTd);

      function addMetricCell(key, label, digits, suffix) {
        var value = screenerColumnValue(row, key);
        var reason = screenerColumnReason(row, key);
        var fmt = formatMetricCell(value, digits, suffix);
        var td = makeCell(fmt.text, "num-col" + (fmt.unavailable ? " screener-unavailable" : ""), reason || "");
        tr.appendChild(td);
        if (fmt.unavailable) {
          addTableNote(notes, seenNotes, row.ticker || "", label, reason || "Value unavailable.");
        } else if (reason) {
          addTableNote(notes, seenNotes, row.ticker || "", label + " note", reason);
        }
      }

      addMetricCell("return_1m", "1M return", 2, "%");
      addMetricCell("return_1y", "1Y return", 2, "%");
      addMetricCell("return_5y", "5Y return", 2, "%");
      addMetricCell("volatility_ann", "Annualized volatility", 2, "%");
      addMetricCell("max_drawdown_1y", "1Y max drawdown", 2, "%");
      addMetricCell("beta_nifty50", "Beta vs Nifty 50", 3, "");
      addMetricCell("var_95_20d_pct", "20d VaR 95%", 2, "%");
      addMetricCell("cvar_95_20d_pct", "20d CVaR 95%", 2, "%");

      screenerTableBody.appendChild(tr);
    });

    renderScreenerTableNotes(notes);
    renderRiskMap(filtered);
  }

  function selectTickerFromScreener(ticker, goToStock) {
    if (!ticker) return;
    if (tickerSelect.value !== ticker) {
      tickerSelect.value = ticker;
      tickerSelect.dispatchEvent(new Event("change", { bubbles: true }));
    } else {
      showStockSummary();
      renderScreener();
    }
    if (goToStock && window.location.hash !== "#stock") {
      window.location.hash = "#stock";
    }
    if (stockSummarySection) {
      var reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
      stockSummarySection.scrollIntoView({ behavior: reduce ? "auto" : "smooth", block: "start" });
    }
  }

  async function loadScreener() {
    setStatus(screenerStatus, "Loading screener metrics...", "info", true);
    if (screenerTableStatus) setStatus(screenerTableStatus, "Loading screener metrics...", "info", true);
    try {
      var data = await api.getScreener();
      var metrics = Array.isArray(data && data.metrics) ? data.metrics : [];
      state.screenerRows = metrics;
      state.screenerLoaded = true;
      if (metrics.length === 0) {
        if (selectedTicker()) { showStockSummary(); }
        resetScreenerView();
        setStatus(screenerStatus, "No screener metrics stored yet. Run `python -m scripts.compute_screener_metrics`.", "error");
        if (screenerTableStatus) setStatus(screenerTableStatus, "No screener metrics stored yet. Run `python -m scripts.compute_screener_metrics`.", "error");
        renderScreenerTable();
        return;
      }
      if (screenerTableStatus) clearStatus(screenerTableStatus);
      renderScreener();
      renderScreenerTable();
    } catch (error) {
      state.screenerRows = null;
      state.screenerLoaded = false;
      if (selectedTicker()) { showStockSummary(); }
      resetScreenerView();
      showError(screenerStatus, error, "Loading screener metrics");
      if (screenerTableStatus) showError(screenerTableStatus, error, "Loading screener metrics");
      renderScreenerTable();
    }
  }

  function filterTickerOptions(query) {
    var q = String(query || "").trim().toUpperCase();
    Array.prototype.slice.call(tickerSelect.options).forEach(function (option, index) {
      if (index === 0) return; // keep placeholder visible
      var label = option.textContent.toUpperCase();
      option.hidden = q !== "" && label.indexOf(q) === -1;
    });
  }

  function handleQuickSearch() {
    var query = String(quickSearch ? quickSearch.value : "").trim();
    var currentView = getCurrentView();
    if (currentView === "stock") {
      filterTickerOptions(query);
    } else if (currentView === "screener") {
      if (screenerFilterTicker) screenerFilterTicker.value = query;
      renderScreenerTable();
    }
  }

  function wireEvents() {
    tickerSelect.addEventListener("change", function () {
      var ticker = selectedTicker();
      renderReliabilityTested();
      // Cancel any in-flight fade and mark the displayed ticker as pending
      // BEFORE any DOM value swaps, so async responses cannot paint new
      // numbers under the old stock's name.
      cancelStockValueTransition();
      state.stockDisplayTicker = "__pending__";
      clearForecastView("Ticker changed. Run a forecast to see a summary.", true);
      clearStatus(forecastStatus);
      loadPricesForSelectedInterval(true, true);
      renderAnnouncementsLinks(ticker);

      // Fade old values out, swap to placeholders/latest values, fade in.
      // Token check in fadeSwapStockValues() ignores late fades for earlier tickers.
      fadeSwapStockValues(function () {
        applyPlaceholderStockValues(ticker);
        if (ticker !== selectedTicker()) return;
        renderScreener();
        if (isFiniteNumber(state.latestPriceValue)) {
          renderIdentity(ticker);
        }
      });
    });

    if (modelSelect) {
      modelSelect.addEventListener("change", function () {
        renderReliabilityTested();
        clearForecastView("Model changed. Run a forecast to see a summary.");
        clearStatus(forecastStatus);
      });
    }

    intervalButtons.forEach(function (button) {
      button.addEventListener("click", function () {
        var interval = button.getAttribute("data-interval");
        if (!interval || interval === state.selectedInterval) {
          return;
        }
        setIntervalButtons(interval);
        loadPricesForSelectedInterval(true, false);
      });
    });

    dayButtons.forEach(function (button) {
      button.addEventListener("click", function () {
        var days = button.getAttribute("data-days");
        if (!days) return;
        daysInput.value = days;
        setDayButtons(days);
        renderReliabilityTested();
        setOutlookVarLabel(days);
        if (selectedTicker()) {
          runForecast();
        }
      });
    });

    daysInput.addEventListener("input", function () {
      var days = String(daysInput.value || "20");
      setDayButtons(daysInput.value);
      renderReliabilityTested();
      setText(outlookEyebrow, "OUTLOOK · " + days + " TRADING DAYS");
      setOutlookVarLabel(days);
      setText(forecastStartTag, "+" + days + " trading days");
    });

    runForecastBtn.addEventListener("click", function () {
      runForecast();
    });

    // Allow pressing Enter in the days field to run the forecast.
    daysInput.addEventListener("keydown", function (event) {
      if (event.key === "Enter") {
        event.preventDefault();
        runForecast();
      }
    });

    if (quickSearch) {
      quickSearch.addEventListener("input", handleQuickSearch);
      quickSearch.addEventListener("keydown", function (event) {
        if (event.key === "Enter" && getCurrentView() === "stock") {
          event.preventDefault();
          var options = Array.prototype.slice.call(tickerSelect.options).filter(function (o) {
            return o.value && !o.hidden;
          });
          if (options.length > 0) {
            tickerSelect.value = options[0].value;
            tickerSelect.dispatchEvent(new Event("change", { bubbles: true }));
          }
        }
      });
    }

    if (tabRiskMap) {
      tabRiskMap.addEventListener("click", function () { setScreenerTab("risk-map"); });
    }
    if (tabFullTable) {
      tabFullTable.addEventListener("click", function () { setScreenerTab("table"); });
    }
    if (riskMapFullTableLink) {
      riskMapFullTableLink.addEventListener("click", function () {
        setScreenerTab("table");
        if (tabFullTable) tabFullTable.focus();
      });
    }
    [tabRiskMap, tabFullTable].forEach(function (tab) {
      if (!tab) return;
      tab.addEventListener("keydown", function (event) {
        if (event.key === "ArrowRight" || event.key === "ArrowLeft") {
          event.preventDefault();
          var next = tab === tabRiskMap ? tabFullTable : tabRiskMap;
          setScreenerTab(next === tabFullTable ? "table" : "risk-map");
          if (next) next.focus();
        }
      });
    });

    screenerSortButtons.forEach(function (btn) {
      btn.addEventListener("click", function () {
        var key = btn.getAttribute("data-sort-key");
        if (!key) return;
        if (state.screenerSortKey === key) {
          state.screenerSortDir = state.screenerSortDir === "asc" ? "desc" : "asc";
        } else {
          state.screenerSortKey = key;
          state.screenerSortDir = key === "ticker" ? "asc" : "desc";
        }
        renderScreenerTable();
      });
    });

    riskMapSortButtons.forEach(function (btn) {
      btn.addEventListener("click", function () {
        var key = btn.getAttribute("data-sort-key");
        if (!key) return;
        if (riskSortKey === key) {
          riskSortDir = riskSortDir === "asc" ? "desc" : "asc";
        } else {
          riskSortKey = key;
          riskSortDir = key === "ticker" ? "asc" : "desc";
        }
        updateRiskMapSortButtons();
        var result = getFilteredScreenerRows();
        renderRiskMap(result ? result.filtered : []);
      });
    });

    updateRiskMapSortButtons();

    [screenerFilterTicker, screenerFilterVol, screenerFilterBeta, screenerFilterRet1y].forEach(function (input) {
      if (!input) return;
      var handler = function () { renderScreenerTable(); };
      input.addEventListener("input", handler);
      input.addEventListener("change", handler);
    });

    if (screenerClearFiltersBtn) {
      screenerClearFiltersBtn.addEventListener("click", function () {
        if (screenerFilterTicker) screenerFilterTicker.value = "";
        if (screenerFilterVol) screenerFilterVol.value = "";
        if (screenerFilterBeta) screenerFilterBeta.value = "";
        if (screenerFilterRet1y) screenerFilterRet1y.value = "";
        if (quickSearch && getCurrentView() === "screener") quickSearch.value = "";
        renderScreenerTable();
      });
    }
  }

  // Hash routing state
  function getCurrentView() {
    var hash = window.location.hash;
    if (hash === "" || hash === "#stock") return "stock";
    if (hash === "#screener") return "screener";
    if (hash === "#method") return "method";
    return "stock"; // default
  }

  // Render announcements links for the selected ticker
  function renderAnnouncementsLinks(ticker) {
    var annSection = document.getElementById("announcements-section");
    if (!annSection) return;

    var annLinksDiv = document.getElementById("announcements-links") || annSection.querySelector(".announcements-links");
    var emptyMsg = document.getElementById("announcements-empty");
    if (!annLinksDiv) return;

    annLinksDiv.innerHTML = "";

    if (!ticker) {
      if (emptyMsg) {
        emptyMsg.hidden = false;
        setText(emptyMsg, "Select a stock to see announcement links.");
      }
      return;
    }

    // Remove .NS suffix and URL-encode the symbol (e.g. M&M -> M%26M)
    var symbol = ticker.replace(/\.NS$/i, "");
    var encodedSymbol = encodeURIComponent(symbol);

    // NSE URL patterns (per DESIGN_GUIDELINES.md). Pattern not externally verified in-session;
    // links are still provided as requested and labeled as external.
    var corporateActionsUrl = "https://www.nseindia.com/companies-listing/corporate-filings-actions?symbol=" + encodedSymbol + "&tabIndex=equity";
    var companyAnnouncementsUrl = "https://www.nseindia.com/companies-listing/corporate-filings-announcements?symbol=" + encodedSymbol + "&tabIndex=equity";

    function makeLink(href, label) {
      var a = document.createElement("a");
      a.setAttribute("href", href);
      a.setAttribute("rel", "noopener noreferrer");
      a.setAttribute("target", "_blank");
      a.className = "announcement-link";
      a.textContent = label;
      var ext = document.createElement("span");
      ext.className = "external-indicator";
      ext.setAttribute("aria-hidden", "true");
      ext.textContent = " ↗";
      a.appendChild(ext);
      var sr = document.createElement("span");
      sr.className = "sr-only";
      sr.textContent = " (opens in new tab)";
      a.appendChild(sr);
      return a;
    }

    annLinksDiv.appendChild(makeLink(companyAnnouncementsUrl, "Company announcements (NSE)"));
    annLinksDiv.appendChild(makeLink(corporateActionsUrl, "Corporate actions (NSE)"));

    if (emptyMsg) {
      emptyMsg.hidden = true;
    }
  }

  function updateViewNav(view) {
    var links = Array.prototype.slice.call(document.querySelectorAll("[data-view-link]"));
    links.forEach(function (link) {
      var linkView = link.getAttribute("data-view-link");
      var active = linkView === view;
      link.classList.toggle("is-active", active);
      if (active) {
        link.setAttribute("aria-current", "page");
      } else {
        link.removeAttribute("aria-current");
      }
    });
    if (quickSearch) {
      quickSearch.placeholder = view === "stock" ? "⌕  Search ticker" : "⌕  Search or filter";
    }
  }

  function resizeVisibleCharts() {
    if (typeof chartsLib.resizeCharts === "function") {
      chartsLib.resizeCharts([priceChart, forecastChart]);
      return;
    }
    [priceChart, forecastChart].forEach(function (chart) {
      if (!chart) return;
      try {
        var canvas = chart.canvas;
        if (canvas && canvas.offsetParent !== null && typeof chart.resize === "function") {
          chart.resize();
        }
      } catch (_e) {
        // ignore resize errors
      }
    });
  }

  function setView(view) {
    var tickerToPreserve = state.selectedTicker || (tickerSelect ? tickerSelect.value : "") || "";
    if (tickerToPreserve) state.selectedTicker = tickerToPreserve;

    var sections = Array.prototype.slice.call(document.querySelectorAll("[data-view]"));
    sections.forEach(function (el) { el.hidden = true; });

    if (view === "stock") {
      sections.forEach(function (el) {
        if (el.getAttribute("data-view") === "stock") el.hidden = false;
      });
    } else {
      sections.forEach(function (el) {
        if (el.getAttribute("data-view") === view) el.hidden = false;
      });
    }

    var banner = document.getElementById("data-age-banner");
    if (banner) {
      if (view !== "stock") {
        banner.hidden = true;
      }
    }

    if (view === "stock") {
      renderAnnouncementsLinks(state.selectedTicker || (tickerSelect ? tickerSelect.value : ""));
    }

    updateViewNav(view);
    handleQuickSearch();

    var newHash = "#" + view;
    if (window.location.hash !== newHash) {
      window.location.hash = newHash;
    }

    window.requestAnimationFrame(function () {
      resizeVisibleCharts();
    });
  }

  // Skip link focus manager — moves focus to ticker selector without changing hash
  function initSkipLink() {
    var skipLink = document.getElementById("skip-link");
    var selector = document.getElementById("ticker-select");
    if (!skipLink || !selector) return;

    skipLink.addEventListener("keydown", function (event) {
      if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        selector.focus();
        selector.style.outline = "2px solid var(--color-text)";
        selector.style.outlineOffset = "2px";
      }
    });
  }

  function initAnimatedDetails() {
    var detailsList = document.querySelectorAll("details.maths-details");
    Array.prototype.forEach.call(detailsList, function (details) {
      if (!details || details.dataset.animReady === "true") return;
      details.dataset.animReady = "true";

      var summary = details.querySelector("summary");
      if (!summary) return;

      // Wrap non-summary content so we can animate height/opacity.
      var wrapper = document.createElement("div");
      wrapper.className = "details-anim-content";
      var kids = [];
      Array.prototype.forEach.call(details.childNodes, function (node) {
        if (node !== summary) kids.push(node);
      });
      kids.forEach(function (node) { wrapper.appendChild(node); });
      details.appendChild(wrapper);

      function setOpenClass() {
        if (details.open) details.classList.add("is-open");
        else details.classList.remove("is-open");
      }
      setOpenClass();

      var anim = null;

      function clearStyles() {
        wrapper.style.height = "";
        wrapper.style.opacity = "";
        wrapper.style.overflow = "";
      }

      function animate(opening) {
        if (prefersReducedMotion() || typeof wrapper.animate !== "function") {
          if (anim) { try { anim.cancel(); } catch (e) {} anim = null; }
          clearStyles();
          details.open = opening;
          setOpenClass();
          return;
        }

        // Capture current visual state BEFORE canceling (cancel removes fill).
        var startHeight = wrapper.getBoundingClientRect().height;
        var startOpacity = 1;
        try {
          var cs = window.getComputedStyle(wrapper);
          var op = parseFloat(cs.opacity);
          if (isFinite(op)) startOpacity = op;
        } catch (e) {}

        if (anim) {
          try { anim.cancel(); } catch (e2) {}
          anim = null;
        }

        wrapper.style.overflow = "hidden";
        wrapper.style.height = startHeight + "px";
        wrapper.style.opacity = String(startOpacity);

        if (opening) {
          details.open = true;
          setOpenClass();
          var prevHeight = wrapper.style.height;
          wrapper.style.height = "auto";
          var endHeight = wrapper.getBoundingClientRect().height;
          wrapper.style.height = prevHeight;
          wrapper.offsetHeight; // force reflow
          anim = wrapper.animate([
            { height: startHeight + "px", opacity: startOpacity },
            { height: endHeight + "px", opacity: 1 }
          ], { duration: 250, easing: "ease-out" });
          var openingAnim = anim;
          anim.onfinish = function () {
            if (anim !== openingAnim) return;
            anim = null;
            clearStyles();
            details.open = true;
            setOpenClass();
          };
        } else {
          wrapper.offsetHeight; // force reflow
          anim = wrapper.animate([
            { height: startHeight + "px", opacity: startOpacity },
            { height: "0px", opacity: 0 }
          ], { duration: 250, easing: "ease-out" });
          var closingAnim = anim;
          anim.onfinish = function () {
            if (anim !== closingAnim) return;
            anim = null;
            details.open = false;
            setOpenClass();
            clearStyles();
          };
        }
      }

      summary.addEventListener("click", function (event) {
        if (prefersReducedMotion() || typeof wrapper.animate !== "function") {
          return; // native toggle; 'toggle' event will sync class
        }
        event.preventDefault();
        animate(!details.open);
      });

      // Keep open class in sync for native toggles (keyboard/reduced motion etc.)
      details.addEventListener("toggle", function () {
        if (!anim) {
          setOpenClass();
          clearStyles();
        }
      });
    });
  }

  function init() {
    initAnimatedDetails();
    setIntervalButtons(state.selectedInterval);
    setDayButtons(daysInput.value);
    renderReliabilityTested();
    clearForecastView("Run a forecast to see a summary.");
    resetPricesView();
    hideStockSummary();
    resetScreenerView();
    setScreenerTab("risk-map");
    renderScreenerTable();
    renderAnnouncementsLinks("");
    wireEvents();
    loadSymbols();
    loadScreener();
    var initialView = getCurrentView();
    setView(initialView);

    window.addEventListener("hashchange", function () {
      var view = getCurrentView();
      setView(view);
    });

    initSkipLink();

    window.addEventListener("resize", function () {
      window.requestAnimationFrame(resizeVisibleCharts);
    });
  }

  init();
})();
