// Optimus: an original armoured robot head and shoulders drawn with three.js (no external models).
// A faceted gunmetal helm in the line of the old Central Asian war helmets, brushed-steel armour,
// a heavy V brow over slit eyes, a nasal guard, a jaw that opens with the voice, swept-back temple
// blades, layered pauldrons and a chest plate etched with a glowing girih star pattern around a
// hexagonal core. The agents' brains float around it and feed light into its forehead.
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

/** A girih star lattice (eight-pointed stars and their linking lines), white lines on black,
 *  used as the chest plate's emissive map. */
function girihTexture() {
  const size = 512, c = document.createElement('canvas'); c.width = size; c.height = size;
  const g = c.getContext('2d');
  g.fillStyle = '#000'; g.fillRect(0, 0, size, size);
  g.strokeStyle = '#fff'; g.lineCap = 'round';
  const cell = size / 2;
  const star = (cx, cy, r, inner) => {
    g.beginPath();
    for (let k = 0; k <= 16; k++) {
      const a = k * Math.PI / 8 + Math.PI / 8, rr = k % 2 ? inner : r;
      const x = cx + Math.cos(a) * rr, y = cy + Math.sin(a) * rr;
      if (k) g.lineTo(x, y); else g.moveTo(x, y);
    }
    g.stroke();
  };
  for (let i = 0; i <= 2; i++) for (let j = 0; j <= 2; j++) {
    const cx = i * cell, cy = j * cell;
    g.lineWidth = 7; star(cx, cy, cell * .36, cell * .25);
    g.lineWidth = 4; star(cx, cy, cell * .2, cell * .14);
    // Linking lines between neighbouring stars.
    g.lineWidth = 4; g.beginPath();
    g.moveTo(cx + cell * .36, cy); g.lineTo(cx + cell * .64, cy);
    g.moveTo(cx, cy + cell * .36); g.lineTo(cx, cy + cell * .64);
    g.stroke();
    // The diamond between four stars.
    g.lineWidth = 3; g.beginPath();
    const mx = cx + cell / 2, my = cy + cell / 2, d = cell * .16;
    g.moveTo(mx - d, my); g.lineTo(mx, my - d); g.lineTo(mx + d, my); g.lineTo(mx, my + d); g.closePath(); g.stroke();
  }
  const texture = new T.CanvasTexture(c);
  texture.wrapS = texture.wrapT = T.RepeatWrapping;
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
  scene.environment = environment.texture; scene.environmentIntensity = .38;
  room.dispose(); pmrem.dispose();
  const lamp = (color, power, x, y, z) => { const l = new T.DirectionalLight(color, power); l.position.set(x, y, z); scene.add(l); return l; };
  lamp(0xfff2e0, 1.25, -2, 3.5, 2.5); lamp(0x7fb8ff, .6, 3, 1.2, 1.5); const rim = lamp(0x39e6ff, 1.1, 0, 2.2, -3);
  const time = {value: 0};
  const accent = new T.Color(0x3fe0ff);

  // ---------- Materials ----------
  // Dark gunmetal under bright brushed-steel armour, brass for the small fittings, and light only
  // where the machine is alive: eyes, mouth, core, crest and the edges of the plates.
  // Standard (not physical) materials: the armour covers much of the canvas, and every pixel
  // pays for each extra lobe on a software renderer.
  const gunmetal = new T.MeshStandardMaterial({color: 0x222831, metalness: .92, roughness: .32, flatShading: true});
  const steel = new T.MeshStandardMaterial({color: 0x9099a5, metalness: .9, roughness: .33, flatShading: true});
  const brass = new T.MeshStandardMaterial({color: 0xb98a3e, metalness: 1, roughness: .32, flatShading: true});
  // Open shells (gorget, lames) are seen from both sides.
  const open = material => { const m = material.clone(); m.side = T.DoubleSide; return m; };
  const gunmetalOpen = open(gunmetal), steelOpen = open(steel);
  const dark = new T.MeshStandardMaterial({color: 0x07090d, metalness: .6, roughness: .5});
  const glowMaterial = () => new T.MeshBasicMaterial({color: accent.clone(), toneMapped: false});
  const girih = girihTexture();
  girih.repeat.set(3.2, 3.2);
  const chestMaterial = new T.MeshStandardMaterial({color: 0x59616d, metalness: .75, roughness: .28,
    emissive: accent.clone(), emissiveMap: girih, emissiveIntensity: .25, flatShading: true});
  const glows = [];
  const glowing = mesh => { glows.push(mesh.material); return mesh; };

  const bot = new T.Group(); scene.add(bot);
  const add = (parent, geometry, material, x = 0, y = 0, z = 0) => { const m = new T.Mesh(geometry, material); m.position.set(x, y, z); parent.add(m); return m; };
  /** Mirrors a part built for the right side (+x) onto `side`. */
  const mirror = (mesh, side) => { mesh.scale.x *= side; return mesh; };

  // ---------- Torso and shoulders ----------
  const torso = new T.Group(); bot.add(torso);
  {
    // The chest: a faceted barrel flattened front to back, wide at the shoulders.
    const profile = [[0, .98], [.2, .99], [.23, 1.08], [.25, 1.2], [.26, 1.3], [.24, 1.37], [.16, 1.42], [.08, 1.44], [0, 1.44]]
      .map(([x, y]) => new T.Vector2(x, y));
    const chest = add(torso, new T.LatheGeometry(profile, high ? 16 : 10), gunmetal);
    chest.scale.set(1.15, 1, .62);
    // Pectoral plates in a V towards the centre.
    for (const side of [-1, 1]) {
      const pec = mirror(add(torso, plate([[0, .045], [.14, .07], [.155, -.005], [.08, -.07], [0, -.04]], .022, .006), steel, side * .095, 1.31, .118), side);
      pec.rotation.set(-.12, side * .42, 0);
    }
    // The chest plate: a shield etched with girih, and the hexagonal core in its middle.
    const shield = add(torso, plate([[-.17, .12], [.17, .12], [.2, .02], [.15, -.12], [0, -.2], [-.15, -.12], [-.2, .02]], .02, .008), chestMaterial, 0, 1.24, .15);
    shield.rotation.x = -.12; shield.scale.set(.78, .82, 1);
    const coreRim = add(torso, new T.CylinderGeometry(.05, .054, .03, 6), brass, 0, 1.23, .17);
    coreRim.rotation.x = Math.PI / 2 - .12; coreRim.rotation.y = Math.PI / 6;
    const core = glowing(add(torso, new T.CylinderGeometry(.034, .034, .032, 6), glowMaterial(), 0, 1.23, .176));
    core.rotation.copy(coreRim.rotation);
    torso.userData.core = core;
    // Abdomen bands under the plate.
    for (let i = 0; i < 3; i++) {
      const band = add(torso, new T.BoxGeometry(.3 - i * .03, .022, .05), i % 2 ? dark : gunmetal, 0, 1.06 - i * .035, .12 - i * .004);
      band.rotation.x = -.05;
    }
    // A high faceted gorget around the neck, a dark collar and a glowing seam.
    const gorget = add(torso, new T.CylinderGeometry(.1, .155, .075, 8, 1, true), steelOpen, 0, 1.42, 0);
    gorget.scale.set(1.1, 1, .85); gorget.rotation.y = Math.PI / 8;
    const collar = add(torso, new T.TorusGeometry(.085, .018, seg(12), seg(40)), dark, 0, 1.45, 0);
    collar.rotation.x = Math.PI / 2;
    const seam = glowing(add(torso, new T.TorusGeometry(.1, .004, 6, seg(48)), glowMaterial(), 0, 1.457, 0));
    seam.rotation.x = Math.PI / 2;
    // Pauldrons: a faceted steel dome over a gunmetal joint, two flared lames below it with a
    // glowing edge, and a raised fin along the top.
    for (const side of [-1, 1]) {
      const shoulder = new T.Group(); shoulder.position.set(side * .3, 1.36, -.01); shoulder.rotation.z = -side * .32; torso.add(shoulder);
      add(shoulder, new T.SphereGeometry(.08, 8, 6), gunmetal);
      const dome = add(shoulder, new T.SphereGeometry(.14, high ? 10 : 8, 4, 0, Math.PI * 2, 0, Math.PI * .42), steel, 0, -.02, 0);
      dome.scale.set(1.12, .85, 1);
      for (let k = 0; k < 2; k++) {
        const r = .132 + k * .013;
        add(shoulder, new T.CylinderGeometry(r, r + .017, .034, high ? 10 : 8, 1, true), k ? steelOpen : gunmetalOpen, 0, -.056 - k * .031, 0).scale.set(1.12, 1, 1);
      }
      const edge = glowing(add(shoulder, new T.TorusGeometry(.162, .0025, 4, seg(40)), glowMaterial(), 0, -.104, 0));
      edge.rotation.x = Math.PI / 2; edge.scale.set(1.12, 1, 1);
      mirror(add(shoulder, plate([[-.1, 0], [.1, 0], [.07, .04], [-.04, .065]], .012, .004), gunmetal, 0, .08, 0), side);
    }
  }

  // ---------- Neck ----------
  const neck = new T.Group(); neck.position.set(0, 1.44, 0); bot.add(neck);
  for (let i = 0; i < 4; i++) add(neck, new T.CylinderGeometry(.05 - i * .002, .054 - i * .002, .022, 8), i % 2 ? dark : gunmetal, 0, .012 + i * .024, 0);
  for (const side of [-1, 1]) for (const z of [-.02, .03]) {
    const cable = new T.CatmullRomCurve3([new T.Vector3(side * .07, -.01, z), new T.Vector3(side * .06, .05, z - .02), new T.Vector3(side * .045, .1, z)]);
    add(neck, new T.TubeGeometry(cable, seg(12), .007, 6), dark);
  }

  // ---------- Head ----------
  // An armoured helm in the line of the old Central Asian war helmets: a faceted crown with one
  // blade crest, a heavy V brow over slit eyes, a nasal guard, cheek blades, a jaw that opens with
  // the voice, swept-back temple blades and a flared neck guard of lames.
  const head = new T.Group(); head.position.set(0, 1.55, 0); bot.add(head);
  const skull = new T.Group(); skull.position.set(0, .09, 0); skull.scale.setScalar(1.34); head.add(skull);
  const helmet = add(skull, new T.SphereGeometry(.12, high ? 14 : 10, high ? 10 : 8), gunmetal);
  helmet.scale.set(.92, 1.06, 1.04);
  // The crest: one steel blade from the brow back over the crown.
  const crest = add(skull, plate([[.118, .055], [.085, .135], [0, .17], [-.09, .155], [-.145, .075], [-.11, .065], [0, .118], [.075, .1], [.1, .045]], .014, .004), dark);
  crest.rotation.y = -Math.PI / 2;
  // Brows: two heavy plates meeting low in the middle, a V over the eyes.
  const eyes = [], brows = [];
  for (const side of [-1, 1]) {
    const brow = mirror(add(skull, plate([[-.004, .006], [.088, .05], [.096, .034], [.004, -.012]], .03, .004), steel, side * .004, .026, .112), side);
    brow.rotation.set(-.3, side * .3, 0);
    brows.push(brow);
    // A dark socket, and in it a narrow slit of light, its inner corner low.
    mirror(add(skull, plate([[-.03, -.004], [.034, .018], [.034, -.01], [-.026, -.028]], .01, .002), dark, side * .043, .004, .113), side).rotation.y = side * .3;
    const pivot = new T.Group(); pivot.position.set(side * .043, .006, .127); pivot.rotation.y = side * .3; skull.add(pivot);
    const slit = new T.Shape([[-.022, -.008], [.024, .007], [.022, -.002], [-.02, -.014]].map(([x, y]) => new T.Vector2(x, y)));
    const eye = glowing(add(pivot, new T.ShapeGeometry(slit), glowMaterial()));
    eye.scale.x = side; eyes.push(eye);
    // Cheek blades sweeping back from under the eyes.
    mirror(add(skull, plate([[0, 0], [.055, .014], [.07, -.035], [.05, -.062], [.008, -.03]], .012, .003), steel, side * .036, -.02, .112), side).rotation.y = side * .55;
    // Temple blades: two, swept back and out.
    for (const [len, y, mat] of [[.15, .05, steel], [.11, .008, gunmetal]]) {
      const blade = add(skull, plate([[.03, 0], [-len, .045], [-len - .006, .028], [.02, -.022]], .01, .003), mat, side * .102, y, .01);
      blade.rotation.y = -Math.PI / 2 - side * .16;
    }
    // A hexagonal plate over each ear, with a brass boss.
    add(skull, new T.CylinderGeometry(.034, .038, .02, 6), gunmetal, side * .1, -.02, -.01).rotation.z = Math.PI / 2;
    add(skull, new T.CylinderGeometry(.012, .012, .026, 6), brass, side * .104, -.02, -.01).rotation.z = Math.PI / 2;
  }
  // The nasal guard down the middle of the face.
  add(skull, plate([[-.011, .03], [.011, .03], [.007, -.035], [0, -.045], [-.007, -.035]], .016, .003), steel, 0, 0, .124);
  // The mouth: a dark recess under a steel lip with a slot of light; the jaw below it opens.
  const mouthGroup = new T.Group(); mouthGroup.position.set(0, -.064, .108); skull.add(mouthGroup);
  add(mouthGroup, plate([[-.045, .012], [.045, .012], [.04, -.034], [-.04, -.034]], .02, .003), dark).position.z = -.012;
  const slot = glowing(add(mouthGroup, new T.BoxGeometry(.06, .006, .004), glowMaterial(), 0, 0, .002));
  add(mouthGroup, plate([[-.05, .016], [.05, .016], [.044, .004], [-.044, .004]], .014, .003), steel, 0, 0, .004);
  const jaw = new T.Group(); jaw.position.set(0, -.07, 0); skull.add(jaw);
  add(jaw, plate([[-.068, 0], [.068, 0], [.055, -.032], [0, -.058], [-.055, -.032]], .08, .005), steel, 0, -.004, .07).rotation.x = .12;
  // The neck guard: three flared lames around the back.
  for (let i = 0; i < 3; i++) {
    const r = .098 + i * .014;
    add(skull, new T.CylinderGeometry(r, r + .014, .03, high ? 12 : 8, 1, true, Math.PI * .5, Math.PI), i % 2 ? gunmetalOpen : steelOpen, 0, -.055 - i * .025, -.01);
  }
  // A forehead gem under the crest's tip: where the agents' streams flow in.
  const gem = glowing(add(skull, new T.OctahedronGeometry(.011), glowMaterial(), 0, .056, .128));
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
    gem.rotation.y = now * 1.2;
    chestMaterial.emissive.copy(accent);
    chestMaterial.emissiveIntensity = .18 + .1 * Math.sin(now * 1.1) + p.jaw * .45 + flow * .15;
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
    girih.dispose(); sky.dispose(); environment.dispose(); composer?.dispose(); renderer.dispose();
  }};
}
