'use strict';

const {createServer} = require('node:http');
const {readFile} = require('node:fs/promises');
const {join} = require('node:path');
const {randomUUID} = require('node:crypto');

const source = 'https://opensky-network.org/api/states/all?lamin=37.17&lamax=38.07&lomin=-122.95&lomax=-121.81';
const carriers = /^(AAL|ACA|ASA|DAL|FFT|HAL|JBU|JZA|QXE|SCX|SKW|SWA|UAL|VOI|VRD|WJA)\d{1,5}$/;
const extensions = new Map([['css', 'text/css'], ['js', 'text/javascript'], ['html', 'text/html']]);
const files = new Set(['index.html', 'style.css', 'app.js', 'tracker.js', 'scenario.js', 'globe.js', 'land.js', 'sector.js', 'benchmark-data.js']);
const delay = 120;
const snapshots = [];
const aliases = new Map();
let pending = null;
let lastAttempt = 0;
let cooldown = 15000;
let lastSourceTime = 0;
let error = '';

function normalize(data, now) {
  if (!Number.isSafeInteger(data.time) || data.time > now + 3 || data.time < now - 35 ||
      data.time <= lastSourceTime) return;
  lastSourceTime = data.time;
  const aircraft = [];
  const seen = new Set();
  for (const row of data.states ?? []) {
    const [icao, callsign, , positionTime, , lon, lat, baro, onGround] = row;
    const altitude = row[13] ?? baro;
    if (typeof icao !== 'string' || !carriers.test(String(callsign).trim()) || onGround ||
        ![lon, lat, altitude, positionTime].every(Number.isFinite) ||
        lon < -122.95 || lon > -121.81 || lat < 37.17 || lat > 38.07 ||
        altitude < 300 || altitude > 13000 || Math.abs(data.time - positionTime) > 12 || seen.has(icao)) continue;
    seen.add(icao);
    const key = aliases.get(icao)?.key ?? randomUUID();
    aliases.set(icao, {key, seen: now});
    aircraft.push({key, lon, lat, altitude});
  }
  for (const [key, alias] of aliases) if (alias.seen < now - 300) aliases.delete(key);
  snapshots.push({time: data.time, aircraft});
}

async function refresh() {
  if (pending) return pending;
  if (Date.now() - lastAttempt < cooldown) return;
  lastAttempt = Date.now();
  pending = (async () => {
    try {
      const response = await fetch(source, {signal: AbortSignal.timeout(6500), redirect: 'error'});
      if (!response.ok) {
        cooldown = response.status === 429 ? 120000 : 30000;
        error = 'OpenSky returned HTTP ' + response.status + '. Waiting before retrying.';
        return;
      }
      normalize(await response.json(), Math.floor(Date.now() / 1000));
      cooldown = 15000;
      error = lastSourceTime > Math.floor(Date.now() / 1000) - 35 ? '' : 'OpenSky has not returned a fresh state vector.';
    } catch {
      cooldown = 30000;
      error = 'OpenSky is unreachable. Waiting before retrying.';
    } finally {
      pending = null;
    }
  })();
  return pending;
}

const server = createServer(async (req, res) => {
  const port = server.address().port;
  if (req.method !== 'GET' || !['127.0.0.1:' + port, 'localhost:' + port].includes(req.headers.host) ||
      req.headers['sec-fetch-site'] === 'cross-site') {
    res.writeHead(403).end();
    return;
  }
  const url = new URL(req.url, 'http://127.0.0.1');
  if (url.pathname === '/api/aircraft') {
    await refresh();
    const now = Math.floor(Date.now() / 1000);
    while (snapshots[0]?.time < now - 240) snapshots.shift();
    res.writeHead(error ? 503 : 200, {'content-type': 'application/json', 'cache-control': 'no-store'});
    res.end(JSON.stringify(error ? {error} : {scans: snapshots.filter((scan) => scan.time <= now - delay)}));
    return;
  }
  const name = url.pathname === '/' ? 'index.html' : url.pathname.slice(1);
  if (!files.has(name)) {
    res.writeHead(404).end();
    return;
  }
  try {
    const body = await readFile(join(__dirname, 'web', name));
    res.writeHead(200, {'content-type': extensions.get(name.split('.').at(-1)) + '; charset=utf-8',
      'x-content-type-options': 'nosniff', 'cache-control': 'no-cache'});
    res.end(body);
  } catch {
    res.writeHead(500).end();
  }
});

if (require.main === module) {
  server.listen(Number(process.argv[2] || 4178), '127.0.0.1', () => {
    console.log('Air Picture is running at http://127.0.0.1:' + server.address().port);
  });
}
module.exports = server;
