const {Tracker, assign} = require('./web/tracker');
const {sample, scenarios} = require('./web/scenario');
const cap = 5000;
const names = Object.keys(scenarios);
const seeds = Array.from({length: 16}, (_, i) => 8001 + i);

function measure(replay, kind, straightNoise) {
  const tracker = new Tracker(kind, straightNoise);
  const totals = {square: 0, matchedSquare: 0, scans: 0, missed: 0, truth: 0, falseTracks: 0,
    switches: 0, outageSquare: 0, outageTruth: 0};
  const prior = new Map();
  for (const frame of replay) {
    const estimates = tracker.step(frame.time, frame.points).filter((track) => track.confirmed);
    if (frame.time < 10) continue;
    totals.scans++;
    const squared = frame.truth.map(({x}) => estimates.map((t) =>
      (x[0] - t.x[0]) ** 2 + (x[1] - t.x[1]) ** 2 + (x[2] - t.x[2]) ** 2));
    const costs = squared.map((row) =>
      row.map((d) => Math.min(d, cap ** 2)).concat(frame.truth.map(() => cap ** 2)));
    let matches = 0;
    const current = new Map();
    assign(costs).forEach((i, row) => {
      const d = squared[row][i] ?? Infinity;
      const id = frame.truth[row].id;
      totals.truth++;
      totals.square += Math.min(d, cap ** 2);
      if (frame.blackout) {
        totals.outageTruth++;
        totals.outageSquare += Math.min(d, cap ** 2);
      }
      if (d >= cap ** 2) {
        totals.missed++;
        return;
      }
      matches++;
      totals.matchedSquare += d;
      current.set(id, estimates[i].id);
      if (prior.has(id) && prior.get(id) !== estimates[i].id) totals.switches++;
    });
    prior.clear();
    for (const [key, value] of current) prior.set(key, value);
    totals.falseTracks += estimates.length - matches;
  }
  return totals;
}

function summarize(totals) {
  return {
    truthScans: totals.truth,
    cappedRmseM: Math.round(Math.sqrt(totals.square / totals.truth)),
    matchedRmseM: Math.round(Math.sqrt(totals.matchedSquare / (totals.truth - totals.missed))),
    blackoutRmseM: totals.outageTruth ? Math.round(Math.sqrt(totals.outageSquare / totals.outageTruth)) : null,
    missedPct: +(100 * totals.missed / totals.truth).toFixed(2),
    unmatchedTracksPerScan: +(totals.falseTracks / totals.scans).toFixed(3),
    adjacentIdSwitches: totals.switches,
  };
}

const tuningSeeds = [2111, 2112, 2113, 2114];
const candidates = [3.5, 6, 10, 16, 24, 36];
const tuning = candidates.map((straightNoise) => {
  let square = 0, truth = 0;
  for (const name of names) {
    for (const seed of tuningSeeds) {
      const result = measure(sample(name, seed), 'cv', straightNoise);
      square += result.square;
      truth += result.truth;
    }
  }
  return {straightNoise, pooledCappedRmseM: Math.sqrt(square / truth)};
}).sort((a, b) => a.pooledCappedRmseM - b.pooledCappedRmseM);
const chosen = tuning[0].straightNoise;
const output = {tuningSeeds, tuning, chosenCvStraightNoise: chosen, seeds, scenarios: {}};
for (const name of names) {
  const totals = {cv: {}, imm: {}};
  for (const seed of seeds) {
    const tape = sample(name, seed);
    for (const kind of ['cv', 'imm']) {
      for (const [key, value] of Object.entries(measure(tape, kind, kind === 'cv' ? chosen : undefined))) {
        totals[kind][key] = (totals[kind][key] || 0) + value;
      }
    }
  }
  output.scenarios[name] = Object.fromEntries(Object.entries(totals).map(([k, v]) => [k, summarize(v)]));
}
console.log(JSON.stringify(output, null, 2));
