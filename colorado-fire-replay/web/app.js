"use strict";

const data = window.FIRE_REPLAY;
const names = {distance: "Distance only", geometry: "Burn geometry", full: "Terrain, fuel + wind"};
const el = id => document.getElementById(id);
const text = (id, value) => { el(id).textContent = value; };
const pct = value => `${(100 * value).toFixed(1)}%`;
const signed = value => `${value >= 0 ? "+" : "−"}${(100 * Math.abs(value)).toFixed(1)}`;
const canvas = el("terrain");
const ctx = canvas.getContext("2d");
const [rows, columns] = data.shape;
let angle = -0.46;
let pitch = 0.65;
let dragged = null;

for (const [index, day] of data.days.entries()) el("day").add(new Option(day.target, index));
for (const [key, name] of Object.entries(names)) el("method").add(new Option(name, key));
el("day").value = "2";
el("method").value = "full";
text("sample", `${data.holdout_days} South Rim days · ${data.total_growth} newly mapped cells`);
text("verdict", data.win ? "Full model passed the preset rule" : "Full model missed the preset rule");
const [low, high] = data.interval;
text("interval", `95% paired day interval ${signed(low)} to ${signed(high)} percentage points for full minus baseline average precision.`);
for (const [key, score] of Object.entries(data.scores)) {
  const row = el("scores").insertRow();
  const name = key === data.baseline ? `${names[key]} · baseline` : names[key];
  for (const value of [name, pct(score.ap), pct(score.iou), score.hits]) row.insertCell().textContent = value;
}

function draw() {
  const entry = data.days[Number(el("day").value)];
  const method = el("method").value;
  const forecast = new Set(entry.nominations[method]);
  const previous = new Set(entry.burned);
  const observed = new Set(el("actual").checked ? entry.new : []);
  const width = canvas.clientWidth;
  const height = canvas.clientHeight;
  const resolution = window.devicePixelRatio || 1;
  canvas.width = width * resolution;
  canvas.height = height * resolution;
  ctx.setTransform(resolution, 0, 0, resolution, 0, 0);

  const sky = ctx.createLinearGradient(0, 0, 0, height);
  sky.addColorStop(0, "#141f25");
  sky.addColorStop(1, "#31423c");
  ctx.fillStyle = sky;
  ctx.fillRect(0, 0, width, height);

  const scale = Math.min(width / 145, height / 89);
  const cosine = Math.cos(angle);
  const sine = Math.sin(angle);
  const vertex = (row, column) => {
    const x = column - (columns - 1) / 2;
    const y = row - (rows - 1) / 2;
    const along = x * sine + y * cosine;
    const z = (data.elevation[row * columns + column] - 2200) / 100;
    return [width * 0.50 + scale * (x * cosine - y * sine),
            height * 0.51 + scale * (along * pitch - z * 2.1), along];
  };
  const surfaces = [];
  const mesh = 2;
  for (let row = 0; row + mesh < rows; row += mesh) {
    for (let column = 0; column + mesh < columns; column += mesh) {
      const cells = [row * columns + column, row * columns + column + 1,
                     (row + 1) * columns + column, (row + 1) * columns + column + 1];
      const corners = [vertex(row, column), vertex(row, column + mesh),
                       vertex(row + mesh, column + mesh), vertex(row + mesh, column)];
      const relief = data.elevation[cells[0]];
      const slope = data.elevation[cells[3]] - relief;
      const light = Math.max(23, Math.min(56, 33 + (relief - 2200) / 58 - slope / 19));
      const hasForecast = cells.some(cell => forecast.has(cell));
      const hasGrowth = cells.some(cell => observed.has(cell));
      const hasHit = cells.some(cell => observed.has(cell) && forecast.has(cell));
      let fill = `hsl(${Math.min(110, 86 + (relief - 2100) / 49)} 19% ${light}%)`;
      if (cells.some(cell => previous.has(cell))) fill = "#493f46";
      if (hasForecast) fill = "#e7a255";
      if (hasGrowth) fill = "#e45c4c";
      if (hasHit) fill = "#ffe27a";
      surfaces.push({corners, depth: corners.reduce((sum, point) => sum + point[2], 0), fill});
    }
  }
  surfaces.sort((a, b) => a.depth - b.depth);
  for (const surface of surfaces) {
    ctx.fillStyle = surface.fill;
    ctx.strokeStyle = surface.fill;
    ctx.lineWidth = 0.75;
    ctx.beginPath();
    for (const [index, [x, y]] of surface.corners.entries()) {
      if (index) ctx.lineTo(x, y);
      else ctx.moveTo(x, y);
    }
    ctx.closePath();
    ctx.fill();
    ctx.stroke();
  }
  const snippet = el("actual").checked
    ? `${entry.hits[method]} of ${entry.new.length} newly mapped cells in the 200-cell review.`
    : "Next-day growth is hidden.";
  text("detail", `Forecast issued after ${entry.issue}. ${snippet}`);
  canvas.setAttribute("aria-label", `South Rim terrain, forecast target ${entry.target}. ${snippet}`);
}

for (const id of ["day", "method", "actual"]) el(id).addEventListener("change", draw);
canvas.addEventListener("pointerdown", event => {
  dragged = [event.clientX, event.clientY];
  canvas.setPointerCapture(event.pointerId);
});
canvas.addEventListener("pointermove", event => {
  if (!dragged) return;
  angle += (event.clientX - dragged[0]) / 140;
  pitch = Math.min(0.95, Math.max(0.38, pitch + (event.clientY - dragged[1]) / 420));
  dragged = [event.clientX, event.clientY];
  draw();
});
for (const eventName of ["pointerup", "pointercancel"]) canvas.addEventListener(eventName, () => { dragged = null; });
canvas.addEventListener("keydown", event => {
  const rotations = {ArrowLeft: [-0.15, 0], ArrowRight: [0.15, 0],
                     ArrowUp: [0, -0.06], ArrowDown: [0, 0.06]};
  if (!rotations[event.key]) return;
  event.preventDefault();
  const [horizontal, vertical] = rotations[event.key];
  angle += horizontal;
  pitch = Math.min(0.95, Math.max(0.38, pitch + vertical));
  draw();
});
draw();
new ResizeObserver(draw).observe(canvas);
