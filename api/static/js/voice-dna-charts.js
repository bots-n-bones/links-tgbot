// Voice DNA report — renders the 13 chart_* entries from
// channel_voice_reports.chart_data_json (TZ_CHANNELS.md §7.4) into the
// [data-chart-id] canvases on the page, using Chart.js loaded via CDN.
(function () {
  "use strict";

  var dataEl = document.getElementById("chart-data");
  if (!dataEl || typeof Chart === "undefined") return;

  var chartData;
  try {
    chartData = JSON.parse(dataEl.textContent);
  } catch (e) {
    return;
  }

  var charts = [];
  function renderCharts() {
    charts.forEach(function (chart) { chart.destroy(); });
    charts = [];
    var style = getComputedStyle(document.documentElement);
    var palette = ['--moss','--fern','--emerald','--sage','--t-video','--indigo'].map(function (name) { return style.getPropertyValue(name).trim(); });
    var textMuted = style.getPropertyValue('--muted').trim();
    var gridColor = style.getPropertyValue('--hairline').trim();
    var cardColor = style.getPropertyValue('--card').trim();
    Chart.defaults.color = textMuted;
    Chart.defaults.borderColor = gridColor;
    Chart.defaults.font.family = 'IBM Plex Sans, sans-serif';

  document.querySelectorAll("[data-chart-id]").forEach(function (canvas) {
    var id = canvas.dataset.chartId;
    var spec = chartData[id];
    if (!spec) return;
    var values = (spec.data.datasets || []).flatMap(function (ds) { return ds.data || []; });
    if (!values.some(function (value) { return value !== null && value !== undefined; })) {
      var message = document.createElement('p');
      message.textContent = 'Not enough data for this chart.';
      canvas.replaceWith(message);
      return;
    }

    var datasets = (spec.data.datasets || []).map(function (ds, i) {
      var color = palette[i % palette.length];
      return Object.assign(
        {}, ds, {
          backgroundColor: spec.type === "doughnut" ? palette : spec.type === "radar" ? color + "33" : color,
          borderColor: color,
        }
      );
    });
    // A single unlabeled dataset (most of these charts) would otherwise show
    // a legend entry reading literally "undefined".
    var showLegend = spec.type === "doughnut" || datasets.length > 1 || !!(datasets[0] && datasets[0].label);

    var options = Object.assign({responsive:true, maintainAspectRatio:false}, spec.options || {});
    options.plugins = Object.assign({}, options.plugins || {}, {legend: {display:showLegend, labels:{color:textMuted}}});
    var scaleNames = spec.type === 'radar' ? ['r'] : spec.type === 'doughnut' ? [] : ['x','y'];
    options.scales = Object.assign({}, options.scales || {});
    scaleNames.forEach(function (key) {
      var scale = options.scales[key] = Object.assign({}, options.scales[key] || {});
      scale.grid = Object.assign({}, scale.grid || {}, {color:gridColor});
      scale.border = Object.assign({}, scale.border || {}, {color:gridColor});
      scale.ticks = Object.assign({}, scale.ticks || {}, {color:textMuted, backdropColor:cardColor});
      if (key === 'r') {
        scale.angleLines = {color:gridColor};
        scale.pointLabels = {color:textMuted};
      }
    });
    var chart = new Chart(canvas.getContext("2d"), {
      type: spec.type,
      data: { labels: spec.data.labels, datasets: datasets },
      options: options,
    });
    charts.push(chart);
  });
  }
  renderCharts();
  document.addEventListener('bnb:theme', function () { requestAnimationFrame(renderCharts); });
})();
