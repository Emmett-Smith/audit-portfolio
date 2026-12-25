"use strict";

const forecast = window.FORECAST;
const baseline = forecast.locked_baseline;
const labels = {persist: "Last value", throughput: "Throughput", ridge: "Ridge"};
const colors = {actual: "#242c47", baseline: "#626e85", ridge: "#bc552c"};
const cellSelect = document.querySelector("#cell");
const checkpointSelect = document.querySelector("#checkpoint");
const chart = document.querySelector("#chart");
const ctx = chart.getContext("2d");

const fixed = value => Number(value).toFixed(1);
const text = (id, value) => { document.getElementById(id).textContent = value; };
const currentCell = () => forecast.cells.find(cell => cell.cell === Number(cellSelect.value));

text("win", forecast.win ? "Transfer passed" : "Transfer missed");
const percentage = Math.abs(forecast.relative_gain * 100).toFixed(1);
const direction = forecast.relative_gain >= 0 ? "lower" : "higher";
text("reason", `${percentage}% ${direction} error than the locked baseline · Wins on ${forecast.better_cells} of 4 cells.`);
text("baseline-error", `${fixed(forecast.average_mae[baseline])} mAh`);
text("ridge-error", `${fixed(forecast.average_mae.ridge)} mAh`);
text("baseline-name", `${labels[baseline]} · Mean absolute error across cells`);
text("baseline-key", labels[baseline]);
text("support-count", `${forecast.support.recharge_ratio} of ${forecast.cells.reduce((total, cell) => total + cell.count, 0)}`);
for (const cell of forecast.cells) {
  cellSelect.add(new Option(`RW${cell.cell} · ${cell.count} forecasts`, cell.cell));
}

function renderTable() {
  const body = document.querySelector("#cells");
  body.replaceChildren();
  for (const [label, mae, id] of [
    ...forecast.cells.map(cell => [`RW${cell.cell}`, cell.mae, cell.cell]),
    ["Mean", forecast.average_mae, null],
  ]) {
    const row = body.insertRow();
    if (id === currentCell().cell) row.classList.add("selected");
    for (const value of [label, ...Object.keys(labels).map(key => fixed(mae[key]))]) {
      row.insertCell().textContent = value;
    }
  }
}

function draw() {
  const cell = currentCell();
  const selected = Number(checkpointSelect.value);
  const points = cell.points;
  const ratio = window.devicePixelRatio || 1;
  const width = chart.clientWidth;
  const height = chart.clientHeight;
  chart.width = width * ratio;
  chart.height = height * ratio;
  ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
  const inset = {left: 53, right: width - 18, top: 13, bottom: height - 31};
  const series = [
    {key: "baseline", value: point => point.pred[baseline]},
    {key: "ridge", value: point => point.pred.ridge},
    {key: "actual", value: point => point.actual},
  ];
  const values = points.flatMap(point => series.map(line => line.value(point)));
  const rawMin = Math.min(...values);
  const rawMax = Math.max(...values);
  const tick = (rawMax - rawMin) > 900 ? 250 : (rawMax - rawMin) > 450 ? 125 : 50;
  const low = Math.floor((rawMin - 1) / tick) * tick;
  const high = Math.ceil((rawMax + 1) / tick) * tick;
  const firstDay = points[0].target_day;
  const lastDay = points.at(-1).target_day;
  const x = day => inset.left + (day - firstDay) * (inset.right - inset.left) / (lastDay - firstDay || 1);
  const y = capacity => inset.bottom - (capacity - low) * (inset.bottom - inset.top) / (high - low);

  ctx.font = "11px system-ui";
  ctx.textBaseline = "middle";
  for (let capacity = low; capacity <= high; capacity += tick) {
    const at = y(capacity);
    ctx.strokeStyle = "#e7ded0";
    ctx.lineWidth = 1;
    ctx.beginPath(); ctx.moveTo(inset.left, at); ctx.lineTo(inset.right, at); ctx.stroke();
    ctx.fillStyle = "#596070";
    ctx.textAlign = "right";
    ctx.fillText(String(capacity), inset.left - 7, at);
  }
  for (let part = 0; part <= 4; part++) {
    const day = firstDay + (lastDay - firstDay) * part / 4;
    ctx.textAlign = part === 4 ? "right" : "center";
    ctx.fillText(`Day ${Math.round(day)}`, x(day), inset.bottom + 16);
  }

  const chosen = points[selected];
  const target = x(chosen.target_day);
  ctx.strokeStyle = "#b49d7c";
  ctx.lineWidth = 1;
  ctx.beginPath(); ctx.moveTo(target, inset.top); ctx.lineTo(target, inset.bottom); ctx.stroke();
  for (const line of series) {
    ctx.strokeStyle = colors[line.key];
    ctx.lineWidth = line.key === "actual" ? 2.6 : 2;
    ctx.setLineDash(line.key === "baseline" ? [5, 4] : []);
    ctx.beginPath();
    for (const [index, point] of points.entries()) {
      const at = x(point.target_day);
      const value = y(line.value(point));
      if (index === 0) ctx.moveTo(at, value);
      else ctx.lineTo(at, value);
    }
    ctx.stroke();
    ctx.setLineDash([]);
    ctx.fillStyle = colors[line.key];
    ctx.beginPath(); ctx.arc(target, y(line.value(chosen)), 4, 0, 2 * Math.PI); ctx.fill();
  }
  const details = `Issued day ${fixed(chosen.issue_day)} · Measured day ${fixed(chosen.target_day)} (${fixed(chosen.actual)} mAh) · ${labels[baseline]} ${fixed(chosen.pred[baseline])} · Ridge ${fixed(chosen.pred.ridge)}.`;
  text("checkpoint-info", details);
  chart.setAttribute("aria-label", `Capacity in mAh by target day for held-out cell RW${cell.cell}. ${details}`);
}

function renderCell() {
  const cell = currentCell();
  checkpointSelect.replaceChildren();
  for (const [index, point] of cell.points.entries()) {
    checkpointSelect.add(new Option(`Check ${point.checkpoint} → ${point.checkpoint + 2}`, index));
  }
  checkpointSelect.value = Math.floor((cell.points.length - 1) / 2);
  renderTable();
  draw();
}

cellSelect.addEventListener("change", renderCell);
checkpointSelect.addEventListener("change", draw);
renderCell();
new ResizeObserver(draw).observe(chart);
