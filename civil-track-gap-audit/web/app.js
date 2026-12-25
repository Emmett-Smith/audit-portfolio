"use strict";

const benchmark = window.FLIGHT_AUDIT;
const labels = {rolling: "Rolling velocity", kalman: "Linear Kalman", imm: "Interacting filter"};
const palette = {rolling: "#875bb1", kalman: "#3c48c0", imm: "#b44f25"};
const scenarios = document.querySelector("#scenario");
const flights = document.querySelector("#flight");
const issues = document.querySelector("#issue");
const horizons = document.querySelector("#horizon");
const canvas = document.querySelector("#route");
const ctx = canvas.getContext("2d");

const write = (id, value) => { document.getElementById(id).textContent = value; };
const meters = value => `${Math.abs(value).toFixed(1)} m`;
const number = value => `${value < 0 ? "−" : "+"}${meters(value)}`;
const currentData = () => benchmark.scenarios[scenarios.value];

const primary = benchmark.scenarios.primary;
write("win", primary.win ? "Preset rule passed" : "Preset rule missed");
write("base", meters(primary.mean_error[primary.baseline][1]));
write("imm", meters(primary.mean_error.imm[1]));
write("cohort", `${benchmark.holdout} later flights · Three forecast issues per flight · Mean horizontal error`);
for (const [index, horizon] of benchmark.horizons.entries()) {
  horizons.add(new Option(`${horizon} seconds`, index));
}
horizons.value = "1";

function draw() {
  const data = currentData();
  const view = data.views[Number(flights.value)][Number(issues.value)];
  const index = Number(horizons.value);
  const seconds = benchmark.horizons[index];
  const truthIndex = 9 + seconds / 5;
  const chosen = view.reference[truthIndex];
  const width = canvas.clientWidth;
  const height = canvas.clientHeight;
  const factor = window.devicePixelRatio || 1;
  canvas.width = width * factor;
  canvas.height = height * factor;
  ctx.setTransform(factor, 0, 0, factor, 0, 0);

  const path = view.reference.slice(0, truthIndex + 1);
  const endpoints = Object.fromEntries(Object.entries(view.estimates).map(([method, positions]) => [method, positions[index]]));
  const samples = [...path, ...view.observed, ...Object.values(endpoints)];
  const xs = samples.map(point => point[0]);
  const ys = samples.map(point => point[1]);
  const xmid = (Math.max(...xs) + Math.min(...xs)) / 2;
  const ymid = (Math.max(...ys) + Math.min(...ys)) / 2;
  const scale = Math.min((width - 48) / (Math.max(...xs) - Math.min(...xs) + 60),
                         (height - 32) / (Math.max(...ys) - Math.min(...ys) + 60));
  const px = point => width / 2 + (point[0] - xmid) * scale;
  const py = point => height / 2 - (point[1] - ymid) * scale;
  const line = (points, color, dash = []) => {
    ctx.strokeStyle = color;
    ctx.lineWidth = 2.2;
    ctx.setLineDash(dash);
    ctx.beginPath();
    points.forEach((point, i) => {
      if (i === 0) ctx.moveTo(px(point), py(point));
      else ctx.lineTo(px(point), py(point));
    });
    ctx.stroke();
    ctx.setLineDash([]);
  };
  const dot = (point, color, size = 4) => {
    ctx.fillStyle = color;
    ctx.beginPath();
    ctx.arc(px(point), py(point), size, 0, 2 * Math.PI);
    ctx.fill();
  };
  const distance600 = 600 * scale;
  ctx.strokeStyle = "#a1acc2";
  ctx.lineWidth = 1.4;
  ctx.beginPath(); ctx.moveTo(16, height - 17); ctx.lineTo(16 + distance600, height - 17); ctx.stroke();
  ctx.font = "11px system-ui";
  ctx.fillStyle = "#596782";
  ctx.fillText("600 m", 16, height - 22);
  line(path.slice(0, 10), "#465372");
  line(path.slice(9), "#465372", [5, 4]);
  for (const point of view.observed) dot(point, "#97a5c0", 2.5);
  dot(path[9], "#222b43", 4.8);
  dot(chosen, "#465372", 4.2);
  for (const [method, endpoint] of Object.entries(endpoints)) {
    line([chosen, endpoint], palette[method]);
    dot(endpoint, palette[method], 4.2);
  }
  const errors = Object.entries(endpoints).map(([method, [x, y]]) =>
    `${labels[method]} ${meters(Math.hypot(x - chosen[0], y - chosen[1]))}`
  );
  const detail = `${seconds}-second miss distance · ${errors.join(" · ")}`;
  write("inspect", detail);
  canvas.setAttribute("aria-label", `Flight-local path and predicted position endpoints. ${detail}.`);
}

function renderScenario() {
  const data = currentData();
  flights.replaceChildren();
  data.views.forEach((_, index) => flights.add(new Option(`Flight ${index + 1}`, index)));
  const body = document.querySelector("#scores");
  body.replaceChildren();
  for (const [method, scores] of Object.entries(data.mean_error)) {
    const row = body.insertRow();
    const label = method === data.baseline ? `${labels[method]} · baseline` : labels[method];
    for (const value of [label, ...scores.map(meters)]) row.insertCell().textContent = value;
  }
  const [low, high] = data.interval;
  write("comparison", `30-second interacting minus baseline error · 95% whole-flight interval ${number(low)} to ${number(high)}.`);
  write("coverage", `The interacting filter’s nominal 90% ellipse covered ${(100 * data.coverage[1]).toFixed(1)}% of 30-second reference positions.`);
  draw();
}

scenarios.addEventListener("change", renderScenario);
for (const select of [flights, issues, horizons]) select.addEventListener("change", draw);
renderScenario();
new ResizeObserver(draw).observe(canvas);
