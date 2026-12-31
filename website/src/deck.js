// Two holographic scenes above the desk: the cockpit opening around Jarvis, and circling something to ask about it.
import * as THREE from 'three';
import { V, clamp, lerp, smooth, damp, canvasTex } from './util.js';
import { ORB } from './room.js';

const F = 'Saira, "Segoe UI", sans-serif';
const INK = '#eef2f7', SOFT = '#9fb0c3';
const flatMat = (map, opacity = 1) => new THREE.MeshBasicMaterial({ map, transparent: true, opacity, depthWrite: false, toneMapped: false });
const plane = (w, h, mat) => new THREE.Mesh(new THREE.PlaneGeometry(w, h), mat);
const PX = 1220;                                   // canvas pixels per unit of the scene

// A pane of glass with its own words; the frame is a second layer so it can change colour.
function pane(w, h, draw) {
  const g = new THREE.Group(), cw = Math.round(w * PX), ch = Math.round(h * PX);
  const cut = (c) => { c.beginPath(); c.moveTo(0, 0); c.lineTo(cw - 30, 0); c.lineTo(cw, 30); c.lineTo(cw, ch); c.lineTo(30, ch); c.lineTo(0, ch - 30); c.closePath(); };
  const body = canvasTex(cw, ch, (c) => { cut(c); c.fillStyle = 'rgba(8,12,20,.86)'; c.fill(); draw(c, cw, ch); });
  const frame = canvasTex(cw, ch, (c) => { cut(c); c.strokeStyle = 'rgba(255,255,255,.55)'; c.lineWidth = 3; c.stroke(); c.fillStyle = '#fff'; c.fillRect(0, 0, 90, 6); c.fillRect(cw - 90, ch - 6, 90, 6); c.fillRect(34, 60, 46, 5); });
  const a = plane(w, h, flatMat(body)), b = plane(w, h, flatMat(frame)); b.position.z = 0.002; g.add(a, b);
  g.userData = { mats: [a.material, b.material], tint: b.material };
  return g;
}
const heading = (c, t) => { c.fillStyle = INK; c.font = `700 26px ${F}`; c.fillText(t, 34, 46); };
const rows = (list) => (c, w) => list.forEach(([a, b, col], i) => { const y = 112 + i * 52; c.font = `600 29px ${F}`; c.fillStyle = col || INK; c.textAlign = 'left'; c.fillText(a, 34, y); c.fillStyle = col || SOFT; c.font = `500 26px ${F}`; c.textAlign = 'right'; c.fillText(b, w - 30, y); c.textAlign = 'left'; });
const titled = (t, list) => (c, w) => { heading(c, t); rows(list)(c, w); };
const fade = (g, k) => { g.visible = k > 0.01; g.userData.mats.forEach(m => { m.opacity = k; }); };

const MODES = [
  ['#ffb547', 'STANDING BY', 'Say “Hey Jarvis”'], ['#6fd6ff', 'LISTENING', '“Find out how volcanoes erupt”'], ['#b48cff', 'RESEARCHING', 'Reading four sources'],
  ['#ff5f6d', 'NEEDS YOUR YES', 'He checks before anything risky'], ['#a9c8ff', 'FOCUS MODE', 'Stay with it'], ['#ff4fa3', 'GAME MODE', 'He stops listening while you play'],
];

export function buildDeck(scene) {
  const deck = new THREE.Group(); deck.visible = false; scene.add(deck);
  const tint = new THREE.Color(MODES[0][0]), want = new THREE.Color();

  // ---- side panels, in an arc facing you
  const side = [
    [-0.47, 1.44, 0.05, 0.42, titled('TODAY', [['Maths club', '17:00'], ['Dinner', '19:30'], ['Pack bag', '21:00']])],
    [-0.47, 1.18, 0.05, 0.42, titled('HOMEWORK', [['Lab report', 'late', '#ff8b95'], ['History essay', 'Friday'], ['Spellings', 'Monday']])],
    [0.47, 1.44, 0.05, -0.42, titled('MESSAGES', [['Sam', '16:18'], ['Class group', '15:52']])],
    [0.47, 1.18, 0.05, -0.42, titled('DOING NOW', [['Slides', 'writing'], ['Facts', 'done']])],
  ].map(([x, y, z, ry, draw]) => { const p = pane(0.33, 0.2, draw); p.userData.home = V(x, y, z); p.userData.ry = ry; deck.add(p); return p; });

  // ---- research sources, the yes/no card
  const sources = [['SCIENCE SITE', 'Hot magma rises', -0.2, 1.555], ['MUSEUM PAGE', 'Gas makes it explode', 0.2, 1.555], ['ENCYCLOPEDIA', 'Most sit on plate edges', -0.2, 1.07], ['YOUR NOTES', 'Chapter four, page two', 0.2, 1.07]]
    .map(([t, s, x, y]) => { const p = pane(0.28, 0.1, (c) => { heading(c, t); c.font = `500 25px ${F}`; c.fillStyle = SOFT; c.fillText(s, 34, 112); }); p.userData.home = V(x, y, 0.2); deck.add(p); return p; });
  const ask = pane(0.46, 0.235, (c, w) => {
    heading(c, 'SEND THIS TO SAM?'); c.textAlign = 'center'; c.fillStyle = INK; c.font = `600 34px ${F}`; c.fillText('“On my way, see you at 5!”', w / 2, 136);
    [['Yes, send', w * 0.28], ['No', w * 0.72]].forEach(([t, x]) => { c.strokeStyle = '#ff8b95'; c.lineWidth = 3; c.strokeRect(x - 120, 190, 240, 70); c.font = `600 30px ${F}`; c.fillText(t, x, 236); }); c.textAlign = 'left';
  });
  deck.add(ask);

  // ---- focus: a countdown ring; game: a controller
  const ring = new THREE.Mesh(new THREE.TorusGeometry(0.27, 0.007, 8, 180), new THREE.MeshBasicMaterial({ color: '#a9c8ff', transparent: true, depthWrite: false, toneMapped: false }));
  ring.position.set(ORB.x, ORB.y, 0.14); ring.rotation.z = Math.PI / 2; deck.add(ring);
  const clock = plane(0.4, 0.14, flatMat(canvasTex(600, 210, (c, w) => { c.textAlign = 'center'; c.fillStyle = '#fff'; c.font = `700 130px ${F}`; c.fillText('32:09', w / 2, 135); c.font = `500 34px ${F}`; c.fillStyle = SOFT; c.fillText('left of 45 minutes', w / 2, 192); })));
  clock.position.set(ORB.x, ORB.y, 0.17); deck.add(clock);
  const pad = plane(0.42, 0.28, flatMat(canvasTex(630, 420, (c) => {
    c.translate(15, -90); c.scale(1.5, 1.5); c.strokeStyle = '#ff4fa3'; c.lineWidth = 9; c.lineJoin = c.lineCap = 'round'; c.shadowColor = '#ff4fa3'; c.shadowBlur = 30;
    c.stroke(new Path2D('M150 150h100c34 0 52 26 58 62l6 34c4 26-26 38-42 18l-20-25h-104l-20 25c-16 20-46 8-42-18l6-34c6-36 24-62 58-62Z M152 178v32 M136 194h32'));
    for (const [x, y] of [[240, 204], [262, 184]]) { c.beginPath(); c.arc(x, y, 7, 0, 7); c.stroke(); }
  })));
  pad.position.set(ORB.x, ORB.y, 0.18); deck.add(pad);

  // ---- the title under it all
  const words = canvasTex(1100, 190, () => {});
  const title = plane(0.74, 0.128, flatMat(words)); title.position.set(0, 1.675, 0.08); deck.add(title);
  let drawn = -1;
  const say = (m) => { if (m === drawn) return; drawn = m; const [col, head, line] = MODES[m]; words.redraw((c, w) => { c.textAlign = 'center'; c.shadowColor = col; c.shadowBlur = 26; c.fillStyle = '#fff'; c.font = `700 72px ${F}`; c.fillText(head.split('').join(' '), w / 2, 84, w - 30); c.shadowBlur = 8; c.shadowColor = '#000'; c.fillStyle = '#d3dce7'; c.font = `500 40px ${F}`; c.fillText(line, w / 2, 152); }); };

  // ---------- circling: a homework page on a floating screen
  const point = new THREE.Group(); point.visible = false; scene.add(point);
  const W = 0.8, H = 0.5, at = V(0, 1.32, 0.06), CW = 1200, CH = 750;
  const volcano = (c) => {
    c.fillStyle = '#7d6a58'; c.beginPath(); c.moveTo(250, 640); c.lineTo(520, 270); c.lineTo(640, 270); c.lineTo(930, 640); c.closePath(); c.fill();
    c.fillStyle = '#e8622c'; c.beginPath(); c.moveTo(560, 640); c.lineTo(566, 270); c.lineTo(594, 270); c.lineTo(610, 640); c.fill(); c.beginPath(); c.ellipse(580, 600, 120, 46, 0, 0, 7); c.fill();
    c.fillStyle = '#9aa3ad'; for (const [x, y, r] of [[560, 215, 42], [615, 180, 55], [555, 140, 34]]) { c.beginPath(); c.arc(x, y, r, 0, 7); c.fill(); }
  };
  const page = canvasTex(CW, CH, (c) => {
    c.fillStyle = '#f3efe6'; c.fillRect(0, 0, CW, CH); c.fillStyle = '#26211b'; c.font = `700 52px ${F}`; c.fillText('Geography homework', 56, 90); c.font = `500 30px ${F}`; c.fillText('Label the parts of the volcano.', 56, 138);
    volcano(c); c.strokeStyle = '#26211b'; c.lineWidth = 3; c.font = `600 32px ${F}`; c.fillStyle = '#26211b';
    for (const [t, x, y, tx, ty] of [['?', 588, 440, 900, 420], ['crater', 600, 272, 850, 230], ['magma chamber', 500, 610, 90, 520]]) { c.beginPath(); c.moveTo(x, y); c.lineTo(tx, ty); c.stroke(); c.fillText(t, t === 'magma chamber' ? 56 : tx + 14, ty + 8); }
  });
  const screen = plane(W, H, new THREE.MeshBasicMaterial({ map: page, color: new THREE.Color(0.8, 0.79, 0.76), transparent: true }));
  const glow = plane(W + 0.016, H + 0.016, new THREE.MeshBasicMaterial({ color: '#ffb547', transparent: true, depthWrite: false })); glow.position.z = -0.003;
  const sheet = new THREE.Group(); sheet.add(glow, screen); sheet.position.copy(at); point.add(sheet);
  const local = (x, y, z = 0) => V((x / CW - 0.5) * W, (0.5 - y / CH) * H, z);
  // the circle: a hand-drawn loop around the pipe up the middle
  const loop = new THREE.CatmullRomCurve3(Array.from({ length: 40 }, (_, i) => { const a = -2.2 + (i / 39) * 6.6, wob = 1 + 0.06 * Math.sin(i * 1.7); return local(580 + Math.cos(a) * 105 * wob, 440 - Math.sin(a) * 135 * wob, 0.012); }));
  const tube = (r, color, opacity) => { const m = new THREE.Mesh(new THREE.TubeGeometry(loop, 200, r, 8), new THREE.MeshBasicMaterial({ color, transparent: true, opacity, depthWrite: false, toneMapped: false })); sheet.add(m); return m; };
  const trail = [tube(0.0075, '#8a5200', 0.55), tube(0.0042, '#ffb040', 1), tube(0.0016, '#fff1d8', 1)];
  const arrow = plane(0.035, 0.05, flatMat(canvasTex(70, 100, (c) => { c.fillStyle = '#fff'; c.strokeStyle = '#111'; c.lineWidth = 6; c.beginPath(); c.moveTo(6, 6); c.lineTo(6, 78); c.lineTo(24, 62); c.lineTo(38, 94); c.lineTo(52, 88); c.lineTo(38, 57); c.lineTo(62, 56); c.closePath(); c.stroke(); c.fill(); })));
  sheet.add(arrow);
  // the circled part, lifted out of the page
  const lens = plane(0.19, 0.19, flatMat(canvasTex(300, 300, (c) => { c.save(); c.beginPath(); c.arc(150, 150, 144, 0, 7); c.clip(); c.fillStyle = '#f3efe6'; c.fillRect(0, 0, 300, 300); c.translate(150 - 580 * 1.2, 150 - 440 * 1.2); c.scale(1.2, 1.2); volcano(c); c.restore(); c.strokeStyle = '#ffb040'; c.lineWidth = 9; c.beginPath(); c.arc(150, 150, 144, 0, 7); c.stroke(); }))); sheet.add(lens);
  const got = pane(0.17, 0.07, (c, w, h) => { c.textAlign = 'center'; c.font = `700 40px ${F}`; c.fillStyle = '#ffd98a'; c.fillText('Got it ✓', w / 2, h / 2 + 14); c.textAlign = 'left'; }); sheet.add(got);
  const answer = pane(0.43, 0.2, (c) => { heading(c, 'JARVIS'); c.fillStyle = INK; c.font = `600 29px ${F}`; ['That’s the main vent. It’s the', 'pipe magma climbs from the', 'chamber up to the crater.'].forEach((s, i) => c.fillText(s, 34, 118 + i * 50)); }); sheet.add(answer);

  const cursor = V(0, 0, 0), tmp = V(0, 0, 0);
  return {
    tint,
    // p: how far through the cockpit chapter; q: through the circling chapter. Returns what Jarvis himself should do.
    update(t, dt, p, q, from, narrow, tall) {
      const out = { tintK: 0, follow: 0, at: cursor };
      const e = smooth(0.0, 0.13, p) * (1 - smooth(0.93, 1, p)); deck.visible = e > 0.005;
      if (deck.visible) {
        const step = clamp(Math.floor(p * 5), 0, 4), within = p * 5 - step, m = step === 0 ? 0 : step === 1 ? (within < 0.45 ? 1 : 2) : step + 1;
        say(m); want.set(MODES[m][0]); tint.lerp(want, damp(dt, 6)); out.tintK = e;
        const game = m === 5, focus = m === 4;
        side.forEach((s, i) => {
          const k = smooth(i * 0.012, 0.11 + i * 0.012, p) * (1 - smooth(0.93, 1, p)), h = s.userData.home;
          s.position.lerpVectors(from, h, k); if (!game) s.position.y += Math.sin(t * 0.9 + i * 1.6) * 0.005; s.position.z += Math.sin(k * Math.PI) * 0.25;
          s.rotation.set((1 - k) * -1.1, s.userData.ry + (1 - k) * (i < 2 ? -1.4 : 1.4), 0); s.scale.setScalar(lerp(0.08, 1, k)); fade(s, k * (focus && i > 1 ? 0.28 : game && i === 2 ? 0.28 : 1)); s.userData.tint.color.copy(tint);
        });
        sources.forEach((s, i) => { const k = m === 2 ? smooth(0.45 + i * 0.08, 0.6 + i * 0.08, within) : 0; const u = s.userData; u.k = (u.k ?? 0) + (k - (u.k ?? 0)) * damp(dt, 9); s.position.lerpVectors(ORB, u.home, u.k); s.scale.setScalar(lerp(0.2, 1, u.k)); fade(s, u.k * e); u.tint.color.copy(tint); });
        const a = ask.userData; a.k = (a.k ?? 0) + ((m === 3 ? 1 : 0) - (a.k ?? 0)) * damp(dt, 9); ask.position.set(0, ORB.y, lerp(-0.05, 0.3, a.k)); ask.rotation.x = (1 - a.k) * -0.9; ask.scale.setScalar(lerp(0.3, 1, a.k)); fade(ask, a.k * e); a.tint.color.copy(tint);
        const f = ring.userData; f.k = (f.k ?? 0) + ((focus ? 1 : 0) - (f.k ?? 0)) * damp(dt, 8); ring.visible = clock.visible = f.k > 0.01; ring.material.opacity = clock.material.opacity = f.k * e; ring.scale.setScalar(lerp(1.6, 1, f.k)); ring.geometry.setDrawRange(0, Math.floor((ring.geometry.index.count * lerp(0.86, 0.5, within)) / 48) * 48);
        const g = pad.userData; g.k = (g.k ?? 0) + ((game ? 1 : 0) - (g.k ?? 0)) * damp(dt, 8); pad.visible = g.k > 0.01; pad.material.opacity = g.k * e; pad.scale.setScalar(lerp(0.4, 1, g.k));
        out.hide = Math.max(g.k, f.k * 0.75, a.k * 0.6) * e;
        title.material.opacity = e;
      }
      const v = smooth(0.0, 0.12, q) * (1 - smooth(0.9, 1, q)); point.visible = v > 0.005;
      if (point.visible) {
        sheet.scale.setScalar(lerp(0.3, 1, v)); sheet.position.set(at.x, lerp(1.0, at.y, v) + Math.sin(t * 0.8) * 0.004, at.z); sheet.rotation.set((1 - v) * -1.3, narrow ? 0 : -0.16, 0);
        screen.material.opacity = v; glow.material.opacity = v * 0.5;
        const d = smooth(0.34, 0.6, q);                     // how much of the circle is drawn
        trail.forEach(x => x.geometry.setDrawRange(0, Math.floor(d * 200) * 48)); trail.forEach(x => { x.visible = d > 0.001; });
        const go = smooth(0.1, 0.33, q), start = loop.getPointAt(0);
        if (d <= 0) arrow.position.lerpVectors(local(1040, 660, 0.02), start, go); else loop.getPointAt(Math.min(1, d), arrow.position);
        arrow.position.x += 0.016; arrow.position.y -= 0.024; arrow.position.z = 0.022;
        const got_k = smooth(0.62, 0.66, q) * (1 - smooth(0.72, 0.76, q)); got.position.copy(local(580, 690, 0.06)); got.scale.setScalar(lerp(0.5, 1, got_k)); fade(got, got_k * v);
        const l = smooth(0.66, 0.78, q); lens.position.copy(local(580, 440, 0.01)).lerp(tall ? tmp.set(0.21, 0.31, 0.12) : tmp.set(0.38, 0.17, 0.17), l); lens.scale.setScalar(lerp(0.9, 1.15, l)); lens.visible = l > 0.001; lens.material.opacity = smooth(0, 0.3, l) * v;
        const n = smooth(0.74, 0.86, q); answer.position.set(tall ? 0 : lerp(0.1, -0.2, n), tall ? lerp(-0.2, -0.38, n) : -0.17, lerp(0, 0.16, n)); answer.scale.setScalar(lerp(0.4, tall ? 1.4 : 1, n)); fade(answer, n * v);
        // Jarvis rides beside the pointer
        sheet.updateMatrixWorld(); cursor.copy(arrow.position); cursor.x += 0.075; cursor.y -= 0.01; cursor.z = 0.09; sheet.localToWorld(cursor);
        out.follow = smooth(0.0, 0.14, q) * (1 - smooth(0.88, 1, q));
      }
      return out;
    },
  };
}
