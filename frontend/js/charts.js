/*
  StockCast dashboard - chart helpers
  - Creates Chart.js charts for price history and forecast ranges.
  - Reads Weather Forecast theme tokens from CSS variables.
  - Adds a custom canvas "ridge" plugin for history/forecast visual depth.
  - No new libraries. No API/engine changes.
*/

(function () {
  "use strict";

  var FONT_SANS = '"Lato", -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif';
  var FONT_MONO = '"IBM Plex Mono", ui-monospace, SFMono-Regular, Menlo, Consolas, monospace';

  // Ridge strength knob (the only place to change the default).
  // Options: "subtle" | "strong". Can also be previewed with ?ridge=subtle|strong.
  var RIDGE_STRENGTH = "subtle";
  var RIDGE_PRESETS = {
    subtle: {
      historyFillTop: 0.18,
      historyFillBottom: 0.0,
      forecastLinesPerZone: 7,
      forecastLineAlphaMax: 0.16,
      forecastLineAlphaMin: 0.03,
      forecastLineWidth: 1,
      forecastEdgeWidth: 1.1
    },
    strong: {
      historyFillTop: 0.30,
      historyFillBottom: 0.0,
      forecastLinesPerZone: 12,
      forecastLineAlphaMax: 0.30,
      forecastLineAlphaMin: 0.05,
      forecastLineWidth: 1.1,
      forecastEdgeWidth: 1.2
    }
  };

  function getRidgePreset() {
    var name = RIDGE_STRENGTH;
    try {
      var params = new URLSearchParams(window.location.search || "");
      var q = params.get("ridge");
      if (q === "subtle" || q === "strong") name = q;
    } catch (_e) {}
    return RIDGE_PRESETS[name] || RIDGE_PRESETS.subtle;
  }

  if (window.Chart && Chart.defaults && Chart.defaults.font) {
    Chart.defaults.font.family = FONT_SANS;
    Chart.defaults.color = "#A7ADB7";
  }

  function readTheme() {
    var styles = getComputedStyle(document.documentElement);
    function v(name, fallback) {
      var value = styles.getPropertyValue(name).trim();
      return value || fallback;
    }
    var medianWidth = parseFloat(v("--median-line-width", "2.5"));
    if (!isFinite(medianWidth)) {
      medianWidth = 2.5;
    }
    return {
      ink: v("--color-text", "#EDF0F5"),
      muted: v("--color-text-muted", "#A7ADB7"),
      secondary: v("--color-text-secondary", "#C3C9D2"),
      grid: v("--chart-grid", "rgba(237, 240, 245, 0.06)"),
      accent: v("--color-accent", "#FF4E1B"),
      canvas: v("--color-canvas", "#020305"),
      median: v("--color-median", "#FF4E1B"),
      // Requested ridge colors (history moss, forecast orange).
      historical: "#99A57D",
      forecast: "#F77E0D",
      band90: "rgba(247, 126, 13, 0.16)",
      band50: "rgba(247, 126, 13, 0.30)",
      bandEdge90: "rgba(247, 126, 13, 0.58)",
      bandEdge50: "rgba(247, 126, 13, 0.82)",
      medianWidth: medianWidth
    };
  }

  function prefersReducedMotion() {
    return typeof window.matchMedia === "function" &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  }

  function revealChartCanvas(chart) {
    var wrap = chart.canvas && chart.canvas.parentElement;
    if (wrap && wrap.hidden) {
      wrap.hidden = false;
      chart.resize();
    }
  }

  function formatMoney(value, currency) {
    if (typeof value !== "number" || !isFinite(value)) {
      return "-";
    }
    var code = (currency || "").trim();
    var prefix = "₹";
    if (code && code !== "INR" && code !== "₹") {
      prefix = code + " ";
    }
    var number = value.toLocaleString("en-IN", {
      minimumFractionDigits: 2,
      maximumFractionDigits: 2
    });
    return prefix + number;
  }

  function finite(value) {
    return typeof value === "number" && isFinite(value);
  }

  function lerp(a, b, t) {
    return a + (b - a) * t;
  }

  function rgba(hex, alpha) {
    var h = String(hex || "").replace("#", "");
    if (h.length === 3) h = h[0] + h[0] + h[1] + h[1] + h[2] + h[2];
    var r = parseInt(h.slice(0, 2), 16);
    var g = parseInt(h.slice(2, 4), 16);
    var b = parseInt(h.slice(4, 6), 16);
    if (!isFinite(r) || !isFinite(g) || !isFinite(b)) return hex;
    return "rgba(" + r + "," + g + "," + b + "," + alpha + ")";
  }

  function getX(chart, index) {
    var xScale = chart.scales.x;
    if (!xScale || typeof xScale.getPixelForValue !== "function") return NaN;
    var xs = (chart.$ridge && chart.$ridge.xs) || [];
    if (finite(xs[index])) return xScale.getPixelForValue(xs[index]);
    var p = xScale.getPixelForValue(index);
    return isFinite(p) ? p : NaN;
  }

  // Linear x scale labels: real dates on the history side, "+N days" on forecast side.
  function xTickLabel(chart, value) {
    var ridge = (chart && chart.$ridge) || {};
    var hist = ridge.history || { labels: [], values: [] };
    var hn = hist.labels.length;
    if (!hn || !finite(value)) return "";
    var f = ridge.forecast;
    var clamp = function (i) { return Math.max(0, Math.min(hn - 1, i)); };
    if (f && f.p05 && f.p05.length) {
      if (value >= 60) {
        var maxDay = f.days[f.days.length - 1];
        var day = Math.round(((value - 60) / 40) * maxDay);
        // At the join (x = 60), show the last stored date rather than "+0 days".
        return day <= 0 ? hist.labels[hn - 1] : "+" + day + " days";
      }
      return hist.labels[clamp(Math.round((value / 60) * (hn - 1)))];
    }
    return hist.labels[clamp(Math.round((value / 100) * (hn - 1)))];
  }

  function pointY(dataset, index) {
    var p = dataset && dataset.data && dataset.data[index];
    if (p && typeof p === "object") return p.y;
    return p;
  }

  function getY(chart, value) {
    var yScale = chart.scales.y;
    if (!yScale || !finite(value)) return NaN;
    return yScale.getPixelForValue(value);
  }

  function clipArea(ctx, area) {
    ctx.beginPath();
    ctx.rect(area.left, area.top, area.right - area.left, area.bottom - area.top);
    ctx.clip();
  }

  function drawLine(ctx, chart, series, opts) {
    var started = false;
    ctx.beginPath();
    for (var i = 0; i < series.length; i++) {
      var v = series[i];
      if (!finite(v)) { started = false; continue; }
      var x = getX(chart, i);
      var y = getY(chart, v) + (opts.yOffsetPx || 0);
      if (!isFinite(x) || !isFinite(y)) continue;
      if (!started) { ctx.moveTo(x, y); started = true; }
      else { ctx.lineTo(x, y); }
    }
    ctx.strokeStyle = opts.strokeStyle;
    ctx.lineWidth = opts.lineWidth || 1;
    ctx.globalAlpha = opts.alpha == null ? 1 : opts.alpha;
    ctx.stroke();
  }

  function drawFillUnder(ctx, chart, series, color, topAlpha, bottomAlpha) {
    var points = [];
    for (var i = 0; i < series.length; i++) {
      var v = series[i];
      if (!finite(v)) continue;
      var x = getX(chart, i);
      var y = getY(chart, v);
      if (!isFinite(x) || !isFinite(y)) continue;
      points.push({ x: x, y: y });
    }
    if (points.length < 2) return;
    var area = chart.chartArea;
    var grad = ctx.createLinearGradient(0, area.top, 0, area.bottom);
    grad.addColorStop(0, rgba(color, topAlpha));
    grad.addColorStop(1, rgba(color, bottomAlpha));
    ctx.beginPath();
    ctx.moveTo(points[0].x, points[0].y);
    for (var j = 1; j < points.length; j++) ctx.lineTo(points[j].x, points[j].y);
    ctx.lineTo(points[points.length - 1].x, area.bottom);
    ctx.lineTo(points[0].x, area.bottom);
    ctx.closePath();
    ctx.fillStyle = grad;
    ctx.globalAlpha = 1;
    ctx.fill();
  }

  function drawHistoryRidge(ctx, chart, ridge) {
    var hist = ridge.displayHistory || ridge.history;
    if (!hist || !hist.values || hist.values.length === 0) return;
    // One soft gradient fill under the exact stored history line.
    // No offset copies: the real line stays exact and clean.
    drawFillUnder(ctx, chart, hist.values, ridge.theme.historical,
      ridge.preset.historyFillTop, ridge.preset.historyFillBottom);
  }

  function buildSeries(length, index, values) {
    var out = [];
    for (var i = 0; i < length; i++) out.push(null);
    if (!values || !values.length) return out;
    for (var j = 0; j < values.length; j++) {
      var idx = index + j;
      if (idx >= 0 && idx < length) out[idx] = values[j];
    }
    return out;
  }

  function drawForecastInterpolation(ctx, chart, ridge) {
    var f = ridge.forecast;
    if (!f || !f.p05 || !f.p05.length) return;
    var labelsLen = (chart.data.labels || []).length;
    var start = f.startIndex || 0;
    var p05 = buildSeries(labelsLen, start, f.p05);
    var p25 = buildSeries(labelsLen, start, f.p25);
    var p50 = buildSeries(labelsLen, start, f.p50);
    var p75 = buildSeries(labelsLen, start, f.p75);
    var p95 = buildSeries(labelsLen, start, f.p95);
    var preset = ridge.preset;
    var n = preset.forecastLinesPerZone;

    // Interpolated lines are shading only (not simulations), fading to edges.
    for (var i = 1; i <= n; i++) {
      var t = i / (n + 1); // 0 near p25/p75, 1 near p05/p95
      var lower = [];
      var upper = [];
      for (var k = 0; k < labelsLen; k++) {
        lower.push(finite(p25[k]) && finite(p05[k]) ? lerp(p25[k], p05[k], t) : null);
        upper.push(finite(p75[k]) && finite(p95[k]) ? lerp(p75[k], p95[k], t) : null);
      }
      // lower zone: fade toward p05 edge
      drawLine(ctx, chart, lower, {
        strokeStyle: ridge.theme.forecast,
        lineWidth: preset.forecastLineWidth,
        alpha: lerp(preset.forecastLineAlphaMax, preset.forecastLineAlphaMin, t),
        yOffsetPx: 0
      });
      // upper zone: fade toward p95 edge
      drawLine(ctx, chart, upper, {
        strokeStyle: ridge.theme.forecast,
        lineWidth: preset.forecastLineWidth,
        alpha: lerp(preset.forecastLineAlphaMax, preset.forecastLineAlphaMin, t),
        yOffsetPx: 0
      });
    }

    // Keep range edges clear (real percentile boundaries).
    drawLine(ctx, chart, p05, { strokeStyle: ridge.theme.bandEdge90, lineWidth: preset.forecastEdgeWidth, alpha: 0.95, yOffsetPx: 0 });
    drawLine(ctx, chart, p95, { strokeStyle: ridge.theme.bandEdge90, lineWidth: preset.forecastEdgeWidth, alpha: 0.95, yOffsetPx: 0 });
    drawLine(ctx, chart, p25, { strokeStyle: ridge.theme.bandEdge50, lineWidth: preset.forecastEdgeWidth, alpha: 0.95, yOffsetPx: 0 });
    drawLine(ctx, chart, p75, { strokeStyle: ridge.theme.bandEdge50, lineWidth: preset.forecastEdgeWidth, alpha: 0.95, yOffsetPx: 0 });

    // Median is drawn by the dataset itself (boldest). We do not redraw it here.
  }

  function drawJoinDivider(ctx, chart, ridge) {
    var f = ridge.forecast;
    if (!f || !f.p05 || !f.p05.length) return;
    var idx = f.startIndex || 0;
    var x = getX(chart, idx);
    var area = chart.chartArea;
    if (!isFinite(x)) return;
    ctx.save();
    ctx.beginPath();
    ctx.rect(area.left, area.top, area.right - area.left, area.bottom - area.top);
    ctx.clip();
    ctx.strokeStyle = rgba(ridge.theme.ink, 0.22);
    ctx.lineWidth = 1;
    ctx.setLineDash([4, 4]);
    ctx.beginPath();
    ctx.moveTo(x + 0.5, area.top);
    ctx.lineTo(x + 0.5, area.bottom);
    ctx.stroke();
    ctx.setLineDash([]);

    var label = "Last stored price";
    ctx.font = '10px "Lato", sans-serif';
    ctx.fillStyle = rgba(ridge.theme.secondary, 0.9);
    ctx.textAlign = "left";
    ctx.textBaseline = "top";
    var pad = 4;
    var textX = x + 6;
    var maxX = area.right - 110;
    if (textX > maxX) {
      ctx.textAlign = "right";
      textX = x - 6;
    }
    ctx.fillText(label, textX, area.top + pad);
    ctx.restore();
  }

  var stockRidgePlugin = {
    id: "stockRidge",
    beforeDatasetsDraw: function (chart) {
      var ridge = chart.$ridge;
      if (!ridge || !ridge.enabled) return;
      var area = chart.chartArea;
      if (!area) return;
      var ctx = chart.ctx;
      ctx.save();
      clipArea(ctx, area);
      drawHistoryRidge(ctx, chart, ridge);
      drawForecastInterpolation(ctx, chart, ridge);
      ctx.restore();
      drawJoinDivider(ctx, chart, ridge);
    }
  };

  function commonScaleOptions(theme, xTitle, yTitle) {
    return {
      x: {
        type: "linear",
        min: 0,
        max: 100,
        title: {
          display: true,
          text: xTitle,
          color: theme.muted,
          font: { family: FONT_SANS, size: 11, weight: "700" }
        },
        ticks: {
          color: theme.muted,
          maxTicksLimit: window.innerWidth < 700 ? 6 : 11,
          font: { family: FONT_MONO, size: 10 },
          maxRotation: 0,
          callback: function (value) {
            return xTickLabel(this.chart, Number(value));
          }
        },
        // No vertical gridlines; only faint horizontal ones on the y axis.
        grid: { display: false, drawBorder: false },
        border: { display: false }
      },
      y: {
        title: {
          display: true,
          text: yTitle,
          color: theme.muted,
          font: { family: FONT_SANS, size: 11, weight: "700" }
        },
        ticks: {
          color: theme.muted,
          font: { family: FONT_MONO, size: 10 },
          callback: function (value) {
            return "₹" + Number(value).toLocaleString("en-IN", { maximumFractionDigits: 0 });
          }
        },
        grid: { color: theme.grid, drawBorder: false },
        border: { display: false }
      }
    };
  }

  function tooltipOptions(theme) {
    return {
      backgroundColor: theme.canvas,
      titleColor: theme.ink,
      bodyColor: theme.secondary,
      titleFont: { family: FONT_MONO, size: 12 },
      bodyFont: { family: FONT_MONO, size: 12 },
      borderColor: theme.accent,
      borderWidth: 1,
      padding: 10,
      displayColors: true
    };
  }

  function historyForecastDividerPlugin() {
    // Divider is drawn by stockRidgePlugin; keep a no-op hook point for clarity.
    return stockRidgePlugin;
  }

  function createPriceChart(canvas) {
    var theme = readTheme();
    var chart = new Chart(canvas, {
      type: "line",
      data: {
        labels: [],
        datasets: [
          {
            label: "Price history",
            data: [],
            borderColor: theme.historical,
            backgroundColor: theme.historical,
            borderWidth: 2.2,
            pointRadius: 0,
            pointHoverRadius: 0,
            pointHitRadius: 8,
            tension: 0,
            fill: false,
            order: 1
          },
          {
            label: "p95 boundary",
            data: [],
            borderColor: theme.bandEdge90,
            borderWidth: 1,
            backgroundColor: "rgba(0,0,0,0)",
            pointRadius: 0,
            pointHoverRadius: 0,
            pointHitRadius: 0,
            fill: false,
            tension: 0,
            spanGaps: false,
            isHelper: true,
            order: 5
          },
          {
            label: "90% range",
            data: [],
            borderColor: theme.bandEdge90,
            borderWidth: 1,
            backgroundColor: theme.band90,
            pointRadius: 0,
            pointHoverRadius: 0,
            pointHitRadius: 0,
            fill: "-1",
            tension: 0,
            spanGaps: false,
            isHelper: false,
            order: 6
          },
          {
            label: "p75 boundary",
            data: [],
            borderColor: theme.bandEdge50,
            borderWidth: 1,
            backgroundColor: "rgba(0,0,0,0)",
            pointRadius: 0,
            pointHoverRadius: 0,
            pointHitRadius: 0,
            fill: false,
            tension: 0,
            spanGaps: false,
            isHelper: true,
            order: 5
          },
          {
            label: "50% range",
            data: [],
            borderColor: theme.bandEdge50,
            borderWidth: 1,
            backgroundColor: theme.band50,
            pointRadius: 0,
            pointHoverRadius: 0,
            pointHitRadius: 0,
            fill: "-1",
            tension: 0,
            spanGaps: false,
            isHelper: false,
            order: 4
          },
          {
            label: "Median",
            data: [],
            borderColor: theme.median,
            backgroundColor: theme.median,
            borderWidth: 2.5,
            pointRadius: 0,
            pointHoverRadius: 0,
            pointHitRadius: 8,
            fill: false,
            tension: 0,
            spanGaps: false,
            isHelper: false,
            order: 0
          }
        ]
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        animation: false,
        interaction: { mode: "index", intersect: false },
        plugins: {
          legend: {
            // The single legend is the custom one above the chart.
            display: false
          },
          tooltip: Object.assign(tooltipOptions(theme), {
            filter: function (tooltipItem) {
              return !tooltipItem.dataset.isHelper && tooltipItem.parsed.y !== null;
            },
            callbacks: {
              title: function (items) {
                if (!items || items.length === 0) return "";
                var chart = items[0].chart;
                var idx = items[0].dataIndex;
                var ridge = chart.$ridge || {};
                var hist = ridge.history || { labels: [] };
                var f = ridge.forecast;
                if (f && f.startIndex != null && idx >= f.startIndex) {
                  var day = idx - f.startIndex;
                  if (day === 0) {
                    return "Last stored price (day 0) · " + hist.labels[hist.labels.length - 1];
                  }
                  return "Trading day +" + day + " (simulation)";
                }
                return "History: " + hist.labels[idx];
              },
              label: function (context) {
                var label = context.dataset.label || "Value";
                var value = context.parsed.y;
                var chart = context.chart;
                var idx = context.dataIndex;
                var currency = chart.$currency || "";
                if (value == null || !isFinite(value)) return null;
                if (label === "Median") return "Median: " + formatMoney(value, currency);
                if (label === "50% range") {
                  var p75 = pointY(chart.data.datasets[3], idx);
                  var p25 = pointY(chart.data.datasets[4], idx);
                  if (!finite(p25) || !finite(p75)) return null;
                  return "50% range: " + formatMoney(p25, currency) + " to " + formatMoney(p75, currency);
                }
                if (label === "90% range") {
                  var p95 = pointY(chart.data.datasets[1], idx);
                  var p05 = pointY(chart.data.datasets[2], idx);
                  if (!finite(p05) || !finite(p95)) return null;
                  return "90% range: " + formatMoney(p05, currency) + " to " + formatMoney(p95, currency);
                }
                if (label === "Price history") return "Price history: " + formatMoney(value, currency);
                return label + ": " + formatMoney(value, currency);
              }
            }
          })
        },
        scales: commonScaleOptions(theme, "Date / trading days ahead (different scales)", "Adjusted close price")
      },
      plugins: [historyForecastDividerPlugin()]
    });

    chart.$ridge = {
      enabled: true,
      theme: theme,
      preset: getRidgePreset(),
      history: { labels: [], values: [] },
      forecast: null
    };
    armRevealInteractionGuard(chart);
    return chart;
  }

  function computeYBounds(chart) {
    var ridge = chart.$ridge || {};
    var hist = (ridge.history && ridge.history.values) || [];
    var f = ridge.forecast;
    var min = Infinity;
    var max = -Infinity;
    function include(v) { if (finite(v)) { if (v < min) min = v; if (v > max) max = v; } }
    for (var i = 0; i < hist.length; i++) include(hist[i]);
    if (f) {
      [f.p05, f.p25, f.p50, f.p75, f.p95].forEach(function (arr) {
        (arr || []).forEach(include);
      });
    }
    if (!isFinite(min) || !isFinite(max)) return null;
    if (min === max) { min = min * 0.98; max = max * 1.02; }
    var pad = (max - min) * 0.08;
    return { min: min - pad, max: max + pad };
  }

  function applyThemeToChart(chart) {
    var theme = readTheme();
    chart.$ridge.theme = theme;
    chart.$ridge.preset = getRidgePreset();
    chart.data.datasets[0].borderColor = theme.historical;
    chart.data.datasets[0].backgroundColor = theme.historical;
    chart.data.datasets[1].borderColor = theme.bandEdge90;
    chart.data.datasets[2].borderColor = theme.bandEdge90;
    chart.data.datasets[2].backgroundColor = theme.band90;
    chart.data.datasets[3].borderColor = theme.bandEdge50;
    chart.data.datasets[4].borderColor = theme.bandEdge50;
    chart.data.datasets[4].backgroundColor = theme.band50;
    chart.data.datasets[5].borderColor = theme.median;
    chart.data.datasets[5].backgroundColor = theme.median;
    chart.data.datasets[5].borderWidth = theme.medianWidth;

    chart.options.plugins.legend.display = false;
    chart.options.scales.x.title.color = theme.muted;
    chart.options.scales.x.ticks.color = theme.muted;
    chart.options.scales.x.ticks.font = { family: FONT_MONO, size: 10 };
    chart.options.scales.x.grid.display = false;
    chart.options.scales.y.title.color = theme.muted;
    chart.options.scales.y.ticks.color = theme.muted;
    chart.options.scales.y.ticks.font = { family: FONT_MONO, size: 10 };
    chart.options.scales.y.grid.color = theme.grid;
    return theme;
  }

  function renderCombined(chart, animate) {
    var ridge = chart.$ridge;
    // Stop any in-flight animation so a quick forecast run after a ticker or
    // interval change does not leave history points at old x positions.
    if (typeof chart.stop === "function") chart.stop();
    var theme = applyThemeToChart(chart);
    var hist = ridge.history || { labels: [], values: [] };
    var f = ridge.forecast;
    var hasForecast = !!(f && f.p05 && f.p05.length);
    var histLen = hist.labels.length;
    // No downsampling: every stored history row (including all highs and lows) is kept.
    // A linear 0..100 x scale gives history 0..60 and forecast 60..100, so the
    // forecast always gets >=30% width regardless of how many history rows exist.
    var joinIndex = hasForecast ? histLen - 1 : null;
    var extraForecastDays = hasForecast ? Math.max(0, f.p05.length - 1) : 0;
    var totalLen = histLen + extraForecastDays;
    var xs = [];
    var i;
    for (i = 0; i < histLen; i++) {
      xs.push(hasForecast ? (histLen > 1 ? (i / (histLen - 1)) * 60 : 60)
                          : (histLen > 1 ? (i / (histLen - 1)) * 100 : 50));
    }
    if (hasForecast) {
      var span = Math.max(1, f.p05.length - 1);
      for (i = 1; i <= extraForecastDays; i++) {
        xs.push(60 + (i / span) * 40);
      }
    }
    // Keep labels aligned with data indices for tooltips / diagnostics.
    var labels = hist.labels.slice();
    if (hasForecast) {
      for (i = 1; i < f.days.length; i++) labels.push("+" + f.days[i] + "d");
    }
    chart.data.labels = labels;

    function point(x, y) {
      return { x: x, y: finite(y) ? y : null };
    }

    // Every entry is an {x, y} object with a numeric x; missing values use
    // y: null. Mixing primitive null with objects on a linear scale makes
    // Chart.js parse the forecast side as primitives and skip its points.
    var histSeries = [];
    for (i = 0; i < totalLen; i++) {
      histSeries.push(point(xs[i], i < histLen ? hist.values[i] : null));
    }
    chart.data.datasets[0].data = histSeries;
    chart.data.datasets[0].label = "Price history";

    function forecastSeries(arr) {
      var out = [];
      for (var idx = 0; idx < totalLen; idx++) {
        var k = idx - joinIndex;
        var hasPoint = hasForecast && k >= 0 && k < arr.length;
        out.push(point(xs[idx], hasPoint ? arr[k] : null));
      }
      return out;
    }

    chart.data.datasets[1].data = forecastSeries(hasForecast ? f.p95 : []); // p95 boundary helper
    chart.data.datasets[2].data = forecastSeries(hasForecast ? f.p05 : []); // 90% range (fill to p95)
    chart.data.datasets[3].data = forecastSeries(hasForecast ? f.p75 : []); // p75 boundary helper
    chart.data.datasets[4].data = forecastSeries(hasForecast ? f.p25 : []); // 50% range (fill to p75)
    chart.data.datasets[5].data = forecastSeries(hasForecast ? f.p50 : []); // median

    chart.$ridge.displayHistory = { labels: hist.labels.slice(), values: hist.values.slice() };
    chart.$ridge.xs = xs;
    chart.$ridge.forecastStartIndex = joinIndex;
    if (hasForecast) chart.$ridge.forecast.startIndex = joinIndex;

    chart.options.scales.x.min = 0;
    chart.options.scales.x.max = 100;
    chart.options.scales.x.ticks.maxTicksLimit = window.innerWidth < 700 ? 6 : 11;
    chart.options.scales.x.title.text = hasForecast
      ? "History (compressed)  |  simulated trading days ahead (different time scales)"
      : "Date";
    chart.options.scales.y.title.text = "Adjusted close price" + (chart.$currency ? " (" + chart.$currency + ")" : "");

    var scaleNote = document.getElementById("prices-scale-note");
    if (scaleNote) scaleNote.hidden = !hasForecast;

    var bounds = computeYBounds(chart);
    if (bounds) {
      chart.options.scales.y.min = bounds.min;
      chart.options.scales.y.max = bounds.max;
    } else {
      delete chart.options.scales.y.min;
      delete chart.options.scales.y.max;
    }

    // Legend remains: 90% range, 50% range, Median, Price history (no helpers).
    // Chart.js's own animation is turned off; the left-to-right reveal is
    // driven by the off-screen snapshot loop in startPlotReveal().
    chart.options.animation = false;
    chart.update("none");
    // Stop any in-flight reveal loop: this render's static draw is the new baseline.
    stopPlotReveal(chart);
    if (!prefersReducedMotion()) {
      var areaRect = plotAreaRect(chart);
      if (areaRect) {
        var phases = [];
        if (hasForecast && joinIndex != null && chart.scales && chart.scales.x) {
          var joinX = chart.scales.x.getPixelForValue(xs[joinIndex]);
          if (typeof joinX === "number" && isFinite(joinX)) {
            if (animate) {
              // Interval change with a forecast still shown: the history
              // reveals first (left edge to the join divider), then the
              // forecast region (join divider to the right). The fan must
              // not appear before the history reveal has finished.
              phases.push({ startX: areaRect.left, endX: joinX, duration: REVEAL_HISTORY_MS });
              phases.push({ startX: joinX, endX: areaRect.right, duration: REVEAL_FORECAST_MS });
            } else {
              // Forecast only: from the join divider to the right.
              phases.push({ startX: joinX, endX: areaRect.right, duration: REVEAL_FORECAST_MS });
            }
          }
        }
        if (phases.length === 0 && animate) {
          phases.push({ startX: areaRect.left, endX: areaRect.right, duration: REVEAL_HISTORY_MS });
        }
        if (phases.length > 0) {
          chart.$plotSnapshot = null;
          startRevealPhases(chart, phases);
        }
      }
    }
  }

  function updatePriceChart(chart, labels, values, currencyLabel, animate) {
    if (labels.length > 0) {
      revealChartCanvas(chart);
    } else {
      // Empty history means the view is being reset; clear the overlay too.
      chart.$ridge.forecast = null;
    }
    chart.$currency = currencyLabel || "";
    chart.$ridge.history = { labels: labels || [], values: values || [] };
    renderCombined(chart, animate);
  }

  function clearForecastOverlay(chart) {
    chart.$ridge.forecast = null;
    renderCombined(chart, false);
  }

  function createForecastChart(canvas) {
    // Legacy compatibility: return a hidden dummy chart object wrapper if called unexpectedly.
    // The main combined chart is used instead.
    return createPriceChart(canvas);
  }

  function updateForecastChart(chart, labels, p05, p25, p50, p75, p95, currencyLabel, animate) {
    // `chart` here is the main combined chart in app.js usage after wiring.
    // Keep signature compatible with existing calls.
    if (!chart.$ridge) return;
    if (labels && labels.length > 0) revealChartCanvas(chart);
    if (currencyLabel) chart.$currency = currencyLabel;
    if (!labels || labels.length === 0) {
      chart.$ridge.forecast = null;
      renderCombined(chart, false);
      return;
    }
    var days = (labels || []).map(function (d) { return Number(d); });
    chart.$ridge.forecast = {
      days: days,
      p05: p05 || [],
      p25: p25 || [],
      p50: p50 || [],
      p75: p75 || [],
      p95: p95 || [],
      startIndex: null
    };
    // No animation when reduced motion is on. Forecast reveal uses static draw.
    renderCombined(chart, false);
  }

  // ---------- Left-to-right reveal (off-screen snapshot, rAF only) ----------
  var REVEAL_HISTORY_MS = 800;
  var REVEAL_FORECAST_MS = 700;

  function easeOutQuad(t) {
    return 1 - (1 - t) * (1 - t);
  }

  function plotAreaRect(chart) {
    var area = chart && chart.chartArea;
    if (!area) return null;
    return {
      left: area.left,
      top: area.top,
      right: area.left + area.width,
      bottom: area.top + area.height,
      width: area.width,
      height: area.height
    };
  }

  function stopPlotReveal(chart) {
    // Stop the running animation loop without touching the canvas.
    if (!chart || !chart.$plotReveal) return;
    if (chart.$plotReveal.raf) {
      cancelAnimationFrame(chart.$plotReveal.raf);
      chart.$plotReveal.raf = null;
    }
    chart.$plotReveal = null;
  }

  function restorePlotSnapshot(chart) {
    // Redraw the finished chart (from the off-screen copy) in full.
    if (!chart || !chart.$plotSnapshot) return;
    var off = chart.$plotSnapshot;
    if (!off || !off.width) return;
    var ctx = chart && chart.ctx;
    if (!ctx) return;
    ctx.save();
    try {
      // Identity transform: draw in device pixel space.
      ctx.setTransform(1, 0, 0, 1, 0, 0);
      ctx.drawImage(off, 0, 0);
    } finally {
      ctx.restore();
    }
  }

  function cancelPlotReveal(chart) {
    // Cancel the running animation and finish immediately with the
    // fully revealed chart (no leftover partial reveal).
    stopPlotReveal(chart);
    restorePlotSnapshot(chart);
  }

  function captureCanvasSnapshot(chart) {
    // Copy the finished chart (axes + plot content) into an off-screen
    // canvas with the same device-pixel size as the live canvas.
    var live = chart && chart.canvas;
    if (!live || typeof live.width !== "number") return null;
    var off = document.createElement("canvas");
    off.width = live.width;
    off.height = live.height;
    try {
      var offCtx = off.getContext("2d");
      if (!offCtx) return null;
      offCtx.drawImage(live, 0, 0, live.width, live.height);
    } catch (e) {
      return null;
    }
    return off;
  }

  // Redraw the full finished chart from the off-screen copy, but only
  // reveal the left part of the plot area (up to revealX). Everything
  // outside the plot area (axes, labels) is redrawn in full.
  function drawRevealedFrame(chart, state, revealX) {
    var ctx = chart && chart.ctx;
    if (!ctx || !state || !state.off || !state.off.width) return;
    var area = plotAreaRect(chart);
    if (!area) return;
    var live = chart && chart.canvas;
    if (!live || !live.width || !live.height) return;
    var dpr = window.devicePixelRatio || 1;
    // Device-pixel rect of the plot area.
    var x0 = area.left * dpr;
    var y0 = area.top * dpr;
    var x1 = area.right * dpr;
    var y1 = area.bottom * dpr;
    var w = live.width;
    var h = live.height;
    // Revealed width inside the plot area (device px), clamped to the plot area.
    var revealW = Math.max(0, Math.min(revealX, area.right) - area.left) * dpr;
    revealW = Math.min(revealW, x1 - x0);
    ctx.save();
    try {
      // Identity transform: draw in device pixel space.
      ctx.setTransform(1, 0, 0, 1, 0, 0);
      // Hide the whole plot area; it will be redrawn from the copy.
      ctx.clearRect(x0, y0, x1 - x0, y1 - y0);
      // Redraw everything outside the plot area (axes, titles, labels).
      if (y0 > 0) {
        ctx.drawImage(state.off, 0, 0, w, y0, 0, 0, w, y0);
      }
      if (y1 < h) {
        ctx.drawImage(state.off, 0, y1, w, h - y1, 0, y1, w, h - y1);
      }
      // Redraw the revealed part of the plot area from the copy.
      if (revealW > 0) {
        ctx.drawImage(state.off, x0, y0, revealW, y1 - y0, x0, y0, revealW, y1 - y0);
      }
    } finally {
      ctx.restore();
    }
  }

  function startPlotReveal(chart, opts, onDone) {
    // Only one reveal loop at a time.
    stopPlotReveal(chart);
    var area = plotAreaRect(chart);
    if (!area || !chart || !chart.canvas) return;
    // Capture the off-screen copy once per render; later phases reuse it.
    if (!chart.$plotSnapshot) {
      var off = captureCanvasSnapshot(chart);
      if (!off) return;
      chart.$plotSnapshot = off;
    }
    var state = {
      raf: null,
      startTime: null,
      duration: opts.duration,
      startX: opts.startX,
      endX: opts.endX,
      chart: chart,
      off: chart.$plotSnapshot,
      onDone: typeof onDone === "function" ? onDone : null
    };
    chart.$plotReveal = state;

    function frame(now) {
      if (state.startTime === null) state.startTime = now;
      var elapsed = now - state.startTime;
      var t = Math.min(1, elapsed / state.duration);
      var f = easeOutQuad(t);
      var revealX = state.startX + f * (state.endX - state.startX);
      drawRevealedFrame(state.chart, state, revealX);
      if (t >= 1) {
        cancelAnimationFrame(state.raf);
        state.raf = null;
        chart.$plotReveal = null;
        // Ensure the fully revealed state.
        drawRevealedFrame(state.chart, state, state.endX);
        if (state.onDone) state.onDone();
        return;
      }
      state.raf = requestAnimationFrame(frame);
    }
    state.raf = requestAnimationFrame(frame);
  }

  function startRevealPhases(chart, phases) {
    var idx = 0;
    function next() {
      if (idx >= phases.length) return;
      var p = phases[idx++];
      startPlotReveal(chart, p, next);
    }
    next();
  }

  // Finish immediately if the user interacts during a reveal.
  function armRevealInteractionGuard(chart) {
    if (!chart || chart.$revealGuardArmed) return;
    chart.$revealGuardArmed = true;
    var finish = function () {
      // Only finish (complete) the chart if a reveal is actually running.
      if (chart.$plotReveal) cancelPlotReveal(chart);
    };
    var events = ["mousemove", "click", "touchstart", "keydown"];
    events.forEach(function (evt) {
      if (chart.canvas && chart.canvas.addEventListener) {
        chart.canvas.addEventListener(evt, finish);
      }
    });
    if (typeof window.addEventListener === "function") {
      window.addEventListener("resize", finish);
    }
  }

  window.StockCastCharts = {
    createPriceChart: createPriceChart,
    updatePriceChart: updatePriceChart,
    createForecastChart: createForecastChart,
    updateForecastChart: updateForecastChart,
    clearForecastOverlay: clearForecastOverlay
  };
})();
