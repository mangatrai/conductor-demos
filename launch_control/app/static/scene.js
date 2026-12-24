// Draws the rocket, the pad, the sky and the booster's way home. Sizes are in metres until the last moment.
const Scene = (() => {
  const clamp = (x, a = 0, b = 1) => Math.max(a, Math.min(b, x));
  const lerp = (a, b, k) => a + (b - a) * k;
  const smooth = (a, b, x) => { const k = clamp((x - a) / (b - a)); return k * k * (3 - 2 * k); };
  const hex = (c) => [1, 3, 5].map((i) => parseInt(c.slice(i, i + 2), 16));
  const mix = (a, b, k) => { const x = hex(a), y = hex(b); return '#' + x.map((v, i) => Math.round(lerp(v, y[i], clamp(k))).toString(16).padStart(2, '0')).join(''); };
  const seeded = (n) => { let s = n; return () => (s = (s * 16807) % 2147483647) / 2147483647; };

  const rnd = seeded(77);
  const STARS = Array.from({ length: 260 }, () => [rnd(), rnd(), 0.4 + rnd() * 1.1, 0.35 + rnd() * 0.65]);
  const CLOUDS = Array.from({ length: 46 }, () => ({ x: rnd() * 1.6 - 0.3, alt: 1.1 + rnd() * 6.5, s: 0.5 + rnd() * 1.1, k: Math.floor(rnd() * 4) }));
  const PUFFS = Array.from({ length: 4 }, (_, n) => cloudSprite(n + 3));

  function cloudSprite(seed) {
    const c = document.createElement('canvas'); c.width = 420; c.height = 170;
    const g = c.getContext('2d'), r = seeded(seed * 999);
    for (let i = 0; i < 34; i++) {
      const x = 90 + r() * 240, y = 95 + (r() - 0.6) * 60 * (1 - Math.abs(x - 210) / 200), rad = 18 + r() * 42;
      const grad = g.createRadialGradient(x, y, 0, x, y, rad);
      grad.addColorStop(0, 'rgba(255,255,255,.26)'); grad.addColorStop(1, 'rgba(255,255,255,0)');
      g.fillStyle = grad; g.beginPath(); g.arc(x, y, rad, 0, 7); g.fill();
    }
    return c;
  }

  // Height of the sun above the horizon, in degrees, at a place and time.
  function sunElevation(lat, lon, ms) {
    const d = ms / 86400000 + 2440587.5 - 2451545, rad = Math.PI / 180;
    const g = (357.529 + 0.98560028 * d) * rad, q = 280.459 + 0.98564736 * d;
    const L = (q + 1.915 * Math.sin(g) + 0.02 * Math.sin(2 * g)) * rad, e = 23.439 * rad;
    const dec = Math.asin(Math.sin(e) * Math.sin(L)), ra = Math.atan2(Math.cos(e) * Math.sin(L), Math.cos(L));
    const ha = ((18.697374558 + 24.06570982441908 * d) * 15 + lon) * rad - ra;
    return Math.asin(Math.sin(lat * rad) * Math.sin(dec) + Math.cos(lat * rad) * Math.cos(dec) * Math.cos(ha)) / rad;
  }

  function sky(c, w, h, altKm, sun) {
    const day = smooth(-7, 14, sun), dusk = Math.exp(-(((sun - 1) / 7) ** 2)), space = smooth(4, 52, altKm);
    let top = mix('#070b1f', '#2f7fd0', day), mid = mix('#101736', '#77b7ea', day), low = mix('#1d2549', '#cfe6f5', day);
    top = mix(top, '#2b3a78', dusk * 0.7); mid = mix(mid, '#a9698c', dusk * 0.75); low = mix(low, '#f6b073', dusk * 0.9);
    const g = c.createLinearGradient(0, 0, 0, h);
    g.addColorStop(0, mix(top, '#02030b', space)); g.addColorStop(0.55, mix(mid, '#03050f', space));
    g.addColorStop(1, mix(low, '#050818', smooth(12, 80, altKm)));
    c.fillStyle = g; c.fillRect(0, 0, w, h);
    return { day, dusk, space, dark: Math.max(1 - day, space) };
  }

  function stars(c, w, h, dark, drift) {
    const a = smooth(0.55, 1, dark); if (a <= 0) return;
    c.fillStyle = '#fff';
    for (const [x, y, s, b] of STARS) {
      c.globalAlpha = a * b * 0.9;
      const px = ((x - drift * 0.00006 * (0.5 + b)) % 1 + 1) % 1;
      c.fillRect(px * w, y * h, s, s);
    }
    c.globalAlpha = 1;
  }

  function limb(c, w, h, altKm, day) {
    const k = smooth(14, 130, altKm); if (k <= 0) return;
    const R = w * lerp(5, 1.5, smooth(20, 260, altKm)), y = h * lerp(1.12, 0.84, k), cx = w * 0.42, cy = y + R;
    const lit = 0.35 + 0.65 * day;
    const glow = c.createRadialGradient(cx, cy, R * 0.985, cx, cy, R + h * 0.13);
    glow.addColorStop(0, `rgba(120,190,255,${0.75 * lit})`); glow.addColorStop(0.25, `rgba(80,140,255,${0.3 * lit})`);
    glow.addColorStop(1, 'rgba(60,110,255,0)');
    c.fillStyle = glow; c.beginPath(); c.arc(cx, cy, R + h * 0.13, 0, 7); c.fill();
    const body = c.createLinearGradient(0, y, 0, h);
    body.addColorStop(0, mix('#0c1b3f', '#3f86c9', day)); body.addColorStop(1, mix('#050a1c', '#0f3a74', day));
    c.fillStyle = body; c.beginPath(); c.arc(cx, cy, R, 0, 7); c.fill();
  }

  // One engine flame. `spread` grows as the air thins; `k` is the throttle.
  function flame(c, x, y, wide, long, spread, k, blue) {
    if (k <= 0.01) return;
    const f = 0.93 + Math.random() * 0.14, len = long * k * f, end = wide * spread;
    c.save(); c.globalCompositeOperation = 'lighter';
    for (const [sw, sl, a] of [[1, 1, 0.5], [0.62, 0.72, 0.65], [0.3, 0.42, 0.9]]) {
      const g = c.createLinearGradient(0, y, 0, y + len * sl);
      if (blue) { g.addColorStop(0, `rgba(205,222,255,${0.62 * a})`); g.addColorStop(0.35, `rgba(120,150,255,${0.24 * a})`); g.addColorStop(1, 'rgba(90,110,255,0)'); }
      else { g.addColorStop(0, `rgba(255,250,225,${a})`); g.addColorStop(0.25, `rgba(255,196,92,${0.85 * a})`); g.addColorStop(0.65, `rgba(255,120,40,${0.4 * a})`); g.addColorStop(1, 'rgba(255,80,20,0)'); }
      c.fillStyle = g; c.beginPath(); c.moveTo(x - wide * 0.5 * sw, y);
      c.quadraticCurveTo(x - end * 0.62 * sw, y + len * sl * 0.4, x - end * 0.18 * sw, y + len * sl);
      c.quadraticCurveTo(x, y + len * sl * 1.05, x + end * 0.18 * sw, y + len * sl);
      c.quadraticCurveTo(x + end * 0.62 * sw, y + len * sl * 0.4, x + wide * 0.5 * sw, y); c.fill();
    }
    c.restore();
  }

  const metal = (c, half, light, dark) => {
    const g = c.createLinearGradient(-half, 0, half, 0);
    g.addColorStop(0, dark); g.addColorStop(0.3, light); g.addColorStop(0.55, light); g.addColorStop(1, dark); return g;
  };
  const shade = (n) => ({ white: [mix('#8f97b5', '#ffffff', n), mix('#4c5478', '#b9c1d8', n)], black: [mix('#2b2f48', '#4b5068', n), '#12142a'] });

  // Drawing origin: the engine end, y up is negative, 1 unit = 1 metre.
  function firstStage(c, n, o = {}) {
    const p = shade(n), r = 1.85;
    c.fillStyle = '#23263c';
    for (const x of [-1.25, 0, 1.25]) { c.beginPath(); c.moveTo(x - 0.35, -1.3); c.lineTo(x + 0.35, -1.3); c.lineTo(x + 0.58, 0); c.lineTo(x - 0.58, 0); c.fill(); }
    c.fillStyle = metal(c, r, ...p.black); c.fillRect(-r, -3.2, 2 * r, 2);
    c.fillStyle = metal(c, r, ...p.white); c.fillRect(-r, -41, 2 * r, 38);
    if (o.soot) { const g = c.createLinearGradient(0, -34, 0, -3); g.addColorStop(0, 'rgba(40,36,50,.05)'); g.addColorStop(1, 'rgba(34,30,44,.62)'); c.fillStyle = g; c.fillRect(-r, -36, 2 * r, 33); }
    if (o.frost > 0) { c.fillStyle = `rgba(225,240,255,${0.35 * o.frost})`; c.fillRect(-r, -3 - 38 * o.frost, 2 * r, 38 * o.frost); }
    c.fillStyle = '#6366f1'; c.fillRect(-r, -38.6, 2 * r, 0.7);
    c.save(); c.translate(0.02, -21); c.rotate(-Math.PI / 2); c.fillStyle = '#3f43c9'; c.font = '700 2.3px system-ui, sans-serif';
    c.textAlign = 'center'; c.textBaseline = 'middle'; c.fillText('M A E S T R O', 0, 0.1); c.restore();
    c.fillStyle = metal(c, r, ...p.black); c.fillRect(-r, -46.6, 2 * r, 5.6);
    c.fillStyle = '#34384f';
    if (o.fins) { c.fillRect(-r - 1.5, -43.9, 1.5, 1.7); c.fillRect(r, -43.9, 1.5, 1.7); } else { c.fillRect(-r - 0.25, -44.4, 0.3, 2.2); c.fillRect(r - 0.05, -44.4, 0.3, 2.2); }
    const legs = o.legs || 0;
    for (const s of [-1, 1]) {
      c.save(); c.translate(s * r, -2.6); c.rotate(s * lerp(0, 2.15, legs)); c.fillStyle = legs ? '#2a2d45' : '#30344c';
      c.fillRect(-0.28, -lerp(8.6, 7.4, legs), 0.56, lerp(8.6, 7.4, legs)); c.restore();
    }
  }

  function secondStage(c, n, o = {}) {      // origin: bottom of the second-stage tank
    const p = shade(n), r = 1.85;
    if (o.engine) {
      c.fillStyle = metal(c, 1.6, '#5a5f7a', '#1b1e33'); c.beginPath(); c.moveTo(-0.45, 0); c.lineTo(0.45, 0);
      c.quadraticCurveTo(0.9, 1.8, 1.45, 3.6); c.lineTo(-1.45, 3.6); c.quadraticCurveTo(-0.9, 1.8, -0.45, 0); c.fill();
    }
    c.fillStyle = metal(c, r, ...p.white); c.fillRect(-r, -10.5, 2 * r, 10.5);
    c.fillStyle = '#6366f1'; c.fillRect(-r, -2.2, 2 * r, 0.7);
    if (o.payload) {
      c.fillStyle = metal(c, 1.3, '#d7b56a', '#7a5a1f'); c.fillRect(-1.3, -14.6, 2.6, 3.9);
      c.fillStyle = '#2b3a78'; c.fillRect(-1.75, -14.3, 0.4, 3.3); c.fillRect(1.35, -14.3, 0.4, 3.3);
    }
    if (o.fairing) fairing(c, n, 0);
  }

  function fairing(c, n, side) {             // side 0: closed, -1 / 1: one half
    const p = shade(n); c.save(); c.translate(0, -10.5);
    if (side) { c.beginPath(); c.rect(side < 0 ? -4 : 0, -16, 4, 18); c.clip(); }
    c.fillStyle = metal(c, 2.6, ...p.white); c.beginPath(); c.moveTo(-1.85, 0); c.lineTo(-2.6, -1.5); c.lineTo(-2.6, -8);
    c.bezierCurveTo(-2.6, -11, -1.2, -13.2, 0, -14); c.bezierCurveTo(1.2, -13.2, 2.6, -11, 2.6, -8); c.lineTo(2.6, -1.5); c.lineTo(1.85, 0); c.fill();
    c.strokeStyle = 'rgba(60,66,100,.35)'; c.lineWidth = 0.12; c.beginPath(); c.moveTo(0, 0); c.lineTo(0, -13.8); c.stroke();
    c.restore();
  }

  function satellite(c) {
    c.fillStyle = metal(c, 1.3, '#e3c27a', '#7a5a1f'); c.fillRect(-1.3, -1.9, 2.6, 3.8);
    c.fillStyle = '#32459a'; c.fillRect(-8.4, -1.1, 6.6, 2.2); c.fillRect(1.8, -1.1, 6.6, 2.2);
    c.strokeStyle = '#8ea0ee'; c.lineWidth = 0.1; for (let x = -8.4; x <= -1.8; x += 1.1) { c.strokeRect(x, -1.1, 1.1, 2.2); c.strokeRect(-x - 1.1, -1.1, 1.1, 2.2); }
    c.fillStyle = '#c9cfe6'; c.fillRect(-1.85, -0.12, 3.7, 0.24);
  }

  function ground(c, w, h, y, S, light, m, x0) {
    if (y > h + 10) return;
    const { day, dusk } = light;
    const sea = c.createLinearGradient(0, y - 26 * S * 0.4, 0, y);
    sea.addColorStop(0, mix(mix('#131b3d', '#5f9fce', day), '#c98a7c', dusk * 0.6)); sea.addColorStop(1, mix('#0b1128', '#3f7fae', day));
    c.fillStyle = sea; c.fillRect(0, y - 9 * S * 0.4, w, 9 * S * 0.4 + 1);
    const land = mix(mix('#090d20', '#4e6350', day), '#3b2f3f', dusk * 0.5);
    c.fillStyle = land; c.fillRect(0, y, w, h - y + 2);
    c.fillStyle = mix(land, '#000010', 0.35); c.beginPath(); c.moveTo(0, y + 1);
    for (let x = 0; x <= w; x += 9) c.lineTo(x, y - (2.2 + 1.6 * Math.sin(x * 0.021) + 1.1 * Math.sin(x * 0.067 + 2)) * S * 0.55);
    c.lineTo(w, y + 1); c.fill();
    c.save(); c.translate(x0, y); c.scale(S, S);
    const steel = mix('#48517f', '#7f8aa8', day);
    c.fillStyle = mix('#2a2f4c', '#8b93a6', day); c.beginPath(); c.moveTo(-30, 0.5); c.lineTo(-21, -5); c.lineTo(21, -5); c.lineTo(30, 0.5); c.fill();
    c.fillStyle = mix('#3a4064', '#6d7690', day); c.fillRect(-6, -7, 12, 2);
    c.strokeStyle = steel; c.lineWidth = 0.42;
    for (const mast of [-46, 46]) { c.beginPath(); c.moveTo(mast - 1.6, 0); c.lineTo(mast, -92); c.lineTo(mast + 1.6, 0); c.stroke(); }
    c.lineWidth = 0.5; c.strokeRect(-19, -80, 7, 75);
    c.lineWidth = 0.26; c.beginPath();
    for (let k = -80; k < -5; k += 7.5) { c.moveTo(-19, k); c.lineTo(-12, k + 7.5); c.moveTo(-12, k); c.lineTo(-19, k + 7.5); c.moveTo(-19, k); c.lineTo(-12, k); }
    c.stroke();
    const swing = m.armOpen; c.lineWidth = 1.1;
    for (const a of [-67, -44]) { c.beginPath(); c.moveTo(-12, a); c.lineTo(lerp(-2, -11, swing), a - swing * 3); c.stroke(); }
    if (m.repair) {                          // the crew's truck, with its light turning
      c.fillStyle = '#e8b93c'; c.fillRect(9, -8.2, 8.5, 2.6); c.fillStyle = '#f4f5fb'; c.fillRect(17.5, -8.8, 3.2, 3.2); c.fillStyle = '#23263c';
      for (const x of [11, 15.4, 19]) { c.beginPath(); c.arc(x, -5.4, 0.85, 0, 7); c.fill(); }
      c.strokeStyle = '#e8b93c'; c.lineWidth = 0.5; c.beginPath(); c.moveTo(11, -8.2); c.lineTo(3.4, -10.5); c.stroke();
      const blink = 0.5 + 0.5 * Math.sin(performance.now() / 130), g = c.createRadialGradient(3, -9, 0, 3, -9, 8);
      g.addColorStop(0, `rgba(255,214,120,${0.35 + 0.5 * blink})`); g.addColorStop(1, 'rgba(255,190,80,0)'); c.fillStyle = g; c.fillRect(-6, -18, 18, 18);
    }
    c.restore();
    if (light.dark > 0.4) {
      const pool = c.createRadialGradient(x0, y - 4 * S, 0, x0, y - 4 * S, 62 * S);
      pool.addColorStop(0, 'rgba(255,214,150,.34)'); pool.addColorStop(0.35, 'rgba(255,200,140,.13)'); pool.addColorStop(1, 'rgba(255,190,130,0)');
      c.fillStyle = pool; c.fillRect(x0 - 62 * S, y - 66 * S, 124 * S, 92 * S);
      c.save(); c.globalCompositeOperation = 'lighter';
      for (const [lx, ly] of [[-46, 0], [46, 0]]) {
        const gx = x0 + lx * S, gy = y + ly * S, tx = x0, ty = y - 42 * S, g = c.createLinearGradient(gx, gy, tx, ty);
        g.addColorStop(0, 'rgba(190,205,255,.20)'); g.addColorStop(1, 'rgba(190,205,255,0)'); c.fillStyle = g;
        c.beginPath(); c.moveTo(gx, gy); c.lineTo(tx - 16 * S, ty - 34 * S); c.lineTo(tx + 16 * S, ty - 34 * S); c.fill();
      }
      c.restore();
      c.fillStyle = `rgba(255,90,90,${0.45 + 0.45 * Math.sin(performance.now() / 420)})`;
      for (const mast of [-46, 46]) { c.beginPath(); c.arc(x0 + mast * S, y - 92.5 * S, 2, 0, 7); c.fill(); }
    }
  }

  const smoke = []; let smokeGround = null;
  function smokeTick(c, dt, emit, x, y, S, light, wind) {
    const fell = smokeGround === null ? 0 : y - smokeGround; smokeGround = y;      // smoke stays on the ground
    for (const p of smoke) p.y += fell;
    if (emit > 0) for (let i = 0; i < 4 * emit; i++) {
      const s = Math.random() < 0.5 ? -1 : 1;
      smoke.push({ x: x + s * Math.random() * 6 * S, y: y - Math.random() * 3 * S, vx: s * (18 + Math.random() * 46) * S, vy: -Math.random() * 7 * S, r: (3 + Math.random() * 4) * S, life: 1, hot: Math.random() });
    }
    if (smoke.length > 420) smoke.splice(0, smoke.length - 420);
    for (let i = smoke.length - 1; i >= 0; i--) {
      const p = smoke[i]; p.life -= dt * 0.23; if (p.life <= 0) { smoke.splice(i, 1); continue; }
      p.x += (p.vx + wind * S * 0.8) * dt; p.y += p.vy * dt; p.vx *= 1 - 1.5 * dt; p.vy *= 1 - 0.7 * dt; p.r += 7 * S * dt;
      const b = Math.round(lerp(96, 238, Math.max(light.day, light.dusk * 0.75))), warm = emit > 0 ? 70 * p.hot * p.life : 0;
      const g = c.createRadialGradient(p.x, p.y, 0, p.x, p.y, p.r);
      const a = 0.30 * Math.min(1, p.life * 1.6);
      g.addColorStop(0, `rgba(${Math.min(255, b + warm + 14)},${Math.min(255, b + warm * 0.55 + 6)},${b + 10},${a})`); g.addColorStop(1, `rgba(${b},${b},${b + 14},0)`);
      c.fillStyle = g; c.beginPath(); c.arc(p.x, p.y, p.r, 0, 7); c.fill();
    }
  }

  const vapour = [];
  function vapourTick(c, dt, rate, x, y, S, light, wind) {
    if (Math.random() < rate * dt * 26) vapour.push({ x, y: y - (12 + Math.random() * 30) * S, r: 0.8 * S, life: 1, s: Math.random() < 0.5 ? -1 : 1 });
    for (let i = vapour.length - 1; i >= 0; i--) {
      const p = vapour[i]; p.life -= dt * 0.42; if (p.life <= 0) { vapour.splice(i, 1); continue; }
      p.x += ((wind || 1.5) * 1.6 + p.s * 1.5 * p.life) * S * dt; p.y += 2.6 * S * dt; p.r += 3.4 * S * dt;
      const b = Math.round(lerp(150, 255, light.day)), g = c.createRadialGradient(p.x, p.y, 0, p.x, p.y, p.r);
      g.addColorStop(0, `rgba(${b},${b},${b},${0.26 * p.life})`); g.addColorStop(1, `rgba(${b},${b},${b},0)`);
      c.fillStyle = g; c.beginPath(); c.arc(p.x, p.y, p.r, 0, 7); c.fill();
    }
  }

  // m: { alt km, pitch, stage, throttle, downrange, sun, cloud %, wind, oxygen %, ignition 0..1, sinceSep s, sinceFairing s,
  //      fairingOn, deployed s, moving, engines, armOpen }
  function launch(c, w, h, dt, m) {
    const cx = w * lerp(w > 640 ? 0.71 : 0.5, 0.5, smooth(0.15, 3, m.alt));      // on the pad it stands aside for the card
    const light = sky(c, w, h, m.alt, m.sun), altM = m.alt * 1000;
    stars(c, w, h, light.dark, m.downrange * 1000);
    limb(c, w, h, m.alt, light.day);
    const upper = m.stage === 2 || (m.stage === 0 && m.sinceSep > 0), wide = Math.min(1, w / 760);
    const padS = (h * 0.70) / 92, flyS = lerp((h * 0.46) / 72, (h * 0.40) / 34, upper ? smooth(0, 14, m.sinceSep) : 0) * lerp(0.75, 1, wide);
    const S = lerp(padS, flyS, smooth(0.05, 3, m.alt)), up = smooth(0.0, 0.7, m.alt), n = 0.42 + 0.58 * Math.max(light.day, light.space * 0.9, m.ignition * 0.5, m.alt < 0.3 ? 0.55 : 0);
    const length = upper ? 26 : 71, padY = h * 0.9;
    const rise = h * 0.15 * (1 - Math.exp((-altM * S) / (h * 0.17)));          // it climbs before the camera follows
    const yBase = lerp(padY - 7 * S - rise, h * 0.5 + (length / 2) * S, up), groundY = yBase + 7 * S + altM * S;

    if (m.alt < 40) {
      const count = Math.round(CLOUDS.length * clamp((m.cloud ?? 30) / 100)), tint = lerp(0.16, 0.85, light.day);
      for (let i = 0; i < count; i++) {
        const q = CLOUDS[i], y = h * 0.5 - (q.alt - m.alt) * h * 0.42; if (y < -200 || y > h + 200) continue;
        const cw = w * 0.5 * q.s, x = (((q.x - m.downrange * 0.05) % 1.6) + 1.6) % 1.6 - 0.35;
        c.globalAlpha = tint * (1 - smooth(20, 40, m.alt)); c.drawImage(PUFFS[q.k], x * w, y - cw * 0.2, cw, cw * 0.4);
      }
      c.globalAlpha = 1;
    }
    ground(c, w, h, groundY, S, light, m, cx);

    const spread = 1.1 + 5.5 * smooth(8, 70, m.alt);
    if (m.ignition > 0 && m.alt < 0.6) {
      const g = c.createRadialGradient(cx, yBase, 0, cx, yBase, 80 * S);
      g.addColorStop(0, `rgba(255,190,100,${0.55 * m.ignition * (1 - light.day * 0.6)})`); g.addColorStop(1, 'rgba(255,150,60,0)');
      c.fillStyle = g; c.fillRect(0, 0, w, h);
    }
    c.save(); c.translate(cx, yBase - (length / 2) * S); c.rotate(((90 - m.pitch) * Math.PI) / 180); c.translate(0, (length / 2) * S);
    if (m.moving && m.throttle > 0.3 && m.alt < 60) c.translate((Math.random() - 0.5) * 1.1, (Math.random() - 0.5) * 1.1);
    c.scale(S, S);
    if (!upper) {
      flame(c, 0, 0, 3.3, 48 + 26 * smooth(5, 50, m.alt), spread, m.throttle, false);
      firstStage(c, n, { frost: (m.oxygen || 0) / 100 });
      c.save(); c.translate(0, -46.6); secondStage(c, n, { fairing: true }); c.restore();
    } else {
      flame(c, 0, 3.4, 2.7, 30, 6.5, m.throttle, true);
      secondStage(c, n, { engine: true, payload: !(m.deployed > 0), fairing: m.fairingOn });
      if (m.sinceSep < 26) {
        const s = m.sinceSep; c.save(); c.globalAlpha = 1 - smooth(16, 26, s); c.translate(s * 0.5, 46.8 + 1.1 * s + 0.09 * s * s);
        c.translate(0, -23); c.rotate(smooth(5, 26, s) * 1.5); c.translate(0, 23); firstStage(c, n, { fins: s > 6, soot: true }); c.restore();
      }
      if (!m.fairingOn && m.sinceFairing < 22) {
        const s = m.sinceFairing;
        for (const side of [-1, 1]) { c.save(); c.globalAlpha = 1 - smooth(12, 22, s); c.translate(side * (0.4 + s * 0.8), s * 0.55 + s * s * 0.07); c.rotate(side * s * 0.05); fairing(c, n, side); c.restore(); }
      }
      if (m.deployed > 0) { c.save(); c.translate(0, -14 - 7 * (1 - Math.exp(-m.deployed / 5))); c.scale(0.9, 0.9); satellite(c); c.restore(); }
    }
    c.restore();
    vapourTick(c, dt, m.alt < 0.05 && m.ignition === 0 ? (m.oxygen || 0) / 100 : 0, cx, yBase, S, light, m.wind);
    smokeTick(c, dt, m.alt < 0.35 ? m.ignition * (1 - m.alt / 0.35) : 0, cx, groundY - 3 * S, S, light, m.wind || 2);
  }

  // The booster's own camera. m: { alt km, burning, sun, miss m (signed), landed, onShip, legs, phaseSplash }
  function booster(c, w, h, dt, m) {
    const light = sky(c, w, h, m.alt, m.sun); stars(c, w, h, light.dark, 0); limb(c, w, h, m.alt, light.day);
    const S = lerp((h * 0.52) / 50, (h * 0.62) / 50, smooth(3, 0, m.alt)), base = h * 0.80, sea = base + m.alt * 1000 * S * 0.6 + (m.onShip || !m.landed ? 3.4 * S : -9 * S);
    if (sea < h + 40) {
      c.fillStyle = mix(mix('#0a1230', '#2f74a8', light.day), '#6c4a63', light.dusk * 0.5); c.fillRect(0, sea, w, h - sea + 40);
      c.strokeStyle = `rgba(200,220,255,${0.12 + 0.18 * light.day})`; c.lineWidth = 1;
      for (let i = 0; i < 7; i++) { const y = sea + 5 + i * 8; c.beginPath(); for (let x = 0; x <= w; x += 8) c.lineTo(x, y + Math.sin(x * 0.05 + i * 2 + performance.now() / 900) * 1.6); c.stroke(); }
      const sx = w / 2 + clamp(m.miss, -5000, 5000) * S;
      if (Math.abs(sx - w / 2) < w) {
        c.save(); c.translate(sx, sea); c.scale(S, S); c.fillStyle = '#2a2f4d'; c.beginPath(); c.moveTo(-27, -3); c.lineTo(27, -3); c.lineTo(23, 2.6); c.lineTo(-23, 2.6); c.fill();
        c.fillStyle = '#4a5078'; c.fillRect(-27, -3.4, 54, 0.8); c.fillStyle = '#6366f1'; c.fillRect(-7, -3.45, 14, 0.5); c.fillStyle = '#5a6188'; c.fillRect(-25, -6.5, 4, 3.2); c.fillRect(21, -6.5, 4, 3.2); c.restore();
      }
    }
    const n = 0.42 + 0.58 * Math.max(light.day, light.space * 0.9, m.burning ? 0.5 : 0);
    c.save(); c.translate(w / 2, base); c.scale(S, S);
    flame(c, 0, 0, m.alt > 20 ? 3 : 1.5, m.alt > 20 ? 26 : 20, 1.2 + 4 * smooth(10, 60, m.alt), m.burning ? 1 : 0, false);
    if (m.landed && !m.onShip) { c.beginPath(); c.rect(-20, -60, 40, 60 - 9); c.clip(); }
    firstStage(c, n, { fins: true, soot: true, legs: m.legs }); c.restore();
  }

  return { launch, booster, sunElevation, clamp, lerp, smooth };
})();
