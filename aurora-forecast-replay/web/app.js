"use strict";

const audit = window.AURORA;
const names = {persist: "Persistence", history: "Kp history", solar: "History + solar wind"};
const el = id => document.getElementById(id);
const text = (id, value) => { el(id).textContent = value; };
const pct = value => `${(100 * value).toFixed(1)}%`;
const hourText = hour => `${String(hour).padStart(2, "0")}:00 UTC`;
const dates = Object.keys(audit.days);

text("cohort", `${audit.total.toLocaleString()} windows · ${audit.positives} reached storm level`);
text("verdict", audit.win ? "Solar-wind model passed the preset rule" : "Solar-wind model missed the preset rule");
const [low, high] = audit.interval;
text("interval", `Seven-day block interval for solar-wind minus ${names[audit.baseline].toLowerCase()} Brier ${low.toFixed(4)} to ${high.toFixed(4)}.`);
for (const [name, result] of Object.entries(audit.scores)) {
  const row = el("scores").insertRow();
  const label = name === audit.baseline ? `${names[name]} · baseline` : names[name];
  for (const value of [label, result.brier.toFixed(4), pct(result.ap)]) row.insertCell().textContent = value;
}
const noaa = audit.external;
text("noaa", noaa.ap
  ? `${noaa.matched} of ${noaa.possible} windows matched in four preselected months. Average precision was ${pct(noaa.ap.noaa)} for NOAA and ${pct(noaa.ap.solar)} for the solar-wind model.`
  : "The selected windows had insufficient issued forecast coverage for a comparison.");
el("day").min = dates[0];
el("day").max = dates.at(-1);
el("day").value = dates.includes("2025-06-01") ? "2025-06-01" : dates[0];

function canvas(id) {
  const target = el(id);
  const context = target.getContext("2d");
  const width = target.clientWidth, height = target.clientHeight;
  const resolution = window.devicePixelRatio || 1;
  target.width = width * resolution;
  target.height = height * resolution;
  context.setTransform(resolution, 0, 0, resolution, 0, 0);
  return {context, width, height};
}

function globe(kp) {
  const {context: ctx, width, height} = canvas("earth");
  const center = [width / 2, height / 2];
  const radius = Math.min(width, height) * 0.38;
  const tilt = 0.46;
  const gradient = ctx.createRadialGradient(
    center[0] - radius * 0.34, center[1] - radius * 0.32, 0, center[0], center[1], radius
  );
  gradient.addColorStop(0, "#386991");
  gradient.addColorStop(1, "#172e4b");
  ctx.fillStyle = gradient;
  ctx.beginPath(); ctx.arc(...center, radius, 0, 2 * Math.PI); ctx.fill();
  ctx.strokeStyle = "#6186a7";
  ctx.stroke();
  const position = (latitude, longitude) => {
    const x = Math.cos(latitude) * Math.cos(longitude);
    const y = Math.cos(latitude) * Math.sin(longitude);
    const z = Math.sin(latitude);
    return [center[0] + x * radius, center[1] - (z * Math.cos(tilt) - y * Math.sin(tilt)) * radius,
            y * Math.cos(tilt) + z * Math.sin(tilt)];
  };
  const stroke = (points, color, weight) => {
    ctx.strokeStyle = color;
    ctx.lineWidth = weight;
    ctx.beginPath();
    points.forEach(([x, y, depth], index) => {
      if (index && depth >= 0 && points[index - 1][2] >= 0) ctx.lineTo(x, y);
      else ctx.moveTo(x, y);
    });
    ctx.stroke();
  };
  for (let latitude = -60; latitude <= 60; latitude += 30) {
    stroke(Array.from({length: 81}, (_, index) => position(latitude * Math.PI / 180, index * Math.PI / 40)),
           "#4d7396", 0.8);
  }
  for (let longitude = 0; longitude < 360; longitude += 30) {
    stroke(Array.from({length: 43}, (_, index) => position((index - 21) * Math.PI / 42, longitude * Math.PI / 180)),
           "#4d7396", 0.8);
  }
  const latitude = (76 - 2.2 * kp) * Math.PI / 180;
  stroke(Array.from({length: 81}, (_, index) => position(latitude, index * Math.PI / 40)),
         kp >= 5 ? "#9bf0bd" : "#4a8e84", kp >= 5 ? 3 : 1.8);
  el("earth").setAttribute("aria-label", `Schematic Earth for definitive planetary Kp ${kp.toFixed(1)}. The ring is illustrative.`);
}

function chart(values, slot) {
  const {context: ctx, width, height} = canvas("bars");
  const left = 35, right = width - 12, top = 23, bottom = height - 26;
  const step = (right - left) / values.length;
  const y = risk => bottom - risk * (bottom - top);
  ctx.font = "11px system-ui";
  ctx.fillStyle = "#aab9cd";
  ctx.fillText("Storm probability · solar wind / baseline", left, 12);
  for (const level of [0, 0.5, 1]) {
    ctx.strokeStyle = "#334258";
    ctx.beginPath(); ctx.moveTo(left, y(level)); ctx.lineTo(right, y(level)); ctx.stroke();
    ctx.fillText(`${Math.round(level * 100)}%`, 3, y(level) + 4);
  }
  for (const [index, row] of values.entries()) {
    const [hour, , , solar, baseline] = row;
    const at = left + step * index;
    if (index === slot) {
      ctx.fillStyle = "#263b50";
      ctx.fillRect(at, top, step, bottom - top);
    }
    ctx.fillStyle = "#7bd5b6";
    ctx.fillRect(at + step * 0.19, y(solar), step * 0.25, bottom - y(solar));
    ctx.fillStyle = "#92a5c6";
    ctx.fillRect(at + step * 0.48, y(baseline), step * 0.25, bottom - y(baseline));
    ctx.fillStyle = "#aab9cd";
    ctx.fillText(String(hour).padStart(2, "0"), at + step * 0.29, bottom + 14);
  }
}

function render() {
  const values = audit.days[el("day").value];
  if (!values) return;
  const index = Number(el("slot").value);
  const [time, kp, previous, solar, baseline, noaaPoint] = values[index];
  text("kp", kp.toFixed(1));
  text("risk", pct(solar));
  text("observations", `Latest eligible GFZ nowcast ${previous.toFixed(1)} · NOAA issued Kp ${noaaPoint === null ? "unmatched" : noaaPoint.toFixed(2)}`);
  text("readout", `${hourText(time)} target window · ${names[audit.baseline]} ${pct(baseline)} · Verifying Kp ${kp.toFixed(1)}.`);
  globe(kp);
  chart(values, index);
}

function update() {
  if (!audit.days[el("day").value]) el("day").value = dates[0];
  const values = audit.days[el("day").value];
  el("slot").replaceChildren();
  values.forEach(([hour], index) => el("slot").add(new Option(hourText(hour), index)));
  el("slot").value = Math.min(values.length - 1, 3);
  render();
}

el("day").addEventListener("change", update);
el("slot").addEventListener("change", render);
update();
new ResizeObserver(render).observe(el("earth"));
