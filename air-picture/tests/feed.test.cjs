const {test} = require('node:test');
const assert = require('node:assert/strict');
const {get} = require('node:http');
const server = require('../serve.cjs');

function request(port, path, headers) {
  return new Promise((resolve, reject) => {
    get({hostname: '127.0.0.1', port, path, headers}, (res) => {
      let body = '';
      res.setEncoding('utf8');
      res.on('data', (chunk) => { body += chunk; });
      res.on('end', () => resolve({status: res.statusCode, body}));
    }).on('error', reject);
  });
}

test('public adapter holds fresh scans for two minutes and emits only delayed anonymous airliner records',
  async (context) => {
    let now = 1800000000;
    let upstreamCalls = 0;
    const observed = (id, call, overrides = {}) => {
      const row = [id, call, 'United States', now, now, -122.2, 37.7, 1800, false,
        150, 52, 0, null, 1900];
      for (const [key, value] of Object.entries(overrides)) row[Number(key)] = value;
      return row;
    };
    context.mock.method(Date, 'now', () => now * 1000);
    context.mock.method(globalThis, 'fetch', async () => {
      upstreamCalls++;
      return Response.json({time: now, states: [
        observed('123fed', 'UAL123'),
        observed('123aaa', 'OTHER'),
        observed('123bbb', 'UAL234', {8: true}),
        observed('123ccc', 'UAL345', {3: now - 40}),
        observed('123ddd', 'UAL456', {5: -110}),
      ]});
    });
    await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve));
    context.after(() => new Promise((resolve) => server.close(resolve)));
    const port = server.address().port;
    assert.equal((await request(port, '/api/aircraft', {'sec-fetch-site': 'cross-site'})).status, 403);
    const getScans = async () => JSON.parse((await request(port, '/api/aircraft')).body).scans;
    assert.deepEqual(await getScans(), []);
    assert.deepEqual(await getScans(), []);
    assert.equal(upstreamCalls, 1);
    now += 119;
    assert.deepEqual(await getScans(), []);
    now++;
    const [first] = await getScans();
    assert.equal(now - first.time, 120);
    assert.equal(first.aircraft.length, 1);
    assert.deepEqual(Object.keys(first.aircraft[0]).sort(), ['altitude', 'key', 'lat', 'lon']);
    assert.match(first.aircraft[0].key, /^[0-9a-f-]{36}$/);
    assert.notEqual(first.aircraft[0].key, '123fed');
    now += 119;
    const scans = await getScans();
    assert.equal(scans.length, 2);
    assert.equal(scans[1].aircraft[0].key, first.aircraft[0].key);
  });
