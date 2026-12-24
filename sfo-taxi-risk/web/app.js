"use strict";

const result = window.SFO_RESULTS;
const labels = {schedule: "Schedule baseline", local: "+ SFO weather", regional: "+ Bay stations & buoy"};
const keys = Object.keys(labels);
const colors = {observed: "#172d42", schedule: "#ae5b20", local: "#08796e", regional: "#6261ad"};
const pct = x => x === null ? "—" : (x * 100).toFixed(1) + "%";
const val = x => x === null ? "—" : x.toFixed(4);
const count = x => x.toLocaleString("en-US");
const el = selector => document.querySelector(selector);
let cohort = "all";
let chart = "weekly";

function table(headers, rows) {
  return "<table><thead><tr>" + headers.map(h => '<th scope="col">' + h + "</th>").join("") +
    "</tr></thead><tbody>" + rows.map(row => "<tr>" + row.map((cell, i) =>
      i === 0 ? '<th scope="row">' + cell + "</th>" : "<td>" + cell + "</td>"
    ).join("") + "</tr>").join("") + "</tbody></table>";
}

function renderCohort() {
  const selected = result.cohorts[cohort];
  const best = keys.reduce((a, b) => selected.models[a].brier <= selected.models[b].brier ? a : b);
  const details = [
    ["Scored flights", count(selected.n)],
    ["Taxi-out ≥25 min", pct(selected.events / selected.n)],
    ["Lowest Brier", val(selected.models[best].brier)]
  ];
  el("#stats").innerHTML = details.map(([name, value]) =>
    "<div><dt>" + name + "</dt><dd>" + value + "</dd></div>").join("");
  el("#scores").innerHTML = keys.map(key => {
    const metrics = selected.models[key];
    return '<tr><th scope="row">' + labels[key] + '</th><td' +
      (key === best ? ' class="winner"' : "") + ">" + val(metrics.brier) + "</td><td>" +
      val(metrics.logLoss) + "</td><td>" + pct(metrics.averagePrecision) + "</td><td>" +
      pct(metrics.meanRisk) + "</td></tr>";
  }).join("");
  const intervals = result.changeIntervals;
  const range = values => values.map(val).join(" to ");
  el("#inference").textContent = cohort === "all"
    ? "95% paired week-bootstrap intervals for change in Brier. SFO weather vs. schedule: " +
        range(intervals.local) + ". Bay stations and buoy vs. SFO weather: " + range(intervals.regional) + "."
    : "The closure cohorts describe different weeks. Weather, demand, and runway work all vary across those weeks.";
}

function labelDate(day) {
  return new Intl.DateTimeFormat("en-US", {month: "short", day: "numeric", timeZone: "UTC"})
    .format(new Date(day + "T00:00:00Z"));
}

function draw() {
  const canvas = el("#plot");
  const w = canvas.clientWidth;
  const h = canvas.clientHeight;
  if (!w || !h) return;
  const pixel = window.devicePixelRatio || 1;
  canvas.width = Math.round(w * pixel);
  canvas.height = Math.round(h * pixel);
  const ctx = canvas.getContext("2d");
  ctx.scale(pixel, pixel);
  ctx.font = "11px system-ui";
  const compact = w < 540;
  const left = 40, right = w - 14, top = 15, bottom = h - 31;
  const y = (value, max) => bottom - value / max * (bottom - top);
  function line(points, color, dashed = false) {
    ctx.beginPath();
    ctx.strokeStyle = color;
    ctx.lineWidth = 2;
    ctx.setLineDash(dashed ? [5, 4] : []);
    points.forEach(([x, py], i) => i ? ctx.lineTo(x, py) : ctx.moveTo(x, py));
    ctx.stroke();
    ctx.setLineDash([]);
  }
  function point(x, py, color, radius = 2.7) {
    ctx.fillStyle = color;
    ctx.beginPath();
    ctx.arc(x, py, radius, 0, Math.PI * 2);
    ctx.fill();
  }
  function grid(max, divisions) {
    ctx.lineWidth = 1;
    for (let i = 0; i <= divisions; i++) {
      const level = max * i / divisions;
      const py = y(level, max);
      ctx.beginPath();
      ctx.strokeStyle = "#d8e2e7";
      ctx.moveTo(left, py);
      ctx.lineTo(right, py);
      ctx.stroke();
      ctx.fillStyle = "#526475";
      ctx.textAlign = "right";
      ctx.fillText(Math.round(level * 100) + "%", left - 7, py + 4);
    }
  }
  const weekly = result.weekly;
  if (chart === "weekly") {
    const max = Math.max(.2, Math.ceil(10 * Math.max(...weekly.flatMap(
      week => [week.events / week.n, ...keys.map(key => week.models[key].meanRisk)]
    ))) / 10);
    const first = Date.parse(weekly[0].week);
    const last = Date.parse(weekly.at(-1).week);
    const x = day => left + (Date.parse(day) - first) / (last - first) * (right - left);
    const closureX = x(result.closure);
    ctx.fillStyle = "#edf3ee";
    ctx.fillRect(closureX, top, right - closureX, bottom - top);
    grid(max, 4);
    line([[closureX, top], [closureX, bottom]], "#7b967b", true);
    ["schedule", "local", "regional", "observed"].forEach(key => {
      const points = weekly.map(week => [x(week.week), y(key === "observed"
        ? week.events / week.n : week.models[key].meanRisk, max)]);
      line(points, colors[key]);
      points.forEach(([px, py]) => point(px, py, colors[key]));
    });
    weekly.forEach((week, i) => {
      const step = compact ? 4 : 2;
      if (i % step) return;
      ctx.fillStyle = "#526475";
      ctx.textAlign = i === 0 ? "left" : i === weekly.length - 1 ? "right" : "center";
      ctx.fillText(labelDate(week.week), x(week.week), bottom + 18);
    });
  } else {
    const maximumBin = Math.max(...keys.flatMap(key => result.calibration[key].flatMap(
      bin => [bin.predicted, bin.observed]
    )));
    const max = Math.min(1, Math.max(.4, Math.ceil(maximumBin * 10) / 10));
    const x = value => left + value / max * (right - left);
    grid(max, 5);
    line([[x(0), y(0, max)], [x(max), y(max, max)]], "#a7b4bf", true);
    keys.forEach(key => {
      const points = result.calibration[key].map(bin => [x(bin.predicted), y(bin.observed, max)]);
      line(points, colors[key]);
      points.forEach(([px, py]) => point(px, py, colors[key], 4));
    });
    for (let i = 0; i <= 5; i++) {
      ctx.fillStyle = "#526475";
      ctx.textAlign = i === 5 ? "right" : "center";
      ctx.fillText(Math.round(max * 100 * i / 5) + "%", x(max * i / 5), bottom + 18);
    }
  }
}

function renderChart() {
  const observed = chart === "weekly";
  el("#chart-title").textContent = observed ? "Observed vs. forecast risk" : "Calibration by risk band";
  el("#chart-description").textContent = observed
    ? "All held-out flights, grouped by local week. The shaded period begins with the Jan 18 runway closure."
    : "All held-out flights. Forecast probability on the horizontal axis and observed frequency on the vertical axis.";
  const legend = observed ? {observed: "Observed", ...labels} : labels;
  el("#legend").innerHTML = Object.entries(legend).map(([key, label]) =>
    '<span><i style="background:' + colors[key] + '"></i>' + label + "</span>").join("");
  el("#chart-table").innerHTML = observed
    ? table(["Week of", "Flights", "Observed", "Schedule", "+ SFO", "+ Bay & buoy"],
      result.weekly.map(week => [labelDate(week.week), count(week.n), pct(week.events / week.n),
        ...keys.map(key => pct(week.models[key].meanRisk))]))
    : table(["Model", "Flights", "Mean forecast", "Observed frequency"],
      keys.flatMap(key => result.calibration[key].map(bin =>
        [labels[key], count(bin.n), pct(bin.predicted), pct(bin.observed)])));
  draw();
}

function listen(selector, dataKey, update) {
  const group = el(selector);
  group.addEventListener("click", event => {
    const button = event.target.closest("button");
    if (!button) return;
    group.querySelectorAll("button").forEach(item => item.setAttribute("aria-pressed", item === button));
    update(button.dataset[dataKey]);
  });
}

if (result) {
  listen("#cohort-controls", "cohort", value => { cohort = value; renderCohort(); });
  listen("#chart-controls", "chart", value => { chart = value; renderChart(); });
  renderCohort();
  renderChart();
  new ResizeObserver(draw).observe(el("#plot"));
} else {
  el("#inference").textContent = "Benchmark results are missing. Run replay.py to generate results.js.";
}
