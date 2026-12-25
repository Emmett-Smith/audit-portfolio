"use strict";

const data = window.CARTPOLE;
const names = {nominal: "Nominal variation", mechanical: "Heavier mechanism", latency: "Actuator delay"};
const palette = {pid: "#ad5529", lqr: "#177169"};
const el = id => document.getElementById(id);
const text = (id, value) => { el(id).textContent = value; };
const percent = fraction => `${(100 * fraction).toFixed(1)}%`;
const signed = fraction => `${fraction >= 0 ? "+" : "−"}${(100 * Math.abs(fraction)).toFixed(1)}`;
const range = el("time");
let frameId = null;
let animationStart = null;

for (const [key, label] of Object.entries(names)) el("scenario").add(new Option(label, key));
for (const [index, seed] of data.seeds.entries()) el("seed").add(new Option(seed, index));
for (const [key, row] of Object.entries(data.cohorts)) {
  const tableRow = el("scores").insertRow();
  for (const value of [names[key], `${row.pid.success}/${row.pid.count}`, `${row.lqr.success}/${row.lqr.count}`]) {
    tableRow.insertCell().textContent = value;
  }
}
const method = data.winner ? data.winner.toUpperCase() : null;
text("verdict", method ? `${method} passed the preset rule` : "Neither controller passed the preset rule");
const [low, high] = data.interval;
text("interval", `Pooled LQR minus PID success ${signed(data.effects)} points (95% paired interval ${signed(low)} to ${signed(high)}).`);
text("rails", `Rail contacts · PID ${data.aggregate.pid.rails}/240 · LQR ${data.aggregate.lqr.rails}/240`);

function layer(id) {
  const canvas = el(id);
  const context = canvas.getContext("2d");
  const scale = window.devicePixelRatio || 1;
  const width = canvas.clientWidth, height = canvas.clientHeight;
  canvas.width = width * scale;
  canvas.height = height * scale;
  context.setTransform(scale, 0, 0, scale, 0, 0);
  return {canvas, context, height, width};
}

function machine(method, snapshot) {
  const {canvas, context: ctx, width, height} = layer(method);
  const [, x, angle, force, balancing, alive] = snapshot;
  const color = palette[method];
  const margin = 17;
  const ground = height * 0.55;
  const center = width / 2;
  const scale = (width - 2 * margin) / 2.2;
  const cart = center + Math.max(-1.1, Math.min(1.1, x)) * scale;
  const pinY = ground - 12;
  const length = Math.min(62, height * 0.34);
  const bob = [cart + length * Math.sin(angle), pinY - length * Math.cos(angle)];
  const line = (a, b, stroke, weight = 1) => {
    ctx.strokeStyle = stroke;
    ctx.lineWidth = weight;
    ctx.beginPath(); ctx.moveTo(...a); ctx.lineTo(...b); ctx.stroke();
  };
  line([margin, ground], [width - margin, ground], "#827d71", 2);
  line([center, ground - 8], [center, ground + 9], "#afa798");
  line([margin, ground - 9], [margin, ground + 9], "#87796c", 2);
  line([width - margin, ground - 9], [width - margin, ground + 9], "#87796c", 2);
  ctx.fillStyle = alive ? color : "#7d5145";
  ctx.fillRect(cart - 10, ground - 10, 20, 9);
  line([cart, pinY], bob, alive ? color : "#7d5145", 3);
  ctx.beginPath(); ctx.arc(...bob, 5, 0, 2 * Math.PI); ctx.fill();
  const move = force * 3.1;
  line([cart, ground + 18], [cart + move, ground + 18], color, 2);
  const degrees = Math.abs(angle) * 180 / Math.PI;
  const status = alive ? balancing ? "Balance engaged" : "Swing-up" : "Rail contact";
  text(`${method}-note`, `${status} · ${degrees.toFixed(1)}° from upright · ${force.toFixed(1)} N`);
  canvas.setAttribute("aria-label", `${method.toUpperCase()} ${status}, pole ${degrees.toFixed(1)} degrees from upright.`);
}

function angleTrace(traces, time) {
  const {context: ctx, width, height} = layer("trace");
  const left = 37, right = width - 16, top = 15, bottom = height - 26;
  const x = value => left + value * (right - left) / 12;
  const y = value => bottom - value * (bottom - top) / 180;
  ctx.fillStyle = "#e3eee5";
  ctx.fillRect(left, y(8), right - left, bottom - y(8));
  ctx.font = "11px system-ui";
  ctx.fillStyle = "#655d58";
  for (const tick of [0, 60, 120, 180]) {
    ctx.strokeStyle = "#e3ddd3";
    ctx.lineWidth = 1;
    ctx.beginPath(); ctx.moveTo(left, y(tick)); ctx.lineTo(right, y(tick)); ctx.stroke();
    ctx.fillText(`${tick}°`, 5, y(tick) + 4);
  }
  for (const tick of [0, 4, 8, 12]) ctx.fillText(`${tick}s`, x(tick) - 5, height - 8);
  ctx.strokeStyle = "#6c6a63";
  ctx.beginPath(); ctx.moveTo(x(time), top); ctx.lineTo(x(time), bottom); ctx.stroke();
  for (const [key, values] of Object.entries(traces)) {
    ctx.strokeStyle = palette[key];
    ctx.lineWidth = 1.7;
    ctx.beginPath();
    values.forEach(([seconds, , angle], index) => {
      const location = [x(seconds), y(Math.abs(angle) * 180 / Math.PI)];
      if (index === 0) ctx.moveTo(...location);
      else ctx.lineTo(...location);
    });
    ctx.stroke();
  }
}

function render() {
  const time = Number(range.value);
  const source = data.traces[el("scenario").value];
  const seed = Number(el("seed").value);
  const traces = {pid: source.pid[seed], lqr: source.lqr[seed]};
  text("clock", `${time.toFixed(2)} s`);
  for (const [key, values] of Object.entries(traces)) machine(key, values[Math.min(values.length - 1, Math.round(time / 0.04))]);
  angleTrace(traces, time);
}

function stop() {
  if (frameId !== null) cancelAnimationFrame(frameId);
  frameId = null;
  animationStart = null;
  text("play", "Play replay");
}

function tick(time) {
  if (animationStart === null) animationStart = time - Number(range.value) * 1000;
  const seconds = Math.min(11.96, (time - animationStart) / 1000);
  range.value = seconds;
  render();
  if (seconds >= 11.96) stop();
  else frameId = requestAnimationFrame(tick);
}

el("play").addEventListener("click", () => {
  if (frameId !== null) { stop(); return; }
  if (Number(range.value) >= 11.96) range.value = 0;
  text("play", "Pause");
  frameId = requestAnimationFrame(tick);
});
for (const key of ["scenario", "seed", "time"]) el(key).addEventListener("input", () => { stop(); render(); });
render();
new ResizeObserver(render).observe(el("pid"));
