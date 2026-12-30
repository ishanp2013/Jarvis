// Jarvis himself: a hot core, a wire shell, instrument rings and a cloud of particles that can become
// a sphere, a voice waveform, or five smaller cores (his team).
import * as THREE from 'three';
import { NOISE, V, rng } from './util.js';

export const TEAM = [
  { id: 'scholar', color: '#6fb1ff' }, { id: 'forge', color: '#ff8a5c' }, { id: 'herald', color: '#c08bff' },
  { id: 'operator', color: '#4fe3a1' }, { id: 'scout', color: '#ffd54a' },
];
export const teamPos = (i, spin, out = V(0, 0, 0)) => {
  const a = spin + (i / 5) * Math.PI * 2;
  return out.set(Math.cos(a) * 0.44, Math.sin(a * 2 + 0.6) * 0.035, Math.sin(a) * 0.44);
};

export function buildOrb({ mobile }) {
  const group = new THREE.Group();
  const U = {
    uTime: { value: 0 }, uVoice: { value: 0 }, uWave: { value: 0 }, uSplit: { value: 0 }, uPulse: { value: 0 }, uShow: { value: 1 },
    uSpin: { value: 0 }, uPx: { value: 900 }, uMouse: { value: V(9, 9, 9) }, uPick: { value: -1 }, uSunK: { value: 0 },
    uCol: { value: TEAM.map(t => new THREE.Color(t.color)) },
    uTint: { value: new THREE.Color('#ffb547') }, uTintK: { value: 0 },
  };

  // ---- core
  const core = new THREE.Mesh(new THREE.IcosahedronGeometry(0.066, 24), new THREE.ShaderMaterial({
    uniforms: U, transparent: true, depthWrite: false,
    vertexShader: `uniform float uTime,uVoice,uPulse; varying vec3 vN; varying vec3 vE; varying vec3 vP; ${NOISE}
      void main(){ vP=position; float n=vnoise(position*42.0+uTime*1.3)-.5; vec3 p=position*(1.0+n*(.05+uVoice*.5)+uPulse*.25);
        vec4 mv=modelViewMatrix*vec4(p,1.); vN=normalize(normalMatrix*normal); vE=normalize(-mv.xyz); gl_Position=projectionMatrix*mv; }`,
    fragmentShader: `uniform float uTime,uVoice,uSplit,uShow,uSunK,uTintK; uniform vec3 uTint; varying vec3 vN,vE,vP; ${NOISE}
      void main(){ float f=clamp(dot(vN,vE),0.,1.); vec3 q=vP*34.0; q+=vec3(vnoise(q*1.3+uTime*.5),vnoise(q*1.3-uTime*.4),vnoise(q*1.1+7.))*2.2; float n=vnoise(q+vec3(0.,uTime*.5,0.))*.62+vnoise(q*2.6-uTime*.6)*.38;
        vec3 deep=vec3(1.0,.26,.02), gold=vec3(1.0,.50,.09), hot=vec3(1.0,.80,.46);
        float vein=pow(1.-abs(n-.5)*2.,7.); vec3 c=mix(deep*.22,gold*.75,smoothstep(.3,.72,n)); c+=hot*vein*(1.0+uVoice*.8)*(.35+.65*f); c+=hot*pow(f,9.)*(.4+uVoice*.4); c+=gold*pow(max(0.,1.-f),2.4)*1.6; c=mix(c,vec3(2.1,1.15,.42)*(.55+.45*f),uSunK);
        c=mix(c,uTint*uTint*dot(c,vec3(.45,.4,.15))*2.2,uTintK); gl_FragColor=vec4(c,(1.-uSplit)*uShow); }`,
  }));
  group.add(core);

  // ---- wire shell
  const wireMat = new THREE.LineBasicMaterial({ color: new THREE.Color('#ffb350'), transparent: true, opacity: 0.4, blending: THREE.AdditiveBlending, depthWrite: false });
  const shellA = new THREE.LineSegments(new THREE.EdgesGeometry(new THREE.IcosahedronGeometry(0.106, 1)), wireMat);
  const shellB = new THREE.LineSegments(new THREE.EdgesGeometry(new THREE.IcosahedronGeometry(0.128, 0)), wireMat.clone());
  shellB.material.opacity = 0.2;
  group.add(shellA, shellB);

  // ---- instrument rings: drawn in a shader so ticks and gaps stay crisp up close
  const rings = [];
  const ring = (r, w, kind, tilt, speed) => {
    const m = new THREE.Mesh(new THREE.RingGeometry(r - w, r + w, 160, 1), new THREE.ShaderMaterial({
      uniforms: { ...U, uKind: { value: kind }, uR: { value: r }, uW: { value: w } }, transparent: true, depthWrite: false, side: THREE.DoubleSide, blending: THREE.AdditiveBlending,
      vertexShader: 'varying vec2 vP; void main(){ vP=position.xy; gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.); }',
      fragmentShader: `uniform float uKind,uR,uW,uTime,uSplit,uShow,uVoice,uWave,uTintK; uniform vec3 uTint; varying vec2 vP;
        void main(){ float a=atan(vP.y,vP.x)/6.2831853+.5, d=(length(vP)-uR)/uW, m=0.;
          float line=smoothstep(.9,.55,abs(d));
          if(uKind<.5) m=line*step(.12,fract(a*3.))*1.5;
          else if(uKind<1.5){ float k=fract(a*90.); float big=step(fract(a*15.),.1); m=smoothstep(.16,.08,abs(k-.5))*step(abs(d),mix(.45,1.,big))*(.35+big); }
          else m=smoothstep(.35,.0,abs(d))*(.25+1.6*pow(fract(a-uTime*.13),14.));
          float al=m*(1.-uSplit*.92)*uShow*(1.-uWave*.75); gl_FragColor=vec4(mix(vec3(1.,.58,.18),uTint*uTint,uTintK)*(1.05+uVoice*.7),al); }`,
    }));
    m.rotation.set(tilt[0], tilt[1], 0); m.userData.speed = speed; rings.push(m); group.add(m);
  };
  ring(0.205, 0.0022, 0, [0, 0], 0.12); ring(0.226, 0.0075, 1, [0, 0], -0.05); ring(0.168, 0.002, 2, [1.25, 0.35], 0.3);
  ring(0.185, 0.002, 2, [1.05, -0.6], -0.24); ring(0.15, 0.0016, 2, [0.5, 1.15], 0.4);

  // ---- particles
  const N = mobile ? 5200 : 12000, r = rng(7);
  const sph = new Float32Array(N * 3), rnd = new Float32Array(N * 4), tm = new Float32Array(N);
  for (let i = 0; i < N; i++) {
    const u = r() * 2 - 1, a = r() * Math.PI * 2, q = Math.sqrt(1 - u * u), R = r() < 0.55 ? 0.118 + r() * 0.012 : 0.12 + Math.pow(r(), 2.2) * 0.16;
    sph.set([q * Math.cos(a) * R, u * R, q * Math.sin(a) * R], i * 3); rnd.set([r(), r(), r(), r()], i * 4); tm[i] = i % 5;
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.BufferAttribute(sph, 3)); g.setAttribute('aR', new THREE.BufferAttribute(rnd, 4)); g.setAttribute('aT', new THREE.BufferAttribute(tm, 1));
  g.boundingSphere = new THREE.Sphere(V(0, 0, 0), 1);
  const points = new THREE.Points(g, new THREE.ShaderMaterial({
    uniforms: U, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
    vertexShader: `attribute vec4 aR; attribute float aT; uniform float uTime,uVoice,uWave,uSplit,uPulse,uSpin,uPx,uPick,uShow,uTintK; uniform vec3 uTint; uniform vec3 uMouse; uniform vec3 uCol[5];
      varying vec3 vC; varying float vA; ${NOISE}
      vec3 rotY(vec3 p,float a){ float c=cos(a),s=sin(a); return vec3(c*p.x+s*p.z,p.y,-s*p.x+c*p.z); }
      void main(){
        vec3 s=rotY(position,uTime*(.10+aR.x*.16)); float n=vnoise(s*16.+uTime*.35); s*=1.+(n-.5)*(.22+uVoice*.9)+uPulse*(.5+aR.y);
        // voice: a ribbon of sound wrapped into a ring
        float a=aR.x*6.2831853; float lane=floor(aR.y*5.); float amp=(.012+uVoice*.13)*(1.-lane*.14);
        float w=sin(a*7.+uTime*3.1+lane*.7)*.5+sin(a*13.-uTime*4.3+lane)*.3+(vnoise(vec3(a*5.,uTime*2.,lane))-.5)*1.2;
        float R=.2+lane*.012+(aR.z-.5)*.006; vec3 wv=vec3(cos(a)*R,w*amp+(aR.w-.5)*.006,sin(a)*R);
        // team: five little worlds
        float ta=uSpin+aT/5.*6.2831853; vec3 c=vec3(cos(ta)*.44,sin(ta*2.+.6)*.035,sin(ta)*.44);
        float on=1.-step(.5,abs(uPick-aT)); vec3 tp=c+rotY(normalize(position)*(.05+aR.z*aR.z*.05)*(1.+on*.45),uTime*(.6+aR.x));
        float d=clamp(uSplit*1.7-aR.w*.7,0.,1.); d=d*d*(3.-2.*d);
        vec3 p=mix(s,wv,smoothstep(0.,1.,clamp(uWave*1.5-aR.z*.5,0.,1.)));
        vec3 mid=rotY(mix(p,tp,d),sin(d*3.14159)*1.1); mid.y+=sin(d*3.14159)*(aR.x-.4)*.16; p=mid;
        vec4 wp=modelMatrix*vec4(p,1.); vec3 md=wp.xyz-uMouse; float ml=length(md); wp.xyz+=md/max(ml,.001)*.05*exp(-ml*ml*120.);
        vec4 mv=viewMatrix*wp; gl_Position=projectionMatrix*mv;
        float sc=length(modelMatrix[0].xyz); gl_PointSize=clamp(uPx*sc*(.0011+aR.y*aR.y*.0024)*(1.+on*uSplit*.4)/-mv.z,1.,26.);
        vec3 gold=mix(vec3(1.,.42,.07),vec3(1.,.72,.34),aR.z); vec3 tc=uCol[int(aT+.5)];
        vC=mix(mix(gold,uTint*uTint*1.3,uTintK),tc*tc*1.4,d); vA=(.16+.6*aR.w)*(.7+.3*sin(uTime*2.+aR.x*40.))*uShow*(.7+uWave*(1.-uSplit)*.9+uVoice*.4+on*uSplit*.4);
      }`,
    fragmentShader: 'varying vec3 vC; varying float vA; void main(){ float d=length(gl_PointCoord-.5); float a=smoothstep(.5,.05,d); gl_FragColor=vec4(vC,a*a*vA); }',
  }));
  points.frustumCulled = false; group.add(points);

  // ---- the five team cores (also what the pointer picks)
  const minis = TEAM.map((t, i) => {
    const col = new THREE.Color(t.color);
    const m = new THREE.Mesh(new THREE.IcosahedronGeometry(0.034, 5), new THREE.ShaderMaterial({
      uniforms: { uC: { value: col }, uK: { value: 0 }, uOn: { value: 0 } }, transparent: true,
      vertexShader: 'varying vec3 vN,vE; void main(){ vec4 mv=modelViewMatrix*vec4(position,1.); vN=normalize(normalMatrix*normal); vE=normalize(-mv.xyz); gl_Position=projectionMatrix*mv; }',
      fragmentShader: 'uniform vec3 uC; uniform float uK,uOn; varying vec3 vN,vE; void main(){ float f=clamp(dot(vN,vE),0.,1.); vec3 k=uC*uC; vec3 c=k*(.22+pow(max(0.,1.-f),2.)*1.9)+mix(k,vec3(1.),.35)*pow(f,7.)*(.75+uOn*1.3); gl_FragColor=vec4(c,uK); }',
    }));
    const hit = new THREE.Mesh(new THREE.SphereGeometry(0.1, 8, 6), new THREE.MeshBasicMaterial({ visible: false })); hit.userData = { kind: 'team', id: t.id, i }; m.add(hit); m.userData.hit = hit;
    group.add(m); return m;
  });
  const coreHit = new THREE.Mesh(new THREE.SphereGeometry(0.17, 12, 8), new THREE.MeshBasicMaterial({ visible: false })); coreHit.userData = { kind: 'orb' }; group.add(coreHit);

  const light = new THREE.PointLight('#ffb45c', 1.2, 5, 2); group.add(light);
  let spin = 0, vel = 0;
  return {
    group, U, light, minis, hits: [coreHit, ...minis.map(m => m.userData.hit)],
    push(v) { vel += v; },
    update(t, dt, pick, dragging) {
      U.uTime.value = t; U.uPulse.value *= Math.exp(-dt * 3.2);
      if (!dragging) vel *= Math.exp(-dt * 2.2);
      spin += vel + dt * (pick >= 0 ? 0.03 : 0.13); U.uSpin.value = spin; U.uPick.value = pick;
      const k = U.uSplit.value, show = U.uShow.value;
      shellA.rotation.set(t * 0.12, t * 0.2, 0); shellB.rotation.set(-t * 0.1, t * 0.13, t * 0.05);
      wireMat.color.set('#ffb350').lerp(U.uTint.value, U.uTintK.value); shellB.material.color.copy(wireMat.color); light.color.set('#ffb45c').lerp(U.uTint.value, U.uTintK.value);
      const voice = U.uVoice.value; shellA.scale.setScalar(1 + voice * 0.12); wireMat.opacity = 0.42 * (1 - k) * show * (1 - U.uWave.value * 0.55); shellB.material.opacity = 0.2 * (1 - k) * show * (1 - U.uWave.value * 0.7);
      rings.forEach((m, i) => { m.rotation.z += m.userData.speed * dt * (1 + voice * 3); });
      core.visible = k < 0.98; core.scale.setScalar(1 - k * 0.7);
      minis.forEach((m, i) => { teamPos(i, spin, m.position); const on = pick === i ? 1 : 0; const u = m.material.uniforms; u.uK.value = k * show; u.uOn.value += (on - u.uOn.value) * (1 - Math.exp(-dt * 8)); m.visible = k > 0.05; m.scale.setScalar((0.3 + 0.7 * k) * (1 + u.uOn.value * 0.4)); });
      light.intensity = (0.9 + voice * 1.4 + U.uPulse.value * 2) * show;
    },
  };
}
