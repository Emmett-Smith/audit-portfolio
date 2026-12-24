const $ = (id) => document.getElementById(id);
const cohort = $("cohort");
const quarter = $("quarter");
const canvas = $("plot");
const modelLabels = { ar: "GDP-only AR(1)", bridge: "Four-signal bridge", gdpnow: "Atlanta Fed GDPNow", revised: "August 2026 revisions" };
const colors = { actual: "#202825", bridge: "#0b6250", ar: "#315f9c" };
const groups = {
  "All quarters": (row) => row,
  "2015–2019": (row) => Number(row.cutoff.slice(0, 4)) < 2020,
  "2020–2021": (row) => ["2020", "2021"].includes(row.cutoff.slice(0, 4)),
  "2022–2025": (row) => Number(row.cutoff.slice(0, 4)) >= 2022,
};
const format = (value) => value.toFixed(2);
let rows = [];

function quarterIndex(row) {
  const [year, quarterName] = row.quarter.split(" Q");
  return Number(year) * 4 + Number(quarterName);
}

function draw() {
  if (!rows.length) return;
  const width = canvas.clientWidth;
  const height = canvas.clientHeight;
  if (width < 80) return;
  const ratio = window.devicePixelRatio || 1;
  canvas.width = width * ratio;
  canvas.height = height * ratio;
  const ctx = canvas.getContext("2d");
  ctx.scale(ratio, ratio);
  const values = rows.flatMap((row) => [row.actual, row.ar, row.bridge]);
  const minimum = Math.min(...values, 0);
  const maximum = Math.max(...values, 0);
  const rawStep = (maximum - minimum) / 5 || 1;
  const step = [0.5, 1, 2, 5, 10, 20, 50, 100].find((candidate) => candidate >= rawStep) || rawStep;
  const low = Math.floor(minimum / step) * step;
  const high = Math.max(low + step, Math.ceil(maximum / step) * step);
  const left = 33, right = width - 12, top = 12, bottom = height - 24;
  const start = quarterIndex(rows[0]);
  const extent = Math.max(1, quarterIndex(rows.at(-1)) - start);
  const x = (index) => left + (right - left) * (quarterIndex(rows[index]) - start) / extent;
  const y = (value) => bottom - (bottom - top) * (value - low) / (high - low);
  ctx.font = "10px system-ui";
  ctx.fillStyle = "#535f57";
  ctx.textAlign = "right";
  ctx.textBaseline = "middle";
  for (let value = low; value <= high; value += step) {
    const position = y(value);
    ctx.strokeStyle = value === 0 ? "#a3ac9f" : "#e5e6de";
    ctx.beginPath();
    ctx.moveTo(left, position);
    ctx.lineTo(right, position);
    ctx.stroke();
    ctx.fillText(String(value), left - 6, position);
  }
  ctx.textBaseline = "top";
  const labelEvery = Math.max(1, Math.ceil(rows.length / (width > 480 ? 9 : 4)));
  rows.forEach((row, index) => {
    if (index % labelEvery !== 0) return;
    ctx.textAlign = index === 0 ? "left" : x(index) > right - 18 ? "right" : "center";
    ctx.fillText(row.quarter, x(index), bottom + 6);
  });
  const selected = rows.findIndex((row) => row.quarter === quarter.value);
  if (selected >= 0) {
    ctx.strokeStyle = "#8ea697";
    ctx.beginPath();
    ctx.moveTo(x(selected), top);
    ctx.lineTo(x(selected), bottom);
    ctx.stroke();
  }
  for (const model of ["ar", "bridge", "actual"]) {
    ctx.strokeStyle = colors[model];
    ctx.fillStyle = colors[model];
    ctx.lineWidth = model === "ar" ? 1.5 : 2;
    ctx.setLineDash(model === "ar" ? [4, 3] : []);
    ctx.beginPath();
    rows.forEach((row, index) => {
      if (index === 0 || quarterIndex(row) - quarterIndex(rows[index - 1]) > 1) {
        ctx.moveTo(x(index), y(row[model]));
      } else {
        ctx.lineTo(x(index), y(row[model]));
      }
    });
    ctx.stroke();
    if (selected >= 0) {
      ctx.beginPath();
      ctx.arc(x(selected), y(rows[selected][model]), 3.5, 0, Math.PI * 2);
      ctx.fill();
    }
  }
}

function updateDetails() {
  const entry = rows.find((row) => row.quarter === quarter.value);
  const detailRows = [
    ["Forecast cutoff", entry.cutoff], ["First release", format(entry.actual) + "%"],
    ["Four-signal bridge", format(entry.bridge) + "%"], ["GDP-only AR(1)", format(entry.ar) + "%"],
    ["With later revisions", format(entry.revised) + "%"],
    ["Earlier training quarters", entry.history],
    ["Months per feed¹", entry.coverage.join(" / ")],
  ];
  $("detail").replaceChildren(...detailRows.map(([label, value]) => {
    const row = document.createElement("div");
    const term = document.createElement("dt");
    const description = document.createElement("dd");
    term.textContent = label;
    description.textContent = value;
    row.append(term, description);
    return row;
  }));
  draw();
}

function updateCohort() {
  const name = cohort.value;
  const summary = replay.summary[name];
  rows = replay.forecasts.filter(groups[name]);
  const matched = name === "All quarters" && replay.external_summary;
  const models = ["ar", "bridge", "gdpnow", "revised"];
  $("scorecards").replaceChildren(...models.map((model) => {
    const score = model === "gdpnow" ? matched?.gdpnow : summary[model];
    const card = document.createElement("div");
    card.className = "card";
    card.dataset.model = model;
    const label = document.createElement("p");
    label.textContent = modelLabels[model];
    const metric = document.createElement("strong");
    metric.textContent = score ? format(score.mae) : "—";
    const unit = document.createElement("small");
    unit.textContent = score ? " pp MAE" : " Full period only";
    card.append(label, metric, unit);
    return card;
  }));
  const coverage = matched ? " GDPNow uses the last archived forecast on or before the same cutoff." : "";
  $("cohort-note").textContent = summary.n + " scored quarters. Lower error is better. The revisions column is a hindsight check." + coverage;
  quarter.replaceChildren(...rows.map((row) => new Option(row.quarter, row.quarter)));
  const visiblePandemicStart = rows.find((row) => row.quarter === "2020 Q2");
  quarter.value = visiblePandemicStart?.quarter || rows.at(-1).quarter;
  updateDetails();
}

cohort.replaceChildren(...Object.keys(replay.summary).map((name) => new Option(name, name)));
cohort.addEventListener("change", updateCohort);
quarter.addEventListener("change", updateDetails);
new ResizeObserver(draw).observe(canvas);
updateCohort();
