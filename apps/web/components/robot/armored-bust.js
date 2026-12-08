// Optimus’s cinematic armor. Voice and agent animation share the existing 3D stage.
import * as T from 'three';
import {RoomEnvironment} from 'three/addons/environments/RoomEnvironment.js';
import {EffectComposer} from 'three/addons/postprocessing/EffectComposer.js';
import {RenderPass} from 'three/addons/postprocessing/RenderPass.js';
import {UnrealBloomPass} from 'three/addons/postprocessing/UnrealBloomPass.js';
import {OutputPass} from 'three/addons/postprocessing/OutputPass.js';

/** A seeded random generator, so every load builds the same brains. */
function random(seed) {
  let s = seed >>> 0;
  return () => ((s = (s * 1664525 + 1013904223) >>> 0) / 4294967296);
}

/** Points on (and a little inside) a brain: two folded hemispheres, a cerebellum and a stem. */
function brainCloud(count, seed) {
  const rnd = random(seed), pos = new Float32Array(count * 3), rand = new Float32Array(count);
  for (let i = 0; i < count; i++) {
    const r = rnd();
    let x, y, z;
    if (r < .08) {
      const a = rnd() * Math.PI * 2, b = Math.acos(2 * rnd() - 1);
      x = Math.sin(b) * Math.cos(a) * .3; y = -.2 + Math.cos(b) * .1; z = -.33 + Math.sin(b) * Math.sin(a) * .13;
    } else if (r < .1) {
      const t = rnd();
      x = (rnd() - .5) * .08; y = -.2 - t * .22; z = -.12 - t * .05 + (rnd() - .5) * .06;
    } else {
      const side = rnd() < .5 ? -1 : 1, a = rnd() * Math.PI * 2, b = Math.acos(2 * rnd() - 1);
      let dx = Math.sin(b) * Math.cos(a); const dy = Math.cos(b), dz = Math.sin(b) * Math.sin(a);
      if (dx * side < -.15) dx = -.15 * side + (dx + .15 * side) * .25;
      const fold = 1 + .085 * Math.sin(10 * dy + 6 * dz + side) * Math.sin(8 * dz - 5 * dx) + .045 * Math.sin(19 * dx + 15 * dy - 7 * dz);
      const depth = rnd() < .82 ? 1 : .45 + .5 * rnd();
      x = side * .15 + dx * .27 * fold * depth;
      y = dy * .34 * fold * depth;
      z = dz * .5 * fold * depth;
      if (y < -.16) y = -.16 + (y + .16) * .35;
    }
    pos.set([x, y, z], i * 3);
    rand[i] = rnd();
  }
  const geometry = new T.BufferGeometry();
  geometry.setAttribute('position', new T.BufferAttribute(pos, 3));
  geometry.setAttribute('aRand', new T.BufferAttribute(rand, 1));
  return geometry;
}

function brainMaterial(color, size) {
  return new T.ShaderMaterial({
    transparent: true, depthWrite: false, blending: T.AdditiveBlending,
    uniforms: {uTime: {value: 0}, uColor: {value: new T.Color(color)}, uActive: {value: 0}, uFlow: {value: 0},
      uSize: {value: size}, uPixel: {value: 1}, uGain: {value: 1}},
    vertexShader: `attribute float aRand;uniform float uTime,uActive,uFlow,uSize,uPixel,uGain;varying float vGlow;varying float vHot;
      void main(){
        float twinkle=.5+.5*sin(uTime*(1.3+aRand*3.1)+aRand*40.);
        float sweep=fract(uTime*(.18+uFlow*.55+uActive*.6)+aRand*.07)*2.4-1.2;
        float wave=exp(-pow(position.z*1.4+position.y*.5-sweep,2.)*14.);
        vGlow=(.28+.55*twinkle)*(.55+uActive*.8+uFlow*.3)+wave*(.5+uActive*1.6+uFlow);
        vHot=wave*(.3+uActive)*uGain;vGlow*=uGain;
        vec4 mv=modelViewMatrix*vec4(position,1.);
        gl_PointSize=max(1.3,uSize*(.6+aRand*.9)*(1.+uActive*.4+wave*.6)*uPixel/-mv.z);
        gl_Position=projectionMatrix*mv;}`,
    fragmentShader: `uniform vec3 uColor;varying float vGlow;varying float vHot;
      void main(){float d=length(gl_PointCoord-.5);float a=smoothstep(.5,.0,d);float core=smoothstep(.18,.0,d);
        vec3 c=uColor*a*vGlow+mix(uColor,vec3(1.),.6)*core*(vGlow*.6+vHot);
        gl_FragColor=vec4(c,1.);}`,
  });
}

/** The stage's dark sky: the same radial night as the page, a little warmer behind the head. */
function skyTexture() {
  const c = document.createElement('canvas'); c.width = 512; c.height = 512;
  const g = c.getContext('2d');
  const sky = g.createRadialGradient(256, 170, 10, 256, 230, 420);
  sky.addColorStop(0, '#13284f'); sky.addColorStop(.35, '#081833'); sky.addColorStop(.7, '#040c20'); sky.addColorStop(1, '#01040c');
  g.fillStyle = sky; g.fillRect(0, 0, 512, 512);
  const texture = new T.CanvasTexture(c); texture.colorSpace = T.SRGBColorSpace;
  return texture;
}

/** Baked, subtle machining marks on the painted panels. */
function finishTexture() {
  const size = 512, canvas = document.createElement('canvas');
  canvas.width = size; canvas.height = size;
  const context = canvas.getContext('2d'), rng = random(164);
  const finish = context.createLinearGradient(0, 0, 0, size);
  finish.addColorStop(0, '#bababa');
  finish.addColorStop(.29, '#eeeeee');
  finish.addColorStop(.53, '#c0c0c0');
  finish.addColorStop(.82, '#e3e3e3');
  finish.addColorStop(1, '#b9b9b9');
  context.fillStyle = finish; context.fillRect(0, 0, size, size);
  for (let i = 0; i < 4200; i++) {
    const x = rng() * size, y = rng() * size;
    context.fillStyle = i % 2 ? 'rgba(0,0,0,.23)' : 'rgba(255,255,255,.40)';
    context.fillRect(x, y, 1 + rng() * 5, 1);
  }
  for (let i = 0; i < 70; i++) {
    const x = rng() * size, y = rng() * size;
    context.strokeStyle = 'rgba(255,255,255,.46)';
    context.beginPath(); context.moveTo(x, y); context.lineTo(x + rng() * 23, y - rng() * 5); context.stroke();
  }
  const texture = new T.CanvasTexture(canvas);
  texture.colorSpace = T.SRGBColorSpace;
  texture.wrapS = texture.wrapT = T.RepeatWrapping;
  texture.repeat.set(11, 11);
  return texture;
}

/** A flat plate from a 2D outline, with bevelled edges, `depth` thick. */
function plate(points, depth, bevel, curveSegments = 6) {
  const shape = new T.Shape(points.map(([x, y]) => new T.Vector2(x, y)));
  const geometry = new T.ExtrudeGeometry(shape, {depth, bevelEnabled: true, bevelThickness: bevel, bevelSize: bevel, bevelSegments: 2, curveSegments});
  geometry.translate(0, 0, -depth / 2);
  geometry.computeVertexNormals();
  return geometry;
}

/**
 * Builds the stage on `canvas`. `quality` "low" (phones) builds lighter shapes and never blooms.
 * `agents` are the small brains: [{id, color}].
 */
export async function createPortrait(canvas, signal, {quality = 'high', agents = [], bloom = 'auto'} = {}) {
  const high = quality !== 'low';
  signal.throwIfAborted();
  const seg = n => (high ? n : Math.max(8, Math.round(n * .5)));

  const renderer = new T.WebGLRenderer({canvas, antialias: true, alpha: false, powerPreference: 'high-performance'});
  renderer.toneMapping = T.ACESFilmicToneMapping;
  renderer.toneMappingExposure = .92;
  const scene = new T.Scene();
  const sky = skyTexture();
  scene.background = sky;
  const camera = new T.PerspectiveCamera(26, 1, .05, 40);
  const room = new RoomEnvironment(), pmrem = new T.PMREMGenerator(renderer);
  const environment = pmrem.fromScene(room, .04);
  scene.environment = environment.texture; scene.environmentIntensity = .70;
  room.dispose(); pmrem.dispose();
  const lamp = (color, power, x, y, z) => { const l = new T.DirectionalLight(color, power); l.position.set(x, y, z); scene.add(l); return l; };
  lamp(0xffead7, 1.95, -2, 3.5, 2.5); lamp(0x8aabff, .80, 3, 1.2, 2.5); const rim = lamp(0x39e6ff, 1.55, 0, 2.2, -3);
  const time = {value: 0};
  const accent = new T.Color(0x3fe0ff);

  // ---------- Materials ----------
  const paint = finishTexture();
  const alloy = (color, metalness = .72, roughness = .35, map = null) =>
    new T.MeshStandardMaterial({color, metalness, roughness, map});
  const blue = alloy(0x263e69, .75, .38, paint);
  const red = alloy(0x852f28, .66, .40, paint);
  const steel = alloy(0x8996a2, .76, .39, paint);
  const gunmetal = alloy(0x353e49, .72, .43);
  const brass = alloy(0x7e684b, .74, .38);
  const dark = alloy(0x111821, .48, .49);
  const glass = alloy(0x3f4f57, .67, .24);
  const glowMaterial = () => new T.MeshBasicMaterial({color: accent.clone(), toneMapped: false});
  const glows = [];
  const glowing = mesh => { glows.push(mesh.material); return mesh; };

  const bot = new T.Group(); scene.add(bot);
  const add = (parent, geometry, material, x = 0, y = 0, z = 0) => {
    const mesh = new T.Mesh(geometry, material);
    mesh.position.set(x, y, z);
    parent.add(mesh);
    return mesh;
  };
  const panel = (parent, outline, depth, bevel, material, side, x, y, z) => {
    const mesh = add(parent, plate(outline, depth, bevel), material, side * x, y, z);
    mesh.scale.x = side;
    return mesh;
  };
  const cylinder = (parent, radius, length, material, x, y, z) =>
    add(parent, new T.CylinderGeometry(radius, radius, length, seg(20)), material, x, y, z);
  const chest = new T.Group();
  const torso = new T.Group(); bot.add(torso); torso.add(chest);
  const frame = add(chest, new T.BoxGeometry(.51,.46,.24), dark, 0, 1.15, -.046);
  frame.rotation.x = -.1;
  add(chest, plate([[-.157,.064],[.157,.064],[.142,-.105],[-.142,-.105]], .06, .009),
    dark, 0, 1.14, .10);
  for (let row = 0; row < 5; row++) {
    add(chest, new T.BoxGeometry(.223 - .012 * row, .008, .023), row % 2 ? gunmetal : steel,
      0, 1.19 - .024 * row, .135);
  }
  const collarShape = [[.037,.01],[.076,.05],[.16,.049],[.247,.005],[.24,-.032],[.139,-.019],[.076,-.027]];
  const windowShape = [[0,.069],[.138,.094],[.189,.044],[.166,-.055],[.008,-.066]];
  const windowInset = [[.013,.052],[.132,.078],[.17,.042],[.148,-.041],[.02,-.05]];
  for (const side of [-1, 1]) {
    panel(chest, collarShape, .049, .006, gunmetal, side, 0, 1.406, .083);
    panel(chest, [[.081,.031],[.144,.034],[.203,.008],[.144,.002],[.08,.006]],
      .014, .003, blue, side, 0, 1.407, .113);
    const pec = new T.Group();
    pec.position.set(side * .027, 1.29, .164);
    pec.rotation.y = side * .28;
    chest.add(pec);
    panel(pec, windowShape, .048, .008, red, side, 0, 0, 0);
    panel(pec, windowInset, .016, .003, brass, side, 0, 0, .03);
    panel(pec, windowInset, .009, .003, glass, side, .004, .003, .041).scale.multiplyScalar(.89);
    panel(pec, [[.025,.055],[.151,.065],[.161,.053],[.023,.041]], .007, .002, steel, side, 0, 0, .045);
    panel(pec, [[-.006,.082],[.124,.121],[.177,.096],[.136,.077],[.008,.064]], .025, .004, blue, side, 0, 0, .025);
    panel(pec, [[.008,-.078],[.172,-.066],[.144,-.123],[.036,-.148]], .026, .005, red, side, 0, 0, .021);

    const shoulder = new T.Group();
    shoulder.position.set(side * .285, 1.365, -.012);
    shoulder.rotation.z = -side * .16;
    torso.add(shoulder);
    const joint = cylinder(shoulder, .104, .11, dark, 0, -.028, 0);
    joint.rotation.z = Math.PI / 2;
    const housing = add(shoulder, new T.SphereGeometry(.132, seg(26), seg(16), 0, Math.PI * 2, 0, Math.PI * .62), blue);
    housing.scale.set(1.13, .68, .95);
    panel(shoulder, [[-.115,.041],[.079,.071],[.131,.032],[.104,-.046],[-.078,-.052]],
      .046, .008, red, side, 0, 0, .077);
    panel(shoulder, [[-.082,.032],[.077,.049],[.107,.026],[.08,.008],[-.068,.006]],
      .008, .004, steel, side, 0, 0, .106);
    panel(shoulder, [[-.103,-.061],[.117,-.06],[.09,-.128],[-.074,-.123]],
      .09, .008, blue, side, 0, 0, .032);

    for (let i = 0; i < 4; i++) {
      const vent = add(shoulder, new T.BoxGeometry(.058,.008,.014), i % 2 ? gunmetal : dark,
        side * .019, -.074 - i * .012, .09);
      vent.rotation.z = side * .09;
    }
    const stack = cylinder(torso, .021, .221, gunmetal, side * .239, 1.515, -.082);
    for (let i = 0; i < 8; i++) {
      const sleeve = cylinder(torso, .024, .008, steel, side * (.234 + i * .001), 1.44 + i * .014, -.082);
      sleeve.rotation.z = -side * .14;
    }
    stack.rotation.z = -side * .14;
    const outlet = cylinder(torso, .022, .013, dark, side * .257, 1.626, -.082);
    outlet.rotation.copy(stack.rotation);
  }
  const core = glowing(add(torso, plate([[-.021,.013],[.021,.013],[.016,-.013],[-.016,-.013]],
    .01, .003), glowMaterial(), 0, 1.276, .196));
  torso.userData.core = core;

  // ---------- Neck ----------
  const neck = new T.Group(); neck.position.set(0, 1.44, 0); bot.add(neck);
  cylinder(neck, .061, .14, dark, 0, .05, 0);
  for (let i = 0; i < 4; i++) {
    const ring = add(neck, new T.TorusGeometry(.064, .005, 6, seg(24)), gunmetal, 0, .018 + i * .027, 0);
    ring.rotation.x = Math.PI / 2;
  }
  for (const side of [-1, 1]) {
    cylinder(neck, .012, .11, steel, side * .061, .052, .028).rotation.z = side * .25;
    cylinder(neck, .016, .064, dark, side * .066, .026, .027).rotation.z = side * .25;
  }

  // ---------- Head ----------
  // The mouth and eyes keep the existing pivots used by the voice animation.
  const head = new T.Group(); head.position.set(0, 1.55, 0); bot.add(head);
  const skull = new T.Group(); skull.position.set(0, .09, 0); skull.scale.setScalar(1.34); head.add(skull);
  const helmet = add(skull, new T.SphereGeometry(.12, seg(30), seg(22)), blue, 0, .019, -.012);
  helmet.scale.set(.96, 1.02, 1);
  const eyes = [], brows = [];
  for (const side of [-1, 1]) {
    panel(skull, [[.014,.109],[.052,.119],[.091,.084],[.112,.047],[.091,.026],[.054,.053],[.017,.054]],
      .034, .005, blue, side, 0, .003, .077).rotation.y = side * .26;
    panel(skull, [[.043,-.05],[.077,-.046],[.102,-.017],[.105,.038],[.093,.05],[.081,.007],[.064,-.021]],
      .027, .005, gunmetal, side, 0, -.003, .082).rotation.y = side * .16;
    const tower = [[0,-.044],[.02,-.056],[.027,.004],[.019,.106],[.014,.151],[.007,.122]];
    panel(skull, tower, .025, .004, gunmetal, side, .101, .025, -.012).rotation.y = side * .20;
    panel(skull, [[.004,.007],[.018,.015],[.014,.127],[.009,.106]],
      .009, .002, steel, side, .106, .027, .004);
    panel(skull, [[0,.023],[.021,.021],[.02,-.024],[0,-.03]], .024, .004, blue, side, .096, -.018, .055);
    panel(skull, [[0,.013],[.014,.013],[.011,-.02],[0,-.017]], .009, .002, brass, side, .105, -.015, .069);
    const brow = panel(skull,
      [[-.011,.006],[.01,.011],[.048,.017],[.059,.008],[.051,.001],[.012,-.004]],
      .014, .003, gunmetal, side, .035, .026, .107);
    brow.rotation.y = side * .23; brows.push(brow);
    panel(skull, [[-.031,-.012],[-.021,.012],[.018,.020],[.039,.004],[.026,-.019]],
      .014, .002, dark, side, .045, .006, .104).rotation.y = side * .24;
    const pivot = new T.Group();
    pivot.position.set(side * .045, .006, .119); pivot.rotation.y = side * .24; skull.add(pivot);
    const lens = new T.Shape([[-.024,-.006],[-.015,.004],[.020,.008],[.027,.004],[.017,-.006],[-.017,-.009]]
      .map(([x,y]) => new T.Vector2(x,y)));
    const eye = glowing(add(pivot, new T.ShapeGeometry(lens), glowMaterial()));
    eyes.push(eye);
    add(eye, new T.SphereGeometry(.006, 12, 8), dark, .004 * side, -.001, .001)
      .scale.set(1, 1, .15);

    panel(skull, [[0,.02],[.051,.048],[.064,.026],[.043,-.027],[.013,-.044],[0,-.027]],
      .019, .003, steel, side, .011, -.037, .111).rotation.y = side * .15;
    panel(skull, [[.001,-.004],[.031,.018],[.045,.025],[.039,.011],[.012,-.019]],
      .01, .002, gunmetal, side, .029, -.042, .121).rotation.y = side * .22;
    for (let i = 0; i < 3; i++) {
      panel(skull, [[0,0],[.015,.009],[.015,.004],[0,-.005]], .004, .001, brass,
        side, .077, -.033 - .009 * i, .101 - .003 * i);
    }
  }
  add(skull, plate([[-.018,.133],[.012,.134],[.021,.111],[.014,.052],[0,.036],[-.013,.053],[-.021,.11]], .025, .004),
    blue, 0, 0, .092);
  for (let i = 0; i < 4; i++) {
    add(skull, new T.BoxGeometry(.022 - .002 * i, .004, .012), i % 2 ? gunmetal : steel,
      0, .112 - i * .012, .11 + .001 * i);
  }
  add(skull, plate([[0,.024],[.015,.009],[.016,-.008],[0,-.018],[-.016,-.008],[-.015,.009]], .014, .003),
    steel, 0, -.01, .12);

  const mouthGroup = new T.Group(); mouthGroup.position.set(0, -.064, .108); skull.add(mouthGroup);
  add(mouthGroup, plate([[-.045,.01],[.045,.01],[.041,-.038],[-.041,-.038]], .02, .003), dark, 0, 0, -.014);
  const slot = glowing(add(mouthGroup, new T.BoxGeometry(.054, .0045, .009), glowMaterial(), 0, -.002, -.002));
  add(mouthGroup, plate([[-.048,.01],[0,.003],[.048,.01],[.039,-.004],[0,-.007],[-.039,-.004]], .014, .003), steel, 0, .009, .011);
  const jaw = new T.Group(); jaw.position.set(0, -.07, 0); skull.add(jaw);
  add(jaw, plate([[-.056,-.004],[-.026,.001],[.026,.001],[.056,-.004],[.04,-.037],[.014,-.05],[-.014,-.05],[-.04,-.037]],
    .052, .005), steel, 0, -.006, .084).rotation.x = .10;
  add(jaw, plate([[-.012,.008],[.012,.008],[.015,-.017],[0,-.026],[-.015,-.017]],
    .012, .002), gunmetal, 0, -.025, .115);
  const gem = glowing(add(skull, new T.BoxGeometry(.016, .004, .006), glowMaterial(), 0, .063, .126));
  // Tears of light for crying.
  const tears = eyes.map((eye, i) => {
    const drop = glowing(add(skull, new T.SphereGeometry(.005, 8, 6), glowMaterial(), 0, 0, 0));
    drop.scale.set(.8, 1.4, .8); drop.visible = false;
    return {drop, side: i ? 1 : -1};
  });

  // ---------- Agent brains and the streams that feed the head ----------
  const brains = agents.map((agent, i) => {
    const points = new T.Points(brainCloud(high ? 1300 : 280, 100 + i), brainMaterial(agent.color, high ? .0035 : .005));
    const holder = new T.Group(); holder.add(points); scene.add(holder);
    const halo = new T.Mesh(new T.RingGeometry(.62, .64, high ? 64 : 32), new T.MeshBasicMaterial({color: agent.color, transparent: true, opacity: .25, blending: T.AdditiveBlending, depthWrite: false, side: T.DoubleSide}));
    holder.add(halo);
    return {holder, points, halo, color: new T.Color(agent.color), active: 0, offset: 0, spin: random(i + 9)() * 6};
  });
  const PER_STREAM = high ? 90 : 30, streamCount = Math.max(1, brains.length);
  const streamGeometry = new T.BufferGeometry();
  {
    const n = PER_STREAM * streamCount, rnd = random(42), pos = new Float32Array(n * 3), s = new Float32Array(n), phase = new Float32Array(n), r = new Float32Array(n);
    for (let i = 0; i < n; i++) { s[i] = Math.floor(i / PER_STREAM); phase[i] = rnd(); r[i] = rnd(); }
    streamGeometry.setAttribute('position', new T.BufferAttribute(pos, 3));
    streamGeometry.setAttribute('aStream', new T.BufferAttribute(s, 1));
    streamGeometry.setAttribute('aPhase', new T.BufferAttribute(phase, 1));
    streamGeometry.setAttribute('aRand', new T.BufferAttribute(r, 1));
  }
  const curves = Array.from({length: 4}, () => Array.from({length: streamCount}, () => new T.Vector3()));
  const streamMaterial = new T.ShaderMaterial({
    transparent: true, depthWrite: false, blending: T.AdditiveBlending,
    defines: {STREAMS: streamCount},
    uniforms: {uP0: {value: curves[0]}, uP1: {value: curves[1]}, uP2: {value: curves[2]}, uP3: {value: curves[3]},
      uOffset: {value: new Array(streamCount).fill(0)}, uActive: {value: new Array(streamCount).fill(0)},
      uColor: {value: brains.length ? brains.map(b => b.color) : [new T.Color()]}, uPixel: {value: 1}, uTime: time},
    vertexShader: `attribute float aStream,aPhase,aRand;uniform vec3 uP0[STREAMS],uP1[STREAMS],uP2[STREAMS],uP3[STREAMS],uColor[STREAMS];
      uniform float uOffset[STREAMS],uActive[STREAMS],uPixel,uTime;varying vec3 vColor;varying float vA;
      void main(){int s=int(aStream+.5);float t=fract(aPhase+uOffset[s]);float u=1.-t;
        vec3 p=u*u*u*uP0[s]+3.*u*u*t*uP1[s]+3.*u*t*t*uP2[s]+t*t*t*uP3[s];
        float spread=sin(t*3.14159)*(.012+.02*aRand);
        p+=vec3(sin(aRand*91.+uTime*.7),cos(aRand*57.+uTime*.9),sin(aRand*33.))*spread;
        float act=uActive[s];
        vA=sin(t*3.14159)*(.22+act*1.3)*(.6+.4*aRand);
        vColor=mix(uColor[s],vec3(1.),.25+.25*act);
        vec4 mv=modelViewMatrix*vec4(p,1.);
        gl_PointSize=(.004+.004*aRand)*(1.+act*.9)*uPixel/-mv.z;
        gl_Position=projectionMatrix*mv;}`,
    fragmentShader: `varying vec3 vColor;varying float vA;void main(){float d=length(gl_PointCoord-.5);
      gl_FragColor=vec4(vColor*smoothstep(.5,.0,d)*vA,1.);}`,
  });
  const streamPoints = new T.Points(streamGeometry, streamMaterial);
  streamPoints.frustumCulled = false; streamPoints.renderOrder = 2;
  if (brains.length) scene.add(streamPoints);
  const LINE = high ? 48 : 24;
  const lines = brains.map(brain => {
    const geometry = new T.BufferGeometry();
    geometry.setAttribute('position', new T.BufferAttribute(new Float32Array(LINE * 3), 3));
    const fade = new Float32Array(LINE * 3);
    for (let i = 0; i < LINE; i++) { const a = Math.sin(i / (LINE - 1) * Math.PI); fade.set([brain.color.r * a, brain.color.g * a, brain.color.b * a], i * 3); }
    geometry.setAttribute('color', new T.BufferAttribute(fade, 3));
    const line = new T.Line(geometry, new T.LineBasicMaterial({vertexColors: true, transparent: true, opacity: .25, blending: T.AdditiveBlending, depthWrite: false}));
    line.frustumCulled = false; scene.add(line);
    return line;
  });

  // Dust drifting in the light.
  const dustCount = high ? 420 : 100, dust = new Float32Array(dustCount * 3), dustRand = new Float32Array(dustCount);
  {
    const rnd = random(5);
    for (let i = 0; i < dustCount; i++) { dust.set([(rnd() - .5) * 2.4, 1 + rnd() * 1.1, (rnd() - .6) * 1.4], i * 3); dustRand[i] = rnd(); }
  }
  const dustGeometry = new T.BufferGeometry();
  dustGeometry.setAttribute('position', new T.BufferAttribute(dust, 3));
  dustGeometry.setAttribute('aRand', new T.BufferAttribute(dustRand, 1));
  const accentUniform = {value: accent};
  const dustMaterial = new T.ShaderMaterial({transparent: true, depthWrite: false, blending: T.AdditiveBlending,
    uniforms: {uTime: time, uPixel: {value: 1}, uAccent: accentUniform},
    vertexShader: `attribute float aRand;uniform float uTime,uPixel;varying float vA;
      void main(){vec3 p=position;p.y+=sin(uTime*.2+aRand*30.)*.05;p.x+=cos(uTime*.15+aRand*20.)*.05;vA=.18+.2*sin(uTime+aRand*40.);
        vec4 mv=modelViewMatrix*vec4(p,1.);gl_PointSize=.0035*(.5+aRand)*uPixel/-mv.z;gl_Position=projectionMatrix*mv;}`,
    fragmentShader: `uniform vec3 uAccent;varying float vA;void main(){float d=length(gl_PointCoord-.5);
      gl_FragColor=vec4(mix(uAccent,vec3(1.),.4)*smoothstep(.5,.0,d)*vA,1.);}`,
  });
  const dustPoints = new T.Points(dustGeometry, dustMaterial); dustPoints.frustumCulled = false; scene.add(dustPoints);

  // Two thin rings of light behind the head.
  const rings = [];
  for (const [r, opacity] of [[.21, .35], [.26, .18]]) {
    const ring = new T.Mesh(new T.RingGeometry(r, r + .0025, high ? 128 : 64, 1, 0, Math.PI * 1.7),
      new T.MeshBasicMaterial({color: 0x56d8ff, transparent: true, opacity, blending: T.AdditiveBlending, depthWrite: false}));
    scene.add(ring); rings.push(ring);
  }

  // ---------- Camera and layout ----------
  const top = 1.9, bottom = 1.0, headY = 1.67;
  const headWorld = new T.Vector3(), brainWorld = new T.Vector3();
  let width = 1, height = 1, pixel = 1;
  const layout = {size: .15, slots: [], cy: 1.4, halfH: .5};
  const composer = high && bloom !== 'off' ? new EffectComposer(renderer) : null;
  let bloomPass = null;
  if (composer) {
    composer.addPass(new RenderPass(scene, camera));
    bloomPass = new UnrealBloomPass(new T.Vector2(256, 256), .45, .4, .85);
    composer.addPass(bloomPass);
    composer.addPass(new OutputPass());
  }
  // Bloom is earned: on with a GPU (or when asked), off on slow software rendering.
  let glowOn = bloom === 'on', frames = 0, slow = 0, lastNow = 0;
  // Resolution is earned too: where frames come slowly the canvas draws fewer pixels, down to half.
  let renderScale = 1, paceLast = 0, paceRounds = 0;
  const paces = [];
  const resize = () => {
    const w = Math.max(1, canvas.clientWidth), h = Math.max(1, canvas.clientHeight);
    const ratio = Math.min(2, devicePixelRatio || 1), budget = high ? 2.2e6 : 1.1e6;
    pixel = Math.min(ratio, Math.sqrt(budget / (w * h))) * renderScale;
    width = Math.round(w * pixel); height = Math.round(h * pixel);
    renderer.setSize(width, height, false);
    composer?.setSize(width, height);
    const aspect = w / h;
    camera.aspect = aspect;
    const portrait = aspect < .8;
    let halfH, cy;
    if (portrait && agents.length) {
      // Brains in one arc over the head, left to right: 4 2 0 | 1 3 5.
      const crown = top + .42;
      halfH = Math.max((crown - bottom) / 2 * 1.04, .5 / aspect * .5); cy = (crown + bottom) / 2;
      const visibleW = halfH * aspect;
      layout.size = Math.min(.12, visibleW * .25);
      layout.slots = agents.map((_, i) => {
        const side = i % 2 ? 1 : -1, row = Math.floor(i / 2), angle = side * (.3 + row * .6), rx = visibleW * .8, ry = Math.min(.42, rx * 1.1);
        return new T.Vector3(Math.sin(angle) * rx, headY + .14 + Math.cos(angle) * ry, -.05);
      });
    } else if (agents.length) {
      halfH = Math.max((top - bottom) / 2 * 1.06, .62 / aspect); cy = (top + bottom) / 2 + .02;
      const visibleW = halfH * aspect;
      layout.size = Math.min(.15, visibleW * .14);
      layout.slots = agents.map((_, i) => {
        const side = i % 2 ? 1 : -1, row = Math.floor(i / 2);
        return new T.Vector3(side * Math.min(visibleW * .72, .78), top - .1 - row * Math.min(.32, halfH * .42), -.05);
      });
    } else {
      halfH = Math.max(.42 / aspect, (top - bottom) / 2 * 1.04); cy = (top + bottom) / 2 + .02;
      layout.slots = [];
    }
    layout.halfH = halfH; layout.cy = cy;
    const distance = halfH / Math.tan(T.MathUtils.degToRad(camera.fov / 2));
    camera.position.set(0, cy, distance); camera.lookAt(0, cy, 0); camera.updateProjectionMatrix();
    const unit = height / (2 * Math.tan(T.MathUtils.degToRad(camera.fov / 2)));
    for (const b of brains) b.points.material.uniforms.uPixel.value = unit;
    streamMaterial.uniforms.uPixel.value = unit; dustMaterial.uniforms.uPixel.value = unit;
  };
  resize();
  const observer = new ResizeObserver(resize); observer.observe(canvas);

  const anchors = brains.map(() => ({x: 0, y: 0}));
  const projected = new T.Vector3(), control = new T.Vector3();
  let last = 0, speech = 0;
  const lips = {open: 0, round: 0, wide: 0, fricative: 0, closed: 0};
  const gainFor = (worldWidth, at, count) => {
    const px = worldWidth * (height / 2 / Math.tan(T.MathUtils.degToRad(camera.fov / 2))) / Math.max(.1, camera.position.distanceTo(at));
    return T.MathUtils.clamp(px * px / count / 14, .14, 1);
  };

  function draw(p) {
    const now = p.time || 0, dt = Math.min(.1, Math.max(0, now - last)); last = now;
    time.value = now;
    const laugh = p.laugh || 0, cry = p.cry || 0;
    const bounce = laugh * Math.abs(Math.sin(now * 13));
    const s = Math.max(p.smile, laugh), d = Math.max(p.sad, cry), a = p.anger;
    const activeIndex = p.agent ?? -1;
    const tint = activeIndex >= 0 && brains[activeIndex] ? brains[activeIndex].color : new T.Color(0x3fe0ff);
    accent.lerp(tint, Math.min(1, dt * 3));
    const flow = (p.flow ?? 0) + (activeIndex >= 0 ? .6 : 0);

    // Breathing: the chest rises a little; the head follows the gaze and the mood.
    const breath = Math.sin(now * 1.6);
    torso.position.y = breath * .003;
    torso.scale.set(1 + breath * .004, 1, 1 + breath * .006);
    neck.position.y = 1.44 + breath * .003;
    head.position.y = 1.55 + breath * .003 - bounce * .006;
    head.rotation.set(-(p.y * .32) + d * .22 - bounce * .05, p.x * .5, p.roll + d * .04 + cry * .03 * Math.sin(now * 2.1) - s * .02, 'YXZ');

    // Eyes: blink, squint into arcs when glad or laughing, droop when sad.
    const blink = Math.min(1, p.blink + d * .1);
    eyes.forEach((eye, i) => {
      const side = i ? 1 : -1;
      const open = Math.max(.08, (1 - blink) * (1 - s * .55) * (1 + p.attention * .12));
      eye.scale.set(side * (1 + p.attention * .05), open, 1);
      eye.position.y = s * .004 - d * .002;
      eye.rotation.z = side * (d * .25 - a * .2);
      eye.position.x = p.eyeX * .004; eye.parent.position.y = .006 + p.eyeY * .003;
    });
    brows.forEach((brow, i) => {
      const side = i ? 1 : -1;
      brow.rotation.z = side * (a * .35 - d * .3 + s * .08);
      brow.position.y = .026 + s * .004 - a * .004 + d * .002;
    });

    // The mouth: the jaw opens and the slot of light grows with the voice. With a measured voice they
    // take the sound's shape (open vowels open wide, "i"/"e" stretch the slot, "o"/"u" narrow it,
    // "s"/"sh" flicker, "m"/"b"/"p" close); without one they follow the loudness.
    speech += ((p.mouth ? 1 : 0) - speech) * Math.min(1, dt * 10);
    if (p.mouth) Object.assign(lips, p.mouth);
    const g = speech;
    const level = g * (.1 + .7 * lips.open + .25 * lips.round + .2 * lips.wide) * (1 - .85 * lips.closed) + (1 - g) * p.jaw;
    const spread = g * (lips.wide - lips.round * .6);
    const open = Math.min(1, level * 1.3);
    const hiss = g * lips.fricative * (.5 + .5 * Math.sin(now * 40));
    jaw.rotation.x = open * .3 + laugh * .12 * Math.abs(Math.sin(now * 13));
    slot.scale.set(Math.max(.55, 1 + .4 * spread), 1 + open * 4.5 + hiss * 1.5, 1);
    slot.position.y = -open * .011;
    slot.material.color.copy(accent).multiplyScalar(.35 + open * 1.5 + hiss * .6 + s * .25);

    // Glowing parts take the moment's colour; the core and the forehead gem pulse with the voice.
    for (const m of glows) if (m !== slot.material) m.color.copy(accent);
    const pulse = .7 + .3 * Math.sin(now * 2.2) + p.jaw * 1.4 + flow * .3;
    torso.userData.core.material.color.copy(accent).multiplyScalar(pulse);
    gem.material.color.copy(accent).multiplyScalar(1 + flow * .8 + (activeIndex >= 0 ? .6 : 0));
    tears.forEach((tear, i) => {
      const fall = (now * .55 + i * .5) % 1;
      tear.drop.visible = cry > .05;
      tear.drop.position.set(tear.side * .045, -.006 - fall * .09, .128 - fall * .005);
      tear.drop.material.color.copy(accent).multiplyScalar(Math.min(1.4, cry * 1.6) * (1 - fall * .7));
    });

    scene.updateMatrixWorld(true);
    gem.getWorldPosition(headWorld);

    brains.forEach((brain, i) => {
      const on = i === activeIndex ? 1 : 0;
      brain.active += (on - brain.active) * Math.min(1, dt * 4);
      const slot = layout.slots[i];
      brain.holder.position.set(slot.x, slot.y + Math.sin(now * .8 + i) * .02, slot.z);
      brain.holder.scale.setScalar(layout.size * (1 + brain.active * .35));
      brain.points.rotation.set(.25, brain.spin + now * (.25 + brain.active * .6), 0);
      brain.halo.rotation.set(0, 0, now * .4);
      brain.halo.material.opacity = .12 + brain.active * .5;
      brain.halo.lookAt(camera.position);
      const u = brain.points.material.uniforms;
      u.uTime.value = now; u.uActive.value = brain.active; u.uFlow.value = flow;
      u.uGain.value = gainFor(layout.size * .9, brain.holder.position, brain.points.geometry.attributes.position.count) * (1 + brain.active * .5);
      brain.offset += dt * (.12 + flow * .15 + brain.active * .55);
      streamMaterial.uniforms.uOffset.value[i] = brain.offset;
      streamMaterial.uniforms.uActive.value[i] = brain.active;
      brain.holder.getWorldPosition(brainWorld);
      const side = Math.sign(brainWorld.x) || 1;
      curves[0][i].copy(brainWorld);
      curves[1][i].set(brainWorld.x * .55, brainWorld.y + .16, brainWorld.z + .25);
      curves[2][i].set(headWorld.x + side * .2, headWorld.y + .2, headWorld.z + .05);
      curves[3][i].copy(headWorld);
      const positions = lines[i].geometry.attributes.position;
      for (let k = 0; k < LINE; k++) {
        const t = k / (LINE - 1), v = 1 - t;
        control.set(0, 0, 0)
          .addScaledVector(curves[0][i], v * v * v).addScaledVector(curves[1][i], 3 * v * v * t)
          .addScaledVector(curves[2][i], 3 * v * t * t).addScaledVector(curves[3][i], t * t * t);
        positions.setXYZ(k, control.x, control.y, control.z);
      }
      positions.needsUpdate = true;
      lines[i].material.opacity = .14 + brain.active * .55;
      projected.copy(brainWorld); projected.y -= layout.size * .72; projected.project(camera);
      anchors[i].x = (projected.x + 1) / 2; anchors[i].y = (1 - projected.y) / 2;
    });
    rings.forEach((ring, i) => {
      ring.position.set(0, headY, -.22 - i * .03);
      ring.rotation.set(0, 0, now * (i ? -.15 : .22));
      ring.material.color.copy(accent);
    });
    rim.color.copy(accent);

    const paceNow = performance.now();
    // Long gaps count too (a slow software renderer), but not a tab coming back from the background.
    if (paceLast && paceNow - paceLast < 2000) paces.push(paceNow - paceLast);
    paceLast = paceNow;
    if (paces.length >= (paceRounds ? 20 : 10)) {
      paceRounds++;
      paces.sort((x, y) => x - y);
      const median = paces[paces.length >> 1];
      paces.length = 0;
      const next = median > 90 ? .5 : median > 45 ? Math.max(.5, renderScale * .75) : median < 20 ? Math.min(1, renderScale / .75) : renderScale;
      if (Math.abs(next - renderScale) > .01) { renderScale = next; resize(); }
      canvas.dataset.scale = renderScale.toFixed(2);
    }
    if (composer && bloom === 'auto') {
      const nowMs = performance.now();
      if (lastNow) { const ms = nowMs - lastNow; frames++; if (ms > 34) slow++; }
      lastNow = nowMs;
      if (!glowOn && frames >= 40 && slow / frames < .2) glowOn = true;
      if (glowOn && frames > 80 && slow / frames > .5) glowOn = false;
    }
    canvas.dataset.glow = glowOn && composer ? 'on' : 'off';
    if (glowOn && composer) composer.render(); else renderer.render(scene, camera);
  }

  let vertices = 0;
  scene.traverse(obj => { if ((obj.isMesh || obj.isPoints || obj.isLine) && obj.visible !== false) vertices += obj.geometry.getAttribute('position').count; });
  return {draw, vertices, anchors, dispose() {
    observer.disconnect();
    scene.traverse(obj => {
      if (!obj.isMesh && !obj.isPoints && !obj.isLine) return;
      obj.geometry.dispose();
      for (const mat of [].concat(obj.material)) mat.dispose();
    });
    paint.dispose(); sky.dispose(); environment.dispose(); composer?.dispose(); renderer.dispose();
  }};
}
