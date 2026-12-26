// The room: real scanned models (Poly Haven, CC0) around a laptop built here, lit by one lamp, the moon and Jarvis.
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { MeshoptDecoder } from 'three/addons/libs/meshopt_decoder.module.js';
import { RoundedBoxGeometry } from 'three/addons/geometries/RoundedBoxGeometry.js';
import { NOISE, V, clamp, lerp, smooth, canvasTex, rng } from './util.js';

export const TOP = 0.787;                      // the desk's surface
export const ORB = V(0, 1.3, 0.02);
export const WIN = { x: 1.4, y0: 1.02, y1: 2.42, z: -0.8 };
const MODELS = ['metal_office_desk', 'desk_lamp_arm_01', 'mid_century_lounge_chair', 'gamepad', 'gaming_console', 'book_encyclopedia_set_01', 'alarm_clock_01', 'potted_plant_02', 'potted_plant_04', 'stationery_supplies', 'boombox', 'steel_frame_shelves_03', 'television_02', 'modern_ceiling_lamp_01', 'binder_notebook'];

export async function loadModels(onProgress) {
  const gl = new GLTFLoader(); gl.setMeshoptDecoder(MeshoptDecoder);
  let done = 0; const out = {};
  await Promise.all(MODELS.map(async (n) => { out[n] = (await gl.loadAsync(`models/${n}.glb`)).scene; onProgress(++done / MODELS.length); }));
  return out;
}

export function buildRoom(scene, M, { mobile, low, renderer }) {
  const room = new THREE.Group(); scene.add(room);
  const aniso = Math.min(low ? 4 : 8, renderer.capabilities.getMaxAnisotropy());
  const tl = new THREE.TextureLoader();
  const tex = (n, rx, ry, srgb) => { const t = tl.load(`tex/${n}.webp`); t.wrapS = t.wrapT = THREE.RepeatWrapping; t.repeat.set(rx, ry); t.anisotropy = aniso; if (srgb) t.colorSpace = THREE.SRGBColorSpace; return t; };
  const put = (n, x, y, z, ry = 0, s = 1, cast = true) => { const g = M[n]; g.position.set(x, y, z); g.rotation.y = ry; g.scale.multiplyScalar(s); g.traverse(o => { if (o.isMesh) { o.castShadow = cast; o.receiveShadow = true; if (o.material.map) o.material.map.anisotropy = aniso; } }); room.add(g); return g; };

  // ---- shell
  const floorM = new THREE.MeshStandardMaterial({ map: tex('herringbone_parquet_Diffuse', 4, 3, true), normalMap: tex('herringbone_parquet_nor_gl', 4, 3), roughnessMap: tex('herringbone_parquet_Rough', 4, 3), color: '#6a4f3e', roughness: 0.9 });
  const floor = new THREE.Mesh(new THREE.PlaneGeometry(8, 6), floorM); floor.rotation.x = -Math.PI / 2; floor.position.set(0.3, 0, 2.2); floor.receiveShadow = true; room.add(floor);
  const wallM = (rx, ry) => new THREE.MeshStandardMaterial({ map: tex('painted_plaster_wall_Diffuse', rx, ry, true), normalMap: tex('painted_plaster_wall_nor_gl', rx, ry), roughnessMap: tex('painted_plaster_wall_Rough', rx, ry), color: '#59626f', roughness: 1 });
  const wall = (w, h, x, y, z, ry, d = 0.16) => { const m = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), wallM(w / 1.7, h / 1.7)); m.position.set(x, y, z); m.rotation.y = ry; m.receiveShadow = true; m.castShadow = true; room.add(m); };
  const zW = WIN.z - 0.08, X0 = -3.6, X1 = 4.3, HH = 2.8;
  wall(-WIN.x - X0, HH, (X0 - WIN.x) / 2, HH / 2, zW, 0); wall(X1 - WIN.x, HH, (X1 + WIN.x) / 2, HH / 2, zW, 0);
  wall(WIN.x * 2, WIN.y0, 0, WIN.y0 / 2, zW, 0); wall(WIN.x * 2, HH - WIN.y1, 0, (HH + WIN.y1) / 2, zW, 0);
  wall(6, HH, X0, HH / 2, 2.2, Math.PI / 2); wall(6, HH, X1, HH / 2, 2.2, Math.PI / 2);
  const ceil = new THREE.Mesh(new THREE.PlaneGeometry(8, 6), new THREE.MeshStandardMaterial({ color: '#3a3f48', roughness: 1 })); ceil.rotation.x = Math.PI / 2; ceil.position.set(0.3, HH, 2.2); room.add(ceil);
  const skirt = new THREE.Mesh(new THREE.BoxGeometry(7.9, 0.1, 0.02), new THREE.MeshStandardMaterial({ color: '#2f343c', roughness: 0.6 })); skirt.position.set(0.35, 0.05, -0.79); room.add(skirt);

  // ---- window frame, open in the middle so the camera can leave
  const frameM = new THREE.MeshStandardMaterial({ color: '#1b1d21', roughness: 0.45, metalness: 0.6 });
  const bar = (w, h, x, y, d = 0.07, z = -0.84) => { const b = new THREE.Mesh(new RoundedBoxGeometry(w, h, d, 2, 0.008), frameM); b.position.set(x, y, z); b.castShadow = true; room.add(b); };
  const wy = (WIN.y0 + WIN.y1) / 2, wh = WIN.y1 - WIN.y0;
  bar(0.05, wh, -WIN.x, wy); bar(0.05, wh, WIN.x, wy); bar(WIN.x * 2, 0.05, 0, WIN.y0); bar(WIN.x * 2, 0.05, 0, WIN.y1); bar(0.035, wh, -0.62, wy); bar(0.035, wh, 0.62, wy);
  const sill = new THREE.Mesh(new RoundedBoxGeometry(3, 0.035, 0.2, 2, 0.01), new THREE.MeshStandardMaterial({ color: '#77695b', roughness: 0.7 })); sill.position.set(0, WIN.y0 - 0.02, -0.74); sill.receiveShadow = true; sill.castShadow = true; room.add(sill);

  // ---- furniture and things
  put('metal_office_desk', 0, 0, 0);
  M.metal_office_desk.traverse(o => { if (o.isMesh) { o.material.color.set('#b9bec8'); o.material.envMapIntensity = 0.8; o.material.metalness = 0.25; o.material.roughnessMap = null; o.material.roughness = 0.62; } });
  put('mid_century_lounge_chair', -1.75, 0, 0.95, 0.75);
  put('potted_plant_02', -1.72, 0, -0.28, 0.6, 1.12);
  put('steel_frame_shelves_03', 2.55, 0, -0.4, 0);
  put('modern_ceiling_lamp_01', -1.6, 1.62, 0.9, 0);
  put('desk_lamp_arm_01', 0.86, TOP + 0.075, -0.3, 2.45, 0.92);
  put('alarm_clock_01', 0.5, TOP, -0.2, -0.35);
  put('potted_plant_04', -0.42, WIN.y0, -0.73, 0.4, 0.75);
  put('binder_notebook', 0.38, TOP + 0.002, 0.24, -0.32, 0.85);

  // pencils: the cup stands up, the rest lie about
  const st = M.stationery_supplies; const pieces = [];
  st.updateMatrixWorld(true); st.traverse(o => { if (o.isMesh) pieces.push(o); });
  const loose = (o, x, y, z, rx, ry, rz) => { const p = new THREE.Group(); const b = new THREE.Box3().setFromObject(o), c = b.getCenter(V(0, 0, 0)); o.geometry = o.geometry.clone().applyMatrix4(o.matrixWorld); o.position.set(-c.x, -c.y, -c.z); o.quaternion.identity(); o.scale.set(1, 1, 1); o.removeFromParent(); p.add(o); o.castShadow = o.receiveShadow = true; p.position.set(x, y, z); p.rotation.set(rx, ry, rz); room.add(p); return p; };
  const by = (n) => pieces.find(o => o.name.endsWith(n));
  const cup = V(-0.33, TOP + 0.042, -0.24); loose(by('pencilcup'), cup.x, cup.y, cup.z, 0, 0.5, 0);
  [['pencil_new_a', 0.2, 0.3], ['pencil_used', -0.18, 1.6], ['pen_blue', 0.12, 2.9], ['pencil_old', -0.1, 4.2]].forEach(([n, lean, a]) => { const q = by(n); if (q) loose(q, cup.x + Math.cos(a) * 0.014, cup.y + 0.05, cup.z + Math.sin(a) * 0.014, 0, a, Math.PI / 2 + lean); });
  const pen = by('pen_fancy'); if (pen) loose(pen, 0.33, TOP + 0.026, 0.27, 0, 0.5, 0);

  // ---- books: twenty separate volumes, so they can lift off
  const set = M.book_encyclopedia_set_01, books = [];
  set.updateMatrixWorld(true); const vols = []; set.traverse(o => { if (/book\d\d$/.test(o.name)) vols.push(o); });
  vols.sort((a, b) => a.name.localeCompare(b.name)).slice(0, 14).forEach((o, i) => {
    const b = new THREE.Box3().setFromObject(o), c = b.getCenter(V(0, 0, 0)), p = new THREE.Group(); p.attach(o); o.position.sub(c);
    p.userData = { home: V(-0.93 + b.min.x + (b.max.x - b.min.x) / 2 + 0.02, TOP + 0.1185, -0.14), i }; p.position.copy(p.userData.home);
    o.traverse(q => { if (q.isMesh) q.castShadow = q.receiveShadow = true; }); room.add(p); books.push(p);
  });

  // ---- the laptop
  const lap = new THREE.Group(); lap.position.set(0, TOP, 0.02); room.add(lap);
  const alu = new THREE.MeshStandardMaterial({ color: '#3a3d44', metalness: 0.85, roughness: 0.38 }), dark = new THREE.MeshStandardMaterial({ color: '#0c0d0f', roughness: 0.55, metalness: 0.2 });
  const base = new THREE.Mesh(new RoundedBoxGeometry(0.352, 0.0135, 0.242, 5, 0.006), alu); base.position.set(0, 0.0095, 0.03); base.castShadow = base.receiveShadow = true; lap.add(base);
  const well = new THREE.Mesh(new THREE.PlaneGeometry(0.306, 0.108), dark); well.rotation.x = -Math.PI / 2; well.position.set(0, 0.0164, -0.012); lap.add(well);
  const keysTex = canvasTex(1024, 380, (g, w, h) => {
    g.fillStyle = '#000'; g.fillRect(0, 0, w, h); g.fillStyle = '#ffd9a0'; g.textAlign = 'center'; g.textBaseline = 'middle'; g.font = '500 30px Saira, sans-serif';
    ['1234567890-=', 'QWERTYUIOP[]', 'ASDFGHJKL;\'', 'ZXCVBNM,./'].forEach((row, r) => [...row].forEach((ch, i) => g.fillText(ch, (1.62 + i + [0, 0.5, 0.75, 1.25][r]) * (w / 15), (r + 1.5) * (h / 6))));
  });
  const keyGeo = new RoundedBoxGeometry(1, 1, 1, 2, 0.12), rows = [15, 14, 14, 13, 12, 0], kU = 0.302 / 15, kV = 0.104 / 6, list = [];
  for (let r = 0; r < 5; r++) { const n = rows[r], w = 0.302 / n; for (let i = 0; i < n; i++) list.push([-0.151 + (i + 0.5) * w, -0.012 - 0.052 + (r + 0.5) * kV, w - 0.0026, kV - 0.0026]); }
  let x = -0.151; for (const w of [1.2, 1.1, 1.1, 1.3, 5.6, 1.3, 1.1, 1.1, 1.2]) { list.push([x + w * kU / 2, -0.012 - 0.052 + 5.5 * kV, w * kU - 0.0026, kV - 0.0026]); x += w * kU; }
  const keys = new THREE.InstancedMesh(keyGeo, new THREE.MeshStandardMaterial({ color: '#17181b', roughness: 0.62 }), list.length), km = new THREE.Matrix4();
  list.forEach(([kx, kz, w, d], i) => { km.makeScale(w, 0.0022, d); km.setPosition(kx, 0.0172, kz); keys.setMatrixAt(i, km); }); lap.add(keys);
  const legends = new THREE.Mesh(new THREE.PlaneGeometry(0.302, 0.104), new THREE.MeshBasicMaterial({ map: keysTex, blending: THREE.AdditiveBlending, transparent: true, opacity: 0.55, depthWrite: false })); legends.rotation.x = -Math.PI / 2; legends.position.set(0, 0.0186, -0.012); lap.add(legends);
  const pad = new THREE.Mesh(new RoundedBoxGeometry(0.112, 0.001, 0.068, 2, 0.0005), new THREE.MeshStandardMaterial({ color: '#33363c', metalness: 0.7, roughness: 0.3 })); pad.position.set(0, 0.0166, 0.1); lap.add(pad);
  const lid = new THREE.Group(); lid.position.set(0, 0.017, -0.088); lid.rotation.x = -0.3; lap.add(lid);
  const lidB = new THREE.Mesh(new RoundedBoxGeometry(0.352, 0.228, 0.006, 5, 0.003), alu); lidB.position.set(0, 0.114, 0); lidB.castShadow = true; lid.add(lidB);
  const bez = new THREE.Mesh(new THREE.PlaneGeometry(0.344, 0.221), new THREE.MeshPhysicalMaterial({ color: '#050506', roughness: 0.2, clearcoat: 0.6 })); bez.position.set(0, 0.1145, 0.0032); lid.add(bez);
  const shots = ['today', 'team', 'focus', 'settings'].map(n => { const t = tl.load(`img/${n}.webp`); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = aniso; return t; });
  const SU = { uA: { value: shots[0] }, uB: { value: shots[0] }, uMix: { value: 1 }, uTime: { value: 0 }, uGain: { value: 0.95 } };
  const screen = new THREE.Mesh(new THREE.PlaneGeometry(0.333, 0.208), new THREE.ShaderMaterial({ uniforms: SU,
    vertexShader: 'varying vec2 vUv; void main(){ vUv=uv; gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.); }',
    fragmentShader: `uniform sampler2D uA,uB; uniform float uMix,uTime,uGain; varying vec2 vUv; ${NOISE}
      void main(){ float edge=uMix*1.3-.15; float n=(vnoise(vec3(vUv*vec2(9.,26.),uTime*.8))-.5)*.16; float k=smoothstep(edge+.02,edge-.02,vUv.x+n); float band=exp(-pow((vUv.x+n-edge)*26.,2.))*step(.001,uMix)*step(uMix,.999);
        vec2 o=vec2(band*.02,0.); vec3 c=mix(texture2D(uA,vUv+o).rgb,texture2D(uB,vUv-o).rgb,k); c+=vec3(1.,.66,.28)*band*.7; gl_FragColor=vec4(c*uGain,1.); }` }));
  screen.position.set(0, 0.1155, 0.0042); lid.add(screen);
  let shot = 0;
  const setShot = (i) => { if (i === shot && SU.uMix.value >= 1) return; if (SU.uB.value !== shots[i]) { SU.uA.value = SU.uMix.value > 0.5 ? SU.uB.value : SU.uA.value; SU.uB.value = shots[i]; SU.uMix.value = 0; } shot = i; };
  // light cone from the laptop up to Jarvis
  const cone = new THREE.Mesh(new THREE.CylinderGeometry(0.2, 0.03, 0.42, 48, 1, true), new THREE.ShaderMaterial({ transparent: true, depthWrite: false, side: THREE.DoubleSide, blending: THREE.AdditiveBlending, uniforms: { uTime: SU.uTime, uK: { value: 1 } },
    vertexShader: 'varying vec2 vUv; varying vec3 vN,vE; void main(){ vUv=uv; vec4 mv=modelViewMatrix*vec4(position,1.); vN=normalize(normalMatrix*normal); vE=normalize(-mv.xyz); gl_Position=projectionMatrix*mv; }',
    fragmentShader: `uniform float uTime,uK; varying vec2 vUv; varying vec3 vN,vE; ${NOISE} void main(){ float f=pow(abs(dot(vN,vE)),1.6); float n=.6+.4*vnoise(vec3(vUv.x*26.,vUv.y*3.-uTime*.6,0.)); gl_FragColor=vec4(vec3(1.,.66,.28),f*n*pow(max(0.,1.-vUv.y),1.5)*.17*uK); }` }));
  cone.position.set(0, TOP + 0.24, 0.02); room.add(cone);

  // ---- prepared work: pages that come out of the books
  const pages = buildPages(room);

  // ---- distractions and the shield
  const things = [
    { g: put('television_02', 2.95, 1.31, -0.42, -0.25), name: 'YouTube' },
    { g: put('boombox', 1.95, 2.31, -0.38, 0.18, 0.9), name: 'Spotify' },
    { g: put('gaming_console', 2.0, 0.92, -0.3, 0.25), name: 'Steam' },
    { g: put('gamepad', 0.66, TOP + 0.002, 0.2, 0.5, 0.8), name: 'Rocket League' },
  ];
  things.forEach((d, i) => { d.home = d.g.position.clone(); d.rot = d.g.rotation.clone(); d.s0 = d.g.scale.clone(); d.t = 9; d.from = [V(1.5, 1.95, 0.55), V(0.1, 2.35, 0.8), V(1.45, 1.15, 0.9), V(0.6, 1.95, 1.25)][i]; });
  const impacts = Array.from({ length: 5 }, () => new THREE.Vector4(0, 1, 0, 9));
  const shU = { uTime: { value: 0 }, uK: { value: 0 }, uHit: { value: impacts } };
  const SR = 0.62, shieldPos = V(0, TOP + 0.02, 0.02);
  const shield = new THREE.Mesh(new THREE.SphereGeometry(SR, 72, 40, 0, Math.PI * 2, 0, Math.PI * 0.5), new THREE.ShaderMaterial({ uniforms: shU, transparent: true, depthWrite: false, side: THREE.DoubleSide, blending: THREE.AdditiveBlending,
    vertexShader: 'varying vec3 vO,vN,vE; void main(){ vO=normalize(position); vec4 mv=modelViewMatrix*vec4(position,1.); vN=normalize(normalMatrix*normal); vE=normalize(-mv.xyz); gl_Position=projectionMatrix*mv; }',
    fragmentShader: `uniform float uTime,uK; uniform vec4 uHit[5]; varying vec3 vO,vN,vE;
      float hex(vec2 p){ p=abs(p); return max(dot(p,normalize(vec2(1.,1.7320508))),p.x); }
      float cell(vec2 uv){ vec2 r=vec2(1.,1.7320508),h=r*.5; vec2 a=mod(uv,r)-h,b=mod(uv-h,r)-h; vec2 g=dot(a,a)<dot(b,b)?a:b; return .5-hex(g); }
      void main(){ float rim=pow(max(0.,1.-abs(dot(vN,vE))),2.4); vec2 uv=vec2(atan(vO.z,vO.x)*3.1831*1.6,acos(vO.y)*3.1831*1.9); float c=cell(uv*1.6); float ln=smoothstep(.055,.0,c);
        float hit=0.,fillh=0.; for(int i=0;i<5;i++){ float d=acos(clamp(dot(vO,normalize(uHit[i].xyz)),-1.,1.)); float t=uHit[i].w; float w=exp(-pow((d-t*1.5)*9.,2.))*exp(-t*2.6); hit+=w; fillh+=exp(-d*d*26.)*exp(-t*3.4); }
        float grow=smoothstep(uK*1.15,uK*1.15-.12,vO.y<0.?0.:acos(vO.y)/1.5708*-1.+1.); float edge=smoothstep(.0,.05,vO.y);
        vec3 cool=vec3(.42,.68,1.), gold=vec3(1.,.70,.32); float a=(rim*.55+ln*(.05+rim*.35)+hit*(.35+ln*1.6)+fillh*(.3+ln))*grow*uK; gl_FragColor=vec4(mix(cool,gold,clamp(hit*1.4+fillh*1.6,0.,1.))*(.8+hit),a*mix(.5,1.,edge)); }` }));
  shield.position.copy(shieldPos); shield.scale.set(1, 1.24, 0.72); shield.visible = false; room.add(shield);
  const tmp = V(0, 0, 0), hitP = V(0, 0, 0), out = V(0, 0, 0);
  function flight(d, u) {       // 0 at home, .46 at the shield, 1 back home
    const dir = tmp.copy(d.from).sub(shieldPos).normalize(); const pad = 0.17; hitP.set(dir.x * (SR + pad), dir.y * (SR * 1.24 + pad), dir.z * (SR * 0.72 + pad)).add(shieldPos); const sz = 1 - 0.42 * Math.sin(clamp(u * 1.0) * Math.PI); d.g.scale.copy(d.s0).multiplyScalar(sz); const y = -0.1;
    if (u < 0.46) { const k = u / 0.46, e = k * k * (3 - 2 * k), a = (1 - e) * (1 - e), b = 2 * (1 - e) * e, c = e * e; out.set(d.home.x * a + d.from.x * b + hitP.x * c, d.home.y * a + (d.from.y + 0.25) * b + (hitP.y + y * c) * c, d.home.z * a + d.from.z * b + hitP.z * c); }
    else { const k = (u - 0.46) / 0.54, e = 1 - Math.pow(1 - k, 2.2), far = d.from; out.set(lerp(hitP.x, far.x * 1.12, Math.min(1, e * 2)), lerp(hitP.y, far.y, Math.min(1, e * 2)), lerp(hitP.z, far.z * 1.1, Math.min(1, e * 2))); if (k > 0.35) out.lerp(d.home, smooth(0.35, 1, k)); }
    d.g.position.copy(out); const away = Math.sin(clamp(u) * Math.PI); d.g.rotation.set(d.rot.x + away * (0.7 + Math.sin(u * 9) * 0.5), d.rot.y + u * Math.PI * 2, d.rot.z + away * 0.5);
  }
  let hitI = 0; const strike = (d) => { const dir = d.from.clone().sub(shieldPos).normalize(); impacts[hitI].set(dir.x, dir.y, dir.z, 0); hitI = (hitI + 1) % 5; };

  // ---- light
  const lamp = new THREE.SpotLight('#ffbe7d', 9, 4.5, 0.86, 0.75, 1.7); lamp.castShadow = true; lamp.shadow.mapSize.set(low ? 1024 : 2048, low ? 1024 : 2048); lamp.shadow.bias = -0.0004; lamp.shadow.normalBias = 0.012; lamp.shadow.radius = 5; lamp.shadow.camera.near = 0.08;
  room.add(lamp, lamp.target);
  const bulb = new THREE.PointLight('#ffb067', 0.1, 1.6, 2); 
  const moon = new THREE.DirectionalLight('#8fb0ff', 1.5); moon.position.set(-2.6, 4.4, -4.2); moon.target.position.set(0.5, 0.2, 1.4); moon.castShadow = true; moon.shadow.mapSize.set(1024, 1024); Object.assign(moon.shadow.camera, { left: -3.5, right: 3.5, top: 3.5, bottom: -3.5, near: 0.5, far: 12 }); moon.shadow.bias = -0.0006; moon.shadow.normalBias = 0.02; room.add(moon, moon.target);
  const globe = new THREE.PointLight('#ffc488', 1.6, 5, 2); globe.position.set(-1.6, 1.85, 0.9); room.add(globe);
  const scr = new THREE.PointLight('#ffcf94', 0.16, 0.9, 2); scr.position.set(0, TOP + 0.14, 0.12); 
  const shelfL = new THREE.PointLight('#ffae66', 1.1, 2.6, 2); shelfL.position.set(2.5, 1.95, 0.5); 

  // dust in the lamp light
  const DN = mobile ? 160 : 420, dp = new Float32Array(DN * 3), r = rng(5); for (let i = 0; i < DN; i++) dp.set([r() * 4 - 2, 0.7 + r() * 1.7, r() * 2.6 - 0.6], i * 3);
  const dg = new THREE.BufferGeometry(); dg.setAttribute('position', new THREE.BufferAttribute(dp, 3));
  const dust = new THREE.Points(dg, new THREE.ShaderMaterial({ transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, uniforms: { uTime: SU.uTime, uPx: { value: 900 } },
    vertexShader: 'uniform float uTime,uPx; varying float vA; void main(){ vec3 p=position; p+=vec3(sin(uTime*.12+p.y*7.),sin(uTime*.1+p.x*9.),cos(uTime*.11+p.x*5.))*.09; vec4 mv=modelViewMatrix*vec4(p,1.); gl_Position=projectionMatrix*mv; gl_PointSize=clamp(uPx*.0035/-mv.z,1.,7.); vA=smoothstep(.15,.6,-mv.z)*(.4+.6*sin(p.x*40.)*sin(p.x*40.)); }',
    fragmentShader: 'varying float vA; void main(){ float d=length(gl_PointCoord-.5); gl_FragColor=vec4(1.,.8,.55,smoothstep(.5,0.,d)*vA*.2); }' })); room.add(dust);

  const lampHead = V(0.5, TOP + 0.5, 0); room.updateMatrixWorld(true);
  M.desk_lamp_arm_01.traverse(o => { if (o.isMesh && /light/.test(o.material.name)) { new THREE.Box3().setFromObject(o).getCenter(lampHead); o.castShadow = false; o.material.emissive.set('#ffce93'); o.material.emissiveMap = null; o.material.emissiveIntensity = 1.5; } });
  lamp.target.position.set(0.02, TOP, 0.12); lamp.position.copy(lampHead).add(lamp.target.position.clone().sub(lampHead).normalize().multiplyScalar(0.07)); bulb.position.copy(lampHead).add(V(-0.03, -0.1, 0.03));

  return {
    room, screen, lap, lid, setShot, SU, cone, dust, books, pages, things, shield, shU, lamp, bulb, moon, globe, scr, strike, flight, shelfL,
    throwAt(i) { things[i].t = 0; things[i].struck = false; },
    clock() { const now = new Date(), c = M.alarm_clock_01; c.traverse(o => { if (o.name === 'second_hand') o.rotation.z = 0; }); return now; },
    update(t, dt, { school, focus, work }) {
      SU.uTime.value = t; shU.uTime.value = t; SU.uMix.value = Math.min(1, SU.uMix.value + dt * 1.25);
      // books lift one after another, turn, hold, and settle
      const back = 1 - smooth(0.0, 0.5, focus);
      books.forEach((b, i) => {
        const h = b.userData.home, k = smooth(0.02 + i * 0.022, 0.28 + i * 0.022, school) * back * (1 - smooth(0.42 + i * 0.012, 0.62 + i * 0.012, school)), a = i * 0.62 + t * 0.1 + school * 1.8, R = 0.3 + (i % 3) * 0.09;
        b.position.set(lerp(h.x, -0.62 + Math.cos(a) * R, k), lerp(h.y, 1.1 + i * 0.058 + Math.sin(t * 0.8 + i) * 0.012, k) + Math.sin(k * Math.PI) * 0.1, lerp(h.z, 0.02 + Math.sin(a) * R * 0.8, k));
        b.rotation.set(k * (0.35 + Math.sin(i * 2.1) * 0.4), k * (-a + Math.PI / 2), k * Math.sin(i * 1.7) * 0.5);
      });
      pages.update(t, school, work * back);
      things.forEach((d, i) => { if (d.t < 2.3) { d.t += dt; const u = clamp(d.t / 2.3); flight(d, u); if (!d.struck && u >= 0.45) { d.struck = true; strike(d); } } else if (d.t < 9) { d.t = 9; d.g.position.copy(d.home); d.g.rotation.copy(d.rot); d.g.scale.copy(d.s0); } });
      impacts.forEach(v => { v.w = Math.min(9, v.w + dt); });
      shU.uK.value += (smooth(0.06, 0.3, focus) * (1 - smooth(0.88, 1, focus)) - shU.uK.value) * (1 - Math.exp(-dt * 6)); shield.visible = shU.uK.value > 0.01;
    },
  };
}

function buildPages(room) {
  const ink = '#2a221a', wrap = (g, s, x, y, w, lh) => { let l = ''; for (const q of s.split(' ')) { if (g.measureText(l + q).width > w) { g.fillText(l, x, y); y += lh; l = ''; } l += q + ' '; } g.fillText(l, x, y); return y + lh; };
  const slide = (bg, draw) => canvasTex(960, 540, (g, w, h) => { g.fillStyle = bg; g.fillRect(0, 0, w, h); draw(g, w, h); });
  const T = [
    [slide('#1d3b34', (g, w, h) => { g.fillStyle = '#e9c46a'; g.beginPath(); g.arc(w * 0.78, h * 0.44, 118, 0, 7); g.fill(); g.fillStyle = '#2f6b52'; g.beginPath(); g.moveTo(w * 0.42, h); g.quadraticCurveTo(w * 0.7, h * 0.42, w, h * 0.74); g.lineTo(w, h); g.fill(); g.fillStyle = '#f7f1e3'; g.font = '700 82px Saira'; g.fillText('Renewable', 64, 220); g.fillText('energy', 64, 306); g.font = '500 30px Saira'; g.fillText('Ten slides, with sources', 66, 374); }), 0.44, 0.2475],
    [slide('#f3eee3', (g, w, h) => { g.fillStyle = ink; g.font = '700 46px Saira'; g.fillText('Where the power comes from', 60, 96); [['Wind', 0.72, '#2f6b52'], ['Solar', 0.56, '#e0a11b'], ['Hydro', 0.86, '#3c7fb0'], ['Other', 0.3, '#a2563c']].forEach(([n, v, c], i) => { const x = 90 + i * 205; g.fillStyle = c; g.fillRect(x, 440 - v * 290, 130, v * 290); g.fillStyle = ink; g.font = '500 28px Saira'; g.fillText(n, x + 24, 486); }); g.font = '500 20px Saira'; g.fillStyle = '#7a6d5a'; g.fillText('Example slide', 780, 520); }), 0.4, 0.225],
    [canvasTex(620, 877, (g, w, h) => { g.fillStyle = '#fbf8f1'; g.fillRect(0, 0, w, h); g.fillStyle = ink; g.font = '700 42px Saira'; g.fillText('Photosynthesis', 58, 100); g.font = '500 25px Saira'; g.fillStyle = '#6a5c48'; g.fillText('Study notes', 58, 140); g.fillStyle = ink; let y = 208; for (const s of ['Plants use light to turn water and carbon dioxide into sugar and oxygen.', 'It happens in the chloroplasts, where chlorophyll absorbs light.', 'More light speeds it up, until something else runs short.']) y = wrap(g, s, 58, y, 500, 36) + 16; g.fillStyle = '#e8f0de'; g.fillRect(58, y + 6, 504, 150); g.fillStyle = '#38562c'; g.font = '700 26px Saira'; g.fillText('Test yourself', 82, y + 54); g.font = '500 25px Saira'; wrap(g, 'What limits the rate on a cold, sunny day?', 82, y + 94, 460, 34); }), 0.235, 0.332],
    [canvasTex(620, 877, (g, w, h) => { g.fillStyle = '#fbf8f1'; g.fillRect(0, 0, w, h); g.fillStyle = '#7b2d26'; g.fillRect(0, 0, w, 22); g.fillStyle = ink; g.font = '700 40px Saira'; g.fillText('Revision sheet', 58, 108); g.font = '500 25px Saira'; g.fillStyle = '#6a5c48'; g.fillText('Quadratics', 58, 148); g.fillStyle = ink; ['x² + 5x + 6 = 0', 'x² − 9 = 0', '2x² + 7x + 3 = 0', 'x² − 4x + 4 = 0'].forEach((s, i) => { g.font = '600 32px Saira'; g.fillText(`${i + 1}.  ${s}`, 58, 236 + i * 142); g.strokeStyle = '#d9cfbd'; g.lineWidth = 2; for (let k = 0; k < 2; k++) { g.beginPath(); g.moveTo(100, 280 + i * 142 + k * 36); g.lineTo(560, 280 + i * 142 + k * 36); g.stroke(); } }); }), 0.225, 0.318],
    [slide('#101820', (g, w, h) => { g.fillStyle = '#ff7a4d'; for (let i = 0; i < 9; i++) { g.globalAlpha = 0.25 + i * 0.08; g.beginPath(); g.moveTo(w * 0.62 - i * 15, h); g.lineTo(w * 0.77, h * 0.26 + i * 13); g.lineTo(w * 0.92 + i * 12, h); g.fill(); } g.globalAlpha = 1; g.fillStyle = '#fff3e4'; g.font = '700 84px Saira'; g.fillText('Volcanoes', 64, 246); g.font = '500 30px Saira'; g.fillText('Geography, example deck', 66, 304); }), 0.4, 0.225],
  ];
  const slots = [[-1.0, 1.64, 0.02, 0.26], [-0.32, 1.66, 0.0, -0.1], [-1.08, 1.27, 0.12, 0.34], [-0.21, 1.3, 0.1, -0.24], [-0.65, 1.13, 0.16, 0.06]];
  const back = new THREE.MeshStandardMaterial({ color: '#cfc6b6', roughness: 0.9, side: THREE.BackSide });
  const items = T.map(([t, w, h], i) => {
    const g = new THREE.Group(), geo = new THREE.PlaneGeometry(w, h, 18, 1); const p = geo.attributes.position, flat = p.array.slice();
    const front = new THREE.Mesh(geo, new THREE.MeshBasicMaterial({ map: t, color: new THREE.Color(0.8, 0.77, 0.72) })), b = new THREE.Mesh(geo, back); g.add(front, b); g.visible = false; room.add(g);
    return { g, geo, p, flat, w, slot: slots[i] };
  });
  return {
    items,
    update(t, school, show) {
      items.forEach((it, i) => {
        const k = smooth(0.4 + i * 0.06, 0.66 + i * 0.06, school) * show; it.g.visible = k > 0.004; if (!it.g.visible) return;
        const [sx, sy, z, ry] = it.slot, x = -0.65 + (sx + 0.65) * 0.84, y = 1.4 + (sy - 1.4) * 0.84; const e = k;
        it.g.position.set(lerp(-0.65, x, e), lerp(1.42, y, e) + Math.sin(e * Math.PI) * 0.14 + Math.sin(t * 0.7 + i * 1.4) * 0.006, lerp(-0.05, z, e));
        it.g.rotation.set((1 - e) * -1.2, ry + (1 - e) * 2.6, (1 - e) * 0.6); it.g.scale.setScalar(lerp(0.1, 0.84, e));
        const curl = (1 - e) * 5 + 0.16; for (let j = 0; j < it.p.count; j++) { const X = it.flat[j * 3]; it.p.setXYZ(j, Math.sin(X * curl) / curl, it.flat[j * 3 + 1], (1 - Math.cos(X * curl)) / curl); } it.p.needsUpdate = true;
      });
    },
  };
}
