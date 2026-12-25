"use strict";

const data = window.CAISO;
const names = {calendar: "Calendar", dayahead: "Day-ahead", market: "Lagged market", full: "Market + weather"};
const hubs = {
  "TH_NP15_GEN-APND": ["NP15", "Northern California"],
  "TH_ZP26_GEN-APND": ["ZP26", "Central California"],
  "TH_SP15_GEN-APND": ["SP15", "Southern California"],
};
const el = id => document.getElementById(id);
const text = (id, value) => { el(id).textContent = value; };
const pct = value => `${(100 * value).toFixed(1)}%`;
const dates = Object.keys(data.days);
let active = "TH_SP15_GEN-APND";

text("sample", `${data.rows.toLocaleString()} hub-hours · ${data.shocks} spread shocks`);
text("verdict", data.win ? "Full model passed the preset rule" : "Full model missed the preset rule");
const [low, high] = data.interval;
text("interval", `Seven-day block interval for full minus ${names[data.baseline].toLowerCase()} Brier ${low.toExponential(2)} to ${high.toExponential(2)}.`);
for (const [key, score] of Object.entries(data.scores)) {
  const row = el("scores").insertRow();
  const name = key === data.baseline ? `${names[key]} · baseline` : names[key];
  for (const value of [name, score.brier.toFixed(8), `${(100 * score.ap).toFixed(3)}%`, pct(score.precision)]) row.insertCell().textContent = value;
}
for (const [key, [code, location]] of Object.entries(hubs)) {
  const button = document.createElement("button");
  button.type = "button";
  button.dataset.hub = key;
  button.append(document.createElement("strong"), document.createElement("span"));
  button.firstChild.textContent = code;
  button.lastChild.textContent = location;
  button.addEventListener("click", () => { active = key; draw(); });
  el("hubs").append(button);
}
el("day").min = dates[0];
el("day").max = dates.at(-1);
el("day").value = dates.includes("2025-08-07") ? "2025-08-07" : dates[0];

function draw() {
  for (const button of el("hubs").children) button.setAttribute("aria-pressed", button.dataset.hub === active);
  const day = el("day").value;
  const rows = data.days[day]?.[active] ?? [];
  const canvas = el("chart");
  const context = canvas.getContext("2d");
  const width = canvas.clientWidth, height = canvas.clientHeight;
  const scale = window.devicePixelRatio || 1;
  canvas.width = width * scale;
  canvas.height = height * scale;
  context.setTransform(scale, 0, 0, scale, 0, 0);
  const left = 43, top = 27, right = width - 13, bottom = height - 28;
  const interval = (right - left) / 24;
  const maxValue = Math.max(0, ...rows.flatMap(row => row.slice(2)));
  const limit = Math.min(1, Math.max(0.005, Math.ceil(maxValue * 200) / 200));
  const y = value => bottom - (value / limit) * (bottom - top);
  context.font = "11px system-ui";
  context.fillStyle = "#56647a";
  context.fillText("Full model / baseline forecast probabilities · red markers show observed shocks", left, 12);
  for (const tick of [0, limit / 4, limit / 2, 0.75 * limit, limit]) {
    context.strokeStyle = "#dee6f0";
    context.beginPath(); context.moveTo(left, y(tick)); context.lineTo(right, y(tick)); context.stroke();
    context.fillText(`${(tick * 100).toFixed(limit >= 0.10 ? 0 : 2)}%`, 5, y(tick) + 3);
  }
  for (const [hour, actual, baseline, full] of rows) {
    const at = left + interval * hour;
    context.fillStyle = "#2776a1";
    context.fillRect(at + interval * 0.16, y(full), interval * 0.28, bottom - y(full));
    context.fillStyle = "#92a7c3";
    context.fillRect(at + interval * 0.49, y(baseline), interval * 0.28, bottom - y(baseline));
    if (actual) {
      context.fillStyle = "#b84c3e";
      context.beginPath(); context.arc(at + interval * 0.45, top - 5, 3.4, 0, 2 * Math.PI); context.fill();
    }
  }
  context.fillStyle = "#56647a";
  for (const hour of [0, 4, 8, 12, 16, 20, 23]) context.fillText(`${hour}h`, left + interval * hour, height - 10);
  const events = rows.filter(row => row[1]).length;
  const label = `${hubs[active][0]} · ${day} UTC · ${events} shocks across ${rows.length} scored hours.`;
  text("readout", label);
  canvas.setAttribute("aria-label", label);
}
el("day").addEventListener("change", draw);
draw();
new ResizeObserver(draw).observe(el("chart"));
