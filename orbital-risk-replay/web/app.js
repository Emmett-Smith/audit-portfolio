"use strict";

const element = id => document.getElementById(id);
const text = (id, value) => { element(id).textContent = value; };
const controls = Object.fromEntries(["time", "offset", "plane", "phase"].map(id => [id, element(id)]));
const globe = element("globe");
const ctx = globe.getContext("2d");
const colors = ["#78cbff", "#ffae66"];
let angle = -0.35;
let tilt = 0.68;
let dragged = null;
let pair;
let minimum;

function camera(point) {
  const [x, y, z] = point;
  const rx = Math.cos(angle) * x - Math.sin(angle) * y;
  const ry = Math.sin(angle) * x + Math.cos(angle) * y;
  return [rx, Math.cos(tilt) * ry - Math.sin(tilt) * z, Math.sin(tilt) * ry + Math.cos(tilt) * z];
}

function drawGlobe() {
  const width = globe.clientWidth;
  const height = globe.clientHeight;
  const resolution = window.devicePixelRatio || 1;
  globe.width = width * resolution;
  globe.height = height * resolution;
  ctx.setTransform(resolution, 0, 0, resolution, 0, 0);
  const center = [width / 2, height / 2];
  const scale = Math.min(width, height) / 16200;
  const radius = window.Orbit.earthRadius * scale;
  const screen = ([x, y]) => [center[0] + x * scale, center[1] - y * scale];
  const visible = ([x, y, z]) => z >= 0 || Math.hypot(x, y) >= window.Orbit.earthRadius;
  const line = (points, color, weight = 1) => {
    const projected = points.map(camera);
    ctx.strokeStyle = color;
    ctx.lineWidth = weight;
    ctx.beginPath();
    projected.forEach((point, index) => {
      if (index === 0 || !visible(point) || !visible(projected[index - 1])) ctx.moveTo(...screen(point));
      else ctx.lineTo(...screen(point));
    });
    ctx.stroke();
  };

  ctx.fillStyle = "#12243f";
  ctx.fillRect(0, 0, width, height);
  const gradient = ctx.createRadialGradient(
    center[0] - radius * 0.4, center[1] - radius * 0.4, 1, center[0], center[1], radius
  );
  gradient.addColorStop(0, "#3d75a4");
  gradient.addColorStop(0.65, "#234f79");
  gradient.addColorStop(1, "#142e51");
  ctx.fillStyle = gradient;
  ctx.beginPath(); ctx.arc(...center, radius, 0, 2 * Math.PI); ctx.fill();
  ctx.strokeStyle = "#6998c3";
  ctx.lineWidth = 1;
  ctx.stroke();
  for (let parallel = -60; parallel <= 60; parallel += 30) {
    const latitude = parallel * Math.PI / 180;
    const points = Array.from({length: 73}, (_, index) => {
      const longitude = Math.PI * index / 36;
      const r = window.Orbit.earthRadius;
      return [r * Math.cos(latitude) * Math.cos(longitude),
              r * Math.cos(latitude) * Math.sin(longitude), r * Math.sin(latitude)];
    });
    line(points, "#4780ad");
  }
  for (let meridian = 0; meridian < 360; meridian += 30) {
    const longitude = meridian * Math.PI / 180;
    line(Array.from({length: 37}, (_, index) => {
      const latitude = (index - 18) * Math.PI / 36;
      const r = window.Orbit.earthRadius;
      return [r * Math.cos(latitude) * Math.cos(longitude),
              r * Math.cos(latitude) * Math.sin(longitude), r * Math.sin(latitude)];
    }), "#4780ad");
  }
  pair.forEach((orbit, index) => {
    const period = 2 * Math.PI * Math.sqrt(orbit.radius ** 3 / window.Orbit.mu);
    line(Array.from({length: 121}, (_, step) => window.Orbit.position(orbit, period * step / 120)),
         colors[index], 1.5);
  });
  const time = Number(controls.time.value);
  const original = pair.map(orbit => window.Orbit.position(orbit, time));
  const positions = original.map(camera);
  if (positions.every(visible)) line(original, "#e9f3ff", 1);
  positions.forEach((point, index) => {
    if (!visible(point)) return;
    ctx.fillStyle = colors[index];
    ctx.beginPath(); ctx.arc(...screen(point), 4.5, 0, 2 * Math.PI); ctx.fill();
  });

  const separation = window.Orbit.gap(...pair, time);
  text("distance", `${separation.toFixed(2)} km`);
  text("minimum", `${minimum.distance.toFixed(2)} km`);
  text("time-value", `${(time / 60).toFixed(1)} min`);
  globe.setAttribute("aria-label", `Synthetic orbital tracks around Earth. Current separation ${separation.toFixed(2)} km, minimum ${minimum.distance.toFixed(2)} km.`);
}

function configure() {
  const offset = Number(controls.offset.value);
  const plane = Number(controls.plane.value);
  const phase = Number(controls.phase.value);
  pair = window.Orbit.synthetic(offset, plane, phase);
  minimum = window.Orbit.closest(...pair);
  text("offset-value", `${offset} km`);
  text("plane-value", `${plane}°`);
  text("phase-value", `${phase.toFixed(2)}°`);
  drawGlobe();
}

for (const id of ["offset", "plane", "phase"]) controls[id].addEventListener("input", configure);
controls.time.addEventListener("input", drawGlobe);
element("jump").addEventListener("click", () => {
  controls.time.value = Math.round(minimum.seconds);
  drawGlobe();
});
globe.addEventListener("pointerdown", event => {
  dragged = [event.clientX, event.clientY];
  globe.setPointerCapture(event.pointerId);
});
globe.addEventListener("pointermove", event => {
  if (!dragged) return;
  angle += (event.clientX - dragged[0]) / 140;
  tilt += (event.clientY - dragged[1]) / 140;
  dragged = [event.clientX, event.clientY];
  drawGlobe();
});
for (const end of ["pointerup", "pointercancel"]) globe.addEventListener(end, () => { dragged = null; });
globe.addEventListener("keydown", event => {
  const rotations = {ArrowLeft: [-0.12, 0], ArrowRight: [0.12, 0], ArrowUp: [0, -0.12], ArrowDown: [0, 0.12]};
  const change = rotations[event.key];
  if (!change) return;
  event.preventDefault();
  [angle, tilt] = [angle + change[0], tilt + change[1]];
  drawGlobe();
});
configure();
new ResizeObserver(drawGlobe).observe(globe);

const study = window.ESA_AUDIT;
const names = {recent: "Latest risk", trend: "Risk trend", full: "Trend + tracking"};
const percent = value => `${(100 * value).toFixed(1)}%`;
const signed = value => `${value < 0 ? "−" : "+"}${(100 * Math.abs(value)).toFixed(1)}`;
text("sample", `${study.holdout_count.toLocaleString()} held-out encounters · ${study.holdout_positive} final high-risk cases`);
text("verdict", study.win ? "Full model passed the preset test" : "Full model missed the preset test");
const results = element("scores");
for (const [key, score] of Object.entries(study.results)) {
  const row = results.insertRow();
  const label = key === study.baseline ? `${names[key]} · baseline` : names[key];
  for (const value of [label, percent(score.ap), score.brier.toFixed(4), score.hits]) row.insertCell().textContent = value;
}
text("interval", `Full model vs ${names[study.baseline].toLowerCase()} · 95% average precision interval ${signed(study.interval[0])} to ${signed(study.interval[1])} points.`);

const curve = element("curve");
function drawCurves() {
  const width = curve.clientWidth, height = curve.clientHeight;
  const resolution = window.devicePixelRatio || 1;
  curve.width = width * resolution;
  curve.height = height * resolution;
  const paper = curve.getContext("2d");
  paper.setTransform(resolution, 0, 0, resolution, 0, 0);
  const left = 42, top = 16, right = width - 18, bottom = height - 32;
  const x = value => left + value * (right - left);
  const y = value => bottom - value * (bottom - top);
  paper.fillStyle = "#566780";
  paper.font = "10px system-ui";
  paper.fillText("Precision", left, 11);
  paper.fillText("Recall", right - 27, height - 3);
  for (const tick of [0, 0.5, 1]) {
    paper.strokeStyle = "#e0e6ef";
    paper.lineWidth = 1;
    paper.beginPath(); paper.moveTo(left, y(tick)); paper.lineTo(right, y(tick)); paper.stroke();
    paper.fillText(`${Math.round(tick * 100)}%`, 8, y(tick) + 3);
    paper.fillText(`${Math.round(tick * 100)}%`, x(tick) - 10, bottom + 13);
  }
  paper.lineWidth = 2;
  for (const [name, color, pattern] of [
    ["recent", "#586e92", [4, 3]], ["trend", "#849fb6", [2, 3]], ["full", "#2774a7", []],
  ]) {
    paper.strokeStyle = color;
    paper.setLineDash(pattern);
    paper.beginPath();
    study.results[name].curve.forEach(([recall, precision], index) => {
      if (!index) paper.moveTo(x(recall), y(precision));
      else paper.lineTo(x(recall), y(precision));
    });
    paper.stroke();
  }
  paper.setLineDash([]);
}
drawCurves();
new ResizeObserver(drawCurves).observe(curve);
