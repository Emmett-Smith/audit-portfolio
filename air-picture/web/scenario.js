(function (exports) {
  'use strict';
  const {move} = typeof module === 'object' ? require('./tracker') : globalThis.AirMath;
  const origin = {lat: 37.62, lon: -122.38};
  const meters = 6371000 * Math.PI / 180;
  const span = 180;
  const scenarios = {
    coast: {name: 'Coastal crossing', loss: .07, clutter: .35, blackout: null},
    dropout: {name: 'Receiver blackout', loss: .10, clutter: .45, blackout: [66, 86]},
    dense: {name: 'Dense approach', loss: .08, clutter: 1.1, blackout: [105, 116]},
  };
  function earth(e, n) {
    return [origin.lon + e / (meters * Math.cos(origin.lat * Math.PI / 180)), origin.lat + n / meters];
  }
  function local(lon, lat, altitude) {
    return [(lon - origin.lon) * meters * Math.cos(origin.lat * Math.PI / 180),
      (lat - origin.lat) * meters, altitude];
  }
  function generator(seed) {
    let value = seed >>> 0 || 1;
    return () => {
      value ^= value << 13;
      value ^= value >>> 17;
      value ^= value << 5;
      return (value >>> 0) / 4294967296;
    };
  }
  function sample(name, seed) {
    const scenario = scenarios[name];
    const random = generator(seed);
    const gaussian = () => Math.sqrt(-2 * Math.log(Math.max(1e-10, random()))) *
      Math.cos(2 * Math.PI * random());
    const routes = [
      [-19000, -9000, 5100, 209, 81, -4, 50, 39, 2.8],
      [18500, -12000, 6500, -190, 122, 17, 65, 46, -3.2],
      [-4000, 26000, 3400, 38, -222, 0, 69, 33, 2.5],
      [-18000, 17500, 7800, 235, -120, -10, 89, 37, -3.4],
      [-9000, -28500, 2300, 122, 228, 19, 89, 43, 2.7],
      [18500, 22000, 6900, -195, -107, -18, 72, 27, -2.6],
      [-24000, 1600, 5100, 235, -15, 0, 106, 26, 3.0],
      [22500, -2550, 5150, -240, 18, .5, 106, 31, -3.1],
      [6200, -25800, 4600, 1, 224, 13, 90, 31, -2.5],
      [12700, 25500, 6100, -57, -231, -13, 76, 31, 2.6],
    ].slice(0, name === 'dense' ? 10 : 7);
    const aircraft = routes.map((route, id) => ({
      id,
      x: route.slice(0, 6).map((v, i) => v + gaussian() * [900, 900, 125, 9, 9, 2][i]),
      start: route[6] + Math.round(gaussian() * 6),
      end: route[6] + route[7] + Math.round(gaussian() * 4),
      rate: (route[8] + gaussian() * .48) * Math.PI / 180,
    }));
    return Array.from({length: span + 1}, (_, time) => {
      const blackout = Boolean(scenario.blackout && time >= scenario.blackout[0] && time <= scenario.blackout[1]);
      const points = [];
      for (const flight of aircraft) {
        if (time > 0) {
          const rate = time >= flight.start && time < flight.end ? flight.rate : 0;
          flight.x = move(flight.x, rate, 1);
        }
        // The measurement array carries no simulated aircraft identifiers.
        if ((blackout && flight.id % 3 !== 0) || random() < scenario.loss) continue;
        points.push({position: flight.x.slice(0, 3).map((value, i) => value + gaussian() * [90, 90, 55][i])});
      }
      const ghosts = Math.floor(scenario.clutter) + Number(random() < scenario.clutter % 1);
      for (let i = 0; i < ghosts; i++) {
        points.push({position: [(random() - .5) * 58000, (random() - .5) * 58000, 1000 + 6500 * random()]});
      }
      for (let i = points.length - 1; i > 0; i--) {
        const j = Math.floor(random() * (i + 1));
        [points[i], points[j]] = [points[j], points[i]];
      }
      const truth = aircraft.map(({id, x}) => ({id, x: x.slice()}));
      return {time, truth, points, blackout};
    });
  }
  Object.assign(exports, {sample, scenarios, origin, earth, local, span});
})(typeof module === 'object' ? module.exports : (globalThis.AirScene = {}));
