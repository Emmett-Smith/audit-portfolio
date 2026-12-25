'use strict';

class Globe {
  constructor(canvas, repaint, choose) {
    this.canvas = canvas;
    this.context = canvas.getContext('2d');
    this.repaint = repaint;
    this.choose = choose;
    this.reset('sector');
    const drag = (event) => {
      if (!this.pointer) return;
      const {clientX: x, clientY: y} = event;
      if (Math.hypot(x - this.pointer.x, y - this.pointer.y) <= 3 && !this.pointer.active) return;
      this.pointer.active = true;
      const dx = x - this.pointer.lastX, dy = y - this.pointer.lastY;
      if (this.view === 'world') {
        this.lon -= dx * .4;
        this.lat = Math.max(-80, Math.min(80, this.lat + dy * .3));
      } else {
        this.bearing += dx * .006;
        this.elevation = Math.max(.23, Math.min(1.45, this.elevation + dy * .006));
      }
      Object.assign(this.pointer, {lastX: x, lastY: y});
      this.repaint();
    };
    canvas.addEventListener('pointerdown', (event) => {
      const {clientX: x, clientY: y} = event;
      this.pointer = {x, y, lastX: x, lastY: y, active: false};
      canvas.setPointerCapture(event.pointerId);
    });
    canvas.addEventListener('pointermove', drag);
    canvas.addEventListener('pointerup', (event) => {
      if (this.pointer && !this.pointer.active) {
        const box = canvas.getBoundingClientRect();
        const x = event.clientX - box.left, y = event.clientY - box.top;
        const nearby = this.targets
          .map((target) => ({id: target.id, d: Math.hypot(target.p[0] - x, target.p[1] - y)}))
          .filter((target) => target.d < 17).sort((a, b) => a.d - b.d);
        if (nearby.length) this.choose(nearby[0].id);
        if (this.view === 'world' && this.bay && Math.hypot(this.bay[0] - x, this.bay[1] - y) < 19) {
          document.getElementById('sector').click();
        }
      }
      this.pointer = null;
    });
    canvas.addEventListener('pointercancel', () => { this.pointer = null; });
    canvas.addEventListener('wheel', (event) => {
      event.preventDefault();
      this.zoom = Math.max(.60, Math.min(2.9, this.zoom * Math.exp(-event.deltaY * .0015)));
      this.repaint();
    }, {passive: false});
    new ResizeObserver(repaint).observe(canvas);
  }

  reset(view) {
    this.view = view;
    this.lon = -127;
    this.lat = 31;
    this.bearing = -.28;
    this.elevation = .60;
    this.zoom = 1;
  }

  project(e, n, u = 0) {
    const s = this.scale, x = this.centerX, y = this.centerY;
    if (this.view === 'world') return this.sphere(...AirScene.earth(e, n), u);
    const c = Math.cos(this.bearing), sin = Math.sin(this.bearing);
    const sideways = e * c - n * sin;
    const depth = n * c + e * sin;
    return [x + s * sideways, y - s * (depth * Math.sin(this.elevation) + u * 2.4 * Math.cos(this.elevation)), 1];
  }

  sphere(lon, lat, u = 0) {
    const radians = Math.PI / 180;
    const phi = lat * radians, delta = (lon - this.lon) * radians;
    const tilt = this.lat * radians;
    const front = Math.sin(tilt) * Math.sin(phi) + Math.cos(tilt) * Math.cos(phi) * Math.cos(delta);
    const radius = this.radius * (1 + u * 2.4 / 6371000);
    return [this.centerX + radius * Math.cos(phi) * Math.sin(delta),
      this.centerY - radius * (Math.cos(tilt) * Math.sin(phi) - Math.sin(tilt) * Math.cos(phi) * Math.cos(delta)),
      front];
  }

  line(points, stroke, width = 1) {
    const ctx = this.context;
    ctx.beginPath();
    let start = true;
    for (const [x, y, depth] of points) {
      if (depth <= 0) {
        start = true;
      } else if (start) {
        ctx.moveTo(x, y);
        start = false;
      } else {
        ctx.lineTo(x, y);
      }
    }
    ctx.strokeStyle = stroke;
    ctx.lineWidth = width;
    ctx.stroke();
  }

  label(text, x, y, color = '#bac8e3') {
    const ctx = this.context;
    ctx.fillStyle = color;
    ctx.font = '10px "SF Mono", Consolas, monospace';
    ctx.fillText(text, x, y);
  }

  drawWorld(frame) {
    const ctx = this.context, x = this.centerX, y = this.centerY, r = this.radius;
    const ocean = ctx.createRadialGradient(x - r * .24, y - r * .26, 0, x, y, r);
    ocean.addColorStop(0, '#20396b');
    ocean.addColorStop(.75, '#101f43');
    ocean.addColorStop(1, '#26376b');
    ctx.beginPath();
    ctx.arc(x, y, r, 0, Math.PI * 2);
    ctx.fillStyle = ocean;
    ctx.fill();
    ctx.strokeStyle = '#758de0';
    ctx.stroke();
    for (let lat = -75; lat <= 75; lat += 15) {
      this.line(Array.from({length: 181}, (_, i) => this.sphere(i * 2 - 180, lat)), '#677bb13d');
    }
    for (let lon = -180; lon < 180; lon += 15) {
      this.line(Array.from({length: 91}, (_, i) => this.sphere(lon, i * 2 - 90)), '#677bb13d');
    }
    for (const polygon of AirLand) {
      for (const ring of polygon) this.line(ring.map(([a, b]) => this.sphere(a, b)), '#819ad7', .75);
    }
    const pin = this.project(0, 0);
    this.bay = pin[2] > 0 ? pin : null;
    if (this.bay) {
      ctx.beginPath();
      ctx.arc(pin[0], pin[1], 7, 0, Math.PI * 2);
      ctx.strokeStyle = '#61edda';
      ctx.stroke();
      this.label('BAY SECTOR', pin[0] + 12, pin[1] + 1, '#bdfbed');
      if (frame) this.label(frame.tracks.length + ' CONFIRMED', pin[0] + 12, pin[1] + 15, '#9fb8d9');
    }
  }

  drawSector() {
    const ctx = this.context;
    const point = ([lon, lat]) => this.project(...AirScene.local(lon, lat, 0));
    for (let i = -80; i <= 80; i += 8) {
      const d = i * 1000;
      const color = i % 16 === 0 ? '#5f76b542' : '#5f76b522';
      this.line([this.project(d, -80000), this.project(d, 80000)], color);
      this.line([this.project(-80000, d), this.project(80000, d)], color);
    }
    for (const coast of AirCoast) this.line(coast.map(point), '#647ba9', 1.3);
    for (const range of [10, 20, 30]) {
      const r = range * 1000;
      this.line(Array.from({length: 81}, (_, i) => {
        const theta = i * Math.PI / 40;
        return this.project(r * Math.sin(theta), r * Math.cos(theta));
      }), '#7189d276');
      const p = this.project(r * .985, r * .174);
      this.label(range + ' km', p[0] + 4, p[1] - 2, '#8da2cb');
    }
    for (const [name, lon, lat] of [['SFO', -122.375, 37.619], ['OAK', -122.221, 37.721], ['SJC', -121.929, 37.363]]) {
      const p = point([lon, lat]);
      ctx.fillStyle = '#aaa9e4';
      ctx.fillRect(p[0] - 2, p[1] - 2, 4, 4);
      this.label(name, p[0] + 6, p[1] + 3);
    }
  }

  ellipse(track, color) {
    const [a, b, c] = [track.p[0][0], track.p[0][1], track.p[1][1]];
    const split = Math.hypot(a - c, 2 * b);
    const major = Math.sqrt(5.991 * (a + c + split) / 2);
    const minor = Math.sqrt(5.991 * Math.max(0, (a + c - split) / 2));
    const angle = .5 * Math.atan2(2 * b, a - c);
    const [e, n, u] = track.x;
    const points = Array.from({length: 41}, (_, i) => {
      const t = i * Math.PI / 20;
      const a = major * Math.cos(t), b = minor * Math.sin(t);
      return this.project(e + Math.cos(angle) * a - Math.sin(angle) * b,
        n + Math.sin(angle) * a + Math.cos(angle) * b, u);
    });
    this.line(points, color + 'a0', 1);
  }

  draw({frame, selected, raw, truth, uncertainty, compare, histories}) {
    const ctx = this.context, canvas = this.canvas;
    const w = canvas.clientWidth, h = canvas.clientHeight;
    if (!w || !h) return;
    const dpr = Math.min(devicePixelRatio || 1, 2);
    if (canvas.width !== Math.round(w * dpr) || canvas.height !== Math.round(h * dpr)) {
      canvas.width = Math.round(w * dpr);
      canvas.height = Math.round(h * dpr);
    }
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    this.centerX = w * (w < 470 ? .54 : .57);
    this.centerY = h * (this.view === 'world' ? .53 : .62);
    this.scale = Math.min(w / 79000, h / 49000) * this.zoom;
    this.radius = Math.min(w * .43, h * .41) * this.zoom;
    this.targets = [];
    const sky = ctx.createRadialGradient(w * .60, h * .51, w * .03, w * .59, h * .51, w * .65);
    sky.addColorStop(0, '#182b50');
    sky.addColorStop(1, '#080c1a');
    ctx.fillStyle = sky;
    ctx.fillRect(0, 0, w, h);
    if (this.view === 'world') {
      this.drawWorld(frame);
      return;
    }
    this.drawSector();
    if (!frame) return;

    if (raw) {
      ctx.fillStyle = '#a7b8e0';
      for (const point of frame.points) {
        const p = this.project(...point.position);
        ctx.fillRect(p[0] - 1.5, p[1] - 1.5, 3, 3);
      }
    }
    if (truth) {
      for (const flight of frame.truth) {
        const p = this.project(...flight.x.slice(0, 3));
        ctx.strokeStyle = '#eda5ff';
        ctx.strokeRect(p[0] - 3, p[1] - 3, 6, 6);
      }
    }
    if (compare) {
      for (const track of frame.baseline) {
        const p = this.project(...track.x.slice(0, 3));
        ctx.beginPath();
        ctx.arc(p[0], p[1], 5, 0, Math.PI * 2);
        ctx.strokeStyle = '#c1aeff';
        ctx.stroke();
      }
    }
    const ordered = frame.tracks.slice().sort((a, b) => Number(a.id === selected) - Number(b.id === selected));
    for (const track of ordered) {
      const [e, n, u, ve, vn] = track.x;
      const ground = this.project(e, n);
      const p = this.project(e, n, u);
      const picked = track.id === selected;
      const color = track.misses ? '#ffc483' : '#61edda';
      const trail = (histories.get(track.id) || []).filter((sample) => sample.time <= frame.time && sample.time > frame.time - 39);
      this.line(trail.map((sample) => this.project(...sample.x)), color + '8c', picked ? 2 : 1);
      this.line([ground, p], color + (picked ? '82' : '38'));
      if (uncertainty && (picked || track.misses)) this.ellipse(track, color);
      const ahead = this.project(e + ve * 12, n + vn * 12, u);
      this.line([p, ahead], color + 'a6', picked ? 2.2 : 1.2);
      ctx.save();
      ctx.translate(p[0], p[1]);
      ctx.rotate(Math.atan2(ahead[1] - p[1], ahead[0] - p[0]));
      ctx.beginPath();
      ctx.moveTo(9, 0);
      ctx.lineTo(-6, -4);
      ctx.lineTo(-2, 0);
      ctx.lineTo(-6, 4);
      ctx.closePath();
      ctx.fillStyle = color;
      ctx.fill();
      ctx.restore();
      if (picked) {
        ctx.beginPath();
        ctx.arc(p[0], p[1], 13, 0, Math.PI * 2);
        ctx.strokeStyle = color;
        ctx.stroke();
      }
      this.label('T' + String(track.id).padStart(2, '0'), p[0] + 13, p[1] - 7, color);
      this.targets.push({p, id: track.id});
    }
  }
}
