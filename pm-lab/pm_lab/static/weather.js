"use strict";

function denverWeather() {
  let active = true;
  let chart;
  let day;
  const body = el("div", "weather-body");
  const details = el("div", "");
  const status = badge("Loading weather replay", true);
  const slider = el("input");
  slider.type = "range";
  slider.min = "0";
  slider.step = "15";
  slider.setAttribute("aria-label", "Weather replay clock");
  const clock = el("output", "weather-clock");
  const controls = el("div", "controls");
  const plots = el("div", "");
  const audit = el("div", "");
  const degree = v => v == null ? "—" : fmt(v) + " °F";
  const clockLabel = stamp => new Date((stamp - 7 * 3600) * 1000).toISOString().slice(5, 16).replace("T", " ") + " MST";
  const band = m => m.low == null ? "≤ " + m.high + "°" : m.high == null ? "≥ " + m.low + "°" : m.low + "–" + m.high + "°";

  function update() {
    const hour = Number(slider.value) / 60;
    const now = day.start + Number(slider.value) * 60;
    const observed = day.obs.filter(([, available]) => available <= now);
    const guidance = now >= day.forecast_at ? day.lamp : [];
    const climate = day.cli && now >= day.cli[0] ? day.cli[1] : null;
    const settled = now >= day.settlement[0] ? day.settlement[1] : null;
    const model = now >= day.decision ? day.prediction?.[0] : null;
    const observedMax = observed.length ? Math.max(...observed.map(row => row[2])) : null;
    const roundHour = h => String(h).padStart(2, "0") + ":00";
    clock.value = clockLabel(now);
    slider.setAttribute("aria-valuetext", clock.value);
    if (chart) chartObserver.unobserve(chart);
    const visible = [...observed.map(row => row[2]), ...guidance.map(row => row[1]),
      ...[climate, settled].filter(v => v != null)];
    const low = visible.length ? Math.floor((Math.min(...visible) - 2) / 5) * 5 : 25;
    const high = visible.length ? Math.ceil((Math.max(...visible) + 2) / 5) * 5 : 75;
    const x = stamp => (stamp - day.start) / 3600;
    chart = plot("Denver temperature, forecast and running observed high on the replay clock", [
      {coordinates: observed.map(([t, , v]) => [x(t), v]), color: "#71dfb4", dots: true},
      {coordinates: guidance.map(([t, v]) => [x(t), v]), color: "#78aeea", dashed: true, dots: true},
      {coordinates: climate == null ? [] : [[0, climate], [24, climate]], color: "#edb86f", dashed: true},
    ], {min: 0, max: 24, low, high, ticks: [0, 6, 12, 18, 24], xLabel: roundHour,
      yLabel: v => Math.round(v) + "°", referenceX: 12, cursorX: hour < 24 ? hour : null});

    const rows = day.brackets.map(m => {
      const quote = [...m.quotes].reverse().find(item => item[0] <= now && now - item[0] <= 3600 && now < m.close);
      const midpoint = quote ? (quote[1] + quote[2]) / 2 : null;
      const p = model == null ? null : m.p[0];
      const meter = el("progress");
      meter.value = p ?? 0;
      meter.max = 1;
      meter.setAttribute("aria-label", "Combined model probability for " + band(m));
      return [band(m), p == null ? "—" : el("div", "weather-prob", meter, pct(p)), pct(midpoint),
        quote ? clockLabel(quote[0]).slice(6) : "—", now >= m.settled ? (m.hit ? "YES" : "NO") : "—"];
    });
    plots.replaceChildren(
      el("div", "metrics", metric("Observed high so far", degree(observedMax), "Available hourly ASOS reports"),
        metric("Noon model center", degree(model), "Observation + early LAMP run"),
        metric("Archived climate high", degree(climate), climate == null ? "Report pending" : clockLabel(day.cli[0])),
        metric("Kalshi settlement", degree(settled), settled == null ? "Settlement pending" : clockLabel(day.settlement[0]))),
      el("div", "layout weather-layout",
        panel("Station temperature", "Denver International · local standard time", chart,
          el("div", "weather-legend", el("span", "", "● Available observations"),
            el("span", "", "● LAMP run guidance"), el("span", "", "● Archived climate high"))),
        panel("Settlement brackets", "The model freezes at noon. Midpoints use as-of two-sided candles.",
          table(["High °F", "Model YES", "Market YES", "Quote time", "Settled"], rows))));
  }

  get("/api/weather").then(report => {
    if (!active) return;
    status.textContent = report.synthetic ? "Synthetic demo" : "Historical Denver replay";
    if (!report.days.length) throw new Error("The replay contains no Denver station days.");
    const [label, input] = select("Contract day", report.days.map(d => [d.date, d.date]));
    const setDay = d => {
      day = d;
      const last = Math.max(d.settlement[0], d.cli?.[0] ?? 0, d.start + 24 * 3600);
      slider.max = String(Math.ceil((last - d.start) / 900) * 15);
      slider.value = "720";
      update();
    };
    input.value = report.days.at(-1).date;
    input.addEventListener("change", () => setDay(report.days.find(d => d.date === input.value)));
    const noon = el("button", "", "Decision time");
    noon.type = "button";
    noon.addEventListener("click", () => { slider.value = "720"; update(); });
    const result = el("button", "", "After settlement");
    result.type = "button";
    result.addEventListener("click", () => { slider.value = slider.max; update(); });
    slider.addEventListener("input", update);
    controls.replaceChildren(label, el("label", "weather-range", "Replay clock · MST", slider), clock, noon, result);
    setDay(report.days.at(-1));
    if (report.synthetic) {
      audit.replaceChildren(note("The example prices, temperatures and settlement are simulated. Load a historical replay file to inspect the Denver test."));
    } else {
      const e = report.evaluation;
      const summary = count(e.coverage.scored ?? 0) + " / " + count(e.coverage.contracts ?? 0) +
        " brackets across " + count(e.days) + " scored days · " + report.training_days + " earlier winter days for training";
      const score = e.scores ? table(["Forecast", "Day-weighted Brier ↓", "Day-weighted log loss ↓"],
        [["ASOS + LAMP", ...e.scores.combined.map(v => fixed(v))],
         ["LAMP only", ...e.scores.lamp.map(v => fixed(v))],
         ["Kalshi midpoint", ...e.scores.market.map(v => fixed(v))]]) : null;
      const ci = e.difference95?.[1];
      audit.replaceChildren(panel("Held-out test", summary, score,
        ci ? note("Combined minus market log loss, 95% week-block range " +
          fixed(ci[0]) + " to " + fixed(ci[1]) + ".") : null,
        note(count(e.coverage.no_quote ?? 0) + " missing an eligible quote · " +
          count(e.coverage.no_weather ?? 0) + " missing a weather forecast.")));
    }
  }).catch(error => {
    if (active) { status.textContent = "Replay unavailable"; details.replaceChildren(note(error.message)); }
  });
  body.append(controls, details, plots, audit);
  return {stop: () => { active = false; }, nodes: [
    heading("Denver International Airport", "Weather settlement replay",
      "Follow the station forecast, market odds and official high on three separate clocks.", status), body]};
}
