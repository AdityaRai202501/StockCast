/*
  StockCast dashboard - page logic
  What this file does:
  - Loads symbols, price history, and forecast results from the API.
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

  var detailS0 = document.getElementById("detail-s0");
  var detailSigma = document.getElementById("detail-sigma");
  var detailMu = document.getElementById("detail-mu");
  var detailDays = document.getElementById("detail-days");
  var detailSims = document.getElementById("detail-sims");
  var detailLastDate = document.getElementById("detail-last-date");
  var detailVar95 = document.getElementById("detail-var-95");
  var detailCvar95 = document.getElementById("detail-cvar-95");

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

  // Charts
  var priceChart = chartsLib.createPriceChart(document.getElementById("prices-chart"));
  var forecastChart = chartsLib.createForecastChart(document.getElementById("forecast-chart"));

  // Simple state. Request IDs let us ignore stale responses.
  var state = {
    selectedInterval: "1Y",
    latestPriceDate: null,
    pricesRequestId: 0,
    forecastRequestId: 0,
    pricesController: null,
    forecastController: null,
    screenerRows: null,
    screenerLoaded: false,
    screenerSortKey: "ticker",
    screenerSortDir: "asc",
    selectedTicker: ""
  };

  function setText(element, text) {
    element.textContent = text;
  }

  function setStatus(element, message, kind) {
    element.className = "status" + (kind ? " status-" + kind : "");
    setText(element, message || "");
  }

  function clearStatus(element) {
    element.className = "status";
    setText(element, "");
  }

  function hideChart(wrap) {
    if (wrap) {
      wrap.hidden = true;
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

  // Engine tail-risk fields: amount in API currency and percent of S0.
  function formatTailRisk(amount, pctOfS0, currency) {
    if (typeof amount !== "number" || !isFinite(amount) ||
        typeof pctOfS0 !== "number" || !isFinite(pctOfS0)) {
      return "-";
    }
    var prefix = currency ? String(currency) + " " : "";
    return prefix + formatNumber(amount, 2) + " (" + formatNumber(pctOfS0, 2) + "% of S0)";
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

  function setIntervalButtons(activeInterval) {
    state.selectedInterval = activeInterval;
    intervalButtons.forEach(function (button) {
      var isActive = button.getAttribute("data-interval") === activeInterval;
      button.classList.toggle("is-active", isActive);
      button.setAttribute("aria-pressed", isActive ? "true" : "false");
    });
  }

  function clearForecastView(message) {
    chartsLib.updateForecastChart(forecastChart, [], [], [], [], [], [], "");
    hideChart(forecastChartWrap);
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
  }

  async function loadSymbols() {
    setStatus(globalStatus, "Loading symbols...", "info");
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
        // Keep label simple and readable.
        option.textContent = symbol.ticker + " (" + symbol.market + "/" + symbol.currency + ")";
        tickerSelect.appendChild(option);
      });

      setStatus(globalStatus, "Symbols loaded. Select a ticker to view history.", "success");
      // No chart on initial load; wait for the user to choose a ticker.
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
    renderAnnouncementsLinks(ticker);
    renderScreener();

    if (!ticker) {
      resetPricesView();
      hideStockSummary();
      state.latestPriceDate = null;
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

    // A new ticker starts from an empty chart; an interval change keeps the
    // current line visible so Chart.js can animate between the two ranges.
    if (clearBeforeLoad) {
      chartsLib.updatePriceChart(priceChart, [], []);
      if (pricesChartWrap) pricesChartWrap.hidden = false;
    } else {
      if (pricesChartWrap) pricesChartWrap.hidden = false;
    }

    setStatus(pricesStatus, "Loading price history for " + ticker + "...", "info");

    try {
      // First fetch full range for the ticker to find the latest available date.
      // This keeps interval filtering based on actual stored data, not the browser clock.
      var fullData = await api.getPrices(ticker, null, null, { signal: state.pricesController.signal });
      if (requestId !== state.pricesRequestId || ticker !== selectedTicker()) {
        return; // Stale response.
      }

      var allPrices = Array.isArray(fullData.prices) ? fullData.prices : [];
      if (allPrices.length === 0) {
        resetPricesView();
        setStatus(pricesStatus, "No price data available for " + ticker + ".", "error");
        setText(pricesMeta, ticker + ": no data");
        return;
      }

      var lastDate = allPrices[allPrices.length - 1].date;
      state.latestPriceDate = lastDate;
      var startDate = subtractInterval(lastDate, state.selectedInterval);

      var rangeData = await api.getPrices(ticker, startDate, lastDate, { signal: state.pricesController.signal });
      if (requestId !== state.pricesRequestId || ticker !== selectedTicker()) {
        return; // Stale response.
      }

      var prices = Array.isArray(rangeData.prices) ? rangeData.prices : [];
      if (prices.length === 0) {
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
      setStatus(pricesStatus, "Loaded " + prices.length + " price rows for " + ticker + ".", "success");
    } catch (error) {
      if (requestId !== state.pricesRequestId) {
        return; // Ignore stale/canceled request.
      }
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

    // Cancel previous in-flight forecast request.
    if (state.forecastController) {
      state.forecastController.abort();
    }
    state.forecastController = new AbortController();
    var requestId = state.forecastRequestId + 1;
    state.forecastRequestId = requestId;

    runForecastBtn.disabled = true;
    setStatus(forecastStatus, "Running forecast for " + ticker + " (" + daysCheck.value + " trading days)...", "info");

    try {
      var selectedModel = modelSelect ? modelSelect.value : "gbm";
      var data = await api.getForecast(ticker, daysCheck.value, { signal: state.forecastController.signal, model: selectedModel });
      if (requestId !== state.forecastRequestId || ticker !== selectedTicker()) {
        return; // Stale response.
      }

      renderForecast(data);
      setStatus(forecastStatus, "Forecast loaded for " + ticker + ".", "success");
    } catch (error) {
      if (requestId !== state.forecastRequestId) {
        return; // Ignore stale/canceled request.
      }
      showError(forecastStatus, error, "Running forecast");
    } finally {
      if (requestId === state.forecastRequestId) {
        runForecastBtn.disabled = false;
      }
    }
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
      currency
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

    setText(detailS0, formatNumber(s0, 2));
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
    // Render data-age banner from API forecast data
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
      stockSummarySection.hidden = true;
    }
  }

  function showStockSummary() {
    if (stockSummarySection) {
      stockSummarySection.hidden = false;
    }
  }

  function resetScreenerView() {
    var ticker = selectedTicker();
    setText(screenerMeta, ticker ? ticker + " | metrics unavailable" : "No ticker selected");
    screenerContent.hidden = true;
    setText(screenerDetails, "");
    setText(screenerNotesList, "");
    screenerNotesBlock.hidden = true;
    if (!ticker) {
      setStatus(screenerStatus, "Select a stock to see its summary.", "info");
    }
  }

  function renderScreener() {
    var ticker = selectedTicker();
    if (!ticker) {
      hideStockSummary();
      resetScreenerView();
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

    setText(screenerMeta, ticker + " | as of " + (match.as_of_date || "date unavailable"));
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
    if (beta.reason) {
      noteEntries.push(["Beta not available", beta.reason]);
    }
    if (beta.note) {
      noteEntries.push(["Beta event note", beta.note]);
    }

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

  function compareScreenerRows(a, b) {
    var key = state.screenerSortKey;
    var dir = state.screenerSortDir === "desc" ? -1 : 1;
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
      // Show close button only in reduced motion or on hover
      closeBtn.hidden = true;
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

  function renderScreenerTable() {
    if (!screenerTableBody || !screenerTableCount) return;
    setText(screenerTableBody, "");
    renderScreenerTableNotes([]);
    updateSortButtons();

    var rows = Array.isArray(state.screenerRows) ? state.screenerRows.slice() : [];
    if (!state.screenerLoaded) {
      setText(screenerTableCount, "Showing 0 of 0 stocks.");
      if (screenerTableMeta) setText(screenerTableMeta, "Metrics not loaded");
      return;
    }
    if (rows.length === 0) {
      setText(screenerTableCount, "Showing 0 of 0 stocks.");
      if (screenerTableMeta) setText(screenerTableMeta, "No stored metrics");
      return;
    }

    if (screenerTableMeta) {
      var asOf = rows[0].as_of_date || "date unavailable";
      setText(screenerTableMeta, rows.length + " stocks | as of " + asOf);
    }

    var tickerFilter = screenerFilterTicker ? String(screenerFilterTicker.value || "").trim().toUpperCase() : "";
    var maxVol = parseFilterNumber(screenerFilterVol);
    var maxBeta = parseFilterNumber(screenerFilterBeta);
    var minRet1y = parseFilterNumber(screenerFilterRet1y);

    var total = rows.length;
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
  }

  function selectTickerFromScreener(ticker) {
    if (!ticker) return;
    if (tickerSelect.value !== ticker) {
      tickerSelect.value = ticker;
      tickerSelect.dispatchEvent(new Event("change", { bubbles: true }));
    } else {
      showStockSummary();
      renderScreener();
    }
    if (stockSummarySection) {
      var reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
      stockSummarySection.scrollIntoView({ behavior: reduce ? "auto" : "smooth", block: "start" });
    }
  }

  async function loadScreener() {
    setStatus(screenerStatus, "Loading screener metrics...", "info");
    if (screenerTableStatus) setStatus(screenerTableStatus, "Loading screener metrics...", "info");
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

  function wireEvents() {
    tickerSelect.addEventListener("change", function () {
      clearForecastView("Ticker changed. Run a forecast to see a summary.");
      clearStatus(forecastStatus);
      renderScreener();
      loadPricesForSelectedInterval(true, true);
      // Re-render announcements links for the new selection
      renderAnnouncementsLinks(selectedTicker());
    });

    if (modelSelect) {
      modelSelect.addEventListener("change", function () {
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
  // Two links: corporate actions and company announcements, NSE pattern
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
  }

  function resizeVisibleCharts() {
    // Charts drawn while hidden can have zero width; resize after the view is visible.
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
    // Preserve selected ticker when switching views
    var tickerToPreserve = state.selectedTicker || (tickerSelect ? tickerSelect.value : "") || "";
    if (tickerToPreserve) state.selectedTicker = tickerToPreserve;

    // Hide all view-owned sections (panels and stock details grid)
    var sections = Array.prototype.slice.call(document.querySelectorAll("[data-view]"));
    sections.forEach(function (el) { el.hidden = true; });

    // Always keep stock sections visible in stock view in the required order.
    if (view === "stock") {
      sections.forEach(function (el) {
        if (el.getAttribute("data-view") === "stock") el.hidden = false;
      });
    } else {
      sections.forEach(function (el) {
        if (el.getAttribute("data-view") === view) el.hidden = false;
      });
    }

    // Data-age banner is stock-view-only and only shown after a forecast renders it.
    var banner = document.getElementById("data-age-banner");
    if (banner) {
      if (view !== "stock") {
        banner.hidden = true;
      } else {
        // keep current state (set by renderDataAgeBanner)
        // do not force-show before forecast
      }
    }

    // Announcements must exist in stock view and show pre-selection message.
    if (view === "stock") {
      renderAnnouncementsLinks(state.selectedTicker || (tickerSelect ? tickerSelect.value : ""));
    }

    updateViewNav(view);

    // Update hash without breaking skip-link focus (skip link uses JS focus, no hash)
    var newHash = "#" + view;
    if (window.location.hash !== newHash) {
      window.location.hash = newHash;
    }

    // Ensure charts render correctly when becoming visible.
    window.requestAnimationFrame(function () {
      resizeVisibleCharts();
    });
  }

  // Skip link focus manager — moves focus to ticker selector without changing hash
  function initSkipLink() {
    var skipLink = document.getElementById("skip-link");
    var tickerSelect = document.getElementById("ticker-select");
    if (!skipLink || !tickerSelect) return;

    skipLink.addEventListener("keydown", function (event) {
      if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        // Move focus to ticker selector without changing URL hash
        tickerSelect.focus();
        // Set focus-visible style on tickerSelect
        tickerSelect.style.outline = "3px solid var(--color-accent)";
        tickerSelect.style.outlineOffset = "2px";
      }
    });
  }

  function init() {
    setIntervalButtons(state.selectedInterval);
    clearForecastView("Run a forecast to see a summary.");
    resetPricesView();
    hideStockSummary();
    resetScreenerView();
    renderScreenerTable();
    renderAnnouncementsLinks("");
    wireEvents();
    loadSymbols();
    loadScreener();
    // Set initial view based on hash
    var initialView = getCurrentView();
    setView(initialView);

    // Register hashchange listener for view routing
    window.addEventListener("hashchange", function () {
      var view = getCurrentView();
      setView(view);
    });

    // Initialize skip link focus management
    initSkipLink();

    // Resize charts after initial layout.
    window.addEventListener("resize", function () {
      window.requestAnimationFrame(resizeVisibleCharts);
    });
  }

  init();
})();
