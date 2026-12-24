"use strict";

const { results, example, rows, gridSeconds } = window.AUDIT;
const models = {
  touch: ["First-trade fill", "Fills the entire order on the first visible execution."],
  trade: ["Trade-only queue", "Credits executions against the starting queue."],
  fifo: ["Displayed FIFO", "Also credits cancellations of orders ahead."],
};
const metrics = {
  full: ["full fill rate", "orders"],
  any: ["any fill rate", "orders"],
  shares: ["share fill rate", "shares"],
};
const byId = (id) => document.getElementById(id);
const count = (value) => value.toLocaleString("en-US");
const percent = (ratio) => `${(ratio * 100).toFixed(2)}%`;
const controls = ["side", "size", "seconds", "metric"];

function comparison() {
  const [side, size, seconds, metric] = controls.map((id) => byId(id).value);
  const group = results.find((row) => row.side === side && row.size === Number(size)
    && row.seconds === Number(seconds));
  const denominator = group.eligible * (metric === "shares" ? group.size : 1);
  const values = Object.entries(models).map(([key, [name, description]]) => {
    const numerator = group.policies[key][metric];
    return { key, name, description, numerator, ratio: numerator / denominator };
  });
  const ceiling = Math.max(...values.map(({ ratio }) => ratio));
  const axisMax = Math.min(1, Math.max(.05, Math.ceil(ceiling / .05) * .05));
  const spread = values[0].ratio - values[2].ratio;
  byId("summary").innerHTML =
    `<strong>${denominator ? (100 * spread).toFixed(1) + " pp" : "—"}</strong>
     <span>First-trade minus displayed FIFO ${metrics[metric][0]}</span>`;
  byId("chart-scale").textContent = denominator ? `Bar scale 0–${Math.round(axisMax * 100)}%` : "";
  byId("chart").innerHTML = denominator ? values.map(({ key, name, description, numerator, ratio }) =>
    `<div class="model-row" style="--series-color:var(--${key})">
        <div><div class="model-name">${name}</div><p class="model-hint">${description}</p></div>
        <div class="bar-track" aria-hidden="true"><div class="bar" style="width:${ratio / axisMax * 100}%"></div></div>
        <div class="number">${percent(ratio)}<small>${count(numerator)} / ${count(denominator)} ${metrics[metric][1]}</small></div>
      </div>`).join("") : "<p>No comparable trials for this selection.</p>";
  const stopped = group.stops["Best quote moved"] || 0;
  const excluded = group.entered - group.eligible;
  byId("coverage").textContent =
    `${count(rows)} source events · ${gridSeconds}s entry grid · ${count(group.eligible)} compared orders · ${count(stopped)} quote exits · ${count(excluded)} excluded after integrity checks`;
}

function showStep() {
  const position = Number(byId("step").value);
  const step = example.steps[position - 1];
  const [ms, action, quantity, tradeAhead, fifoAhead, ...fills] =
    step || [0, "Bid joins the queue", example.size, example.depth, example.depth, 0, 0, 0];
  byId("step-count").textContent = `Event ${position} of ${example.steps.length}`;
  byId("event-title").textContent = action;
  byId("event-detail").textContent = `+${count(ms)} ms · ${quantity} shares · Trade-only queue ${tradeAhead} ahead · FIFO queue ${fifoAhead} ahead`;
  byId("step-models").innerHTML = Object.entries(models).map(([key, [label]], index) =>
    `<div class="step-model" style="--series-color:var(--${key})">
      <div class="model-name">${label}</div><strong>${fills[index]} / ${example.size}</strong>
    </div>`).join("");
  byId("back").disabled = position === 0;
  byId("next").disabled = position === example.steps.length;
}

function exportSummary() {
  const records = ["side,seconds,size,entered,compared,quote_exits,integrity_exclusions,policy,full_fills,any_fills,shares_filled"];
  for (const group of results) {
    for (const [model, bins] of Object.entries(group.policies)) {
      records.push([group.side, group.seconds, group.size, group.entered, group.eligible,
        group.stops["Best quote moved"] || 0, group.entered - group.eligible,
        model, bins.full, bins.any, bins.shares].join(","));
    }
  }
  const url = URL.createObjectURL(new Blob([records.join("\r\n") + "\r\n"],
    { type: "text/csv;charset=utf-8" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = "fill-audit-summary.csv";
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

for (const id of controls) byId(id).addEventListener("change", comparison);
byId("download").addEventListener("click", exportSummary);
byId("step").max = example.steps.length;
byId("step").addEventListener("input", showStep);
byId("back").addEventListener("click", () => { byId("step").stepDown(); showStep(); });
byId("next").addEventListener("click", () => { byId("step").stepUp(); showStep(); });
comparison();
showStep();
