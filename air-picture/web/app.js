'use strict';

const node = (id) => document.getElementById(id);
const histories = new Map();
let frames = [], frameIndex = 78, selected = null, timer = null;
let feed = null, liveFrame = null;
const clock = (seconds) => String(Math.floor(seconds / 60)).padStart(2, '0') + ':' + String(seconds % 60).padStart(2, '0');
const safeTracks = (tracker, time, points) => tracker.step(time, points).filter((t) => t.confirmed)
  .map(({id, x, p, misses, weights}) => ({id, x, p, misses, weights}));
const displayId = (id) => 'T' + String(id).padStart(2, '0');
const view = new Globe(node('earth'), paint, choose);

function history(frame) {
  for (const track of frame.tracks) {
    let trail = histories.get(track.id);
    if (!trail) {
      trail = [];
      histories.set(track.id, trail);
    }
    trail.push({time: frame.time, x: track.x.slice(0, 3)});
  }
}

function loadReplay() {
  histories.clear();
  const tracker = new AirMath.Tracker();
  const baseline = new AirMath.Tracker('cv', AirBenchmark.chosenCvStraightNoise);
  frames = AirScene.sample(node('scenario').value, 2147).map((scan) => {
    const frame = {...scan, tracks: safeTracks(tracker, scan.time, scan.points),
      baseline: safeTracks(baseline, scan.time, scan.points)};
    history(frame);
    return frame;
  });
  selected = null;
  render();
}

function getFrame() {
  return feed ? liveFrame : frames[frameIndex];
}

function paint() {
  view.draw({frame: getFrame(), selected, histories, raw: node('raw').checked,
    uncertainty: node('uncertainty').checked, compare: !feed && node('compare').checked, truth: !feed && node('truth').checked});
}

function choose(id) {
  selected = id;
  render();
}

function matchedRmse(frame) {
  if (!frame.tracks.length) return '—';
  const cap = 5000 ** 2;
  const squared = frame.truth.map(({x}) => frame.tracks.map((t) =>
    (x[0] - t.x[0]) ** 2 + (x[1] - t.x[1]) ** 2 + (x[2] - t.x[2]) ** 2));
  const matches = AirMath.assign(squared.map((row) =>
    row.map((d) => Math.min(d, cap)).concat(frame.truth.map(() => cap))))
    .map((choice, row) => squared[row][choice]).filter((d) => d !== undefined && d < cap);
  return matches.length ? Math.round(Math.sqrt(matches.reduce((sum, d) => sum + d, 0) / matches.length)) + ' m' : '—';
}

function render() {
  const frame = getFrame();
  const tracks = frame?.tracks ?? [];
  let track = tracks.find((t) => t.id === selected);
  if (!track) {
    track = tracks.find((t) => t.misses > 0) ?? tracks[0];
    selected = track?.id ?? null;
  }
  const newRoster = tracks.map((t) => {
    const using = t.id === selected;
    return '<button class="track" data-id="' + t.id + '" aria-pressed="' + using + '"><span>' +
      displayId(t.id) + '</span><span class="quality' + (t.misses ? ' coast' : '') + '">' +
      (t.misses ? 'COASTING' : 'UPDATED') + '</span><span class="alt">' +
      Math.round(t.x[2] / .3048).toLocaleString('en-US') + ' ft</span></button>';
  }).join('') || '<p class="detail">Waiting for confirmed tracks.</p>';
  const roster = node('roster');
  if (roster.dataset.html !== newRoster) {
    const focused = roster.contains(document.activeElement) ? document.activeElement.dataset.id : null;
    const oldScroll = roster.scrollTop;
    roster.innerHTML = newRoster;
    roster.dataset.html = newRoster;
    roster.scrollTop = oldScroll;
    if (focused) roster.querySelector('[data-id="' + focused + '"]')?.focus({preventScroll: true});
  }
  node('roster-count').textContent = tracks.length ? tracks.length + ' ACTIVE' : '';
  node('track-id').textContent = track ? displayId(track.id) : '—';
  if (track) {
    const horizontal = Math.sqrt(track.p[0][0] + track.p[1][1]);
    const skySpeed = Math.hypot(track.x[3], track.x[4]) / .514444;
    const metrics = [['Groundspeed', Math.round(skySpeed) + ' kt'],
      ['Last return', track.misses.toFixed(0) + ' s ago'],
      ['Altitude', Math.round(track.x[2] / .3048).toLocaleString('en-US') + ' ft'],
      ['Horizontal σ', Math.round(horizontal) + ' m']];
    node('detail').innerHTML = '<div class="metrics">' + metrics.map(([name, value]) =>
      '<div><span>' + name + '</span><b>' + value + '</b></div>').join('') + '</div>' +
      track.weights.map((weight, i) => {
        const label = ['Straight', 'Left turn', 'Right turn'][i];
        const pct = Math.round(weight * 100);
        return '<div class="mode-row"><span>' + label + '</span><i><b style="width:' + pct +
          '%"></b></i><output>' + pct + '%</output></div>';
      }).join('');
  } else {
    node('detail').textContent = 'Select a confirmed track to inspect model weights.';
  }
  node('cv-key').hidden = !!feed || !node('compare').checked;
  node('confirmed').textContent = frame ? tracks.length : '—';
  node('coasting').textContent = frame ? tracks.filter((t) => t.misses).length : '—';
  node('returns').textContent = frame ? frame.points.length : '—';
  const comparing = !feed && node('compare').checked;
  node('error-label').textContent = feed ? 'Scan time (UTC)' :
    (comparing ? 'Match RMSE · IMM / CV' : 'Frame 3D RMSE · matched');
  node('error').textContent = feed ?
    (frame ? new Date(frame.time * 1000).toISOString().slice(11, 19) : '—') :
    (frame ? matchedRmse(frame) + (comparing ? ' / ' +
      matchedRmse({truth: frame.truth, tracks: frame.baseline}) : '') : '—');
  node('time').textContent = clock(frameIndex) + ' / ' + clock(AirScene.span);
  node('seek').value = frameIndex;
  paint();
}

function stop() {
  if (timer) clearInterval(timer);
  timer = null;
  node('play').textContent = 'Play';
}

node('play').addEventListener('click', () => {
  if (timer) {
    stop();
    return;
  }
  if (frameIndex === AirScene.span) frameIndex = 0;
  render();
  timer = setInterval(() => {
    frameIndex = Math.min(frameIndex + Number(node('speed').value), AirScene.span);
    render();
    if (frameIndex === AirScene.span) stop();
  }, 1000);
  node('play').textContent = 'Pause';
});
node('seek').addEventListener('input', () => {
  frameIndex = Number(node('seek').value);
  render();
});
node('scenario').addEventListener('change', () => {
  stop();
  frameIndex = ({coast: 62, dropout: 78, dense: 112})[node('scenario').value];
  loadReplay();
});
node('roster').addEventListener('click', (event) => {
  const button = event.target.closest('button[data-id]');
  if (button) choose(Number(button.dataset.id));
});
for (const id of ['sector', 'world']) {
  node(id).addEventListener('click', () => {
    node('sector').setAttribute('aria-pressed', id === 'sector');
    node('world').setAttribute('aria-pressed', id === 'world');
    view.reset(id);
    node('map-guide').textContent = id === 'world' ? 'Drag to rotate · select Bay Sector to zoom in' :
      'Drag to orbit · scroll to zoom';
    paint();
  });
}
for (const id of ['raw', 'uncertainty', 'truth']) node(id).addEventListener('change', paint);
node('compare').addEventListener('change', render);

function disconnect() {
  clearTimeout(feed.timeout);
  feed.abort.abort();
  feed = null;
  liveFrame = null;
  node('feed').textContent = 'Connect public feed';
  node('mode').textContent = 'SIMULATED REPLAY';
  node('playback').hidden = false;
  node('feed-status').hidden = true;
  node('scenario').disabled = false;
  node('truth').disabled = false;
  node('compare').disabled = false;
  node('subheading').textContent = 'One scan at a time, through noise and missing returns.';
  loadReplay();
}

async function refresh(connection) {
  if (feed !== connection) return;
  if (Date.now() - connection.start > 8 * 60 * 1000) {
    disconnect();
    node('feed-status').hidden = false;
    node('feed-status').textContent = 'Feed session ended after eight minutes. Connect again to restart.';
    return;
  }
  try {
    const response = await fetch('/api/aircraft', {signal: connection.abort.signal, cache: 'no-store'});
    const data = await response.json();
    if (feed !== connection) return;
    if (!response.ok) throw new Error(data.error || 'The public feed could not be reached.');
    for (const scan of data.scans) {
      if (scan.time <= (liveFrame?.time ?? 0)) continue;
      const points = scan.aircraft.map(({key, lon, lat, altitude}) =>
        ({key, position: AirScene.local(lon, lat, altitude)}));
      const actual = safeTracks(connection.tracker, scan.time, points);
      liveFrame = {time: scan.time, points, tracks: actual, truth: []};
      history(liveFrame);
      for (const [key, trail] of histories) {
        const fresh = trail.filter((sample) => sample.time > scan.time - 90);
        if (fresh.length) histories.set(key, fresh);
        else histories.delete(key);
      }
    }
    node('feed-status').textContent = liveFrame ?
      'OpenSky · delayed by at least 120 seconds · sampled every 15 seconds' :
      'Collecting scans. The first public tracks will appear after the two-minute buffer and three confirming scans.';
    render();
  } catch (error) {
    if (feed !== connection) return;
    node('feed-status').textContent = error.message || 'The feed is unavailable. Replay remains available.';
  }
  if (feed === connection) connection.timeout = setTimeout(() => refresh(connection), 15000);
}

node('feed').addEventListener('click', () => {
  if (feed) {
    disconnect();
    return;
  }
  node('feed-status').hidden = false;
  if (location.protocol === 'file:') {
    node('feed-status').textContent = 'To connect to OpenSky, run node serve.cjs and open the local address it prints.';
    return;
  }
  stop();
  histories.clear();
  selected = null;
  feed = {abort: new AbortController(), tracker: new AirMath.Tracker(), start: Date.now(), timeout: null};
  node('feed').textContent = 'Return to replay';
  node('mode').textContent = 'OPENSKY · DELAYED';
  node('playback').hidden = true;
  node('scenario').disabled = true;
  node('truth').disabled = true;
  node('compare').disabled = true;
  node('subheading').textContent = 'Anonymized commercial traffic from the OpenSky Network.';
  node('feed-status').textContent = 'Connecting to OpenSky…';
  render();
  refresh(feed);
});
const benchmark = AirBenchmark.scenarios;
node('benchmark-content').innerHTML = '<p>Matched tracks use 3D distance. Unmatched aircraft are charged 5 km. Lower is better.</p>' +
  '<table><thead><tr><th>Scenario</th><th>Tuned CV RMSE</th><th>IMM RMSE</th><th>Aircraft-scans</th></tr></thead><tbody>' +
  Object.entries(benchmark).map(([key, value]) => '<tr><th scope="row">' + AirScene.scenarios[key].name +
    '</th><td>' + value.cv.cappedRmseM + ' m</td><td>' + value.imm.cappedRmseM + ' m</td><td>' +
    value.cv.truthScans.toLocaleString('en-US') + '</td></tr>').join('') +
  '</tbody></table><p>Both trackers saw the same anonymous returns across 48 synthetic runs. The CV process noise was tuned on separate development seeds.</p>';
loadReplay();
