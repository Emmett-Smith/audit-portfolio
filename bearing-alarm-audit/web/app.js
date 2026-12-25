"use strict";

const {runs, policies} = window.REPLAY;
const names = {rms: "RMS", relative: "Relative RMS", fusion: "Combined"};
const runSelect = document.querySelector("#run");
const bearingSelect = document.querySelector("#bearing");
const methodSelect = document.querySelector("#method");
const periodSelect = document.querySelector("#period");
const canvas = document.querySelector("#chart");
const context = canvas.getContext("2d");

for (const run of runs) {
  const role = run.number === 3 ? "held out" : "development";
  runSelect.add(new Option(`Run ${run.number} · ${role}`, run.number));
}
for (const [method, label] of Object.entries(names)) {
  methodSelect.add(new Option(label, method));
}
runSelect.value = "3";
methodSelect.value = "fusion";

const formatLead = value => value === null ? "Miss" : `${value.toFixed(1)} h`;
const text = (selector, value) => { document.querySelector(selector).textContent = value; };

function addRow(body, values, selected = false) {
  const row = body.insertRow();
  if (selected) row.classList.add("selected");
  for (const value of values) row.insertCell().textContent = value;
}

function controls() {
  return {
    run: runs[Number(runSelect.value) - 1],
    bearing: Number(bearingSelect.value),
    method: methodSelect.value,
    period: Number(periodSelect.value),
  };
}

function syncBearings() {
  const {run} = controls();
  bearingSelect.replaceChildren();
  for (const bearing of [1, 2, 3, 4]) {
    const diagnosis = run.failed.includes(bearing) ? " · damage" : "";
    bearingSelect.add(new Option(`Bearing ${bearing}${diagnosis}`, bearing));
  }
  bearingSelect.value = run.failed[0];
}

function drawChart({run, bearing, method, period}) {
  const threshold = policies[method].threshold;
  const alerts = run.methods[method].alerts.filter(alert =>
    alert.bearing === bearing && alert.hours_before_end <= period
  );
  const column = 1 + (bearing - 1) * 3 + Object.keys(names).indexOf(method);
  const points = run.hourly.filter(row => row[0] >= -period).map(row => [row[0], row[column]]);
  const width = canvas.clientWidth;
  const height = canvas.clientHeight;
  const scale = window.devicePixelRatio || 1;
  canvas.width = width * scale;
  canvas.height = height * scale;
  context.setTransform(scale, 0, 0, scale, 0, 0);
  const left = 42, right = width - 25, top = 17, bottom = height - 31;
  const values = points.map(point => point[1]);
  const low = Math.floor(Math.min(0, ...values) * 4) / 4;
  const high = Math.ceil((Math.max(0.1, threshold || 0, ...values) + 0.02) * 4) / 4;
  const x = hours => left + (hours + period) * (right - left) / period;
  const y = score => bottom - (score - low) * (bottom - top) / (high - low);

  context.fillStyle = "#e2f0e7";
  context.fillRect(x(-24), top, right - x(-24), bottom - top);
  context.font = "11px system-ui";
  context.textBaseline = "middle";
  const steps = Math.ceil((high - low) / 0.25);
  const tickSize = steps > 8 ? 0.5 : 0.25;
  for (let tick = low; tick <= high + 0.01; tick += tickSize) {
    const at = y(tick);
    context.strokeStyle = "#e0e8e4";
    context.lineWidth = 1;
    context.beginPath(); context.moveTo(left, at); context.lineTo(right, at); context.stroke();
    context.fillStyle = "#4c6265";
    context.textAlign = "right";
    context.fillText(tick.toFixed(2), left - 7, at);
  }
  const ticks = period === 72 ? [-72, -48, -24, 0] : [-168, -120, -72, -24, 0];
  for (const hour of ticks) {
    context.fillStyle = "#4c6265";
    context.textAlign = hour === 0 ? "right" : "center";
    context.fillText(hour ? `${Math.abs(hour)}h prior` : "Test stop", x(hour), bottom + 17);
  }

  if (threshold !== null) {
    context.strokeStyle = "#6d817d";
    context.lineWidth = 1.4;
    context.setLineDash([5, 4]);
    context.beginPath(); context.moveTo(left, y(threshold)); context.lineTo(right, y(threshold)); context.stroke();
    context.setLineDash([]);
  }
  context.strokeStyle = "#00766a";
  context.lineWidth = 2.4;
  context.beginPath();
  for (const [index, [hour, score]] of points.entries()) {
    if (index > 0 && hour - points[index - 1][0] === 1) context.lineTo(x(hour), y(score));
    else context.moveTo(x(hour), y(score));
  }
  context.stroke();
  for (const alert of alerts) {
    const at = x(-alert.hours_before_end);
    context.strokeStyle = "#ae4b19";
    context.lineWidth = 1.2;
    context.beginPath(); context.moveTo(at, top + 8); context.lineTo(at, bottom); context.stroke();
    context.fillStyle = "#ae4b19";
    context.beginPath(); context.moveTo(at, top); context.lineTo(at + 5, top + 5);
    context.lineTo(at, top + 10); context.lineTo(at - 5, top + 5); context.closePath(); context.fill();
  }
  const alertText = alerts.length
    ? alerts.map(alert => `${alert.hours_before_end.toFixed(1)} h before stop (${alert.kind})`).join(" · ")
    : "No alert onsets in this view";
  canvas.setAttribute("aria-label", `${names[method]} score for bearing ${bearing}, final ${period} hours. ${alertText}.`);
  text("#chart-note", `Bearing ${bearing} · ${alertText}. Threshold ${threshold === null ? "disabled" : threshold.toFixed(2)}.`);
}

function render() {
  const selection = controls();
  const {run, method} = selection;
  text("#replay-info", `${run.start.slice(0, 10)} to ${run.end.slice(0, 10)} · Damage on bearing ${run.failed.join(" and ")}`);
  const comparison = document.querySelector("#comparison");
  comparison.replaceChildren();
  for (const [key, label] of Object.entries(names)) {
    const result = run.methods[key];
    const leads = Object.values(result.lead_hours);
    const covered = leads.filter(lead => lead !== null).length;
    addRow(comparison, [
      label, `${covered} of ${leads.length}`, leads.map(formatLead).join(" / "),
      result.premature, result.bystander,
    ], key === method);
  }
  text("#exposure", `${run.methods[method].exposure_weeks.toFixed(1)} observed bearing-weeks before the final 24 hours.`);
  const events = document.querySelector("#events");
  events.replaceChildren();
  for (const alert of run.methods[method].alerts) {
    addRow(events, [`${alert.hours_before_end.toFixed(1)} h`, alert.bearing, alert.kind]);
  }
  if (!events.rows.length) addRow(events, ["No episodes", "—", "—"]);
  drawChart(selection);
}

syncBearings();
render();
runSelect.addEventListener("change", () => { syncBearings(); render(); });
for (const select of [bearingSelect, methodSelect, periodSelect]) select.addEventListener("change", render);
new ResizeObserver(() => drawChart(controls())).observe(canvas);
