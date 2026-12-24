"use strict";

const data = window.FD001;
const el = (id) => document.getElementById(id);
const engines = data.engines.toSorted((a, b) => a.actual - b.actual || a.engine - b.engine);
const byId = new Map(engines.map((item) => [item.engine, item]));
const axisMax = Math.ceil(Math.max(...engines.flatMap((item) =>
  [item.actual, ...Object.values(item.forecasts).map((f) => f.high)])) / 50) * 50;
const mean = (values) => values.reduce((sum, value) => sum + value, 0) / values.length;
const baseline = mean(engines.map((item) => Math.abs(item.ageOnly - item.actual)));
const text = (id, value) => { el(id).textContent = value; };
const decimal = (value) => value.toFixed(1);
const colors = {
  grid: "#e0e5de", ink: "#26393a", muted: "#536566", line: "#9bbfb1",
  green: "#127265", orange: "#a84c16", selected: "#e2efe8",
};

let mode = "clean";
let engine = engines.find((item) => item.actual >= 30).engine;
let fleetHitArea;

for (const [id, details] of Object.entries(data.modes)) {
  const label = document.createElement("label");
  const input = document.createElement("input");
  input.type = "radio";
  input.name = "mode";
  input.value = id;
  input.checked = id === mode;
  const caption = document.createElement("span");
  caption.textContent = details.label;
  label.append(input, caption);
  el("scenarios").append(label);
}
for (const item of data.engines) {
  const option = new Option(String(item.engine).padStart(3, "0"), item.engine);
  el("engine").add(option);
}
el("engine").value = engine;

function displayNumber(id, value, unit) {
  const suffix = document.createElement("small");
  suffix.textContent = " " + unit;
  el(id).replaceChildren(document.createTextNode(value), suffix);
}

function evaluate() {
  const limit = Number(el("limit").value);
  const rule = el("rule").value;
  const rows = engines.map((item) => {
    const forecast = item.forecasts[mode];
    const due = item.actual <= limit;
    const flagged = forecast[rule] <= limit;
    return { item, forecast, due, flagged };
  });
  return { limit, rule, rows };
}

function render() {
  const { limit, rows } = evaluate();
  const due = rows.filter((row) => row.due).length;
  const missed = rows.filter((row) => row.due && !row.flagged).length;
  const extra = rows.filter((row) => !row.due && row.flagged).length;
  const coverage = rows.filter(({ item, forecast }) =>
    forecast.low <= item.actual && item.actual <= forecast.high).length;
  const mae = mean(rows.map(({ item, forecast }) => Math.abs(item.actual - forecast.point)));

  text("limit-value", limit + " cycles");
  text("condition", data.modes[mode].description);
  displayNumber("mae", decimal(mae), "cycles");
  text("baseline", "Age-only baseline " + decimal(baseline) + " cycles");
  text("coverage", Math.round(100 * coverage / rows.length) + "%");
  text("missed", missed);
  text("missed-context", "Of " + due + " engines at or below threshold");
  text("extra", extra);
  text("extra-context", "Of " + (rows.length - due) + " engines above threshold");

  const { item, forecast, flagged, due: itemDue } = rows.find((row) => row.item.engine === engine);
  text("actual", item.actual + " cyc");
  text("forecast", decimal(forecast.point) + " cyc");
  text("interval", decimal(forecast.low) + "–" + decimal(forecast.high));
  const message = flagged
    ? (itemDue ? "Flagged for review" : "Flagged above threshold")
    : (itemDue ? "Missed by this review rule" : "Above threshold and unflagged");
  text("engine-status", message);
  el("engine-status").classList.toggle("attention", flagged !== itemDue);
  text("sensor-context", "Cycles " + (item.age - 29) + "–" + item.age +
    (mode === "clean" ? " · original readings" : " · original vs. changed"));
  drawFleet(rows, limit);
  drawSensor(item);
}

function surface(canvas) {
  const { width, height } = canvas.getBoundingClientRect();
  const scale = window.devicePixelRatio || 1;
  const w = Math.round(width * scale);
  const h = Math.round(height * scale);
  if (canvas.width !== w || canvas.height !== h) {
    canvas.width = w;
    canvas.height = h;
  }
  const ctx = canvas.getContext("2d");
  ctx.setTransform(scale, 0, 0, scale, 0, 0);
  ctx.clearRect(0, 0, width, height);
  ctx.font = "11px system-ui, sans-serif";
  return { ctx, width, height };
}

function line(ctx, x1, y1, x2, y2, color, width = 1) {
  ctx.beginPath();
  ctx.strokeStyle = color;
  ctx.lineWidth = width;
  ctx.moveTo(x1, y1);
  ctx.lineTo(x2, y2);
  ctx.stroke();
}

function dot(ctx, x, y, radius, color) {
  ctx.beginPath();
  ctx.fillStyle = color;
  ctx.arc(x, y, radius, 0, Math.PI * 2);
  ctx.fill();
}

function label(ctx, value, x, y, align = "left") {
  ctx.fillStyle = colors.muted;
  ctx.textAlign = align;
  ctx.fillText(value, x, y);
}

function drawFleet(rows, limit) {
  const { ctx, width, height } = surface(el("fleet"));
  const left = 42, right = width - 9, top = 25, bottom = height - 22;
  const step = (right - left) / rows.length;
  fleetHitArea = { left, right, step, top, bottom };
  const y = (value) => bottom - (bottom - top) * value / axisMax;
  label(ctx, "Remaining life (cycles)", 2, 12);
  for (let value = 0; value <= axisMax; value += 50) {
    const gridY = y(value);
    line(ctx, left, gridY, right, gridY, colors.grid);
    label(ctx, String(value), left - 7, gridY + 4, "right");
  }
  const selected = rows.findIndex((row) => row.item.engine === engine);
  ctx.fillStyle = colors.selected;
  ctx.fillRect(left + selected * step, top, Math.max(step, 2), bottom - top);
  ctx.setLineDash([4, 4]);
  line(ctx, left, y(limit), right, y(limit), colors.orange);
  ctx.setLineDash([]);

  rows.forEach(({ item, forecast }, index) => {
    const x = left + step * (index + 0.5);
    const active = item.engine === engine;
    line(ctx, x, y(forecast.low), x, y(forecast.high), active ? colors.green : colors.line, active ? 2 : 1);
    dot(ctx, x, y(forecast.point), active ? 3.4 : 1.65, colors.green);
    dot(ctx, x, y(item.actual), active ? 3.3 : 1.4, colors.ink);
  });
  label(ctx, "1", left, height - 5);
  label(ctx, "Engine rank by actual life remaining", (left + right) / 2, height - 5, "center");
  label(ctx, String(rows.length), right, height - 5, "right");
}

function drawSensor(item) {
  const { ctx, width, height } = surface(el("sensor"));
  const trace = item.forecasts[mode].sensor;
  const original = item.forecasts.clean.sensor;
  const values = Object.values(item.forecasts).flatMap((forecast) => forecast.sensor);
  const min = Math.floor(Math.min(...values) * 2) / 2 - 0.5;
  const max = Math.ceil(Math.max(...values) * 2) / 2 + 0.5;
  const left = 35, right = width - 7, top = 12, bottom = height - 21;
  const y = (value) => bottom - (bottom - top) * (value - min) / (max - min);
  const x = (index) => left + (right - left) * index / (trace.length - 1);
  for (const value of [min, (min + max) / 2, max]) {
    line(ctx, left, y(value), right, y(value), colors.grid);
    label(ctx, value.toFixed(1), left - 5, y(value) + 4, "right");
  }

  function plot(readings, color, stroke) {
    ctx.beginPath();
    readings.forEach((value, i) => {
      if (i === 0) ctx.moveTo(x(i), y(value));
      else ctx.lineTo(x(i), y(value));
    });
    ctx.strokeStyle = color;
    ctx.lineWidth = stroke;
    ctx.stroke();
  }
  plot(original, mode === "clean" ? colors.green : colors.line, mode === "clean" ? 2 : 1.5);
  if (mode !== "clean") plot(trace, colors.orange, 2);
  label(ctx, String(item.age - 29), left, height - 5);
  label(ctx, "Observed cycle", (left + right) / 2, height - 5, "center");
  label(ctx, String(item.age), right, height - 5, "right");
}

function exportCsv() {
  const { limit, rule, rows } = evaluate();
  const lines = ["engine,observed_cycles,actual_rul,age_only_rul,scenario,predicted_rul,lower,upper,threshold_cycles,rule,flagged,actual_at_or_below_threshold"];
  for (const { item, forecast, flagged, due } of rows) {
    lines.push([item.engine, item.age, item.actual, item.ageOnly, mode, forecast.point,
      forecast.low, forecast.high, limit, rule, flagged, due].join(","));
  }
  const url = URL.createObjectURL(new Blob([lines.join("\n") + "\n"], { type: "text/csv" }));
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = "fd001-" + mode + "-review.csv";
  anchor.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

el("scenarios").addEventListener("change", (event) => {
  mode = event.target.value;
  render();
});
el("rule").addEventListener("change", render);
el("limit").addEventListener("input", render);
el("engine").addEventListener("change", () => {
  engine = byId.get(Number(el("engine").value)).engine;
  render();
});
el("fleet").addEventListener("click", (event) => {
  const box = el("fleet").getBoundingClientRect();
  const { left, right, step, top, bottom } = fleetHitArea;
  const x = event.clientX - box.left;
  const y = event.clientY - box.top;
  if (x < left || x >= right || y < top || y > bottom) return;
  engine = engines[Math.floor((x - left) / step)].engine;
  el("engine").value = engine;
  render();
});
el("export").addEventListener("click", exportCsv);
const observer = new ResizeObserver(render);
observer.observe(el("fleet"));
observer.observe(el("sensor"));
render();
