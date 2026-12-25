"use strict";

(() => {
  const mu = 398600.4418;
  const earthRadius = 6378.137;
  const tau = 2 * Math.PI;
  const radians = degrees => degrees * Math.PI / 180;
  const wrap = angle => ((angle + Math.PI) % tau + tau) % tau - Math.PI;

  function eccentricAnomaly(mean, eccentricity) {
    const anomaly = wrap(mean);
    let estimate = anomaly;
    for (let index = 0; index < 12; index++) {
      const residual = estimate - eccentricity * Math.sin(estimate) - anomaly;
      estimate -= residual / (1 - eccentricity * Math.cos(estimate));
    }
    return estimate;
  }

  function position(orbit, seconds) {
    const a = orbit.radius;
    const e = orbit.eccentricity;
    const motion = Math.sqrt(mu / a ** 3);
    const anomaly = eccentricAnomaly(orbit.phase + motion * seconds, e);
    const inPlane = [a * (Math.cos(anomaly) - e), a * Math.sqrt(1 - e * e) * Math.sin(anomaly)];
    const inclination = orbit.inclination;
    const node = orbit.node;
    const x = inPlane[0];
    const y = inPlane[1] * Math.cos(inclination);
    const z = inPlane[1] * Math.sin(inclination);
    return [Math.cos(node) * x - Math.sin(node) * y, Math.sin(node) * x + Math.cos(node) * y, z];
  }

  function gap(first, second, seconds) {
    const a = position(first, seconds);
    const b = position(second, seconds);
    return Math.hypot(...a.map((value, index) => value - b[index]));
  }

  function closest(first, second, duration = 1200) {
    const step = 15;
    let bestTime = -duration;
    let best = gap(first, second, bestTime);
    for (let time = -duration + step; time <= duration; time += step) {
      const current = gap(first, second, time);
      if (current < best) {
        best = current;
        bestTime = time;
      }
    }
    let low = Math.max(-duration, bestTime - step);
    let high = Math.min(duration, bestTime + step);
    for (let round = 0; round < 24; round++) {
      const left = low + (high - low) / 3;
      const right = high - (high - low) / 3;
      if (gap(first, second, left) > gap(first, second, right)) low = left;
      else high = right;
    }
    const seconds = (low + high) / 2;
    const distance = gap(first, second, seconds);
    return distance < best ? {seconds, distance} : {seconds: bestTime, distance: best};
  }

  function synthetic(offsetKm, relativeInclination, phaseDegrees) {
    const a = {radius: 6992, eccentricity: 0.012, inclination: radians(18), node: radians(24), phase: 0};
    return [a, {
      radius: a.radius + offsetKm, eccentricity: 0.012,
      inclination: a.inclination + radians(relativeInclination),
      node: a.node, phase: radians(phaseDegrees),
    }];
  }

  const Orbit = {mu, earthRadius, eccentricAnomaly, position, gap, closest, synthetic};
  if (typeof module !== "undefined" && module.exports) module.exports = Orbit;
  else window.Orbit = Orbit;
})();
