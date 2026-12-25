"use strict";

const content = document.querySelector("#content");
const number = new Intl.NumberFormat("en-US", { maximumFractionDigits: 2 });
const integer = new Intl.NumberFormat("en-US", { maximumFractionDigits: 0 });
const dollars = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" });
const venues = { kalshi: "Kalshi", polymarket: "Polymarket" };
const tabs = { overview: "Overview", live: "Live terminal", wallets: "Wallet tracker", releases: "Release reaction", weather: "Weather settlement", ladders: "Threshold curves", options: "BTC odds surface", forecast: "Walk-forward replay", calibration: "Calibration", liquidity: "Microstructure",
  replay: "Paper replay", markets: "Market explorer" };
let report;
let chartObserver;
let navigation = 0;
let disposeView = () => {};

const fmt = value => value == null ? "—" : number.format(value);
const count = value => value == null ? "—" : integer.format(value);
const fixed = (value, digits = 4) => value == null ? "—" : value.toFixed(digits);
const pct = value => value == null ? "—" : `${(value * 100).toFixed(1)}%`;
const points = value => value == null ? "—" : `${value < 0 ? "−" : value > 0 ? "+" : ""}${(Math.abs(value) * 100).toFixed(1)} pp`;
const cents = value => value == null ? "—" : `${fmt(value * 100)}¢`;
const date = value => value == null ? "—" : new Date(value * 1000).toISOString().slice(0, 10);
const instant = value => value == null ? "—" : new Date(value * 1000).toISOString().slice(0, 16).replace("T", " ") + " UTC";
const venue = value => venues[value] || value;

function el(tag, cls, ...items) {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  for (const item of items.flat()) {
    if (item !== null && item !== undefined) node.append(item instanceof Node ? item : document.createTextNode(String(item)));
  }
  return node;
}
function note(text, highlight) {
  return el("div", "callout", el("p", "", highlight ? el("strong", "", highlight + " ") : null, text));
}
function badge(text, neutral = false) {
  return el("span", neutral ? "badge neutral" : "badge", text);
}
function heading(label, title, text, status) {
  return el("header", "hero", el("div", "", el("span", "eyebrow", label), el("h1", "", title),
    el("p", "", text)), status);
}
function metric(title, value, detail) {
  return el("div", "metric", el("div", "metric-label", title), el("strong", "", value), el("p", "", detail));
}
function panel(title, subtitle, ...nodes) {
  return el("section", "panel", el("header", "panel-heading", el("div", "", el("h2", "", title),
    subtitle ? el("p", "", subtitle) : null)), ...nodes);
}
function table(headers, rows) {
  if (!rows.length) return el("p", "table-note", "No observations match this view.");
  const thead = el("thead", "", el("tr", "", headers.map(label => el("th", "", label))));
  const tbody = el("tbody", "", rows.map(row => el("tr", "", row.map(value => el("td", "", value)))));
  return el("div", "scroll", el("table", "", thead, tbody));
}
function facts(rows) {
  return el("div", "stat-list", rows.map(([key, value]) => el("div", "", key, el("strong", "", value))));
}
function select(label, choices) {
  const input = el("select", "", choices.map(([value, text]) => {
    const option = el("option", "", text);
    option.value = value;
    return option;
  }));
  return [el("label", "", label, input), input];
}
async function get(url) {
  const response = await fetch(url);
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || "The local data could not be loaded.");
  return data;
}

function plot(label, series, options = {}) {
  const canvas = el("canvas", "chart");
  canvas.setAttribute("role", "img");
  canvas.setAttribute("aria-label", label);
  const draw = () => {
    const { width, height } = canvas.getBoundingClientRect();
    if (width < 70) return;
    const scale = window.devicePixelRatio || 1;
    canvas.width = Math.round(width * scale);
    canvas.height = Math.round(height * scale);
    const g = canvas.getContext("2d");
    g.scale(scale, scale);
    const box = { left: 41, right: width - 18, top: 14, bottom: height - 36 };
    const min = options.min ?? 0;
    const max = options.max ?? 1;
    const low = options.low ?? 0;
    const high = options.high ?? 1;
    const putX = x => box.left + (x - min) / (max - min) * (box.right - box.left);
    const putY = y => box.bottom - (y - low) / (high - low) * (box.bottom - box.top);
    g.font = "10px SFMono-Regular, Consolas, monospace";
    g.lineWidth = 1;
    for (let i = 0; i <= 5; i++) {
      const value = low + (high - low) * i / 5;
      const y = putY(value);
      g.strokeStyle = "#303A40";
      g.beginPath();
      g.moveTo(box.left, y);
      g.lineTo(box.right, y);
      g.stroke();
      g.fillStyle = "#9DAAAE";
      g.textAlign = "right";
      g.fillText(options.yLabel ? options.yLabel(value) : `${i * 20}%`, box.left - 7, y + 3);
    }
    const ticks = options.ticks ?? Array.from({length: 5}, (_, i) => min + (max - min) * i / 4);
    for (const x of ticks) {
      const text = options.xLabel ? options.xLabel(x) : options.showTime ? timeOnly(x).slice(0, 8) : options.time ? date(x).slice(5) : `${i * 25}%`;
      g.textAlign = "center";
      g.fillText(text, putX(x), box.bottom + 19);
    }
    if (options.referenceX != null) {
      const x = putX(options.referenceX);
      g.strokeStyle = "#acb8bf";
      g.setLineDash([3, 5]);
      g.beginPath();
      g.moveTo(x, box.top);
      g.lineTo(x, box.bottom);
      g.stroke();
      g.setLineDash([]);
    }
    if (options.cursorX != null) {
      const x = putX(options.cursorX);
      g.strokeStyle = "#A8EE8B";
      g.beginPath();
      g.moveTo(x, box.top);
      g.lineTo(x, box.bottom);
      g.stroke();
    }
    for (const { coordinates, color, dashed, dots, dotsOnly } of series) {
      g.strokeStyle = color;
      g.fillStyle = color;
      g.lineWidth = dashed ? 1 : 2;
      g.setLineDash(dashed ? [4, 5] : []);
      if (!dotsOnly) {
        g.beginPath();
        coordinates.forEach(([x, y], i) => i ? g.lineTo(putX(x), putY(y)) : g.moveTo(putX(x), putY(y)));
        g.stroke();
      }
      g.setLineDash([]);
      if (dots || dotsOnly || coordinates.length === 1) {
        for (const [x, y, n = 1] of coordinates) {
          g.beginPath();
          g.arc(putX(x), putY(y), Math.min(5, 2 + Math.sqrt(n) / 10), 0, 2 * Math.PI);
          g.fill();
        }
      }
    }
  };
  if (!chartObserver) chartObserver = new ResizeObserver(entries => entries.forEach(entry => entry.target.draw()));
  canvas.draw = draw;
  chartObserver.observe(canvas);
  return canvas;
}

function reliability(curve) {
  return el("div", "", plot("Reliability chart. Predicted probability on the horizontal axis and observed YES rate on the vertical axis.", [
    { coordinates: [[0, 0], [1, 1]], color: "#788991", dashed: true },
    { coordinates: curve.map(bin => [bin.p, bin.y, bin.n]), color: "#A8EE8B", dots: true },
  ]), el("div", "legend", el("span", "", el("i"), "Observed YES rate"),
    el("span", "", el("i", "diagonal"), "Perfect calibration")));
}

function overview(r) {
  const baseline = r.scores.find(s => s.name === "Market midpoint" && s.venue === "kalshi")
    || r.scores.find(s => s.name === "Market midpoint");
  const calibrated = r.scores.find(s => s.venue === baseline?.venue && s.name === "Logistic calibration");
  const forecastTable = table(["Model", "Markets", "Log loss ↓", "Brier ↓", "Δ log loss"], r.scores.map(s => [
    el("div", "", s.name, el("small", "", venue(s.venue))), count(s.n), fixed(s.log_loss),
    fixed(s.brier), el("span", s.log_loss_delta < 0 ? "good" : "", fixed(s.log_loss_delta)),
  ]));
  const firstDecision = r.decision_start || r.split;
  const cutoffLabel = firstDecision === r.split ? `Time split ${r.split.slice(0, 10)} UTC`
    : `Training ends ${r.split.slice(0, 10)} UTC · test starts ${firstDecision.slice(0, 10)} UTC`;
  const title = heading("Held-out evaluation", "Market forecast lab",
    `${cutoffLabel} · event-disjoint train and test cohorts`, badge("Paper only"));
  const trained = r.coverage.reduce((sum, row) => sum + row.train, 0);
  const scored = r.coverage.reduce((sum, row) => sum + row.scored, 0);
  const events = r.scores.filter(row => row.name === "Market midpoint").reduce((sum, row) => sum + row.events, 0);
  const metrics = el("div", "metrics",
    metric("Markets in store", count(r.counts.market), `${count(r.counts.quote)} quote and history rows`),
    metric("Training markets", count(trained), `${count(r.purged)} excluded for event overlap`),
    metric("Scored markets", count(scored), `${count(events)} scored venue events`),
    metric("Paper fills", count(r.replay.fills), r.replay.fills ? `${count(r.replay.settled)} settled` : "No qualifying depth-backed fills"));
  const comparison = calibrated ? note(`Market ${fixed(calibrated.market_log_loss)} → calibration ${fixed(calibrated.log_loss)}. Paired event-clustered range for the difference ${calibrated.log_loss_ci?.map(v => fixed(v)).join(" to ") || "unavailable"}.`, "Log loss") : null;
  const feed = table(["Venue", "Source", "Rows", "Latest UTC"], r.feeds.map(f => [
    venue(f.venue), f.source, count(f.rows), date(f.last_ts),
  ]));
  return [title, metrics, el("div", "layout",
    el("div", "stack",
      panel("Forecast scorecard", "Scores use the same settled markets for each model and its market baseline.",
        forecastTable, comparison),
      panel("Feed coverage", "Historical prices, recorded quotes, and book-derived quotes.", feed)),
    el("div", "stack",
      panel("Market reliability", baseline ? `${venue(baseline.venue)} market midpoint · ${count(baseline.n)} scored markets` : "Awaiting resolved forecasts.",
        baseline ? reliability(baseline.curve) : el("p", "", "No reliability curve yet.")),
      panel("Evaluation coverage", "Settlements are scored when publication is known by the report date.",
        facts(r.coverage.map(c => [venue(c.venue), `${count(c.scored)} scored / ${count(c.test)} eligible`]))),
      panel("Outside data", "A release must be available before a forecast can use it.",
        table(["Source", "Series", "Observations"], (r.outside_sources || []).map(row => [
          row.source, row.series, count(row.observations),
        ])))))];
}

function calibration(r) {
  const unique = (field, rows) => [...new Set(rows.map(row => row[field]))].sort();
  const data = r.calibration;
  const [venueLabel, venueInput] = select("Venue", [["", "All venues"], ...unique("venue", data).map(v => [v, venue(v)])]);
  const [categoryLabel, categoryInput] = select("Category", [["", "All categories"], ...unique("category", data).map(v => [v, v])]);
  const [hLabel, hInput] = select("Time to close", [["", "All horizons"], ...["Under 6h", "6–24h", "1–3d", "3–7d", "7d+"].map(v => [v, v])]);
  const rowsPanel = el("div");
  const curvePanel = el("div");
  function render() {
    const rows = data.filter(r => (!venueInput.value || r.venue === venueInput.value)
      && (!categoryInput.value || r.category === categoryInput.value)
      && (!hInput.value || r.horizon === hInput.value));
    const chart = rows[0];
    const existing = curvePanel.querySelector("canvas");
    if (existing) chartObserver.unobserve(existing);
    rowsPanel.replaceChildren(table(["Stratum", "Markets", "Events", "Midpoint", "YES rate", "Gap", "95% range"],
      rows.map(r => [el("div", "", r.category, el("small", "", `${venue(r.venue)} · ${r.horizon}`)),
        count(r.n), count(r.events), pct(r.mean_price), pct(r.observed), points(r.gap),
        r.gap_ci?.map(points).join(" to ") || "—"])));
    curvePanel.replaceChildren(chart ? panel("Reliability by probability", `${chart.category} · ${chart.horizon} · ${count(chart.n)} markets`,
      reliability(chart.curve), table(["Bin", "Markets", "Events", "Forecast", "Observed"],
        chart.curve.map(bin => [bin.bucket, count(bin.n), count(bin.events), pct(bin.p), pct(bin.y)])))
      : panel("Reliability by probability", "No markets in this selection."));
  }
  [venueInput, categoryInput, hInput].forEach(input => input.addEventListener("change", render));
  render();
  return [heading("Probability estimates", "Calibration", "Realized time-to-close strata for settled contracts."),
    el("div", "layout", panel("Market midpoint vs. outcome", "One observation per market in each horizon bucket.",
      el("div", "controls", venueLabel, categoryLabel, hLabel), rowsPanel,
      note("The gap is observed YES frequency minus the midpoint. A range needs at least eight observed events.")), curvePanel)];
}

function liquidity(r) {
  return [heading("Quotes and displayed depth", "Microstructure",
    "Spread, snapshot coverage, and book imbalance for tracked markets."),
  el("div", "layout",
    panel("Spread by category", "Two-sided quotes before known close or settlement, including sampled archive data.",
      table(["Market category", "Quotes", "Markets", "Median", "90th pct", "Median gap"],
        r.liquidity.map(x => [el("div", "", x.category, el("small", "", venue(x.venue))), count(x.quotes),
          count(x.markets), cents(x.spread_p50), cents(x.spread_p90),
          x.gap_p50_minutes == null ? "—" : `${fmt(x.gap_p50_minutes)}m`])),
      note("The gap measures recording frequency. Long gaps indicate limited visibility between observations.")),
    panel("Order book depth", "Bid and ask size within five cents of their respective best prices.",
      table(["Venue and category", "Books", "Depth", "Imbalance", "Paired moves", "Correlation"],
        r.depth.map(x => [el("div", "", venue(x.venue), el("small", "", x.category)), count(x.books),
          fmt(x.depth_p50), pct(x.abs_imbalance_p50), count(x.paired_moves), fixed(x.next_mid_correlation, 3)])),
      note("Correlation requires at least 20 sequential pairs, 30 seconds to one hour apart.")))];
}

function paper(r) {
  const p = r.replay;
  const params = p.parameters;
  return [heading("Execution model", "Paper replay", "Quote-context predictions replayed through later observed books.",
    badge("Paper only")),
  el("div", "metrics", metric("Starting cash", dollars.format(p.start_cash), `Up to ${params.size} contracts per signal`),
    metric("Depth-backed fills", count(p.fills), `${count(p.settled)} settled`),
    metric("Net P&L", p.fills ? dollars.format(p.net_pnl) : "—", p.fills ? "After fees and conservative marks" : "No qualifying fills"),
    metric("Return on deployment", pct(p.return_on_deployed), `${dollars.format(p.deployed)} deployed`)),
  el("div", "layout",
    panel("Fill ledger", "One first eligible decision per market. Exposures are paper estimates.",
      table(["Market", "Side", "Contracts", "Fill", "Fees", "P&L", "State"], p.recent_trades.map(t => [
        t.market, t.side.toUpperCase(), fmt(t.quantity), cents(t.price), dollars.format(t.fee),
        t.pnl == null ? "—" : dollars.format(t.pnl), t.status,
      ])), p.fills ? note(`${count(p.partially_unmarked)} open positions have size without a qualifying liquidation mark.`)
        : note("The historical quote panel lacks depth at the required fill times. Collect repeated books for a prospective paper sample.")),
    el("div", "stack", panel("Execution funnel", "Some signals fail before an order could qualify.",
      facts([["Forecasts considered", count(p.signals)], ...Object.entries(p.skipped).map(([k, v]) => [k, count(v)])])),
      panel("Replay parameters", "All-in costs include crossing the available spread and the captured fee schedule.",
        facts([["Edge buffer", pct(params.edge)], ["Minimum delay", `${params.latency_seconds}s`],
          ["Book window after delay", `${params.window_seconds}s`], ["Free cash", dollars.format(p.cash)]]))))];
}

function marketDetail(data) {
  const m = data.market;
  const settlement = data.settlement;
  const sourceData = data.series;
  const preferred = Object.keys(sourceData).sort((a, b) => sourceData[b].length - sourceData[a].length);
  const [feedLabel, feedInput] = select("Price feed", preferred.map(k => [k, k]));
  const price = el("div");
  function draw() {
    const existing = price.querySelector("canvas");
    if (existing) chartObserver.unobserve(existing);
    const pts = (sourceData[feedInput.value] || []).map(q => [
      q.ts, q.bid != null && q.ask != null && q.bid < q.ask ? (q.bid + q.ask) / 2 : q.last,
    ]).filter(row => row[1] != null);
    if (!pts.length) {
      price.replaceChildren(el("p", "", "No recorded price marks."));
      return;
    }
    const min = pts[0][0], max = pts.at(-1)[0];
    price.replaceChildren(plot("YES probability through time", [
      { coordinates: pts, color: "#A8EE8B", dots: pts.length < 20 },
    ], { min: min === max ? min - 86400 : min, max: min === max ? max + 86400 : max, time: true }),
    el("p", "", `${count(pts.length)} marks · latest ${pct(pts.at(-1)[1])} at ${instant(pts.at(-1)[0])}`));
  }
  feedInput.addEventListener("change", draw);
  draw();
  const depths = data.books.map(b => {
    const asks = JSON.parse(b.asks);
    const bids = JSON.parse(b.bids);
    return el("div", "", el("h3", "", `${b.side.toUpperCase()} · ${instant(b.ts)}`),
      table(["Bid", "Size", "Ask", "Size"], Array.from({ length: Math.min(5, Math.max(bids.length, asks.length)) }, (_, i) =>
        [cents(bids[i]?.[0]), fmt(bids[i]?.[1]), cents(asks[i]?.[0]), fmt(asks[i]?.[1])])));
  });
  const features = Object.entries(data.features);
  return el("div", "stack",
    panel(m.title, `${venue(m.venue)} · ${m.market_id}`, facts([
      ["Category", m.category || "Unclassified"],
      ["Settlement payout", settlement ? pct(settlement.payout) : "Unconfirmed"],
      ["Outcome available", settlement ? instant(settlement.available_ts) : "—"],
    ]), preferred.length ? el("div", "controls", feedLabel) : null, price),
    panel("Latest order books", "Displayed top five levels per outcome.", depths.length
      ? el("div", "depth-rows", depths) : el("p", "", "No depth snapshots for this market.")),
    panel("Outside observations", `As of ${instant(data.feature_asof)}.`,
      features.length ? table(["Series", "Value", "Valid date", "Available date"], features.map(([name, row]) =>
        [name, fmt(row.value), date(row.valid_ts), date(row.available_ts)]))
      : el("p", "", "No linked observations were available at that time.")));
}

function explorer() {
  const [venueLabel, venueInput] = select("Venue", [["", "All venues"], ["kalshi", "Kalshi"], ["polymarket", "Polymarket"]]);
  const search = el("input");
  search.type = "search";
  search.placeholder = "Question, ticker, or market ID";
  const list = el("div");
  const detail = el("div", "", panel("Market detail", "Select a market to inspect its history and depth."));
  let listId = 0, detailId = 0, timer;

  async function open(m) {
    const id = ++detailId;
    detail.replaceChildren(panel("Market detail", "Loading market data…"));
    try {
      const query = new URLSearchParams({ venue: m.venue, id: m.market_id });
      const data = await get("/api/market?" + query);
      if (id === detailId) detail.replaceChildren(marketDetail(data));
    } catch (error) {
      if (id === detailId) detail.replaceChildren(panel("Market detail", error.message));
    }
  }
  async function searchNow() {
    const id = ++listId;
    try {
      const query = new URLSearchParams({ q: search.value.trim(), venue: venueInput.value });
      const rows = await get("/api/markets?" + query);
      if (id !== listId) return;
      const marketRows = rows.map(m => {
        const button = el("button", "market-link", m.title);
        button.addEventListener("click", () => open(m));
        return [el("div", "", button, el("small", "", m.market_id)), venue(m.venue), m.payout == null ? "—" : pct(m.payout)];
      });
      list.replaceChildren(table(["Market", "Venue", "Payout"], marketRows));
    } catch (error) {
      if (id === listId) list.replaceChildren(el("p", "", error.message));
    }
  }
  search.addEventListener("input", () => {
    clearTimeout(timer);
    timer = setTimeout(searchNow, 180);
  });
  venueInput.addEventListener("change", searchNow);
  searchNow();
  return [heading("Recorded market data", "Market explorer", "Inspect contracts, prices, displayed depth, and settlement timestamps."),
    el("div", "layout", panel("Search markets", "Up to 70 matching contracts.", el("div", "controls",
      el("label", "", "Search", search), venueLabel), list), detail)];
}

function releaseTape() {
  const [label, windowInput] = select("Window on each side", [
    [15, "15 minutes"], [60, "1 hour"], [240, "4 hours"], [720, "12 hours"],
  ]);
  windowInput.value = "60";
  const feedPanel = el("div", "release-list");
  const detail = el("div", "stack");
  const status = badge("Loading releases", true);
  const archivePanel = el("div", "archive-coverage");
  let archive = null;
  let active = true;
  let selection = 0;
  let releases = [];
  let request = 0;

  const offsetLabel = seconds => {
    if (seconds === 0) return "Publication";
    const minutes = Math.floor(Math.abs(seconds) / 60);
    const remainder = Math.abs(seconds) % 60;
    const sign = seconds > 0 ? "+" : "−";
    return sign + (minutes ? minutes + "m " : "") + (remainder || !minutes ? remainder + "s" : "");
  };

  function showArchive() {
    if (!archive) return;
    const minutes = Number(windowInput.value);
    const rows = archive.groups.map(group => {
      const coverage = group.windows.find(window => window.minutes === minutes);
      const publication = el("a", "", group.label);
      publication.href = group.source_url;
      publication.target = "_blank";
      publication.rel = "noopener noreferrer";
      const incomplete = coverage.pre_only + coverage.post_only + coverage.split_feeds + coverage.no_quotes;
      return [el("div", "", publication, el("small", "", instant(Date.parse(group.release_utc) / 1000))),
        count(group.markets),
        count(coverage.closed),
        count(incomplete),
        count(coverage.paired),
        count(coverage.control_paired)];
    });
    archivePanel.replaceChildren(panel("Historical quote coverage",
      "Public release clocks joined to exact Kalshi event IDs. Each contract is counted once.",
      table(["Publication", "Contracts", "Closed by release", "Open with incomplete quotes",
        "Two-sided bracket", "Also bracketed yesterday"], rows),
      el("p", "table-note", "A bracket requires a fresh quote on both sides of publication from the same feed.")));
  }

  function render(result) {
    const {event, feeds, window_minutes: minutes, closed_before_release: closed} = result;
    for (const canvas of detail.querySelectorAll("canvas")) chartObserver?.unobserve(canvas);
    const radius = minutes * 60;
    const offsets = [...new Set([0, ...feeds.flatMap(feed => feed.quotes.map(quote => quote.offset))])]
      .sort((left, right) => left - right);
    const slider = el("input", "release-slider");
    slider.type = "range";
    slider.min = "0";
    slider.max = String(offsets.length - 1);
    slider.value = String(offsets.indexOf(0));
    slider.setAttribute("aria-label", "Release replay clock");
    const clock = el("output", "release-stamp");
    const jump = el("button", "", "Jump to publication");
    jump.addEventListener("click", () => {
      slider.value = String(offsets.indexOf(0));
      update();
    });
    const plotArea = el("div", "stack");
    const published = el("div", "");
    function update() {
      const cursor = offsets[Number(slider.value)];
      const label = offsetLabel(cursor);
      clock.textContent = label;
      slider.setAttribute("aria-valuetext", label);
      published.replaceChildren(facts([
        ["Publication", instant(event.available_ts)],
        ["Value on replay clock", cursor < 0 ? "Awaiting publication" : event.series + " · " + fmt(event.value)],
        ["Release vintage", event.revision ? "Revision" : "First recorded"],
        ["Observation period ends", date(event.valid_ts)],
        ["Trading cutoff", instant(result.cutoff)],
      ]));
      for (const canvas of plotArea.querySelectorAll("canvas")) chartObserver?.unobserve(canvas);
      const panels = feeds.map(feed => {
        const before = feed.before && feed.before.offset <= cursor ? feed.before : null;
        const after = feed.after && feed.after.offset <= cursor ? feed.after : null;
        const visible = feed.quotes.filter(q => q.offset <= cursor);
        const chart = plot("YES midpoints visible at replay time", [
          {coordinates: visible.filter(q => q.offset < 0).map(q => [q.offset, q.mid]),
            color: "#84ADEC", dots: true},
          {coordinates: visible.filter(q => q.offset > 0).map(q => [q.offset, q.mid]),
            color: "#A8EE8B", dots: true},
        ], {min: -radius, max: radius, referenceX: 0, cursorX: cursor === 0 ? null : cursor,
          xLabel: offset => offset === 0 ? "Release" : offsetLabel(offset).trim()});
        const quoteTime = quote => quote
          ? offsetLabel(quote.offset) + " · " + cents(quote.spread) + " wide"
          : "Awaiting eligible quote";
        const source = feed.source === "book"
          ? event.clock === "synthetic-demo" ? "Synthetic order books" : "Recorded order books"
          : feed.source;
        const comparable = before && after;
        const range = comparable ? feed.quote_move_range.map(points).join(" to ") : "Requires both quotes";
        const context = comparable && feed.control.move != null
          ? "Same-feed midpoint move around the same UTC time one day earlier."
          : "Requires a release bracket and both previous-day quotes.";
        return panel(source, null,
          el("div", "metrics reaction-metrics",
            metric("Last before", pct(before?.mid), quoteTime(before)),
            metric("First after", pct(after?.mid), quoteTime(after)),
            metric("Midpoint move", points(comparable ? feed.move : null), range + (comparable ? " across bid/ask" : "")),
            metric("Previous-day move", points(comparable ? feed.control.move : null), context)),
          chart);
      });
      if (!panels.length) panels.push(panel("Quote coverage", "No eligible two-sided quotes in this window."));
      plotArea.replaceChildren(...panels);
    }

    slider.addEventListener("input", update);
    const context = event.clock === "synthetic-demo" ? "Synthetic release and quotes."
      : event.mapped_ts > event.available_ts
        ? "The market link was added after publication."
        : "The replay follows the supplied public release clock.";
    const publication = panel(event.title, venue(event.venue) + " · " + event.market_id,
      published, note(context),
      closed ? note("Trading or resolution ended by publication. This market cannot measure a post-release move.") : null);
    const replayClock = panel("Publication clock", "Step through observations in the order they became visible.",
      el("div", "release-clock", clock, slider, jump));
    detail.replaceChildren(...(closed ? [publication, replayClock, plotArea] : [replayClock, plotArea, publication]));
    update();
  }

  async function load(index) {
    if (!releases.length) return;
    selection = index;
    const revision = ++request;
    const event = releases[index];
    for (const [i, button] of [...feedPanel.children].entries()) {
      button.setAttribute("aria-pressed", String(i === index));
    }
    const query = new URLSearchParams({venue: event.venue, id: event.market_id,
      source: event.source, series: event.series, at: event.available_ts, valid: event.valid_ts,
      minutes: windowInput.value});
    try {
      const result = await get("/api/releases?" + query);
      if (active && revision === request) render(result);
    } catch (error) {
      if (active && revision === request) detail.replaceChildren(note(error.message));
    }
  }

  windowInput.addEventListener("change", () => {
    showArchive();
    load(selection);
  });
  get("/macro-coverage.json").then(data => {
    if (!active) return;
    archive = data;
    showArchive();
  }).catch(error => {
    if (active) archivePanel.replaceChildren(note(error.message));
  });
  get("/api/releases").then(data => {
    if (!active) return;
    releases = data.releases;
    status.textContent = releases.length && releases.every(event => event.clock === "synthetic-demo")
      ? `${count(releases.length)} synthetic examples` : `${count(releases.length)} market links`;
    if (!releases.length) {
      feedPanel.replaceChildren(note("Import a timestamped release CSV and bind its series to a market to start."));
      return;
    }
    feedPanel.replaceChildren(...releases.map((event, index) => {
      const button = el("button", "release-option",
        el("small", "", `${instant(event.available_ts)} · ${venue(event.venue)}`),
        el("strong", "", event.title),
        el("span", "", `${event.source} · ${event.series}${event.revision ? " · revision" : ""}`));
      button.addEventListener("click", () => load(index));
      return button;
    }));
    load(0);
  }).catch(error => {
    if (active) {
      status.textContent = "Releases unavailable";
      feedPanel.replaceChildren(note(error.message));
    }
  });
  return {stop: () => {active = false;},
    nodes: [heading("Event study", "Release reaction", "Align market odds with the publication time of outside data.", status),
      el("div", "release-layout", panel("Release tape", "Select a market and publication.", el("div", "controls", label),
        feedPanel), detail), archivePanel]};
}

async function route() {
  const active = ++navigation;
  disposeView();
  disposeView = () => {};
  const key = Object.hasOwn(tabs, location.hash.slice(1)) ? location.hash.slice(1) : "overview";
  document.querySelector("#breadcrumb").textContent = `RESEARCH / ${tabs[key].toUpperCase()}`;
  for (const item of document.querySelectorAll("nav a")) {
    if (item.dataset.tab === key) item.setAttribute("aria-current", "page");
    else item.removeAttribute("aria-current");
  }
  if (chartObserver) chartObserver.disconnect();
  if (key === "live" || key === "wallets") content.removeAttribute("aria-live");
  else content.setAttribute("aria-live", "polite");
  if (key === "markets") {
    content.replaceChildren(...explorer());
    return;
  }
  if (["live", "wallets", "releases", "weather", "ladders", "options", "forecast"].includes(key)) {
    if (key === "releases") document.querySelector("#snapshot").textContent = "PUBLICATION TIME / UTC";
    if (key === "weather") document.querySelector("#snapshot").textContent = "STATION CLOCK / MST";
    if (key === "ladders") document.querySelector("#snapshot").textContent = "MATCHED SNAPSHOTS / UTC";
    if (key === "options") document.querySelector("#snapshot").textContent = "SYNCHRONIZED QUOTES / UTC";
    if (key === "forecast") document.querySelector("#snapshot").textContent = "DECISION CLOCK / UTC";
    const view = {live: liveTerminal, wallets: walletTracker, releases: releaseTape,
      weather: denverWeather, ladders: thresholdCurves, options: bitcoinSurface, forecast: forecastReplay}[key]();
    disposeView = view.stop;
    content.replaceChildren(...view.nodes);
    return;
  }
  try {
    if (key === "overview" || !report) {
      const current = await get("/api/report");
      if (active !== navigation) return;
      report = current;
    }
    document.querySelector("#snapshot").textContent = `REPORT ${report.asof.slice(0, 10)} UTC`;
    const view = { overview, calibration, liquidity, replay: paper }[key];
    content.replaceChildren(...view(report));
  } catch (error) {
    if (active !== navigation) return;
    document.querySelector("#snapshot").textContent = "REPORT UNAVAILABLE";
    content.replaceChildren(heading("Local SQLite", tabs[key], error.message),
      panel("Market data", "", el("p", "", "The market explorer is available independently of the report.")));
  }
}

window.addEventListener("hashchange", route);
route();

const timeOnly = value => value == null ? "—" : new Date(value * 1000).toISOString().slice(11, 19) + "Z";
const signed = value => value == null ? "—" : (value >= 0 ? "+" : "−") + dollars.format(Math.abs(value));
const abbrev = wallet => wallet.slice(0, 8) + "…" + wallet.slice(-5);

function updateCaptureChoices(input, currentLabel, captures, field) {
  const selected = input.value;
  const current = el("option", "", currentLabel);
  current.value = "";
  input.replaceChildren(current, ...captures.map(row => {
    const option = el("option", "", `Capture #${row.id} · ${timeOnly(row[field])}`);
    option.value = row[field];
    option.selected = selected === String(row[field]);
    return option;
  }));
}

function walletName(member) {
  const name = member.username?.trim();
  return name && !/^0x[0-9a-f]{40}(-\d+)?$/i.test(name) ? name : abbrev(member.wallet);
}

function stateChip(message, good) {
  return el("span", good ? "feed-state online" : "feed-state", el("span", "indicator"), message);
}
function clearChart(container) {
  const canvas = container.querySelector("canvas");
  if (canvas && chartObserver) chartObserver.unobserve(canvas);
}
function deckLadder(book) {
  const levels = [...book.bids.slice(0, 8), ...book.asks.slice(0, 8)];
  const weight = Math.max(1, ...levels.map(level => level[1]));
  const legRows = (side, items) => el("div", "ladder", el("h3", "", side), items.slice(0, 8).map(([p, q]) => {
    const depth = el("progress", "");
    depth.max = weight;
    depth.value = q;
    return el("div", "ladder-level", depth, el("strong", "", cents(p)), el("span", "", fmt(q)));
  }), items.length ? null : el("p", "", "No displayed size."));
  return el("div", "depth-rows", legRows("Bids", book.bids), legRows("Asks", book.asks));
}
function matchLegs(match) {
  return table(["Kalshi", "Polymarket", "State", "Size", "Fees", "Net", "Mismatch floor"],
    match.legs.map(leg => [
      leg.kalshi_side.toUpperCase(), leg.poly_side.toUpperCase(), leg.status, fmt(leg.size),
      leg.fees == null ? "—" : dollars.format(leg.fees), signed(leg.net), signed(leg.mismatch_floor),
    ]));
}

function liveTerminal() {
  const priceArea = el("div", "terminal-table");
  const matchArea = el("div", "terminal-table");
  const selectedMatch = el("div");
  const gapArea = el("div", "depth-history");
  let gapKey;
  const bookArea = el("div");
  const metricsArea = el("div", "metrics");
  const status = stateChip("Reading collector", false);
  const [sourceLabel, source] = select("Capture venues", [["polymarket", "Polymarket"], ["both", "Both venues"], ["kalshi", "Kalshi"]]);
  const start = el("button", "start-capture", "Record for 90s");
  const captureError = el("p", "table-note");
  let launching = false;
  let running = false;
  const [windowLabel, windowInput] = select("Book time", [["", "Live"]]);
  const [sizeLabel, size] = select("Target contracts", [[5, "5"], [25, "25"], [50, "50"], [100, "100"]]);
  size.value = "25";
  const filter = el("input");
  filter.type = "search";
  filter.placeholder = "Question or market ID";
  const switchers = el("div", "controls");
  let chosen = null;
  let chosenPair = null;
  let outcome = "yes";
  let active = true;
  let timer;
  let generation = 0;

  function renderBook(b) {
    clearChart(bookArea);
    const side = b.sides[outcome];
    const buckets = b.history.filter(p => p.bid != null && p.ask != null && p.bid < p.ask);
    const bounds = buckets.length ? [buckets[0].ts, buckets.at(-1).ts] : [];
    const chart = bounds.length && bounds[0] < bounds[1] ? plot(
      "First outcome best bid and best ask over recorded snapshots.",
      [{ coordinates: buckets.map(x => [x.ts, x.bid]), color: "#A8EE8B" },
       { coordinates: buckets.map(x => [x.ts, x.ask]), color: "#84ADEC" }],
      { min: bounds[0], max: bounds[1], time: true, showTime: true }) : null;
    const buttons = ["yes", "no"].map(key => {
      const button = el("button", key === outcome ? "chosen" : "", b.labels[key]);
      button.setAttribute("aria-pressed", String(key === outcome));
      button.addEventListener("click", () => {
        outcome = key;
        renderBook(b);
      });
      return button;
    });
    bookArea.replaceChildren(panel(b.title, `${venue(b.venue)} · ${b.market_id}`,
      el("div", "controls", buttons,
        side ? stateChip(`${side.fresh ? "Fresh" : "Stale"} · ${timeOnly(side.ts)}`, side.fresh) : null),
      side ? deckLadder(side) : el("p", "", "No depth for this outcome."),
      chart ? el("div", "depth-history", el("h3", "", `${b.labels.yes} spread history`), chart,
        el("div", "legend", el("span", "", el("i"), "Best bid"),
          el("span", "", el("i", "ask-line"), "Best ask"))) : null));
  }

  async function setMarket(pair) {
    chosen = pair;
    outcome = "yes";
    await refresh();
  }

  function renderPair(m) {
    const items = [["kalshi", m.kalshi_id], ["polymarket", m.poly_id]].map(([exchange, key]) => {
      const button = el("button", "", `Inspect ${venue(exchange)}`);
      button.addEventListener("click", () => setMarket([exchange, key]));
      return button;
    });
    switchers.replaceChildren(...items);
    selectedMatch.replaceChildren(panel("Depth and cost by direction", m.kalshi_title,
      matchLegs(m), switchers, gapArea,
      note(m.reason || "The match comes from the imported candidate list. A quoted gap assumes the settlement rules agree.",
        m.review === "reviewed" ? "Rules reviewed" : m.review === "rejected" ? "Rejected" : "Provisional match")));
  }

  async function renderGapHistory(m) {
    const query = new URLSearchParams({ kalshi: m.kalshi_id, poly: m.poly_id, size: size.value });
    if (windowInput.value) query.set("at", windowInput.value);
    const key = query.toString();
    gapKey = key;
    try {
      const data = await get("/api/match-history?" + query);
      if (!active || gapKey !== key) return;
      clearChart(gapArea);
      const rows = data.history;
      if (!rows.length) {
        gapArea.replaceChildren(el("p", "", m.review === "rejected" ? "Rule differences exclude this pair."
          : "No synchronized, fee-priced snapshots in this window."));
        return;
      }
      const min = rows[0].ts;
      const max = rows.at(-1).ts;
      const values = rows.map(r => r.net_per_share);
      const lower = Math.min(-.002, ...values);
      const upper = Math.max(.002, ...values);
      gapArea.replaceChildren(el("h3", "", "Recorded net gap per share"),
        plot("Best net gap per share after venue fees. Zero is break-even.", [
          { coordinates: [[min - 1, 0], [max + 1, 0]], color: "#788991", dashed: true },
          { coordinates: rows.map(r => [r.ts, r.net_per_share]), color: "#A8EE8B", dots: true },
        ], { min: min - 1, max: max + 1, low: lower, high: upper, showTime: true, yLabel: cents }),
        el("p", "", `${count(rows.length)} synchronized snapshots · last ${cents(rows.at(-1).net_per_share)} at ${timeOnly(max)}`));
    } catch (err) {
      if (active && gapKey === key) gapArea.replaceChildren(el("p", "", err.message));
    }
  }

  function renderLive(data) {
    const capture = data.capture;
    running = Boolean(capture?.running || data.capture_control?.busy);
    start.disabled = running || launching;
    if (data.capture_control?.error) captureError.textContent = data.capture_control.error;
    else if (running || captureError.textContent === "Starting a manual capture.") captureError.textContent = "";
    start.textContent = running ? "Recording…" : "Record for 90s";
    const runState = running ? "Capture running" : "Capture idle";
    status.className = capture?.running ? "feed-state online" : "feed-state";
    status.replaceChildren(el("span", "indicator"), runState);
    updateCaptureChoices(windowInput, "Live", data.capture_windows, "last_cycle_ts");
    document.querySelector("#snapshot").textContent = windowInput.value
      ? `REPLAY ${timeOnly(data.priced_at)}` : `FEED ${timeOnly(data.now)}`;
    const newest = Math.max(0, ...data.counts.map(row => row.ts || 0));
    const priced = data.matches.filter(m => m.best != null).length;
    const reviewed = data.matches.filter(m => m.review === "reviewed" && m.best > 0).length;
    metricsArea.replaceChildren(windowInput.value ? metric("Book replay time", timeOnly(data.priced_at), "End of recorded capture")
      : metric("Latest snapshot", newest ? timeOnly(newest) : "—",
        newest ? `${count(data.now - newest)} seconds ago` : "Awaiting capture"),
    metric("Stored book sides", count(data.counts.reduce((n, r) => n + r.depth_sides, 0)),
      data.counts.map(r => `${venue(r.venue)} ${count(r.depth_sides)}`).join(" · ")),
    metric("Synchronized pairs", count(priced), `Priced at up to ${size.value} contracts`),
    metric("Reviewed positive gaps", count(reviewed), capture?.running ? "Current fee schedules" : "Requires fresh books"));
    const browse = data.recent.map(row => {
      const b = el("button", "market-link", row.title);
      b.addEventListener("click", () => setMarket([row.venue, row.market_id]));
      return [b, venue(row.venue), timeOnly(row.ts)];
    });
    priceArea.replaceChildren(table(["Recent market", "Venue", "Book UTC"], browse),
      capture?.detail ? note(capture.detail, runState) : null);
    matchArea.replaceChildren(table(["Match candidate", "Review", "Net/share", "Books UTC"],
      data.matches.map(m => {
        const b = el("button", "market-link", m.kalshi_title);
        b.addEventListener("click", () => {
          chosenPair = [m.kalshi_id, m.poly_id];
          renderPair(m);
          renderGapHistory(m);
        });
        return [el("div", "", b, el("small", "", m.poly_title)), m.review,
          m.best == null ? "—" : el("span", m.best > 0 ? "good" : "", cents(m.best)),
          `${timeOnly(m.kalshi_ts)} / ${timeOnly(m.poly_ts)}`];
      })));
    const match = data.matches.find(m => chosenPair && m.kalshi_id === chosenPair[0] && m.poly_id === chosenPair[1]);
    if (match) {
      renderPair(match);
      renderGapHistory(match);
    }
    if (!chosen && data.recent.length) chosen = [data.recent[0].venue, data.recent[0].market_id];
  }

  async function refresh() {
    clearTimeout(timer);
    const revision = ++generation;
    try {
      const p = new URLSearchParams({ size: size.value, q: filter.value.trim() });
      if (windowInput.value) p.set("at", windowInput.value);
      const data = await get("/api/live?" + p);
      if (!active || revision !== generation) return;
      renderLive(data);
      if (chosen) {
        const query = new URLSearchParams({ venue: chosen[0], id: chosen[1] });
        if (windowInput.value) query.set("at", windowInput.value);
        const book = await get("/api/depth?" + query);
        if (active && revision === generation) renderBook(book);
      }
    } catch (err) {
      if (active && revision === generation) status.replaceChildren(err.message);
    } finally {
      if (active && revision === generation) timer = setTimeout(refresh, 3000);
    }
  }

  start.addEventListener("click", async () => {
    if (launching || running) return;
    launching = true;
    start.disabled = true;
    captureError.textContent = "";
    try {
      const control = await get("/api/capture");
      const response = await fetch("/api/capture", {
        method: "POST", headers: { "Content-Type": "application/json", "X-PM-Lab-Control": control.token },
        body: JSON.stringify({ venue: source.value, seconds: 90, follow_wallets: source.value !== "kalshi" }),
      });
      const accepted = await response.json();
      if (!response.ok) throw new Error(accepted.error);
      captureError.textContent = "Starting a manual capture.";
    } catch (err) {
      captureError.textContent = err.message;
    } finally {
      launching = false;
      if (active) refresh();
    }
  });
  filter.addEventListener("input", () => {
    clearTimeout(timer);
    generation++;
    timer = setTimeout(refresh, 230);
  });
  size.addEventListener("change", refresh);
  windowInput.addEventListener("change", refresh);
  refresh();
  return { stop: () => { active = false; clearTimeout(timer); },
    nodes: [heading("Public market data", "Live terminal",
      "Watch books, recorded spreads, and cross-venue prices after venue fees.", status),
    metricsArea, el("div", "layout",
      el("div", "stack",
        panel("Cross-venue scanner", "Candidate pairs require a rule review before their gaps can be compared as hedges.",
          el("div", "controls", el("label", "", "Search matches", filter), sizeLabel, windowLabel), matchArea),
        selectedMatch),
      el("div", "stack", bookArea,
        panel("Recorded order books", "The view refreshes from the local recorder every three seconds.",
          el("div", "controls", sourceLabel, start), captureError, priceArea)))] };
}

function walletTracker() {
  const [cohortLabel, cohortInput] = select("Frozen cohort", []);
  const [markLabel, markInput] = select("Valuation", [["", "Current time"]]);
  const metricsArea = el("div", "metrics");
  const overviewArea = el("div");
  const detailArea = el("div", "wallet-detail");
  const status = stateChip("Reading cohort", false);
  let wallet = null;
  let active = true;
  let revision = 0;
  let timer;

  function render(data, replay) {
    const frozen = data.cohort;
    document.querySelector("#snapshot").textContent = frozen ? `COHORT ${frozen.id} · ${timeOnly(frozen.frozen_ts)}` : "NO WALLET COHORT";
    if (!frozen) {
      status.replaceChildren("No frozen cohort");
      overviewArea.replaceChildren(panel("Public leaderboard", "Freeze a cohort from the command line before tracking it."));
      return;
    }
    status.replaceChildren(el("span", "indicator"), `${frozen.board} P&L · ${frozen.category}`);
    const fills = replay.accounts.reduce((n, a) => n + a.fills, 0);
    const trades = data.members.reduce((n, m) => n + m.later_trades, 0);
    const priced = replay.accounts.filter(a => a.net_pnl != null);
    const mark = priced.reduce((n, a) => n + a.net_pnl, 0);
    metricsArea.replaceChildren(metric("Frozen wallets", count(data.members.length), `Selected ${instant(frozen.frozen_ts)}`),
      metric("Post-freeze trades", count(trades), "Public activity actually seen"),
      metric("Copy fills", count(fills), `${count(replay.accounts.filter(a => a.fills).length)} separate paper accounts`),
      metric("Fully marked P&L", priced.length ? signed(mark) : "—",
        priced.length ? `${count(priced.length)} accounts with fills and complete marks` : "Awaiting fills with complete marks"));
    const accounts = new Map(replay.accounts.map(x => [x.wallet, x]));
    const rankRows = data.members.map(m => {
      const account = accounts.get(m.wallet);
      const b = el("button", "market-link wallet-name", walletName(m));
      b.title = walletName(m);
      b.addEventListener("click", () => { wallet = m.wallet; refresh(); });
      return [m.rank, el("div", "", b, m.username !== walletName(m) ? null : el("small", "", abbrev(m.wallet))),
        m.pnl == null ? "—" : signed(m.pnl), count(m.later_trades), count(account?.fills),
        account?.net_pnl == null ? "—" : signed(account.net_pnl)];
    });
    overviewArea.replaceChildren(panel("Frozen leaderboard", `Polymarket realized P&L at selection · ${instant(frozen.frozen_ts)}`,
      table(["Rank", "Wallet", "Board P&L", "Later trades", "Copy fills", "Copy P&L"], rankRows),
      note("The paper account follows only activity first observed after selection. Each wallet has its own cash and fill limits.")));
    if (!data.wallet) {
      detailArea.replaceChildren(panel("Wallet detail", "Select a wallet to inspect its public open positions and paper copies."));
      return;
    }
    const m = data.members.find(row => row.wallet === data.wallet);
    const a = accounts.get(data.wallet);
    const pos = data.positions_scan;
    const copyState = a ? facts([
      ["Valid snapshots", count(a.eligible)], ["Signals awaiting depth", count(a.pending)],
      ["Cash", dollars.format(a.cash)], ["Paid fees", dollars.format(a.fees)],
      ["Realized P&L", signed(a.realized_pnl)],
      ["Value at observed bids", a.fills ? dollars.format(a.equity_floor) : "—"],
      ["Positions with incomplete marks", count(a.unmarked_positions)],
      ...Object.entries(a.skip).map(([label, n]) => [label, count(n)]),
    ]) : null;
    const filled = (a?.ledger || []).slice().reverse().map(row => [
      timeOnly(row.ts), row.type, row.title || row.market, row.outcome,
      fmt(row.quantity), row.price == null ? "—" : cents(row.price), dollars.format(row.fee),
    ]);
    const compared = (a?.ledger || []).filter(row => row.price != null && row.wallet_price != null);
    const executionPlot = compared.length ? plot(
      "Wallet trade price on the horizontal axis and paper fill price on the vertical axis.",
      [{ coordinates: [[0,0], [1,1]], color: "#788991", dashed: true },
        ...[["buy", "#A8EE8B"], ["sell", "#84ADEC"]].map(([side, color]) => ({
          coordinates: compared.filter(row => row.type === side).map(row => [row.wallet_price, row.price]),
          color, dotsOnly: true,
        }))]) : null;
    for (const canvas of detailArea.querySelectorAll("canvas")) chartObserver?.unobserve(canvas);
    detailArea.replaceChildren(
      panel(walletName(m), m.wallet,
        copyState,
        m.latest_scan_truncated ? note("The most recent public trade scan reached its page limit.") : null,
        pos ? note(`Positions observed ${instant(pos.observed_ts)}${pos.has_more ? " · showing the 30 largest" : ""}.`) : null),
      executionPlot ? panel("Wallet price vs. copy fill", "Marks above the diagonal filled at a higher share price.",
        executionPlot, el("div", "legend", el("span", "", el("i"), "Buy"),
          el("span", "", el("i", "ask-line"), "Sell"),
          el("span", "", el("i", "diagonal"), "Same price"))) : null,
      panel("Paper fill ledger", "Simulated at later displayed depth, after market fees.", table(
        ["UTC", "Action", "Contract", "Outcome", "Shares", "Price", "Fee"], filled)),
      panel("Public open positions", "Values and P&L as reported by Polymarket.", el("div", "terminal-table", table(
        ["Contract", "Outcome", "Shares", "Avg", "Value", "P&L"], data.positions.map(row => [
          row.title || "Untitled market", row.outcome, fmt(row.size), cents(row.average_price),
          row.current_value == null ? "—" : dollars.format(row.current_value), signed(row.total_pnl),
        ])))),
      panel("Post-freeze activity", "Source trade price and time it first reached this recorder.", table(
        ["Contract", "Action", "Source UTC", "Seen UTC", "Price", "Shares"], data.activity.map(row => [
          row.title, row.side, timeOnly(row.trade_ts), timeOnly(row.observed_ts), cents(row.price), fmt(row.size),
        ]))));
  }

  async function refresh() {
    clearTimeout(timer);
    const current = ++revision;
    try {
      const query = new URLSearchParams();
      if (cohortInput.value) query.set("cohort", cohortInput.value);
      if (wallet) query.set("wallet", wallet);
      if (markInput.value) query.set("at", markInput.value);
      const data = await get("/api/wallets?" + query);
      if (!active || current !== revision) return;
      const selected = data.cohort?.id;
      cohortInput.replaceChildren(...data.cohorts.map(c => {
        const option = el("option", "", `#${c.id} · ${c.board} · ${date(c.frozen_ts)}`);
        option.value = c.id;
        option.selected = c.id === selected;
        return option;
      }));
      updateCaptureChoices(markInput, "Current time", data.capture_windows, "finished_ts");
      if (selected) query.set("cohort", selected);
      query.delete("wallet");
      if (markInput.value) query.set("at", markInput.value);
      const replay = await get("/api/copy?" + query);
      if (active && current === revision) render(data, replay);
    } catch (err) {
      if (active && current === revision) status.replaceChildren(err.message);
    } finally {
      if (active && current === revision) timer = setTimeout(refresh, 10000);
    }
  }

  cohortInput.addEventListener("change", () => { wallet = null; markInput.value = ""; refresh(); });
  markInput.addEventListener("change", refresh);
  refresh();
  return { stop: () => { active = false; clearTimeout(timer); },
    nodes: [heading("Prospective paper research", "Wallet tracker",
      "Leaderboard snapshots, public holdings, and costed copy results on later trades.", status),
    el("div", "controls", cohortLabel, markLabel), metricsArea,
    el("div", "layout", overviewArea, el("div", "stack", detailArea))] };
}

function thresholdCurves() {
  const state = badge("Loading thresholds", true);
  const [eventLabel, eventInput] = select("Contract event", []);
  const [snapshotLabel, snapshotInput] = select("Synchronized snapshot", []);
  const slider = el("input", "ladder-slider");
  slider.type = "range";
  slider.min = 0;
  slider.value = 0;
  slider.setAttribute("aria-label", "Scrub snapshots, oldest to newest");
  const results = el("div", "ladder-results");
  const scoreResult = el("div");
  const scoreButton = el("button", "", "Score historical forecasts");
  scoreButton.type = "button";
  let active = true;
  let request = 0;
  let snapshots = [];
  const sourceNames = {"synthetic-ladder": "Synthetic demo", "kpm-snapshot-4h": "Recorded archive", book: "Book capture"};
  const sourceName = value => sourceNames[value] || value;

  function render(result) {
    const curve = result.snapshot;
    const previousChart = results.querySelector("canvas");
    if (previousChart && chartObserver) chartObserver.unobserve(previousChart);
    if (!curve) {
      results.replaceChildren(note("At least three eligible strikes need a quote from the same source and timestamp."));
      return;
    }
    state.textContent = sourceName(curve.source);
    const strikes = curve.points.map(point => point.strike);
    const coords = field => curve.points.map(point => [point.strike, point[field]]);
    const graphic = plot("Yes probability by strike with bid, midpoint, ask and monotone fit", [
      {coordinates: coords("bid"), color: "#74858f", dashed: true},
      {coordinates: coords("ask"), color: "#74858f", dashed: true},
      {coordinates: coords("mid"), color: "#f0b566", dots: true},
      {coordinates: coords("fit"), color: "#6de1b7", dots: true},
    ], {min: strikes[0], max: strikes.at(-1), xLabel: x => `${fmt(x)}%`});
    const names = curve.bands.map((_, i) => {
      if (i === 0) return `≤ ${fmt(strikes[0])}%`;
      if (i === strikes.length) return `> ${fmt(strikes.at(-1))}%`;
      return `(${fmt(strikes[i - 1])}%, ${fmt(strikes[i])}%]`;
    });
    const bands = el("div", "ladder-bands", curve.bands.map((mass, index) => {
      const bar = el("progress", "", pct(mass));
      bar.max = 1;
      bar.value = mass;
      bar.setAttribute("aria-label", names[index]);
      return el("div", "ladder-band", el("span", "", names[index]), bar, el("strong", "", pct(mass)));
    }));
    results.replaceChildren(
      el("div", "metrics",
        metric("Strike coverage", `${count(curve.points.length)} / ${count(result.listed)}`, "Quoted / listed in this rule family"),
        metric("Midpoint inversions", count(curve.inversions), "Adjacent thresholds with rising odds"),
        metric("Largest bid / ask conflict", cents(curve.box_conflict), "Higher-strike bid above a lower-strike ask"),
        metric("Market close (UTC)", date(result.close), timeOnly(result.close))),
      el("div", "ladder-grid",
        panel("Exceedance curve", "Amber midpoint · green monotone fit · dashed bid and ask", graphic),
        panel("Implied outcome ranges", "Probability mass from the fitted curve, including both tails.", bands)),
      panel("Underlying quotes", `Available at ${instant(curve.at)}`,
        table(["Strike", "Bid", "Ask", "Midpoint", "Monotone fit"],
          curve.points.map(point => [`> ${fmt(point.strike)}%`, pct(point.bid), pct(point.ask), pct(point.mid), pct(point.fit)]))),
    );
  }

  async function load(selected = "") {
    const id = ++request;
    const key = new URLSearchParams({event: eventInput.value});
    if (selected) {
      const row = snapshots[Number(selected)];
      if (row) Object.entries({at: row.at, ts: row.ts, source: row.source}).forEach(([name, value]) => key.set(name, value));
    }
    try {
      const result = await get("/api/ladders?" + key);
      if (!active || id !== request) return;
      if (!selected) {
        snapshots = result.history;
        snapshotInput.replaceChildren(...snapshots.map((row, index) => {
          const option = el("option", "", `${instant(row.at)} · ${sourceName(row.source)} · ${row.count} strikes`);
          option.value = index;
          return option;
        }));
        slider.max = Math.max(0, snapshots.length - 1);
        slider.value = slider.max;
      }
      snapshotInput.disabled = snapshots.length === 0;
      slider.disabled = snapshots.length < 2;
      render(result);
    } catch (error) {
      if (active && id === request) results.replaceChildren(note(error.message));
    }
  }

  eventInput.addEventListener("change", () => load());
  snapshotInput.addEventListener("change", () => {
    slider.value = Number(slider.max) - Number(snapshotInput.value);
    load(snapshotInput.value);
  });
  slider.addEventListener("input", () => {
    snapshotInput.value = String(Number(slider.max) - Number(slider.value));
    load(snapshotInput.value);
  });
  snapshotInput.disabled = true;
  slider.disabled = true;
  scoreButton.addEventListener("click", async () => {
    scoreButton.disabled = true;
    scoreResult.replaceChildren(el("p", "table-note", "Scoring eligible events…"));
    try {
      const scored = await get("/api/ladder-score");
      if (!active) return;
      scoreResult.replaceChildren(...[
        scored.scored ? note("The fit is a squared-error projection. Its Brier score can only improve or tie when outcomes follow the same threshold ordering.") : null,
        scored.scored ? el("div", "metrics",
          metric("Scored events", count(scored.scored), "One synchronized snapshot per event"),
          metric("Midpoint Brier", fixed(scored.mid, 6), "Equal weight per event"),
          metric("Fitted Brier", fixed(scored.fit, 6), "Lower is better")) :
          note("The offline demo has no real settlements to score."),
        table(["Event", "Decision (UTC)", "Strikes", "Inversions", "Mid Brier", "Fit Brier", "Result"],
          scored.events.map(row => [row.event, instant(row.at), count(row.strikes), count(row.inversions),
            fixed(row.mid, 6), fixed(row.fit, 6), row.status]))].filter(Boolean));
    } catch (error) {
      if (active) scoreResult.replaceChildren(note(error.message));
    } finally {
      if (active) scoreButton.disabled = false;
    }
  });

  get("/api/ladders").then(data => {
    if (!active) return;
    if (!data.events.length) {
      state.textContent = "No available events";
      eventInput.disabled = true;
      results.replaceChildren(note("Seed the offline demo or import an eligible Kalshi CPI or GDP event."));
      return;
    }
    eventInput.replaceChildren(...data.events.map(row => {
      const option = el("option", "", `${row.label} · ${row.event}`);
      option.value = row.event;
      return option;
    }));
    load();
  }).catch(error => {
    if (active) results.replaceChildren(note(error.message));
  });

  return {stop: () => {active = false;}, nodes: [
    heading("Kalshi · macro markets", "Threshold curves", "Replay how odds change across strikes and turn them into a coherent distribution.", state),
    panel("Replay", "Quotes share a source and exact timestamps. Use the slider to replay available snapshots.",
      el("div", "controls", eventLabel, snapshotLabel, slider)),
    results,
    panel("Forecast check", "Compares matched probabilities against final payouts using the latest eligible snapshot 24–48 hours before close.",
      scoreButton, scoreResult),
  ]};
}

function bitcoinSurface() {
  const [eventLabel, eventPicker] = select("Scenario", []);
  const [layerLabel, layer] = select("Height and colour", [
    ["options", "Options-implied odds"], ["market", "Binary-market midpoint"], ["gap", "Binary minus options"],
  ]);
  const selectedTime = el("output", "");
  const time = el("input", "surface-slider");
  time.type = "range";
  time.min = "0";
  time.step = "1";
  const rotation = el("input", "surface-rotation");
  rotation.type = "range";
  rotation.min = "-55";
  rotation.max = "55";
  rotation.value = "-30";
  const canvas = el("canvas", "surface-canvas");
  canvas.setAttribute("role", "img");
  canvas.setAttribute("aria-label", "3D surface of Bitcoin threshold probabilities by time and strike");
  const source = badge("Loading", true);
  const summary = el("div", "metrics surface-metrics");
  const warning = el("div", "surface-warning");
  const termsPanel = el("div", "");
  const rows = el("div", "");
  const frameTitle = el("p", "surface-frame-title");
  let events = [];
  let event = null;
  let active = true;

  function sample(point) {
    if (!point) return null;
    if (layer.value === "options") return point.option?.estimate ?? null;
    return layer.value === "market" ? point.market : point.difference;
  }

  function render() {
    if (!event || !active) return;
    const index = +time.value;
    const frame = event.frames[index];
    const bounds = canvas.getBoundingClientRect();
    if (!bounds.width || !bounds.height) return;
    const ratio = window.devicePixelRatio || 1;
    canvas.width = Math.round(bounds.width * ratio);
    canvas.height = Math.round(bounds.height * ratio);
    const g = canvas.getContext("2d");
    g.scale(ratio, ratio);
    const {width, height} = bounds;
    const scale = Math.min(width * .36, height * .58);
    const vertical = Math.min(width * .28, height * .39);
    const yaw = +rotation.value * Math.PI / 180;
    const sin = Math.sin(yaw), cos = Math.cos(yaw);
    const dates = event.frames.map(item => item.at);
    const strikes = [...new Set(event.frames.flatMap(item => item.points.map(point => point.strike)))].sort((a, b) => a - b);
    const first = dates[0], last = dates.at(-1);
    const low = strikes[0], high = strikes.at(-1);
    const gap = layer.value === "gap";
    const magnitude = gap ? event.frames.reduce((maximum, item) =>
      item.points.reduce((peak, point) => Math.max(peak, Math.abs(point.difference ?? 0)), maximum), .05) : 1;
    const normalize = value => gap ? .5 + value / (2 * magnitude) : value;
    const project = (x, y, z) => {
      const depth = sin * x + cos * y;
      return [width * .51 + (cos * x - sin * y) * scale,
        height * .64 + depth * scale * .36 - z * vertical, depth];
    };
    const label = (value, position, align = "center") => {
      g.font = "11px ui-monospace, monospace";
      g.fillStyle = "#aebcc5";
      g.textAlign = align;
      g.fillText(value, position[0], position[1]);
    };
    function line(points, color, thickness = 1) {
      g.strokeStyle = color;
      g.lineWidth = thickness;
      g.beginPath();
      points.forEach(([x, y], i) => i ? g.lineTo(x, y) : g.moveTo(x, y));
      g.stroke();
    }
    const strikeX = strike => (strike - low) / (high - low || 1) * 2 - 1;
    const timeY = at => 1 - (at - first) / (last - first || 1) * 2;
    for (let axis = 0; axis <= 4; axis++) {
      const each = -1 + axis / 2;
      line([project(each, -1, 0), project(each, 1, 0)], "#33414d");
      line([project(-1, each, 0), project(1, each, 0)], "#33414d");
    }
    line([project(-1, 1, 0), project(-1, 1, 1)], "#637686");
    for (const heightTick of [0, .5, 1]) {
      const p = project(-1, 1, heightTick);
      label(gap ? points((2 * heightTick - 1) * magnitude) : pct(heightTick), [p[0] - 7, p[1] + 3], "right");
    }
    if (strikes.length) {
      for (const strike of new Set([low, strikes[Math.floor(strikes.length / 2)], high])) {
        const p = project(strikeX(strike), 1, 0);
        label("$" + count(strike), [p[0], p[1] + 16]);
      }
    }
    const early = project(1.04, 1, 0), late = project(1.04, -1, 0);
    if (width > 470) {
      label("Earlier", [early[0] + 9, early[1] + 5], "left");
      label("Later", [late[0] + 9, late[1] + 5], "left");
    }
    const maps = event.frames.map(item => new Map(item.points.map(point => [point.strike, point])));
    const cells = [];
    const vertex = (frameIndex, strike) => {
      const value = sample(maps[frameIndex].get(strike));
      return value === null ? null : project(strikeX(strike), timeY(dates[frameIndex]), normalize(value));
    };
    for (let i = 0; i < dates.length - 1; i++) {
      for (let j = 0; j < strikes.length - 1; j++) {
        const a = strikes[j], b = strikes[j + 1];
        const plane = [vertex(i, a), vertex(i, b), vertex(i + 1, b), vertex(i + 1, a)];
        if (plane.some(point => point === null)) continue;
        const value = [sample(maps[i].get(a)), sample(maps[i].get(b)),
          sample(maps[i + 1].get(a)), sample(maps[i + 1].get(b))].reduce((a, b) => a + b, 0) / 4;
        const shade = normalize(value);
        const hue = gap ? (value < 0 ? 268 : 25) : 218 - 82 * shade;
        const glow = gap ? 24 + Math.abs(shade - .5) * 83 : 26 + 34 * shade;
        cells.push({plane, shade: `hsl(${hue} 65% ${glow}%)`,
          depth: plane.reduce((total, point) => total + point[2], 0) / 4});
      }
    }
    cells.sort((a, b) => a.depth - b.depth);
    for (const {plane, shade} of cells) {
      g.fillStyle = shade;
      g.beginPath();
      plane.forEach(([x, y], i) => i ? g.lineTo(x, y) : g.moveTo(x, y));
      g.closePath();
      g.fill();
      line([...plane, plane[0]], "#152d37aa");
    }
    for (let j = 0; j < strikes.length - 1; j++) {
      const pair = [vertex(index, strikes[j]), vertex(index, strikes[j + 1])];
      if (pair.every(Boolean)) line(pair, "#fff1c3", 2);
    }
  }

  function inspect() {
    if (!event) return;
    const frame = event.frames[+time.value];
    selectedTime.textContent = instant(frame.at);
    const scored = frame.points.filter(point => point.difference !== null);
    const available = frame.points.filter(point => point.option !== null);
    const widest = scored.toSorted((a, b) => Math.abs(b.difference) - Math.abs(a.difference))[0];
    summary.replaceChildren(
      metric("Strike comparisons", count(scored.length), `${count(frame.points.length)} binary strikes at this time`),
      metric("Options estimates", count(available.length), "Three synchronized calls per estimate"),
      metric("Largest midpoint gap", points(widest?.difference), widest ? `At $${count(widest.strike)}` : "Comparison unavailable"));
    warning.replaceChildren();
    if (event.differences.length) {
      warning.append(note(event.differences.join(" · ") + ". Gap display and scoring are disabled for these terms."));
    }
    const option = event.option_terms, binary = event.binary_terms;
    termsPanel.replaceChildren(table(["Product", "Index", "Settles (UTC)", "Average"],
      [["Calls", option.benchmark, instant(option.expiry), `${option.window}s`],
       ["Binary", binary.benchmark, instant(binary.expiry), `${binary.window}s`]]));
    frameTitle.textContent = instant(frame.at);
    rows.replaceChildren(table(["Strike", "Binary bid–ask", "Options estimate", "Option bounds", "Midpoint gap", "Quote check"],
      frame.points.map(point => [`$${count(point.strike)}`,
        point.market == null ? "—" : `${pct(point.market_bid)} – ${pct(point.market_ask)}`,
        pct(point.option?.estimate), point.option ? `${pct(point.option.lower)} – ${pct(point.option.upper)}` : "—",
        points(point.difference), point.flag ?? "Matched terms"])));
    render();
  }

  function selectEvent() {
    event = events[Number(eventPicker.value)];
    if (!event) return;
    time.max = String(event.frames.length - 1);
    time.value = String(Math.floor(event.frames.length * .45));
    const gapOption = layer.querySelector('option[value="gap"]');
    gapOption.disabled = Boolean(event.differences.length);
    if (gapOption.disabled && layer.value === "gap") layer.value = "options";
    source.textContent = event.synthetic ? "Synthetic price history" : "Imported price history";
    inspect();
  }

  const observer = new ResizeObserver(render);
  observer.observe(canvas);
  eventPicker.addEventListener("change", selectEvent);
  layer.addEventListener("change", render);
  time.addEventListener("input", inspect);
  rotation.addEventListener("input", render);
  get("/api/options").then(data => {
    if (!active) return;
    events = data.events;
    if (!events.length) {
      source.textContent = "No replay events";
      return;
    }
    eventPicker.replaceChildren(...events.map((item, i) => {
      const option = el("option", "", item.label);
      option.value = String(i);
      return option;
    }));
    selectEvent();
  }).catch(error => {
    if (active) source.textContent = error.message;
  });

  return {stop: () => { active = false; observer.disconnect(); }, nodes: [
    heading("Bitcoin / cross-market replay", "BTC odds surface",
      "Compare the odds implied by call spreads with binary quotes at the same strikes.", source),
    el("div", "controls", eventLabel, layerLabel, el("label", "", "Rotate surface", rotation)),
    warning,
    summary,
    panel("Thresholds over time", "The cream line marks the selected time. Gaps in the mesh mark unavailable comparisons.",
      el("label", "surface-time", "Replay time", time, selectedTime), canvas),
    el("div", "surface-tables",
      panel("Settlement terms", null, termsPanel),
      panel("Selected time", null, frameTitle, rows)),
  ]};
}

function forecastReplay() {
  const status = badge("Loading replay", true);
  const body = el("div", "forecast-body");
  const bandLabel = band => `${band * 10}–${band * 10 + 10}%`;
  const models = [
    ["market", "Market midpoint", "#b4c2d2"],
    ["fixed", "Initial cutoff", "#e8be77"],
    ["expanding", "Weekly refit", "#82e4b5"],
  ];
  const scoreName = {brier: "Brier score", log_loss: "Log loss"};
  const signed = value => value > 0 ? "+" + fixed(value) : fixed(value);
  let active = true;

  get("/api/walk-forward").then(data => {
    if (!active) return;
    if (data.schema !== 1 || !Array.isArray(data.weeks) || !data.weeks.length) {
      throw new Error("The report is missing compatible weekly replay data.");
    }
    status.textContent = data.synthetic ? "Simulated data" : `${venue(data.venue)} archive`;

    const [scoreLabel, metricInput] = select("Score", Object.entries(scoreName));
    const clockInput = el("input");
    clockInput.type = "range";
    clockInput.min = 0;
    clockInput.max = data.weeks.length - 1;
    clockInput.value = Math.max(0, data.weeks.findLastIndex(week => week.scored > 0));
    clockInput.setAttribute("aria-label", "Decision week");
    const clockDate = el("output");
    const results = el("div", "metrics forecast-metrics");
    const audit = el("div", "forecast-audit");
    const matrix = el("div", "scroll");
    const plotArea = el("div", "forecast-plot");
    const chartLegend = el("div", "legend forecast-legend",
      models.map(([key, title]) => el("span", "", el("i", key), title)));
    const explanation = el("p", "forecast-caption");

    function render() {
      const selected = Number(clockInput.value);
      const week = data.weeks[selected];
      const score = metricInput.value;
      clockDate.textContent = date(week.start) + " UTC";
      clockInput.setAttribute("aria-valuetext", clockDate.textContent);
      const delta = data.scores.expanding?.[score] - data.scores.market?.[score];
      const weeklyRange = data.ci.expanding?.[score];
      results.replaceChildren(
        metric("Scored contracts", count(data.scored), `${count(data.scored_events)} events · ${count(data.decisions)} decisions`),
        metric("Market midpoint", fixed(data.scores.market?.[score]), scoreName[score]),
        metric("Weekly refit", fixed(data.scores.expanding?.[score]), scoreName[score]),
        metric("Weekly refit − midpoint", Number.isFinite(delta) ? signed(delta) : "—",
          weeklyRange ? `95% event range ${signed(weeklyRange[0])} to ${signed(weeklyRange[1])}` : "Range needs 15 scored events"),
      );

      const raw = data.weeks.flatMap(w => models.flatMap(([key]) => w.scores[key]?.[score] ?? []));
      const lines = models.map(([key, , color]) => ({color, dotsOnly: true, coordinates: data.weeks
        .flatMap((w, index) => w.scores[key] ? [[index, w.scores[key][score]]] : [])}));
      if (plotArea.firstChild instanceof HTMLCanvasElement) chartObserver?.unobserve(plotArea.firstChild);
      if (raw.length) {
        const lastIndex = data.weeks.length - 1;
        const ticks = [...new Set(Array.from({length: 5}, (_, i) => Math.round(i * lastIndex / 4)))];
        plotArea.replaceChildren(plot(`Weekly ${scoreName[score]} by model, lower is better.`, lines,
          {max: Math.max(1, data.weeks.length - 1), low: 0, high: Math.max(.02, ...raw) * 1.12,
            referenceX: selected, ticks, xLabel: x => date(data.weeks[x].start).slice(5),
            yLabel: y => y.toFixed(2)}));
      } else {
        plotArea.replaceChildren(el("p", "table-note", "No outcomes qualify for a paired score in this replay."));
      }
      explanation.textContent = `Lower is better. Blank weeks lack paired scores. Scoring cutoff ${instant(data.asof)}.`;

      matrix.querySelectorAll("button").forEach((button, index) => {
        button.setAttribute("aria-pressed", String(index === selected));
        button.closest("tr").classList.toggle("selected", index === selected);
      });
      const rowLabel = el("div", "forecast-week-metrics",
        metric("Decisions", count(week.decisions), `${count(week.scored)} scored · ${week.scored_events} events`),
        metric("Training events", count(week.expanding.events), `${count(week.expanding.markets)} known outcomes`),
        metric("Last training outcome", week.expanding.latest_label ? date(week.expanding.latest_label) : "—",
          week.expanding.latest_label ? instant(week.expanding.latest_label) : "No eligible labels"),
      );
      const outcomes = table(["Contract", "Decision UTC", "Midpoint", "Initial cutoff", "Weekly refit", "Outcome known by cutoff"],
        week.examples.map(row => [
          row.market_id, instant(row.decision), pct(row.market), pct(row.fixed), pct(row.expanding),
          row.outcome == null ? "Pending or excluded" : `${row.outcome ? "Yes" : "No"} · ${date(row.settlement)}`,
        ]));
      audit.replaceChildren(rowLabel, table(["Forecast", scoreName[score]], models
        .map(([key, title]) => [title, fixed(week.scores[key]?.[score])])), outcomes);
    }

    const grid = el("table", "forecast-grid");
    grid.append(el("thead", "", el("tr", "", el("th", "", "Decision week"),
      Array.from({length: 10}, (_, index) => el("th", "", bandLabel(index))))));
    grid.append(el("tbody", "", data.weeks.map((week, index) => {
      const button = el("button", "", date(week.start));
      button.type = "button";
      button.addEventListener("click", () => {
        clockInput.value = index;
        render();
      });
      return el("tr", "", el("td", "", button), week.bands.map(band => {
        const value = band.adjustment;
        const level = value == null ? "blank" : Math.abs(value) < .005 ? "flat" :
          value > 0 ? "higher" : "lower";
        const cell = el("td", "forecast-" + level, value == null ? "—" : points(value));
        cell.title = `${bandLabel(band.band)} midpoint · ${band.decisions} decisions · ${fmt(band.weight)} event weight`;
        return cell;
      }));
    })));
    matrix.append(grid);
    clockInput.addEventListener("input", render);
    metricInput.addEventListener("change", render);
    body.replaceChildren(results,
      el("div", "forecast-views",
        panel("Out-of-sample scores", "Same contracts per model. Events receive equal weight.",
          el("div", "controls", scoreLabel), chartLegend, plotArea, explanation),
        panel("Calibration by week", "How the weekly fit adjusts each midpoint band. Select a row to inspect its training cutoff.",
          el("div", "forecast-clock", el("span", "", "Decision week"), clockInput, clockDate), matrix)),
      panel("Selected week", "Training labels precede the weekly cutoff. The table shows up to 12 decisions in recorder order.", audit));
    render();
  }).catch(error => {
    if (active) {
      status.textContent = "Replay unavailable";
      body.replaceChildren(note(error.message));
    }
  });

  return {stop: () => { active = false; }, nodes: [
    heading("FORECAST EVALUATION", "Walk-forward replay",
      "Replay weekly calibration against the market midpoint and an initial-cutoff model.", status), body,
  ]};
}
