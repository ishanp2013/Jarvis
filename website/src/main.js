// One night with Jarvis: a single camera travels from the desk, out of the window, and into the morning as you scroll.
import * as THREE from 'three';
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/addons/postprocessing/RenderPass.js';
import { UnrealBloomPass } from 'three/addons/postprocessing/UnrealBloomPass.js';
import { OutputPass } from 'three/addons/postprocessing/OutputPass.js';
import { ShaderPass } from 'three/addons/postprocessing/ShaderPass.js';
import gsap from 'gsap';
import { ScrollTrigger } from 'gsap/ScrollTrigger';
import { SplitText } from 'gsap/SplitText';
import Lenis from 'lenis';
import { V, clamp, lerp, smooth, damp } from './util.js';
import { buildOrb, TEAM } from './orb.js';
import { buildRoom, loadModels, ORB, TOP } from './room.js';
import { buildCity, PHONE, SUN } from './city.js';
import { bus, showWho, WHO, block, type } from './ui.js';
import { buildDeck } from './deck.js';

gsap.registerPlugin(ScrollTrigger, SplitText);
const $ = (s, el = document) => el.querySelector(s), $$ = (s, el = document) => [...el.querySelectorAll(s)];
const html = document.documentElement, mobile = matchMedia('(max-width: 860px), (pointer: coarse)').matches;
const flat = (why) => { console.info('Showing the simple version:', why); html.classList.add('flat'); $('#loader')?.remove(); window.__gsapOff?.(); };

async function start() {
  const canvas = $('#gl'), loadNum = $('#load-num'); let shown = 0, target = 3;
  const tick = setInterval(() => { shown += (target - shown) * 0.2; loadNum.textContent = Math.round(shown); }, 40);
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: false, powerPreference: 'high-performance' });
  const gpu = (() => { const g = renderer.getContext(), x = g.getExtension('WEBGL_debug_renderer_info'); return x ? String(g.getParameter(x.UNMASKED_RENDERER_WEBGL)) : ''; })();
  const low = mobile || /intel|uhd|iris|swiftshader|basic render|mali|adreno/i.test(gpu);          // small graphics chips get fewer pixels and samples
  let W = innerWidth, H = innerHeight, dpr = low && !mobile ? Math.min(devicePixelRatio, Math.sqrt(720000 / (W * H))) : Math.min(devicePixelRatio, mobile ? 1.5 : 1.75);
  renderer.setPixelRatio(dpr); renderer.setSize(W, H, false);
  renderer.toneMapping = THREE.ACESFilmicToneMapping; renderer.toneMappingExposure = 1.12;
  renderer.shadowMap.enabled = true; renderer.shadowMap.type = THREE.PCFShadowMap;

  const [M] = await Promise.all([loadModels(p => { target = 5 + p * 75; }), document.fonts.load('600 40px Saira'), document.fonts.load('700 40px Saira')]);
  const scene = new THREE.Scene(), camera = new THREE.PerspectiveCamera(36, W / H, 0.03, 900);
  // reflections: a dark room with a few soft lights, baked once
  const envS = new THREE.Scene(); envS.background = new THREE.Color('#06070a');
  for (const [c, k, w, h, x, y, z] of [['#ffc891', 9, 3, 1.6, 3, 3, 3], ['#8fb0ff', 4, 4, 2.4, 0, 2.2, -5], ['#ffdfb5', 3, 1.4, 4, -5, 1, 1], ['#ffb766', 5, 0.7, 0.7, -1.5, 2, 4]]) { const m = new THREE.Mesh(new THREE.PlaneGeometry(w, h), new THREE.MeshBasicMaterial({ color: new THREE.Color(c).multiplyScalar(k), side: THREE.DoubleSide })); m.position.set(x, y, z); m.lookAt(0, 0, 0); envS.add(m); }
  scene.environment = new THREE.PMREMGenerator(renderer).fromScene(envS, 0.03).texture; scene.environmentIntensity = 0.42;
  const hemi = new THREE.HemisphereLight('#7f93c4', '#3a2415', 0.32); scene.add(hemi);
  const outKey = new THREE.DirectionalLight('#ffd3a0', 0); outKey.position.set(5, 7, -2); outKey.target.position.copy(PHONE); scene.add(outKey, outKey.target);

  const R = buildRoom(scene, M, { mobile, low, renderer }), orb = buildOrb({ mobile: low }), C = buildCity(scene, { mobile: low });
  orb.group.position.copy(ORB); scene.add(orb.group);
  const deck = buildDeck(scene), fromScreen = V(0, 0, 0);
  target = 86; await new Promise(r => setTimeout(r, 30));

  const rt = new THREE.WebGLRenderTarget(W, H, { type: THREE.HalfFloatType, samples: low ? 2 : 4 }), composer = new EffectComposer(renderer, rt);
  composer.setPixelRatio(dpr); composer.setSize(W, H); composer.addPass(new RenderPass(scene, camera));
  const bloom = new UnrealBloomPass(new THREE.Vector2(W / 2, H / 2), 0.36, 0.6, 1.0); { const set = bloom.setSize.bind(bloom); bloom.setSize = (w, h) => set(w * 0.5, h * 0.5); bloom.setSize(W * dpr, H * dpr); } composer.addPass(bloom); composer.addPass(new OutputPass());
  const film = new ShaderPass({ uniforms: { tDiffuse: { value: null }, uT: { value: 0 }, uAb: { value: 0 }, uDim: { value: 0 } }, vertexShader: 'varying vec2 vUv; void main(){ vUv=uv; gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.); }',
    fragmentShader: `uniform sampler2D tDiffuse; uniform float uT,uAb,uDim; varying vec2 vUv; float h(vec2 p){ return fract(sin(dot(p,vec2(12.9898,78.233))+uT)*43758.5453); }
      void main(){ vec2 q=vUv-.5; float r2=dot(q,q); vec2 o=q*r2*(.006+uAb); vec3 c=vec3(texture2D(tDiffuse,vUv+o).r,texture2D(tDiffuse,vUv).g,texture2D(tDiffuse,vUv-o).b); c*=(1.-r2*.62)*(1.-uDim); c+=(h(vUv*vec2(1920.,1080.))-.5)*.026; gl_FragColor=vec4(c,1.); }` });
  composer.addPass(film);

  // ---------- the camera's journey: [chapter, progress, position, target, how far the subject moves aside]
  const scr = R.screen.localToWorld(V(0, 0, 0)), nrm = V(0, 0, 1).transformDirection(R.screen.matrixWorld), at = (d, x = 0, y = 0) => scr.clone().addScaledVector(nrm, d).add(V(x, y, 0));
  R.room.updateMatrixWorld(true); R.screen.getWorldPosition(scr); nrm.set(0, 0, 1).transformDirection(R.screen.matrixWorld);
  const KEYS = [
    ['hero', 0, V(-0.62, 1.52, 2.55), V(0.0, 1.13, 0), 0.19], ['hero', 1, V(-0.3, 1.42, 1.6), V(0, 1.22, 0), 0.19],
    ['voice', 0.15, V(0.02, 1.38, 1.12), V(0, 1.29, 0), 0.22], ['voice', 0.55, V(0.34, 1.56, 0.98), V(0, 1.28, 0), 0.22], ['voice', 0.95, V(-0.12, 1.44, 1.1), V(0, 1.27, 0), 0.22],
    ['team', 0.3, V(-0.2, 1.62, 1.72), V(0, 1.26, 0), 0.2], ['team', 0.85, V(0.25, 1.56, 1.62), V(0, 1.27, 0), 0.2],
    ['screen', 0.14, at(0.56, 0.02, 0.02), scr.clone(), 0.17], ['screen', 0.5, at(0.5, -0.05, 0), scr.clone().add(V(0.02, 0, 0)), 0.17], ['screen', 0.9, at(0.55, 0.06, 0.03), scr.clone(), 0.17],
    ['cockpit', 0.14, V(0, 1.4, 1.98), V(0, 1.33, 0), 0.19], ['cockpit', 0.5, V(-0.3, 1.45, 1.96), V(0, 1.33, 0), 0.2], ['cockpit', 0.9, V(0.3, 1.4, 1.95), V(0, 1.33, 0), 0.2],
    ['point', 0.14, V(0.1, 1.42, 1.72), V(0, 1.31, 0.05), -0.22], ['point', 0.55, V(-0.06, 1.36, 1.58), V(0, 1.3, 0.05), -0.22], ['point', 0.9, V(-0.2, 1.4, 1.74), V(0, 1.31, 0.05), -0.22],
    ['school', 0.16, V(-0.42, 1.5, 1.85), V(-0.64, 1.24, 0), -0.23], ['school', 0.5, V(-0.84, 1.46, 1.98), V(-0.65, 1.38, 0.05), -0.23], ['school', 0.9, V(-0.5, 1.44, 1.96), V(-0.65, 1.38, 0.06), -0.23],
    ['focus', 0.2, V(0.75, 1.56, 2.3), V(0.05, 1.12, 0), 0.2], ['focus', 0.85, V(-0.6, 1.66, 2.25), V(0.05, 1.12, 0), 0.2],
    ['phone', 0.08, V(0, 1.82, 0.7), V(0, 1.72, -4), 0], ['phone', 0.18, V(0, 1.78, -1.1), V(0, 1.7, -9), -0.06], ['phone', 0.34, V(0.6, 2.3, -4.7), V(0, 2.3, -9), -0.2],
    ['phone', 0.62, V(3.9, 2.5, -7.2), V(0, 2.32, -9), -0.21], ['phone', 0.92, V(3.1, 3.3, -13.4), V(-0.1, 2.35, -8.4), -0.21],
    ['features', 0.05, V(8, 9, -20), V(16, 5.5, -18), 0], ['features', 0.3, V(6, 13, -24), V(34, 4, -70), 0], ['features', 1, V(-4, 19, -26), V(24, 4, -90), 0],
    ['setup', 0.5, V(-10, 23, -24), V(16, 8, -90), 0], ['safe', 0.5, V(-5, 21, -18), V(24, 14, -90), 0], ['outro', 0.2, V(0, 14, -14), V(34, 15, -95), 0], ['outro', 1, V(1, 15.5, -20), V(36, 19.5, -100), 0],
  ];
  const chs = {}; $$('[data-ch]').forEach(el => { chs[el.dataset.ch] = { el, top: 0, len: 1 }; });
  let ys = [], cp, ct;
  const measure = () => { for (const k in chs) { const c = chs[k]; c.top = c.el.offsetTop; c.len = Math.max(1, c.el.offsetHeight - (c.el.classList.contains('flow') ? 0 : innerHeight)); } ys = KEYS.map(([k, p]) => chs[k].top + p * chs[k].len); };
  cp = new THREE.CatmullRomCurve3(KEYS.map(k => k[2]), false, 'centripetal'); ct = new THREE.CatmullRomCurve3(KEYS.map(k => k[3]), false, 'centripetal');
  const P = (k, y) => clamp((y - chs[k].top) / chs[k].len), pp = V(0, 0, 0), pt = V(0, 0, 0); let ps = 0;
  const path = (y) => { let i = 0; while (i < ys.length - 2 && y > ys[i + 1]) i++; const f = clamp((y - ys[i]) / Math.max(1, ys[i + 1] - ys[i])), u = (i + f) / (ys.length - 1); cp.getPoint(u, pp); ct.getPoint(u, pt); ps = lerp(KEYS[i][4], KEYS[i + 1][4], smooth(0, 1, f)); };
  measure();

  // ---------- smooth scrolling and the words
  const lenis = new Lenis({ lerp: 0.09 }); lenis.on('scroll', ScrollTrigger.update); gsap.ticker.lagSmoothing(0);
  const stepSets = [];
  const moveSteps = (y) => stepSets.forEach(([k, steps]) => {
    const c = chs[k], p = (y - c.top) / c.len, n = steps.length, lead = H / c.len;
    steps.forEach((s, i) => {
      const a = i ? smooth(i / n - 0.02, i / n + 0.045, p) : smooth(-0.45 * lead, 0.02, p), b = i < n - 1 ? smooth((i + 1) / n - 0.065, (i + 1) / n - 0.012, p) : smooth(0.97, 1 + 0.4 * lead, p), o = a * (1 - b);
      s.style.visibility = o < 0.01 ? 'hidden' : 'visible'; s.style.opacity = o; s.style.transform = o < 0.01 || o > 0.999 ? 'none' : `perspective(900px) translateY(${(1 - a) * 70 - b * 60}px) rotateX(${(1 - a) * -14}deg)`;
    });
  });
  const words = () => {
    $$('.flow h2, #outro h2, #team h2, #focus h2').forEach(el => { const s = new SplitText(el, { type: 'lines,words', linesClass: 'ln', mask: 'lines' }); gsap.from(s.words, { yPercent: 112, duration: 1.1, ease: 'expo.out', stagger: 0.05, scrollTrigger: { trigger: el, start: 'top 86%' } }); });
    for (const id of ['#voice', '#screen', '#cockpit', '#point', '#school', '#phone']) {
      const steps = $$(`${id} .step`);
      stepSets.push([id.slice(1), steps]);
    }
    for (const id of ['#hero', '#team', '#focus']) { const c = $(`${id} .copy`), k = id.slice(1); gsap.fromTo(c, { opacity: 1, y: 0 }, { opacity: 0, y: -70, ease: 'power1.in', immediateRender: false, scrollTrigger: { start: () => chs[k].top + chs[k].len * (k === 'hero' ? 0.45 : 0.93), end: () => chs[k].top + chs[k].len + innerHeight * 0.3, scrub: true, invalidateOnRefresh: true } }); }
    for (const id of ['#team', '#focus']) { const k = id.slice(1); gsap.from($$(`${id} .copy > *:not(h2)`), { autoAlpha: 0, y: 46, duration: 0.9, ease: 'expo.out', stagger: 0.09, scrollTrigger: { start: () => chs[k].top - innerHeight * 0.25, invalidateOnRefresh: true } }); }
    gsap.from('#list li', { autoAlpha: 0, y: 34, duration: 0.7, ease: 'expo.out', stagger: 0.035, scrollTrigger: { trigger: '#list', start: 'top 80%' } });
    $$('.do > li, .brain, #safe .wrap').forEach(el => gsap.from(el, { autoAlpha: 0, y: 80, rotateX: -10, transformPerspective: 1200, transformOrigin: '50% 100%', duration: 1.1, ease: 'expo.out', scrollTrigger: { trigger: el, start: 'top 88%' } }));
    gsap.from('#outro .copy > *:not(h2)', { autoAlpha: 0, y: 40, duration: 1, stagger: 0.1, ease: 'expo.out', scrollTrigger: { trigger: '#outro', start: 'top 30%' } });
  };

  // ---------- pointer
  const mouse = new THREE.Vector2(0, 0), ms = new THREE.Vector2(0, 0), ray = new THREE.Raycaster(), hint = $('#hint'), labels = $('#labels');
  let drag = null, down = null, hover = null, picked = -1, seen = false, speakT = 0, speakV = 0, thing = 0, mx = 0, my = 0, abandon = 0;
  const names = TEAM.map((t, i) => { const s = document.createElement('span'); s.textContent = WHO[i][0]; s.style.color = t.color; labels.append(s); return s; });
  const free = e => !e.target.closest?.('a,button,input,summary,.talk,.who,.wrap,header');
  addEventListener('pointermove', e => { seen = e.pointerType === 'mouse'; mx = e.clientX; my = e.clientY; mouse.set((mx / W) * 2 - 1, -(my / H) * 2 + 1); if (drag !== null) { orb.push((mx - drag) * 0.0011); drag = mx; } }, { passive: true });
  addEventListener('pointerdown', e => { mouse.set((e.clientX / W) * 2 - 1, -(e.clientY / H) * 2 + 1); down = free(e) ? [e.clientX, e.clientY] : null; if (down && cur === 'team') { drag = e.clientX; document.body.classList.add('grabbing'); } });
  addEventListener('pointerup', e => { drag = null; document.body.classList.remove('grabbing'); if (!down || Math.hypot(e.clientX - down[0], e.clientY - down[1]) > 7) return; probe(); if (!hover) return; if (hover.kind === 'team') { picked = hover.i; showWho(picked); } else if (hover.kind === 'orb') { orb.U.uPulse.value = 1; } else if (hover.kind === 'phone') ringPhone(); });
  addEventListener('pointercancel', () => { drag = null; document.body.classList.remove('grabbing'); });
  const probe = () => { ray.setFromCamera(mouse, camera); hover = null; const list = cur === 'phone' ? [C.hit] : ['hero', 'voice', 'team'].includes(cur) ? orb.hits : []; for (const h of ray.intersectObjects(list, false)) { const u = h.object.userData; if (u.kind === 'orb' && cur === 'team') continue; if (u.kind === 'team' && cur !== 'team') continue; hover = u; break; } };
  bus.addEventListener('speak', e => { speakT = e.detail; }); bus.addEventListener('pick', e => { picked = e.detail; orb.U.uPulse.value = 0.25; });
  bus.addEventListener('resize', () => { measure(); lenis.resize(); ScrollTrigger.refresh(); });

  $('#throw').addEventListener('click', () => { const i = thing++ % 4; R.throwAt(i); setTimeout(() => block(i), 950); });
  let audio = null, callT = 0;
  const chime = () => { audio ??= new AudioContext(); audio.resume(); [0, 0.18, 0.9, 1.08].forEach((d, i) => { const o = audio.createOscillator(), g = audio.createGain(), t = audio.currentTime + d; o.type = 'sine'; o.frequency.value = i % 2 ? 987 : 784; g.gain.setValueAtTime(0, t); g.gain.linearRampToValueAtTime(0.07, t + 0.015); g.gain.exponentialRampToValueAtTime(0.0004, t + 0.55); o.connect(g).connect(audio.destination); o.start(t); o.stop(t + 0.6); }); };
  function ringPhone() { if (callT > 0) return; callT = 7; C.setCall(null); C.buzz(); navigator.vibrate?.([200, 90, 200]); try { chime(); } catch { /* sound is a bonus */ } }
  $('#ring').addEventListener('click', ringPhone);

  // ---------- each frame
  let cur = 'hero', time = 0, prev = performance.now(), intro = 0, avg = 0, seenF = 0, warping = false, frames = 0, wasOut = null, tShadow = 0;
  const cam = V(-1.9, 2.3, 3.2), look = V(0, 1.05, 0), right = V(0, 0, 0), tmp = V(0, 0, 0), plane = new THREE.Plane(), sunAt = V(0, 0, 0), up = V(0, 1, 0), qa = new THREE.Quaternion(), mtx = new THREE.Matrix4();
  let pull = W < 861 ? 1.3 : 1, sh = 0.19, moved = 0;
  const order = Object.keys(chs), fogless = 0;
  function frame() {
    const now = performance.now(), raw = (now - prev) / 1000, dt = Math.min(raw, 0.05); prev = now; time += dt; const t = time, y = lenis.scroll;
    cur = order.reduce((a, k) => (y >= chs[k].top - H * 0.5 ? k : a), 'hero');
    const pV = P('voice', y), pT = P('team', y), pS = P('screen', y), pL = P('school', y), pF = P('focus', y), pP = P('phone', y), pC = P('cockpit', y), pQ = P('point', y), pFe = P('features', y), pSe = P('setup', y), pSa = P('safe', y), pO = P('outro', y);

    moveSteps(y); path(y); const k = damp(dt, intro < 1 ? 1.9 : 6); cam.lerp(pp, k); look.lerp(pt, k); sh += (ps - sh) * k; ms.lerp(mouse, damp(dt, 4));
    right.subVectors(look, cam); const far = Math.min(right.length(), 6); right.normalize().cross(up).normalize();
    const calm = cur === 'screen' ? 0.35 : 1; const back = W < 861 ? { hero: 1.3, voice: 1.5, team: 1.6, screen: 1.75, cockpit: 1.65, point: 1.75, school: 1.75, focus: 1.45, phone: 1 + 0.45 * smooth(0.2, 0.4, pP) }[cur] ?? 1 : 1; pull += (back - pull) * damp(dt, 5); camera.position.copy(look).addScaledVector(tmp.subVectors(cam, look), pull).addScaledVector(right, ms.x * 0.055 * far * calm).addScaledVector(up, ms.y * 0.032 * far * calm); camera.lookAt(look);
    const narrow = W < 861; camera.fov = narrow ? 48 : lerp(36, 40, smooth(0.05, 0.2, pP)); camera.setViewOffset(W, H, narrow ? 0 : -sh * W, narrow && cur !== 'outro' && !chs[cur].el.classList.contains('flow') ? H * 0.19 : 0, W, H);
    const outside = camera.position.z < -0.95; if (outside !== wasOut) { wasOut = outside; R.room.visible = !outside; C.home.visible = outside; }

    // Jarvis: sphere, voice, team, and at the end the sun
    speakT = Math.max(0, speakT - dt); const talkS = smooth(0.18, 0.3, pV) * (1 - smooth(0.93, 1, pV));
    const chatter = (0.45 + 0.55 * Math.sin(t * 9) * Math.sin(t * 5.3 + 1)) * (0.55 + 0.45 * Math.sin(t * 1.7)); speakV += ((speakT > 0 ? 0.55 + 0.45 * Math.abs(chatter) : talkS * 0.42 * Math.abs(chatter)) - speakV) * damp(dt, 9);
    const u = orb.U; u.uVoice.value = speakV * (1 - u.uSplit.value); u.uWave.value = talkS; const sp = smooth(0.02, 0.3, pT) * (1 - smooth(0.0, 0.1, pS)); u.uSplit.value += (sp - u.uSplit.value) * damp(dt, 7);
    const rise = smooth(0.0, 0.75, pO), sunny = pSa > 0.55 || pO > 0; const dim = cur === 'screen' ? 1 - smooth(0.02, 0.12, pS) * (1 - smooth(0.94, 1, pS)) * 0.93 : 1;
    u.uSunK.value = sunny ? 1 : 0; C.U.uSunY.value = lerp(-0.1, 0.17, rise); if (sunny) { sunAt.copy(SUN).multiplyScalar(150); sunAt.y = lerp(-26, 30, rise); sunAt.add(tmp.set(0, 0, -10)); orb.group.position.copy(sunAt); orb.group.scale.setScalar(95); orb.group.lookAt(camera.position); }
    else { const mv = smooth(0.0, 0.16, pL) * (1 - smooth(0.0, 0.14, pF)); orb.group.position.set(lerp(ORB.x, -0.65, mv), lerp(ORB.y, 1.42, mv) + Math.sin(mv * Math.PI) * 0.12, lerp(ORB.z, -0.02, mv)); moved = mv; orb.group.position.y += Math.sin(t * 0.9) * 0.008; orb.group.scale.setScalar(1 - moved * 0.32); orb.group.rotation.set(-ms.y * 0.16 * (1 - sp), ms.x * 0.24 * (1 - sp), 0); }
    R.screen.getWorldPosition(fromScreen);
    const D = deck.update(t, dt, pC, pQ, fromScreen, W < 861);
    u.uTintK.value += (D.tintK - u.uTintK.value) * damp(dt, 6); u.uTint.value.copy(deck.tint);
    if (D.follow > 0 && !sunny) { orb.group.position.lerp(D.at, D.follow); orb.group.scale.multiplyScalar(lerp(1, 0.3, D.follow)); }
    orb.group.visible = sunny || !outside; u.uShow.value += ((sunny ? 1 : dim * (1 - smooth(0.0, 0.07, pP)) * (1 - (D.hide || 0) * 0.85)) - u.uShow.value) * damp(dt, 7); orb.light.distance = sunny ? 0 : 5; orb.light.visible = !sunny;
    u.uPx.value = R.dust.material.uniforms.uPx.value = H * dpr * 0.9;
    ray.setFromCamera(ms, camera); if (seen && !outside) { plane.setFromNormalAndCoplanarPoint(tmp.subVectors(camera.position, orb.group.position).normalize(), orb.group.position); if (ray.ray.intersectPlane(plane, tmp)) u.uMouse.value.copy(tmp); } else u.uMouse.value.set(99, 99, 99);
    if (seen && frames % 2 === 0) probe(); else if (!seen && drag === null) hover = null;
    document.body.classList.toggle('hot', !!hover); document.body.classList.toggle('grab', cur === 'team' && !hover);
    const pick = hover?.kind === 'team' ? hover.i : picked; if (cur !== 'team' && picked >= 0 && pT <= 0) picked = -1; orb.update(t, dt, cur === 'team' ? pick : -1, drag !== null);
    names.forEach((s, i) => { const on = sp * (1 - smooth(0.93, 1, pT)); if (on < 0.02) { s.style.opacity = 0; return; } orb.minis[i].getWorldPosition(tmp); tmp.y -= 0.095; tmp.project(camera); s.style.transform = `translate(${(tmp.x * 0.5 + 0.5) * W}px,${(-tmp.y * 0.5 + 0.5) * H}px) translate(-50%,-50%)`; s.style.opacity = on * (pick < 0 || pick === i ? 1 : 0.5); });
    const tip = hover?.kind === 'orb' ? 'Give him a poke' : hover?.kind === 'phone' && callT <= 0 ? 'Ring it' : ''; if (tip) { hint.textContent = tip; hint.style.transform = `translate(${mx + 18}px,${my + 18}px)`; } hint.style.opacity = tip ? 1 : 0;

    // the room
    if (R.room.visible) {
      R.setShot(cur === 'screen' ? Math.min(3, Math.floor(pS * 4)) : cur === 'focus' ? 2 : 0);
      R.update(t, dt, { school: pL, focus: pF, work: 1 }); R.cone.material.uniforms.uK.value = u.uShow.value * (1 - sp * 0.6) * (1 - moved) * (1 - D.follow) * (1 - D.tintK * 0.7);
      const fo = smooth(0.05, 0.3, pF) * (1 - smooth(0.9, 1, pF)); R.lamp.intensity = lerp(9, 5, fo) * intro; R.globe.intensity = lerp(1.6, 0.35, fo) * intro;  R.moon.intensity = lerp(1.1, 1.9, fo);
      if (cur === 'focus' && pF > 0.3 && pF < 0.9) { abandon += dt; if (abandon > 3.4) { abandon = 0; const i = thing++ % 4; R.throwAt(i); } } else abandon = 2.4;
      const moving = (cur === 'school' || cur === 'focus' || frames < 40); tShadow += dt; renderer.shadowMap.autoUpdate = false; if ((moving && !(low && frames % 2)) || tShadow > 1.5) { renderer.shadowMap.needsUpdate = true; tShadow = 0; }
    }

    // outside
    const wake = smooth(0.25, 1, pFe) * 0.35 + pSe * 0.3 + pSa * 0.15 + rise * 0.2; C.U.uDawn.value = wake; C.link.uniforms.uK.value = smooth(0.4, 0.62, pP);
    C.phone.visible = pP > 0.02 && pFe < 0.4; if (C.phone.visible) { mtx.lookAt(camera.position, PHONE, up); qa.setFromRotationMatrix(mtx); C.phone.quaternion.slerp(qa, damp(dt, 5)); C.body.rotation.y = lerp(0.95, -0.24, smooth(0.16, 0.44, pP)) - ms.x * 0.12; C.body.rotation.x = ms.y * 0.08; }
    scene.environmentIntensity = outside ? 1.1 : 0.42; const flow = chs[cur].el.classList.contains('flow') ? 1 : 0; film.uniforms.uDim.value += (flow * 0.42 - film.uniforms.uDim.value) * damp(dt, 3); outKey.intensity = outside ? lerp(2.6, 1.2, wake) : 0; C.mote.intensity = 14 * C.link.uniforms.uK.value; hemi.intensity = outside ? 0.9 : 0.32;
    if (callT > 0) { const b = callT; callT -= dt; if (b > 4.6 && callT <= 4.6) C.setCall('“Your science essay is ready, sir. It’s due tomorrow.”'); if (callT <= 0) C.setCall(null); }
    C.update(t, dt, cur === 'phone' || pP > 0.9);
    bloom.strength = lerp(0.42, 0.3, wake) + u.uPulse.value * 0.25; film.uniforms.uT.value = (t * 7.13) % 10; film.uniforms.uAb.value = Math.min(0.03, Math.abs(lenis.velocity) * 0.0004); renderer.toneMappingExposure = lerp(1.12, 1.0, wake);
    composer.render(dt); frames++;
    if (frames > 40 && raw < 0.4 && !warping) { avg += raw; if (++seenF === 40) { const ms = (avg / 40) * 1000; if (ms > 24 && dpr > 0.5) { dpr = Math.max(0.5, dpr * clamp(Math.sqrt(19 / ms), 0.6, 0.92)); resize(); } avg = 0; seenF = 0; } }
  }
  function resize() { W = innerWidth; H = innerHeight; renderer.setPixelRatio(dpr); renderer.setSize(W, H, false); composer.setPixelRatio(dpr); composer.setSize(W, H); camera.aspect = W / H; }
  let lastW = W; addEventListener('resize', () => { if (mobile && innerWidth === lastW && Math.abs(innerHeight - H) < 140) return; lastW = innerWidth; resize(); measure(); ScrollTrigger.refresh(); });

  words(); addEventListener('load', () => { measure(); ScrollTrigger.refresh(); });
  await renderer.compileAsync(scene, camera); C.home.visible = true; await renderer.compileAsync(scene, camera); target = 100; frame();
  await new Promise(r => setTimeout(r, 260)); clearInterval(tick); loadNum.textContent = 100; measure(); ScrollTrigger.refresh();
  gsap.to('.load-core', { scale: 26, duration: 1.1, ease: 'expo.in', overwrite: true }); gsap.to('#loader', { autoAlpha: 0, duration: 0.55, delay: 0.75, onComplete: () => $('#loader').remove() });
  gsap.from('#hero .w > span', { yPercent: 115, duration: 1.25, ease: 'expo.out', stagger: 0.1, delay: 1 }); gsap.from('#hero .fade', { autoAlpha: 0, y: 26, duration: 1, ease: 'expo.out', stagger: 0.1, delay: 1.45 });
  gsap.to({ v: 0 }, { v: 1, duration: 2.6, delay: 0.6, ease: 'power2.inOut', onUpdate() { intro = this.targets()[0].v; } }); setTimeout(() => { orb.U.uPulse.value = 1; }, 1000);
  let on = true; document.addEventListener('visibilitychange', () => { on = !document.hidden; prev = performance.now(); });
  gsap.ticker.add(s => { lenis.raf(s * 1000); if (on) frame(); });
  $$('a[href^="#"]').forEach(a => a.addEventListener('click', e => { const id = a.getAttribute('href').slice(1), c = chs[id]; if (!c) return; e.preventDefault(); lenis.scrollTo(id === 'hero' ? 0 : c.el.classList.contains('flow') ? c.top + 40 : c.top + c.len * 0.1, { duration: 2.4 }); history.replaceState(null, '', `#${id}`); }));
  if (location.hash && chs[location.hash.slice(1)]) { const c = chs[location.hash.slice(1)]; lenis.scrollTo(c.top + 40, { immediate: true }); }
  if (DEBUG) window.__j = { go: (k, p) => { const Y = chs[k].top + chs[k].len * p; lenis.scrollTo(Y, { immediate: true, force: true }); ScrollTrigger.update(); }, warp: (n = 90) => { warping = true; for (let i = 0; i < n; i++) { prev -= 33; frame(); } warping = false; }, R, C, orb, camera, renderer, scene, chs, lenis, composer, bloom, film, setDpr: d => { dpr = d; resize(); } };
}

const ok = (() => { try { return !!document.createElement('canvas').getContext('webgl2'); } catch { return false; } })();
if (matchMedia('(prefers-reduced-motion: reduce)').matches) flat('reduced motion'); else if (!ok) flat('no WebGL 2'); else start().catch(e => { console.error(e); flat('3D could not start'); });
