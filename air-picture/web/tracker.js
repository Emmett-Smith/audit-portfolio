(function (exports) {
  'use strict';
  const modes = [0, 3 * Math.PI / 180, -3 * Math.PI / 180];
  const transition = [
    [.970, .015, .015], [.035, .960, .005], [.035, .005, .960],
  ];
  const gate = 16.27;
  const noise = [90 ** 2, 90 ** 2, 55 ** 2];

  const matrix = (rows, cols, entry) => Array.from({length: rows}, (_, i) =>
    Array.from({length: cols}, (_, j) => entry(i, j)));
  const transpose = (a) => matrix(a[0].length, a.length, (i, j) => a[j][i]);
  const product = (a, b) => matrix(a.length, b[0].length, (i, j) =>
    a[i].reduce((sum, value, k) => sum + value * b[k][j], 0));

  function motion(rate, dt) {
    const angle = rate * dt;
    const cosine = Math.cos(angle);
    const sine = Math.sin(angle);
    const along = rate === 0 ? dt : sine / rate;
    const across = rate === 0 ? 0 : (1 - cosine) / rate;
    return [
      [1, 0, 0, along, -across, 0], [0, 1, 0, across, along, 0],
      [0, 0, 1, 0, 0, dt], [0, 0, 0, cosine, -sine, 0],
      [0, 0, 0, sine, cosine, 0], [0, 0, 0, 0, 0, 1],
    ];
  }

  function move(x, rate, dt) {
    return motion(rate, dt).map((row) => row.reduce((s, v, j) => s + v * x[j], 0));
  }

  function mix(components, weights) {
    const x = components[0].x.map((_, i) =>
      components.reduce((sum, part, j) => sum + weights[j] * part.x[i], 0));
    const p = matrix(6, 6, (i, j) => components.reduce((sum, part, k) =>
      sum + weights[k] * (part.p[i][j] + (part.x[i] - x[i]) * (part.x[j] - x[j])), 0));
    return {x, p};
  }

  function predict(component, rate, dt, straightNoise) {
    const f = motion(rate, dt);
    const propagated = product(product(f, component.p), transpose(f));
    const horizontal = rate === 0 ? straightNoise ** 2 : 5 ** 2;
    const p = matrix(6, 6, (i, j) => {
      if (i % 3 !== j % 3) return propagated[i][j];
      const intensity = i % 3 === 2 ? 2.5 ** 2 : horizontal;
      const power = 3 - Number(i >= 3) - Number(j >= 3);
      return propagated[i][j] + intensity * dt ** power / (i < 3 && j < 3 ? 3 : power);
    });
    return {x: move(component.x, rate, dt), p};
  }

  // Cholesky solves the 3-D innovation system without forming a matrix inverse.
  function innovation(component) {
    const lower = matrix(3, 3, () => 0);
    for (let i = 0; i < 3; i++) {
      for (let j = 0; j <= i; j++) {
        let numerator = component.p[i][j] + (i === j ? noise[i] : 0);
        for (let k = 0; k < j; k++) numerator -= lower[i][k] * lower[j][k];
        lower[i][j] = i === j ? Math.sqrt(numerator) : numerator / lower[j][j];
      }
    }
    const solve = (value) => {
      const y = [];
      for (let i = 0; i < 3; i++) {
        y[i] = (value[i] - y.reduce((sum, v, j) => sum + v * lower[i][j], 0)) / lower[i][i];
      }
      const x = [0, 0, 0];
      for (let i = 2; i >= 0; i--) {
        let numerator = y[i];
        for (let j = i + 1; j < 3; j++) numerator -= lower[j][i] * x[j];
        x[i] = numerator / lower[i][i];
      }
      return x;
    };
    return {solve, logDet: 2 * lower.reduce((s, row, i) => s + Math.log(row[i]), 0)};
  }

  function distance(component, measurement, system) {
    const error = measurement.map((value, i) => value - component.x[i]);
    const solved = system.solve(error);
    return solved.reduce((sum, v, i) => sum + v * error[i], 0);
  }

  function update(component, measurement) {
    const system = innovation(component);
    const gain = component.p.map((row) => system.solve(row.slice(0, 3)));
    const error = measurement.map((value, i) => value - component.x[i]);
    const x = component.x.map((value, i) =>
      value + error.reduce((sum, v, j) => sum + gain[i][j] * v, 0));
    const residual = matrix(6, 6, (i, j) => Number(i === j) - (j < 3 ? gain[i][j] : 0));
    const joseph = product(product(residual, component.p), transpose(residual));
    const p = matrix(6, 6, (i, j) => (joseph[i][j] + joseph[j][i]) / 2 +
      noise.reduce((sum, v, k) => sum + gain[i][k] * v * gain[j][k], 0));
    const logLikelihood = -.5 * (distance(component, measurement, system) + system.logDet);
    return {x, p, logLikelihood};
  }

  // Rectangular Hungarian minimization. Each row can instead take one of the dummy columns.
  function assign(cost) {
    if (cost.length === 0) return [];
    const n = cost.length, m = cost[0].length;
    const u = new Float64Array(n + 1), v = new Float64Array(m + 1);
    const owner = new Int32Array(m + 1), from = new Int32Array(m + 1);
    for (let i = 1; i <= n; i++) {
      owner[0] = i;
      let column = 0;
      const best = new Float64Array(m + 1).fill(Infinity);
      const used = new Uint8Array(m + 1);
      do {
        used[column] = 1;
        const row = owner[column];
        let delta = Infinity, next = 0;
        for (let j = 1; j <= m; j++) {
          if (used[j]) continue;
          const reduced = cost[row - 1][j - 1] - u[row] - v[j];
          if (reduced < best[j]) {
            best[j] = reduced;
            from[j] = column;
          }
          if (best[j] < delta) {
            delta = best[j];
            next = j;
          }
        }
        for (let j = 0; j <= m; j++) {
          if (used[j]) {
            u[owner[j]] += delta;
            v[j] -= delta;
          } else best[j] -= delta;
        }
        column = next;
      } while (owner[column]);
      do {
        const previous = from[column];
        owner[column] = owner[previous];
        column = previous;
      } while (column);
    }
    const columns = Array(n).fill(-1);
    for (let j = 1; j <= m; j++) {
      if (owner[j]) columns[owner[j] - 1] = j - 1;
    }
    return columns;
  }

  class Tracker {
    constructor(kind = 'imm', straightNoise = 3.5) {
      this.kind = kind;
      this.straightNoise = straightNoise;
      this.rates = kind === 'imm' ? modes : [0];
      this.tracks = [];
      this.nextId = 1;
      this.time = null;
    }

    step(time, points) {
      const dt = this.time === null ? 1 : time - this.time;
      if (!Number.isFinite(time) || dt <= 0) throw new RangeError('Scan times must increase');
      this.time = time;
      for (const track of this.tracks) {
        const markov = this.kind === 'imm' ? transition : [[1]];
        // The transition matrix represents one second. Compose it for longer scans.
        let joint = markov.map((row) => row.slice());
        for (let elapsed = 1; elapsed < Math.min(60, Math.round(dt)); elapsed++) {
          joint = product(joint, markov);
        }
        const prior = this.rates.map((_, j) => track.weights.reduce((s, w, i) => s + w * joint[i][j], 0));
        track.components = this.rates.map((rate, j) => predict(
          mix(track.components, track.weights.map((w, i) => w * joint[i][j] / prior[j])),
          rate, dt, this.straightNoise));
        track.weights = prior;
        Object.assign(track, mix(track.components, track.weights));
      }

      const costs = this.tracks.map((track) => {
        const system = innovation(track);
        return points.map((point) => {
          // Identifiers are optional. For identified input, the filter still gates jumps.
          if (track.key !== point.key) return 1e6;
          const d = distance(track, point.position, system);
          return d <= gate ? d : 1e6;
        }).concat(this.tracks.map(() => gate + 1));
      });
      const used = new Set();
      assign(costs).forEach((j, i) => {
        const track = this.tracks[i];
        if (j >= points.length || costs[i][j] > gate) {
          track.misses += dt;
          if (!track.confirmed) track.hits = 0;
          return;
        }
        used.add(j);
        const point = points[j];
        track.components = track.components.map((part) => update(part, point.position));
        const logs = track.components.map((part, m) => part.logLikelihood + Math.log(track.weights[m]));
        const max = Math.max(...logs);
        const weights = logs.map((value) => Math.exp(value - max));
        const total = weights.reduce((a, b) => a + b, 0);
        track.weights = weights.map((value) => value / total);
        track.hits++;
        track.misses = 0;
        track.confirmed ||= track.hits >= 3;
        Object.assign(track, mix(track.components, track.weights));
      });
      this.tracks = this.tracks.filter((track) => track.misses <= (track.confirmed ? 30 : 10));

      const keys = new Set(this.tracks.map((track) => track.key));
      points.forEach((point, i) => {
        if (used.has(i) || (point.key !== undefined && keys.has(point.key))) return;
        const x = [...point.position, 0, 0, 0];
        const variance = [...noise, 250 ** 2, 250 ** 2, 70 ** 2];
        const p = matrix(6, 6, (row, col) => row === col ? variance[row] : 0);
        const weights = this.kind === 'imm' ? [.90, .05, .05] : [1];
        const components = this.rates.map(() => ({x, p}));
        this.tracks.push({id: this.nextId++, key: point.key, x, p, weights, components,
          hits: 1, misses: 0, confirmed: false});
        keys.add(point.key);
      });
      return this.tracks;
    }
  }

  Object.assign(exports, {Tracker, move, assign});
})(typeof module === 'object' ? module.exports : (globalThis.AirMath = {}));
