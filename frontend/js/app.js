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
    forecastController: null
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

  function formatNumber(value, digits) {
    if (typeof value !== "number" || !isFinite(value)) {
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
    if (!ticker) {
      resetPricesView();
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
      hideChart(pricesChartWrap);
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
  }

  function wireEvents() {
    tickerSelect.addEventListener("change", function () {
      clearForecastView("Ticker changed. Run a forecast to see a summary.");
      clearStatus(forecastStatus);
      loadPricesForSelectedInterval(true, true);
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
  }

  function init() {
    setIntervalButtons(state.selectedInterval);
    clearForecastView("Run a forecast to see a summary.");
    resetPricesView();
    wireEvents();
    loadSymbols();
  }

  init();
})();
