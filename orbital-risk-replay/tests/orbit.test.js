"use strict";

const test = require("node:test");
const assert = require("node:assert/strict");
const Orbit = require("../web/orbit.js");

test("elliptical Kepler equations converge over a complete revolution", () => {
  for (const mean of [-2.9, -1.0, 0, 0.5, 2.7]) {
    const eccentricity = 0.2;
    const value = Orbit.eccentricAnomaly(mean, eccentricity);
    assert.ok(Math.abs(value - eccentricity * Math.sin(value) - mean) < 1e-10);
  }
});

test("circular orbit closes after one Kepler period", () => {
  const orbit = {radius: 7000, eccentricity: 0, inclination: 0.3, node: 0.5, phase: 0.1};
  const period = 2 * Math.PI * Math.sqrt(orbit.radius ** 3 / Orbit.mu);
  const atZero = Orbit.position(orbit, 0);
  const later = Orbit.position(orbit, period);
  assert.ok(Math.hypot(...later.map((value, index) => value - atZero[index])) < 1e-8);
  assert.ok(Math.abs(Math.hypot(...later) - 7000) < 1e-8);
});

test("same-phase inclined example has closest approach at the shared plane crossing", () => {
  const pair = Orbit.synthetic(20, 9, 0);
  const result = Orbit.closest(...pair);
  assert.ok(Math.abs(result.seconds) < 1e-5);
  assert.ok(Math.abs(result.distance - Orbit.gap(...pair, 0)) < 1e-8);
  assert.ok(Orbit.gap(...pair, 60) > result.distance);
});

test("closest-approach refinement can find a shifted minimum between sampled times", () => {
  const pair = Orbit.synthetic(12, 13, 0.43);
  const result = Orbit.closest(...pair);
  assert.ok(Math.abs(result.seconds) < 1200);
  assert.ok(result.distance <= Orbit.gap(...pair, result.seconds - 1));
  assert.ok(result.distance <= Orbit.gap(...pair, result.seconds + 1));
});
