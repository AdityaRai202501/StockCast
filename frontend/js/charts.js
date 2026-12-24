/*
  StockCast dashboard - chart helpers
  - Creates Chart.js charts for price history and forecast ranges.
  - Reads Mineral Ivory theme tokens from CSS variables.
  - Keeps legend limited to 90% range, 50% range, Median.
*/

(function () {
  "use strict";

  var FONT_SANS = '"IBM Plex Sans", -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif';
  var FONT_MONO = '"IBM Plex Mono", ui-monospace, SFMono-Regular, Menlo, Consolas, monospace';

  if (window.Chart && Chart.defaults && Chart.defaults.font) {
    Chart.defaults.font.family = FONT_SANS;
    Chart.defaults.color = "#555C62";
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
      ink: v("--color-ink", "#242A30"),
      muted: v("--color-ink-muted", "#737B80"),
      secondary: v("--color-ink-secondary", "#555C62"),
      grid: v("--color-chart-grid", "#D9D5CB"),
      accent: v("--color-accent", "#315C70"),
      accentSecondary: v("--color-accent-secondary", "#527E8D"),
      median: v("--color-median", "#242A30"),
      historical: v("--color-chart-historical", "#315C70"),
      band90: v("--color-band-90", "rgba(49, 92, 112, 0.10)"),
      band50: v("--color-band-50", "rgba(49, 92, 112, 0.20)"),
      bandEdge90: v("--color-band-edge-90", "rgba(49, 92, 112, 0.45)"),
      bandEdge50: v("--color-band-edge-50", "rgba(49, 92, 112, 0.55)"),
      surface: v("--color-surface", "#FAF9F5"),
      medianWidth: medianWidth
    };
  }

  function prefersReducedMotion() {
    return typeof window.matchMedia === "function" &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  }

  // Charts start hidden on first load. Reveal a canvas before its first real
  // data update and resize it so Chart.js gets the right dimensions.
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
    var number = value.toLocaleString("en-IN", {
      minimumFractionDigits: 2,
      maximumFractionDigits: 2
    });
    return code ? (code + " " + number) : number;
  }

  function commonScaleOptions(theme, xTitle, yTitle) {
    return {
      x: {
        title: {
          display: true,
          text: xTitle,
          color: theme.secondary,
          font: { family: FONT_SANS, size: 12, weight: "500" }
        },
        ticks: {
          color: theme.muted,
          maxTicksLimit: 10,
          font: { family: FONT_MONO, size: 11 }
        },
        grid: { color: theme.grid, drawBorder: false },
        border: { display: false }
      },
      y: {
        title: {
          display: true,
          text: yTitle,
          color: theme.secondary,
          font: { family: FONT_SANS, size: 12, weight: "500" }
        },
        ticks: {
          color: theme.muted,
          font: { family: FONT_MONO, size: 11 },
          callback: function (value) {
            return Number(value).toLocaleString("en-IN", { maximumFractionDigits: 0 });
          }
        },
        grid: { color: theme.grid, drawBorder: false },
        border: { display: false }
      }
    };
  }

  function createPriceChart(canvas) {
    var theme = readTheme();
    return new Chart(canvas, {
      type: "line",
      data: {
        labels: [],
        datasets: [
          {
            label: "Adjusted close",
            data: [],
            borderColor: theme.historical,
            backgroundColor: theme.historical,
            borderWidth: 2,
            pointRadius: 0,
            pointHitRadius: 8,
            tension: 0.1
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
            labels: {
              color: theme.secondary,
              usePointStyle: true,
              boxWidth: 10,
              font: { family: FONT_SANS, size: 12 }
            }
          },
          tooltip: {
            backgroundColor: "#FAF9F5",
            titleColor: "#242A30",
            bodyColor: "#555C62",
            borderColor: "#D1CCC0",
            borderWidth: 1,
            padding: 10,
            displayColors: true,
            callbacks: {
              label: function (context) {
                var label = context.dataset.label || "Value";
                var value = context.parsed.y;
                if (typeof value === "number") {
                  return label + ": " + formatMoney(value, context.chart.$currency || "");
                }
                return label;
              }
            }
          }
        },
        scales: commonScaleOptions(theme, "Date", "Adjusted close price")
      }
    });
  }

  function updatePriceChart(chart, labels, values, currencyLabel, animate) {
    if (labels.length > 0) {
      revealChartCanvas(chart);
    }
    var theme = readTheme();
    var yLabel = "Adjusted close price" + (currencyLabel ? " (" + currencyLabel + ")" : "");
    chart.$currency = currencyLabel || "";
    chart.data.labels = labels;
    chart.data.datasets[0].data = values;
    chart.data.datasets[0].borderColor = theme.historical;
    chart.data.datasets[0].backgroundColor = theme.historical;
    chart.options.plugins.legend.labels.color = theme.secondary;
    chart.options.plugins.legend.labels.font = { family: FONT_SANS, size: 12 };
    chart.options.scales.x.title.color = theme.secondary;
    chart.options.scales.x.ticks.color = theme.muted;
    chart.options.scales.x.ticks.font = { family: FONT_MONO, size: 11 };
    chart.options.scales.x.grid.color = theme.grid;
    chart.options.scales.y.title.color = theme.secondary;
    chart.options.scales.y.title.text = yLabel;
    chart.options.scales.y.ticks.color = theme.muted;
    chart.options.scales.y.ticks.font = { family: FONT_MONO, size: 11 };
    chart.options.scales.y.grid.color = theme.grid;

    // Animate only when explicitly requested for a user-driven historical data change.
    var shouldAnimate = Boolean(animate) && !prefersReducedMotion();
    chart.config.options.animation = shouldAnimate
      ? { duration: 420, easing: "easeOutQuart" }
      : false;

    if (shouldAnimate) {
      chart.update();
      // Restore immediately so resizing and later updates remain instant.
      chart.config.options.animation = false;
    } else {
      chart.update("none");
    }
  }

  function createForecastChart(canvas) {
    var theme = readTheme();
    return new Chart(canvas, {
      type: "line",
      data: {
        labels: [],
        datasets: [
          {
            label: "p95 boundary",
            data: [],
            borderColor: theme.bandEdge90,
            borderWidth: 1,
            backgroundColor: "rgba(0, 0, 0, 0)",
            pointRadius: 0,
            pointHitRadius: 0,
            fill: false,
            tension: 0.1,
            isHelper: true
          },
          {
            label: "90% range",
            data: [],
            borderColor: theme.bandEdge90,
            borderWidth: 1,
            backgroundColor: theme.band90,
            pointRadius: 0,
            pointHitRadius: 0,
            fill: "-1",
            tension: 0.1,
            isHelper: false
          },
          {
            label: "p75 boundary",
            data: [],
            borderColor: theme.bandEdge50,
            borderWidth: 1,
            backgroundColor: "rgba(0, 0, 0, 0)",
            pointRadius: 0,
            pointHitRadius: 0,
            fill: false,
            tension: 0.1,
            isHelper: true
          },
          {
            label: "50% range",
            data: [],
            borderColor: theme.bandEdge50,
            borderWidth: 1,
            backgroundColor: theme.band50,
            pointRadius: 0,
            pointHitRadius: 0,
            fill: "-1",
            tension: 0.1,
            isHelper: false
          },
          {
            label: "Median",
            data: [],
            borderColor: theme.median,
            backgroundColor: theme.median,
            borderWidth: 2.5,
            pointRadius: 0,
            pointHitRadius: 8,
            fill: false,
            tension: 0.1,
            isHelper: false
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
            labels: {
              color: theme.secondary,
              usePointStyle: true,
              boxWidth: 10,
              font: { family: FONT_SANS, size: 12 },
              filter: function (legendItem, chartData) {
                var dataset = chartData.datasets[legendItem.datasetIndex];
                return !dataset.isHelper;
              }
            }
          },
          tooltip: {
            backgroundColor: "#FAF9F5",
            titleColor: "#242A30",
            bodyColor: "#555C62",
            borderColor: "#D1CCC0",
            borderWidth: 1,
            padding: 10,
            filter: function (tooltipItem) {
              return !tooltipItem.dataset.isHelper;
            },
            callbacks: {
              title: function (items) {
                if (!items || items.length === 0) return "";
                return "Trading day " + items[0].label;
              },
              label: function (context) {
                var label = context.dataset.label || "";
                var chart = context.chart;
                var index = context.dataIndex;
                var currency = chart.$currency || "";

                if (label === "Median") {
                  return "Median: " + formatMoney(context.parsed.y, currency);
                }
                if (label === "50% range") {
                  var p25 = chart.data.datasets[2].data[index];
                  var p75 = chart.data.datasets[3].data[index];
                  return "50% range: " + formatMoney(p25, currency) + " to " + formatMoney(p75, currency);
                }
                if (label === "90% range") {
                  var p05 = chart.data.datasets[0].data[index];
                  var p95 = chart.data.datasets[1].data[index];
                  return "90% range: " + formatMoney(p05, currency) + " to " + formatMoney(p95, currency);
                }
                return label + ": " + formatMoney(context.parsed.y, currency);
              }
            }
          }
        },
        scales: commonScaleOptions(theme, "Trading days after last available price (day 0)", "Adjusted close price")
      }
    });
  }

  function updateForecastChart(chart, labels, p05, p25, p50, p75, p95, currencyLabel) {
    if (labels.length > 0) {
      revealChartCanvas(chart);
    }
    var theme = readTheme();
    var yLabel = "Adjusted close price" + (currencyLabel ? " (" + currencyLabel + ")" : "");
    chart.$currency = currencyLabel || "";

    chart.data.labels = labels;
    chart.data.datasets[0].data = p95;
    chart.data.datasets[0].borderColor = theme.bandEdge90;
    chart.data.datasets[1].data = p05;
    chart.data.datasets[1].borderColor = theme.bandEdge90;
    chart.data.datasets[1].backgroundColor = theme.band90;
    chart.data.datasets[2].data = p75;
    chart.data.datasets[2].borderColor = theme.bandEdge50;
    chart.data.datasets[3].data = p25;
    chart.data.datasets[3].borderColor = theme.bandEdge50;
    chart.data.datasets[3].backgroundColor = theme.band50;
    chart.data.datasets[4].data = p50;
    chart.data.datasets[4].borderColor = theme.median;
    chart.data.datasets[4].backgroundColor = theme.median;
    chart.data.datasets[4].borderWidth = 2.5;

    chart.options.plugins.legend.labels.color = theme.secondary;
    chart.options.plugins.legend.labels.font = { family: FONT_SANS, size: 12 };
    chart.options.scales.x.title.color = theme.secondary;
    chart.options.scales.x.title.text = "Trading days after last available price (day 0)";
    chart.options.scales.x.ticks.color = theme.muted;
    chart.options.scales.x.ticks.font = { family: FONT_MONO, size: 11 };
    chart.options.scales.x.grid.color = theme.grid;
    chart.options.scales.y.title.color = theme.secondary;
    chart.options.scales.y.title.text = yLabel;
    chart.options.scales.y.ticks.color = theme.muted;
    chart.options.scales.y.ticks.font = { family: FONT_MONO, size: 11 };
    chart.options.scales.y.grid.color = theme.grid;
    chart.update();
  }

  window.StockCastCharts = {
    createPriceChart: createPriceChart,
    updatePriceChart: updatePriceChart,
    createForecastChart: createForecastChart,
    updateForecastChart: updateForecastChart
  };
})();
