// The night outside: an instanced city with lit windows, a sky that turns to dawn, our own building, and the phone.
import * as THREE from 'three';
import { RoundedBoxGeometry } from 'three/addons/geometries/RoundedBoxGeometry.js';
import { NOISE, V, rng, canvasTex } from './util.js';

export const GROUND = -34;
export const SUN = V(0.42, 0.0, -1).normalize();
export const PHONE = V(0, 2.3, -9);

export function buildCity(scene, { mobile }) {
  const U = { uDawn: { value: 0 }, uTime: { value: 0 }, uSun: { value: SUN }, uSunY: { value: -0.12 } };
  const skyFn = /* glsl */`
    vec3 skyCol(vec3 d,float dawn){ float h=clamp(d.y,-.15,1.); float s=max(dot(normalize(vec3(d.x,0.,d.z)+1e-4),uSun),0.);
      vec3 night=mix(vec3(.052,.045,.062),vec3(.006,.009,.022),smoothstep(-.05,.45,h)); night+=vec3(.10,.052,.02)*exp(-max(h,0.)*13.);
      vec3 low=mix(vec3(.13,.16,.27),vec3(.62,.27,.13),smoothstep(.1,.95,s)); vec3 day=mix(low,vec3(.045,.085,.19),smoothstep(-.02,.42,h)); vec3 sd=normalize(vec3(uSun.x,uSunY,uSun.z)); float g=max(dot(d,sd),0.); day+=vec3(1.,.42,.10)*(pow(g,12.)*.38+pow(g,90.)*.5);
      return mix(night,day,dawn); }`;
  const sky = new THREE.Mesh(new THREE.SphereGeometry(420, 40, 24), new THREE.ShaderMaterial({
    uniforms: U, side: THREE.BackSide, depthWrite: false,
    vertexShader: 'varying vec3 vD; void main(){ vD=normalize(position); vec4 p=projectionMatrix*mat4(mat3(viewMatrix))*vec4(position,1.); gl_Position=p.xyww; }',
    fragmentShader: `uniform float uDawn,uTime,uSunY; uniform vec3 uSun; varying vec3 vD; ${NOISE} ${skyFn}
      void main(){ vec3 d=normalize(vD); vec3 c=skyCol(d,uDawn);
        vec3 q=d*170.; vec3 id=floor(q); float st=hash3(id); float s=step(.9965,st)*smoothstep(.5,.1,length(fract(q)-.5))*(.6+.4*sin(uTime*2.+st*900.));
        c+=vec3(.75,.82,1.)*s*smoothstep(.04,.35,d.y)*(1.-uDawn);
        float cl=vnoise(vec3(d.x*5.,d.y*22.,d.z*5.+uTime*.01))*.6+vnoise(vec3(d.x*11.,d.y*46.,d.z*11.))*.4; cl=smoothstep(.52,.85,cl)*smoothstep(.0,.1,d.y)*smoothstep(.55,.15,d.y);
        c+=cl*mix(vec3(.012,.013,.022),vec3(.55,.26,.16),uDawn); gl_FragColor=vec4(c,1.); }`,
  }));
  sky.renderOrder = 12; sky.material.depthFunc = THREE.LessEqualDepth; sky.frustumCulled = false; scene.add(sky);

  const facade = (own) => new THREE.ShaderMaterial({
    uniforms: { ...U, uOwn: { value: own ? 1 : 0 } },
    vertexShader: `varying vec3 vW,vN; varying float vS; void main(){ vec4 p=vec4(position,1.); vec3 n=normal; vS=.37;
      #ifdef USE_INSTANCING
        p=instanceMatrix*p; vS=fract(instanceMatrix[3][0]*.731+instanceMatrix[3][2]*.417);
      #endif
      vec4 w=modelMatrix*p; vW=w.xyz; vN=n; gl_Position=projectionMatrix*viewMatrix*w; }`,
    fragmentShader: `uniform float uDawn,uTime,uOwn,uSunY; uniform vec3 uSun; varying vec3 vW,vN; varying float vS; ${NOISE} ${skyFn}
      void main(){ vec3 n=normalize(vN); vec3 v=normalize(vW-cameraPosition); float dist=length(vW-cameraPosition);
        vec3 base=mix(vec3(.020,.022,.030),vec3(.045,.040,.040),vS); float up=step(.5,n.y);
        float cx=abs(n.x)>.5?vW.z:vW.x; float ribbon=step(.62,fract(vS*23.))*(1.-uOwn); float cw=mix(mix(.8,1.45,fract(vS*7.)),2.4,uOwn), ch=mix(mix(1.55,2.1,fract(vS*17.)),3.1,uOwn); vec2 g=vec2(cx/cw,(vW.y-(${GROUND.toFixed(1)}))/ch); vec2 id=floor(g), f=fract(g);
        float aa=clamp(dist/190.,0.,1.); vec2 e=vec2(mix(.16+vS*.12,.035,ribbon),.26); float win=smoothstep(e.x-.03-aa*.2,e.x+.03+aa*.2,f.x)*smoothstep(1.-e.x+.03+aa*.2,1.-e.x-.03-aa*.2,f.x)*smoothstep(e.y-.03-aa*.2,e.y+.03+aa*.2,f.y)*smoothstep(.95+aa*.1,.88-aa*.1,f.y); win*=1.-up;
        float h=hash3(vec3(id,floor(vS*91.)+n.x*3.+n.z*5.)); float fl=hash3(vec3(id.y,floor(vS*77.),2.)); float lit=step(.74-.2*step(.82,fl),h);
        lit*=1.-uDawn*step(fract(h*13.),.75);
        vec3 lamp=mix(mix(vec3(1.,.46,.13),vec3(1.,.66,.32),fract(h*57.)),vec3(.5,.68,1.),step(.93,fract(h*31.))); float q=fract(h*113.); float inside=(.10+.9*q*q*q)*mix(.55,1.15,f.y)*mix(1.,smoothstep(.0,.04,abs(f.x-.3-.4*fract(h*71.))),.7)*(1.-.55*step(f.y,.42)*step(.5,fract(h*19.)));
        vec3 sunC=vec3(1.5,.70,.30); float sd=max(dot(n,normalize(uSun+vec3(0.,.12,0.))),0.); vec3 amb=skyCol(vec3(n.x*.8,.35+n.y*.4,n.z*.8),uDawn);
        vec3 c=base*(amb*4.2+vec3(.22))+base*sunC*sd*9.*uDawn;
        vec3 r=reflect(v,n); float fr=.10+.9*pow(max(0.,1.-abs(dot(v,n))),4.); c=mix(c,skyCol(normalize(vec3(r.x,abs(r.y)+.02,r.z)),uDawn)*.8,win*fr);
        c+=win*lit*lamp*inside*mix(.95,.5,uDawn); float roof=up*smoothstep(.2,.8,vnoise(vW*.9)); c+=base*roof*.8*(.3+uDawn*2.);
        float street=exp(-(vW.y-(${GROUND.toFixed(1)}))*.16); c+=vec3(.30,.15,.055)*street*(1.-uDawn*.7);
        float fog=1.-exp(-pow(dist*.0052,1.6)); c=mix(c,skyCol(vec3(v.x,max(v.y,.0)*.5+.01,v.z),uDawn),fog); gl_FragColor=vec4(c,1.); }`,
  });

  const N = mobile ? 560 : 1300, r = rng(42);
  const box = new THREE.BoxGeometry(1, 1, 1); box.translate(0, 0.5, 0);
  const city = new THREE.InstancedMesh(box, facade(false), N), m = new THREE.Matrix4();
  let k = 0;
  for (let tries = 0; k < N && tries < 20000; tries++) {
    const gx = Math.floor(r() * 44 - 22), gz = Math.floor(r() * 42 - 13), x = gx * 9.5 + (r() - 0.5) * 1.2, z = -30 - gz * 9.5 + (r() - 0.5) * 1.2;
    if (Math.abs(x) < 7 && z > -66 && z < -20) continue; if (z > -28 && Math.abs(x) < 19) continue; const near = z > -34 || (Math.abs(x) < 20 && z > -44);                                     // an avenue straight ahead of the window
    if (Math.abs(x) > 95 && r() < 0.5) continue;
    const tall = Math.pow(r(), 3.2), off = Math.abs(x + z * 0.42) / 1.08, h = near ? 11 + r() * 17 : 13 + r() * 13 + tall * (off < 17 ? 10 : Math.abs(x) < 70 && z < -52 ? 62 : 24), w = 5 + r() * 2.8, d = 5 + r() * 2.8;
    m.makeScale(w, h, d); m.setPosition(x, GROUND, z); city.setMatrixAt(k++, m);
    if (k < N && tall > 0.35 && !near && off > 17) { m.makeScale(w * 0.62, h + 5 + r() * 7, d * 0.62); m.setPosition(x, GROUND, z); city.setMatrixAt(k++, m); }
  }
  city.renderOrder = 10; city.count = k; city.frustumCulled = false; scene.add(city);

  // streets: warm lanes with moving lights
  const ground = new THREE.Mesh(new THREE.PlaneGeometry(700, 500), new THREE.ShaderMaterial({
    uniforms: U, vertexShader: 'varying vec3 vW; void main(){ vec4 w=modelMatrix*vec4(position,1.); vW=w.xyz; gl_Position=projectionMatrix*viewMatrix*w; }',
    fragmentShader: `uniform float uDawn,uTime,uSunY; uniform vec3 uSun; varying vec3 vW; ${NOISE} ${skyFn}
      float lane(float across,float along,float dir,float s){ float x=along*.10*dir+uTime*.35*(.7+s); float id=floor(x); float on=step(.55,hash1(id*1.7+s*31.)); return on*smoothstep(.12,.0,abs(fract(x)-.5))*smoothstep(.16,.03,abs(across)); }
      void main(){ vec3 v=normalize(vW-cameraPosition); float dist=length(vW-cameraPosition); vec2 g=vec2(vW.x,vW.z+30.)/9.5; vec2 f=fract(g)-.5;
        vec3 c=vec3(.012,.012,.016)+vec3(.12,.055,.018)*(smoothstep(.36,.5,abs(f.x))+smoothstep(.36,.5,abs(f.y)))*(1.-uDawn*.6)+vec3(.10,.06,.05)*uDawn;
        float ax=(.5-abs(f.x))*sign(f.x), az=(.5-abs(f.y))*sign(f.y);
        c+=vec3(1.5,1.2,.8)*(lane(ax-.05,vW.z,1.,floor(g.x+.5)))+vec3(1.4,.16,.07)*(lane(ax+.05,vW.z,-1.,floor(g.x+.5)+9.)); c+=vec3(1.3,1.,.7)*lane(az,vW.x,1.,floor(g.y+.5)+4.)*.8;
        float fog=1.-exp(-pow(dist*.0052,1.6)); c=mix(c,skyCol(vec3(v.x,.01,v.z),uDawn),fog); gl_FragColor=vec4(c,1.); }`,
  }));
  ground.renderOrder = 11; ground.rotation.x = -Math.PI / 2; ground.position.set(0, GROUND, -150); scene.add(ground);

  // our own building, seen from outside, with one gold window
  const home = new THREE.Group();
  const tower = new THREE.Mesh(new THREE.BoxGeometry(17, 62, 12), facade(true)); tower.position.set(1.2, GROUND + 31, 5.05); home.add(tower);
  const winTex = canvasTex(256, 160, (g, w, h) => { const q = g.createRadialGradient(w * 0.5, h * 0.75, 8, w * 0.5, h * 0.7, w * 0.62); q.addColorStop(0, '#fff3d6'); q.addColorStop(0.35, '#ffc46b'); q.addColorStop(1, '#8a4a16'); g.fillStyle = q; g.fillRect(0, 0, w, h); g.fillStyle = '#2a160a'; g.fillRect(w / 2 - 3, 0, 6, h); g.fillRect(w * 0.3, h * 0.8, w * 0.4, h * 0.2); });
  const glow = new THREE.Mesh(new THREE.PlaneGeometry(2.8, 1.4), new THREE.MeshBasicMaterial({ map: winTex, color: new THREE.Color(1.7, 1.55, 1.4) })); glow.rotation.y = Math.PI; glow.position.set(0, 1.72, -0.98); home.add(glow);
  home.visible = false; scene.add(home);

  // the phone
  const phone = new THREE.Group(), body = new THREE.Group(); phone.add(body); phone.position.copy(PHONE); scene.add(phone);
  const S = 14, W = 0.0745 * S, H = 0.158 * S, D = 0.0082 * S;
  body.add(new THREE.Mesh(new RoundedBoxGeometry(W, H, D, 8, D * 0.49), new THREE.MeshPhysicalMaterial({ color: '#8a8f9b', metalness: 0.9, roughness: 0.24, clearcoat: 0.6 })));
  const rr = (w, h, rad) => { const s = new THREE.Shape(), x = -w / 2, y = -h / 2; s.moveTo(x + rad, y); s.lineTo(x + w - rad, y); s.quadraticCurveTo(x + w, y, x + w, y + rad); s.lineTo(x + w, y + h - rad); s.quadraticCurveTo(x + w, y + h, x + w - rad, y + h); s.lineTo(x + rad, y + h); s.quadraticCurveTo(x, y + h, x, y + h - rad); s.lineTo(x, y + rad); s.quadraticCurveTo(x, y, x + rad, y); return s; };
  const flat = (w, h, rad) => { const g = new THREE.ShapeGeometry(rr(w, h, rad), 12), p = g.attributes.position, uv = g.attributes.uv; for (let i = 0; i < p.count; i++) uv.setXY(i, p.getX(i) / w + 0.5, p.getY(i) / h + 0.5); return g; };
  const glass = new THREE.Mesh(flat(W * 0.985, H * 0.992, W * 0.11), new THREE.MeshPhysicalMaterial({ color: '#050506', roughness: 0.08, metalness: 0, clearcoat: 1 })); glass.position.z = D / 2 + 0.001; body.add(glass);
  const drawPhone = (state, label) => (g, w, h) => {
    const bg = g.createLinearGradient(0, 0, 0, h); bg.addColorStop(0, '#4a3115'); bg.addColorStop(0.5, '#24180f'); bg.addColorStop(1, '#121019'); g.fillStyle = bg; g.fillRect(0, 0, w, h);
    const cx = w / 2, cy = h * 0.36, q = g.createRadialGradient(cx, cy, 4, cx, cy, w * 0.42); q.addColorStop(0, '#fff2d2'); q.addColorStop(0.12, '#ffcf7d'); q.addColorStop(0.34, 'rgba(255,160,60,.42)'); q.addColorStop(1, 'rgba(255,150,40,0)'); g.fillStyle = q; g.fillRect(0, 0, w, h * 0.72);
    g.strokeStyle = 'rgba(255,206,130,.85)'; g.lineWidth = 3; for (const [rad, a, b] of [[0.27, 0.3, 2.3], [0.27, 2.7, 4.2], [0.27, 4.6, 6.1], [0.32, 0, 6.28]]) { g.globalAlpha = rad > 0.3 ? 0.25 : 1; g.beginPath(); g.arc(cx, cy, w * rad, a, b); g.stroke(); } g.globalAlpha = 1;
    g.textAlign = 'center'; g.fillStyle = '#fff6e6'; g.font = '600 62px Saira, sans-serif'; g.fillText('Jarvis', cx, h * 0.155);
    g.fillStyle = '#cdbfa8'; g.font = '500 30px Saira, sans-serif'; g.fillText(label, cx, h * 0.2);
    const btn = (x, col, up) => { g.fillStyle = col; g.beginPath(); g.arc(x, h * 0.83, 56, 0, 7); g.fill(); g.save(); g.translate(x, h * 0.83); g.rotate(up ? -0.75 : 2.36 - 0.75 - 0.2); g.strokeStyle = '#fff'; g.lineWidth = 13; g.lineCap = 'round'; g.beginPath(); g.arc(0, -16, 32, 0.55, Math.PI - 0.55); g.stroke(); g.restore(); };
    if (state === 'ring') { btn(w * 0.27, '#d8433c', false); btn(w * 0.73, '#2f9e62', true); g.fillStyle = '#d9cfbf'; g.font = '500 26px Saira, sans-serif'; g.fillText('Decline', w * 0.27, h * 0.915); g.fillText('Answer', w * 0.73, h * 0.915); }
    else { g.font = '500 33px Saira, sans-serif'; g.fillStyle = '#fff6e6'; const words = state.split(' '); let line = '', y = h * 0.62; for (const wd of words) { if (g.measureText(line + wd).width > w * 0.78) { g.fillText(line.trim(), cx, y); y += 44; line = ''; } line += wd + ' '; } g.fillText(line.trim(), cx, y); btn(cx, '#d8433c', false); }
  };
  const screenTex = canvasTex(512, 1086, drawPhone('ring', 'Incoming call'));
  const scr = new THREE.Mesh(flat(W * 0.93, H * 0.962, W * 0.085), new THREE.MeshBasicMaterial({ map: screenTex })); scr.position.z = D / 2 + 0.004; body.add(scr);
  const hole = new THREE.Mesh(new THREE.CircleGeometry(W * 0.022, 24), new THREE.MeshBasicMaterial({ color: '#000' })); hole.position.set(0, H * 0.455, D / 2 + 0.006); body.add(hole);
  for (const [y, h] of [[0.2, 0.13], [0.03, 0.08]]) { const b = new THREE.Mesh(new RoundedBoxGeometry(0.03, H * h, D * 0.4, 3, 0.012), body.children[0].material); b.position.set(W / 2 + 0.004, H * y, 0); body.add(b); }
  const hit = new THREE.Mesh(new THREE.BoxGeometry(W, H, 0.3), new THREE.MeshBasicMaterial({ visible: false })); hit.userData = { kind: 'phone' }; phone.add(hit);

  // rings of sound around the phone
  const waves = [0, 1, 2].map(i => { const w = new THREE.Mesh(new THREE.RingGeometry(0.994, 1, 128), new THREE.MeshBasicMaterial({ color: new THREE.Color(1.5, 0.95, 0.4), transparent: true, opacity: 0, depthWrite: false, side: THREE.DoubleSide, blending: THREE.AdditiveBlending })); w.position.z = -0.1; phone.add(w); return w; });

  // the scrambled link between the window and the phone
  const curve = new THREE.CatmullRomCurve3([V(0, 1.75, -1), V(-1.6, 3.4, -3.4), V(-1.5, 3.9, -6.6), V(-0.15, 2.9, -8.95)]);
  const linkMat = new THREE.ShaderMaterial({ uniforms: { ...U, uK: { value: 0 } }, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
    vertexShader: 'varying vec2 vUv; void main(){ vUv=uv; gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.); }',
    fragmentShader: `uniform float uTime,uK; varying vec2 vUv; ${NOISE} void main(){ float a=step(vUv.x,uK); float x=vUv.x*46.; float d=0.; for(float s=-1.;s<2.;s+=2.){ float y=x-uTime*s*5.; float id=floor(y); d+=step(.62,hash1(id+s*17.))*smoothstep(.5,.15,abs(fract(y)-.5)); } gl_FragColor=vec4(vec3(1.7,.95,.35)*(.16+d*1.1),a*(.25+d)); }` });
  const link = new THREE.Mesh(new THREE.TubeGeometry(curve, 120, 0.018, 6), linkMat); scene.add(link);
  const mote = new THREE.PointLight('#ffb25a', 0, 9, 1.6); mote.position.set(-1.2, 3.4, -7.4); scene.add(mote);

  let ringT = 0, call = null;
  return {
    U, home, phone, body, link: linkMat, hit, mote,
    setCall(text) { screenTex.redraw(drawPhone(text || 'ring', text ? 'On a call' : 'Incoming call')); call = text; },
    ringing: 0, buzz() { ringT = 2.4; },
    update(t, dt, near) {
      U.uTime.value = t; ringT = Math.max(0, ringT - dt);
      const on = (near && !call) ? 1 : 0, strong = ringT > 0 ? 1 : 0.35, gate = Math.max(ringT > 0 ? 1 : 0, Math.sin(t * 2.2) > 0.1 ? 1 : 0);
      body.rotation.z = Math.sin(t * 46) * 0.012 * on * gate * strong * 2; body.position.x = Math.sin(t * 58) * 0.012 * on * gate * strong; body.position.y = Math.sin(t * 0.8) * 0.05;
      waves.forEach((w, i) => { const p = (t * 0.55 + i / 3) % 1; w.scale.setScalar(1.15 + p * 1.1); w.material.opacity = on * (1 - p) * Math.min(1, p * 6) * 0.32 * strong; });
    },
  };
}
