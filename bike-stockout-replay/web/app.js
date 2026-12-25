"use strict";

const data = window.STOCKOUT;
const baseline = data.baseline;
const names = {inventory: "Inventory", trend: "Station trend", full: "Peers + weather"};
const daySelect = document.querySelector("#day");
const chart = document.querySelector("#chart");
const ctx = chart.getContext("2d");
const pct = value => `${(100 * value).toFixed(1)}%`;
const signed = value => `${value >= 0 ? "+" : "−"}${(100 * Math.abs(value)).toFixed(1)}`;
const put = (id, value) => { document.getElementById(id).textContent = value; };
const number = value => value.toLocaleString("en-US");
const dateLabel = value => `Sep ${Number(value.slice(-2))}`;

put("decision", data.win ? "Full model passed" : "Full model missed");
put("baseline", pct(data.results[baseline].precision));
put("full", pct(data.results.full.precision));
put("baseline-label", names[baseline]);
put("sample", `${number(data.rows)} forecasts · ${number(data.positive)} stockouts · ${data.stations} stations`);
put("coverage", `${pct(data.rows / data.possible_rows)} of eligible station-hours had a fresh outcome and could be scored.`);
const [low, high] = data.intervals.precision;
put("interval", `Full model vs ${names[baseline].toLowerCase()} · 95% interval ${signed(low)} to ${signed(high)} percentage points in watchlist precision.`);
for (const [input, scores] of Object.entries(data.results)) {
  const row = document.querySelector("#metrics").insertRow();
  const label = input === baseline ? `${names[input]} · baseline` : names[input];
  for (const value of [label, scores.brier.toFixed(4), pct(scores.precision), pct(scores.recall)]) {
    row.insertCell().textContent = value;
  }
}
for (const [index, date] of data.dates.entries()) daySelect.add(new Option(dateLabel(date), index));
daySelect.value = Math.floor(data.dates.length / 2);

function draw() {
  const index = Number(daySelect.value);
  const series = [
    {key: baseline, color: "#314cc7", dash: [5, 4]},
    {key: "full", color: "#00735e", dash: []},
  ];
  for (const line of series) {
    const scores = data.results[line.key];
    line.points = scores.daily_hits.map((hits, day) => hits / scores.daily_nominated[day]);
  }
  const width = chart.clientWidth, height = chart.clientHeight;
  const dpr = window.devicePixelRatio || 1;
  chart.width = width * dpr;
  chart.height = height * dpr;
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  const left = 44, right = width - 14, top = 13, bottom = height - 26;
  const limit = Math.min(1, Math.max(0.4, Math.ceil(Math.max(...series.flatMap(line => line.points)) * 10) / 10));
  const x = day => left + day * (right - left) / (data.dates.length - 1);
  const y = precision => bottom - precision * (bottom - top) / limit;
  ctx.font = "11px system-ui";
  ctx.textBaseline = "middle";
  for (let tick = 0; tick <= limit + 0.001; tick += 0.1) {
    ctx.strokeStyle = "#e1e7f2";
    ctx.lineWidth = 1;
    ctx.beginPath(); ctx.moveTo(left, y(tick)); ctx.lineTo(right, y(tick)); ctx.stroke();
    ctx.fillStyle = "#53617a";
    ctx.textAlign = "right";
    ctx.fillText(`${Math.round(tick * 100)}%`, left - 6, y(tick));
  }
  for (const day of [0, 7, 14, 21, data.dates.length - 1]) {
    ctx.textAlign = day === data.dates.length - 1 ? "right" : "center";
    ctx.fillText(dateLabel(data.dates[day]), x(day), bottom + 15);
  }
  ctx.strokeStyle = "#8b9bb8";
  ctx.beginPath(); ctx.moveTo(x(index), top); ctx.lineTo(x(index), bottom); ctx.stroke();
  for (const line of series) {
    ctx.strokeStyle = line.color;
    ctx.lineWidth = 2.4;
    ctx.setLineDash(line.dash);
    ctx.beginPath();
    line.points.forEach((point, day) => {
      if (day === 0) ctx.moveTo(x(day), y(point));
      else ctx.lineTo(x(day), y(point));
    });
    ctx.stroke();
    ctx.setLineDash([]);
    ctx.fillStyle = line.color;
    ctx.beginPath(); ctx.arc(x(index), y(line.points[index]), 4, 0, 2 * Math.PI); ctx.fill();
  }
  const scores = data.results;
  const label = `${dateLabel(data.dates[index])} · ${names[baseline]} ${scores[baseline].daily_hits[index]} hits · Full model ${scores.full.daily_hits[index]} hits · ${scores.full.daily_nominated[index]} nominations per model.`;
  put("selection", label);
  chart.setAttribute("aria-label", `Daily September stockout watchlist precision. ${label}`);
}

daySelect.addEventListener("change", draw);
draw();
new ResizeObserver(draw).observe(chart);
