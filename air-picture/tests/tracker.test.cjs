const {test} = require('node:test');
const assert = require('node:assert/strict');
const {Tracker, move, assign} = require('../web/tracker.js');
const {earth, local, sample} = require('../web/scenario.js');

test('integrates a full coordinated turn within floating-point tolerance', () => {
  const x = [21, 45, 6000, 230, 0, 10];
  const turned = move(x, Math.PI / 6, 12);
  for (const i of [0, 1, 3, 4]) assert.ok(Math.abs(x[i] - turned[i]) < 1e-9);
  assert.equal(turned[2], 6120);
});
test('solves a conflict that greedy assignment would lose', () => {
  assert.deepEqual(assign([[1, 3, 17, 17], [2, 99, 17, 17]]), [1, 0]);
});
test('confirms a track after three hits and drops it after bounded coasting', () => {
  const filter = new Tracker();
  for (let t = 0; t <= 2; t++) filter.step(t, [{position: [t * 200, 0, 4000]}]);
  assert.equal(filter.tracks.length, 1);
  assert.ok(filter.tracks[0].confirmed);
  assert.equal(filter.tracks[0].id, 1);
  filter.step(32, []);
  assert.equal(filter.tracks[0].misses, 30);
  filter.step(33, []);
  assert.equal(filter.tracks.length, 0);
});
test('gate rejects a gross measurement jump', () => {
  const filter = new Tracker('cv');
  for (let t = 0; t < 12; t++) filter.step(t, [{position: [180 * t, 0, 3000]}]);
  filter.step(12, [{position: [50000, 50000, 3000]}]);
  assert.equal(filter.tracks.find((t) => t.id === 1).misses, 1);
});
test('mixture probability is normalized and covariance stays finite in a noisy replay', () => {
  const filter = new Tracker();
  for (const scan of sample('dropout', 400)) {
    for (const t of filter.step(scan.time, scan.points)) {
      assert.ok(Math.abs(t.weights.reduce((sum, v) => sum + v, 0) - 1) < 1e-12);
      assert.ok(t.p.every((row, i) => row[i] > 0 && row.every(Number.isFinite)));
    }
  }
});
test('approximated local projection round trips and scenarios reproduce', () => {
  const projected = earth(13500, 21000);
  const actual = local(...projected, 1700);
  assert.ok(Math.abs(actual[0] - 13500) < 1e-7);
  assert.ok(Math.abs(actual[1] - 21000) < 1e-7);
  const frames = sample('coast', 182);
  assert.deepEqual(frames, sample('coast', 182));
  assert.ok(frames.every((scan) => scan.points.every((point) => !('id' in point))));
});
test('identifiers prevent swapping at a close approach', () => {
  const filter = new Tracker('cv');
  for (let t = 0; t < 8; t++) {
    filter.step(t, [
      {key: 'a', position: [100 * t, 0, 4000]},
      {key: 'b', position: [1400 - 100 * t, 0, 4000]},
    ].reverse());
  }
  assert.equal(filter.tracks.length, 2);
  assert.ok(filter.tracks.find((t) => t.key === 'a').x[3] > 75);
  assert.ok(filter.tracks.find((t) => t.key === 'b').x[3] < -75);
});
