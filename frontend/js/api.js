/*
  StockCast dashboard - API helper
  What this file does:
  - Makes GET requests to the FastAPI backend.
  - Handles JSON parsing and turns HTTP errors into readable messages.
  - Provides small functions for /symbols, /prices, and /forecast.
*/

(function () {
  "use strict";

  // Build a readable message from FastAPI error responses.
  function messageFromDetail(detail, status) {
    if (typeof detail === "string" && detail.trim() !== "") {
      return detail;
    }

    // FastAPI validation errors often come as a list of objects.
    if (Array.isArray(detail) && detail.length > 0) {
      var first = detail[0];
      if (first && typeof first.msg === "string") {
        return "Invalid input: " + first.msg;
      }
    }

    if (status === 404) {
      return "The requested item was not found.";
    }
    if (status === 422) {
      return "The request input was invalid.";
    }
    if (status === 503) {
      return "The service is unavailable right now. Please try again.";
    }
    return "Request failed (HTTP " + status + ").";
  }

  // Fetch JSON from the API. Throws an Error with extra fields on failure.
  async function apiGet(path, options) {
    var response;
    try {
      response = await fetch(path, {
        method: "GET",
        headers: { "Accept": "application/json" },
        signal: options && options.signal ? options.signal : undefined
      });
    } catch (error) {
      // Abort is expected when we cancel an old request.
      if (error && error.name === "AbortError") {
        throw error;
      }
      var networkError = new Error("Network error: could not reach the API.");
      networkError.status = 0;
      throw networkError;
    }

    var data = null;
    try {
      data = await response.json();
    } catch (parseError) {
      data = null;
    }

    if (!response.ok) {
      var detail = data && Object.prototype.hasOwnProperty.call(data, "detail") ? data.detail : null;
      var err = new Error(messageFromDetail(detail, response.status));
      err.status = response.status;
      err.detail = detail;
      throw err;
    }

    return data;
  }

  function getSymbols(options) {
    return apiGet("/symbols", options);
  }

  function getPrices(ticker, startDate, endDate, options) {
    var params = new URLSearchParams();
    if (startDate) {
      params.set("start", startDate);
    }
    if (endDate) {
      params.set("end", endDate);
    }
    var query = params.toString();
    var path = "/prices/" + encodeURIComponent(ticker) + (query ? "?" + query : "");
    return apiGet(path, options);
  }

  function getForecast(ticker, days, options) {
    var opts = options || {};
    var params = new URLSearchParams();
    params.set("days", String(days));
    if (opts.model) {
      params.set("model", String(opts.model));
    }
    var path = "/forecast/" + encodeURIComponent(ticker) + "?" + params.toString();
    return apiGet(path, { signal: opts.signal });
  }

  function getScreener(options) {
    return apiGet("/screener", options);
  }

  // Expose a small global object for the other plain JS files.
  window.StockCastAPI = {
    getSymbols: getSymbols,
    getPrices: getPrices,
    getForecast: getForecast,
    getScreener: getScreener
  };
})();
