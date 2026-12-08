// Hamroh's "future humanoid": a full 3D stage drawn with three.js.
//
// - Body: the Geno character from AI4AnimationPy (Meta, CC BY-NC 4.0), skinned, re-materialed as
//   dark glass with luminous neural veins that carry light up to the head.
// - Motion: a real motion-capture idle (AI4AnimationPy's Cranberry "standing" take), retargeted
//   as world-space rotation deltas (scripts/humanoid/extract_idle_motion.py), so the body
//   breathes and shifts its weight the way a person does.
// - Head: our expressive face rig (ARKit blendshapes: smile, frown, laugh, cry...) with a glass
//   cranium that shows a living particle brain inside.
// - Agents: small particle brains float around the figure; streams of light flow from each one
//   into the head's brain. The agent that answers glows, grows and floods its stream.
import * as T from 'three';
import {GLTFLoader} from 'three/addons/loaders/GLTFLoader.js';
import {RoomEnvironment} from 'three/addons/environments/RoomEnvironment.js';
import {EffectComposer} from 'three/addons/postprocessing/EffectComposer.js';
import {RenderPass} from 'three/addons/postprocessing/RenderPass.js';
import {UnrealBloomPass} from 'three/addons/postprocessing/UnrealBloomPass.js';
import {OutputPass} from 'three/addons/postprocessing/OutputPass.js';

const NOISE = `
float hash3(vec3 p){p=fract(p*.3183099+.1);p*=17.;return fract(p.x*p.y*p.z*(p.x+p.y+p.z));}
float vnoise(vec3 x){vec3 i=floor(x),f=fract(x);f=f*f*(3.-2.*f);
  return mix(mix(mix(hash3(i),hash3(i+vec3(1,0,0)),f.x),mix(hash3(i+vec3(0,1,0)),hash3(i+vec3(1,1,0)),f.x),f.y),
             mix(mix(hash3(i+vec3(0,0,1)),hash3(i+vec3(1,0,1)),f.x),mix(hash3(i+vec3(0,1,1)),hash3(i+vec3(1,1,1)),f.x),f.y),f.z);}
`;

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
    if (r < .08) { // cerebellum
      const a = rnd() * Math.PI * 2, b = Math.acos(2 * rnd() - 1);
      x = Math.sin(b) * Math.cos(a) * .3; y = -.2 + Math.cos(b) * .1; z = -.33 + Math.sin(b) * Math.sin(a) * .13;
    } else if (r < .1) { // stem
      const t = rnd();
      x = (rnd() - .5) * .08; y = -.2 - t * .22; z = -.12 - t * .05 + (rnd() - .5) * .06;
    } else {
      const side = rnd() < .5 ? -1 : 1, a = rnd() * Math.PI * 2, b = Math.acos(2 * rnd() - 1);
      let dx = Math.sin(b) * Math.cos(a); const dy = Math.cos(b), dz = Math.sin(b) * Math.sin(a);
      if (dx * side < -.15) dx = -.15 * side + (dx + .15 * side) * .25; // flat inner wall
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
      uSize: {value: size}, uPixel: {value: 1}, uOpacity: {value: 1}, uGain: {value: 1}},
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
    fragmentShader: `uniform vec3 uColor;uniform float uOpacity;varying float vGlow;varying float vHot;
      void main(){float d=length(gl_PointCoord-.5);float a=smoothstep(.5,.0,d);float core=smoothstep(.18,.0,d);
        vec3 c=uColor*a*vGlow+mix(uColor,vec3(1.),.6)*core*(vGlow*.6+vHot);
        gl_FragColor=vec4(c*uOpacity,1.);}`,
  });
}

/** Makes a skinned geometry smaller: keeps only the triangles `keep(vertex)` accepts. */
function compact(geometry, keep) {
  const index = geometry.index.array, used = new Int32Array(geometry.attributes.position.count).fill(-1);
  const triangles = [];
  for (let i = 0; i < index.length; i += 3) {
    const a = index[i], b = index[i + 1], c = index[i + 2];
    if (keep(a) || keep(b) || keep(c)) triangles.push(a, b, c);
  }
  let next = 0;
  for (const v of triangles) if (used[v] < 0) used[v] = next++;
  const out = new T.BufferGeometry();
  for (const [name, attr] of Object.entries(geometry.attributes)) {
    const size = attr.itemSize, array = new attr.array.constructor(next * size);
    for (let v = 0; v < used.length; v++) if (used[v] >= 0) for (let k = 0; k < size; k++) array[used[v] * size + k] = attr.array[v * size + k];
    out.setAttribute(name, new T.BufferAttribute(array, size, attr.normalized));
  }
  out.setIndex(triangles.map(v => used[v]));
  return out;
}

function decode(base64) {
  const bytes = Uint8Array.from(atob(base64), c => c.charCodeAt(0));
  return new Int16Array(bytes.buffer);
}

/** The stage's dark sky: the same radial night as the page, plus a soft halo behind the head. */
function skyTexture() {
  const c = document.createElement('canvas'); c.width = 512; c.height = 512;
  const g = c.getContext('2d');
  const sky = g.createRadialGradient(256, 170, 10, 256, 230, 420);
  sky.addColorStop(0, '#0e2550'); sky.addColorStop(.35, '#071736'); sky.addColorStop(.7, '#040c20'); sky.addColorStop(1, '#01040c');
  g.fillStyle = sky; g.fillRect(0, 0, 512, 512);
  const texture = new T.CanvasTexture(c); texture.colorSpace = T.SRGBColorSpace;
  return texture;
}

/**
 * Builds the stage on `canvas`. `quality` "low" (phones) draws fewer points and never blooms.
 * `agents` are the small brains: [{id, color}], laid out left/right in rows.
 */
export async function createPortrait(canvas, signal, {quality = 'high', agents = [], bloom = 'auto'} = {}) {
  const high = quality !== 'low';
  const fetchModel = async url => {
    const response = await fetch(url, {signal});
    if (!response.ok) throw new Error('Humanoid model unavailable');
    return new GLTFLoader().parseAsync(await response.arrayBuffer(), '');
  };
  const [body, face, motion] = await Promise.all([
    fetchModel('/humanoid/body.glb'), fetchModel('/humanoid/rig.glb'),
    fetch('/humanoid/idle-motion.json', {signal}).then(r => r.ok ? r.json() : null).catch(() => null),
  ]);
  signal.throwIfAborted();

  const renderer = new T.WebGLRenderer({canvas, antialias: true, alpha: false, powerPreference: 'high-performance'});
  renderer.toneMapping = T.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.05;
  const scene = new T.Scene();
  const sky = skyTexture();
  scene.background = sky;
  const camera = new T.PerspectiveCamera(26, 1, .05, 40);
  const room = new RoomEnvironment(), pmrem = new T.PMREMGenerator(renderer);
  const environment = pmrem.fromScene(room, .04);
  scene.environment = environment.texture; scene.environmentIntensity = .2;
  room.dispose(); pmrem.dispose();
  const lamp = (color, power, x, y, z) => { const l = new T.DirectionalLight(color, power); l.position.set(x, y, z); scene.add(l); return l; };
  lamp(0xdfe8ff, 1.3, -2, 3, 3); lamp(0x5fb8ff, .7, 3, 1.5, 1); const rim = lamp(0x39e6ff, 1.4, 0, 2.5, -3);
  const time = {value: 0};

  // ---------- Body (Geno) ----------
  body.scene.updateMatrixWorld(true);
  let skinned;
  body.scene.traverse(o => { if (o.isSkinnedMesh) skinned = o; });
  const bones = skinned.skeleton.bones, boneIndex = name => bones.findIndex(b => b.name === name);
  const headBone = bones[boneIndex('Head')];
  const skinIndex = skinned.geometry.attributes.skinIndex, skinWeight = skinned.geometry.attributes.skinWeight;
  const dominant = v => { let best = 0, w = -1; for (let k = 0; k < 4; k++) { const wk = skinWeight.getComponent(v, k); if (wk > w) { w = wk; best = skinIndex.getComponent(v, k); } } return bones[best].name; };
  // Bind-pose world positions, for the waist line, the head's size and the veins.
  const world = new T.Vector3(), bindPos = [];
  const rawPos = skinned.geometry.attributes.position;
  for (let v = 0; v < rawPos.count; v++) bindPos.push(world.fromBufferAttribute(rawPos, v).applyMatrix4(skinned.matrixWorld).clone());
  const headBox = new T.Box3();
  bindPos.forEach((p, v) => { if (dominant(v) === 'Head') headBox.expandByPoint(p); });
  const legs = /UpLeg|Leg$|Foot|Toe|LegEnd/;
  // Only the upper body is ever in view: legs and Geno's own blank head are dropped.
  const waist = bindPos.reduce((m, p, v) => dominant(v) === 'Hips' ? Math.min(m, p.y) : m, Infinity);
  const neckTop = headBox.min.y + (headBox.max.y - headBox.min.y) * .12;
  const keep = v => { const name = dominant(v); return (name !== 'Head' || bindPos[v].y < neckTop) && !legs.test(name) && bindPos[v].y > waist - .05; };
  skinned.geometry = compact(skinned.geometry, keep);
  const bindMatrix = new T.Matrix4().copy(skinned.matrixWorld);
  const accent = {value: new T.Color(0x3fe0ff)}, flowPower = {value: 0}, voice = {value: 0};
  const heart = new T.Vector3(0, (headBox.min.y + waist) * .5 + .12, .1);
  const bodyMaterial = new T.MeshPhysicalMaterial({color: 0x0a1424, metalness: .35, roughness: .32, clearcoat: .6, clearcoatRoughness: .4, transparent: true});
  bodyMaterial.onBeforeCompile = shader => {
    Object.assign(shader.uniforms, {uTime: time, uAccent: accent, uFlow: flowPower, uVoice: voice,
      uBind: {value: bindMatrix}, uWaist: {value: waist + .07}, uHeart: {value: heart}});
    shader.vertexShader = 'uniform mat4 uBind;varying vec3 vBind;\n' + shader.vertexShader.replace('#include <begin_vertex>',
      '#include <begin_vertex>\nvBind=(uBind*vec4(position,1.)).xyz;');
    shader.fragmentShader = `uniform float uTime,uFlow,uVoice,uWaist;uniform vec3 uAccent,uHeart;varying vec3 vBind;${NOISE}\n` + shader.fragmentShader
      .replace('#include <clipping_planes_fragment>', `#include <clipping_planes_fragment>
        float dissolve=vnoise(vBind*55.);
        if(vBind.y<uWaist+(dissolve-.5)*.09-.04)discard;`)
      .replace('#include <emissivemap_fragment>', `#include <emissivemap_fragment>
        vec3 p=vBind;
        float n=vnoise(p*9.)*.6+vnoise(p*23.)*.4;
        float iso=abs(fract(n*7.)-.5);
        float vein=smoothstep(.045,.0,iso)*(.45+.55*vnoise(p*4.+3.));
        float flow=pow(.5+.5*sin(p.y*26.-uTime*(2.2+uFlow*5.)+n*14.),10.);
        float fres=pow(1.-abs(dot(normalize(vViewPosition),normal)),2.6);
        float heart=exp(-dot(p-uHeart,p-uHeart)/.00012);
        float edge=smoothstep(uWaist+.14,uWaist,p.y);
        vec3 glow=uAccent*vein*(.05+.9*flow*(.5+uFlow))+vec3(.3,.7,1.)*fres*.22
          +mix(uAccent,vec3(1.),.3)*heart*(.6+uVoice*2.)+uAccent*edge*.6*(.4+.6*vnoise(p*30.+uTime));
        totalEmissiveRadiance+=glow;
        // Dark glass: see-through in the middle, denser towards the silhouette.
        diffuseColor.a=.42+.5*fres;`);
  };
  skinned.material = bodyMaterial;
  skinned.frustumCulled = false; skinned.renderOrder = 2;
  scene.add(body.scene);

  // An arms-down rest pose instead of Geno's A-pose, then the motion capture on top.
  const ARM_DROP = -.66, ELBOW = .2;
  const restWorld = new Map(), parentWorld = new T.Quaternion(), q = new T.Quaternion(), q2 = new T.Quaternion();
  const X = new T.Vector3(1, 0, 0), Z = new T.Vector3(0, 0, 1);
  for (const bone of bones) {
    const w = bone.getWorldQuaternion(new T.Quaternion());
    const arm = /^(Left|Right)(Arm|ForeArm|Hand)/.exec(bone.name);
    if (arm) {
      const side = arm[1] === 'Left' ? 1 : -1;
      // The upper arm hangs (the whole chain turns about the shoulder), the elbows bend a little
      // forward and in, the fingers curl softly.
      w.premultiply(q.setFromAxisAngle(Z, side * ARM_DROP));
      if (arm[2] !== 'Arm') w.premultiply(q.setFromAxisAngle(X, -ELBOW)).premultiply(q2.setFromAxisAngle(Z, -side * .1));
      if (/Hand(Thumb|Index|Middle|Ring|Pinky)/.test(bone.name)) w.premultiply(q.setFromAxisAngle(X, -.3));
    }
    restWorld.set(bone, w);
  }
  const clip = motion ? {fps: motion.fps, frames: motion.frames, bones: motion.bones.map(name => bones[boneIndex(name)]),
    rotations: decode(motion.rotations), hips: decode(motion.hips)} : null;
  const target = new Map(), qa = new T.Quaternion(), qb = new T.Quaternion(), ident = new T.Quaternion();
  const hips = bones[boneIndex('Hips')], hipsRest = hips.position.clone();
  const gazeHead = new T.Quaternion(), gazeNeck = new T.Quaternion(), euler = new T.Euler();
  function pose(seconds, gaze, extra) {
    if (clip) {
      const f = (seconds * clip.fps) % clip.frames, a = Math.floor(f), b = (a + 1) % clip.frames, t = f - a;
      const n = clip.bones.length;
      clip.bones.forEach((bone, i) => {
        const read = (frame, out) => out.set(clip.rotations[(frame * n + i) * 4] / 32767, clip.rotations[(frame * n + i) * 4 + 1] / 32767,
          clip.rotations[(frame * n + i) * 4 + 2] / 32767, clip.rotations[(frame * n + i) * 4 + 3] / 32767).normalize();
        read(a, qa); read(b, qb); qa.slerp(qb, t);
        // The capture's motion at 80%, a little calmer on the arms.
        const amount = /Arm|Hand/.test(bone.name) ? .55 : .8;
        target.set(bone, q.copy(ident).slerp(qa, amount).clone());
      });
      const hx = clip.hips[(a * 3)] * (1 - t) + clip.hips[(b * 3)] * t, hy = clip.hips[a * 3 + 1] * (1 - t) + clip.hips[b * 3 + 1] * t;
      const hz = clip.hips[a * 3 + 2] * (1 - t) + clip.hips[b * 3 + 2] * t;
      // 0.1 mm units in the capture, in Geno's bone space (the hips' parent is scaled).
      const parentScale = hips.parent.getWorldScale(world).x;
      hips.position.set(hipsRest.x + hx / 10000 / parentScale * .6, hipsRest.y + hy / 10000 / parentScale * .6, hipsRest.z + hz / 10000 / parentScale * .6);
    }
    euler.set(gaze.pitch * .55, gaze.yaw * .55, gaze.roll, 'YXZ'); gazeHead.setFromEuler(euler);
    euler.set(gaze.pitch * .3 + extra.nod, gaze.yaw * .4, 0, 'YXZ'); gazeNeck.setFromEuler(euler);
    const walk = (bone, parentW) => {
      const rest = restWorld.get(bone);
      let w;
      if (target.has(bone)) w = target.get(bone).clone().multiply(rest); else w = parentW.clone().multiply(restLocal.get(bone));
      if (bone.name === 'Neck') w.premultiply(gazeNeck);
      if (bone.name === 'Head') w.premultiply(gazeHead);
      bone.quaternion.copy(parentW.clone().invert().multiply(w));
      for (const child of bone.children) if (child.isBone) walk(child, w);
    };
    walk(hips, hips.parent.getWorldQuaternion(parentWorld));
  }
  // Local rest rotations derived from the posed world rotations (for bones without capture data).
  const restLocal = new Map();
  for (const bone of bones) {
    const pw = bone.parent && bone.parent.isBone ? restWorld.get(bone.parent) : bone.parent.getWorldQuaternion(new T.Quaternion());
    restLocal.set(bone, pw.clone().invert().multiply(restWorld.get(bone)));
  }


  // ---------- Head (face rig) with a glass cranium ----------
  const faceRoot = new T.Group();
  face.scene.updateMatrixWorld(true);
  const rigHead = face.scene.getObjectByName('head').children[0];
  const rigBox = new T.Box3().setFromObject(rigHead);
  const rigSize = rigBox.getSize(new T.Vector3()), genoSize = headBox.getSize(new T.Vector3());
  const scale = genoSize.y / rigSize.y * 1.45;
  const rigCenter = rigBox.getCenter(new T.Vector3()), genoCenter = headBox.getCenter(new T.Vector3());
  face.scene.scale.multiplyScalar(scale);
  face.scene.position.copy(rigCenter).multiplyScalar(-scale);
  faceRoot.add(face.scene);
  // faceRoot sits at Geno's head centre in the bind pose, then rides the Head bone.
  headBone.updateWorldMatrix(true, false);
  const headBind = headBone.matrixWorld.clone();
  const desired = new T.Matrix4().makeTranslation(genoCenter.x, genoCenter.y + genoSize.y * .08, genoCenter.z + genoSize.z * .1);
  faceRoot.applyMatrix4(headBind.clone().invert().multiply(desired));
  headBone.add(faceRoot);

  const glass = {value: 0};
  const skin = rigHead;
  skin.material = new T.MeshPhysicalMaterial({color: 0xe4eaf3, metalness: .18, roughness: .26, clearcoat: 1, clearcoatRoughness: .08,
    transparent: true, envMapIntensity: .35});
  skin.renderOrder = 3;
  skin.material.onBeforeCompile = shader => {
    Object.assign(shader.uniforms, {uTime: time, uAccent: accent, uGlass: glass});
    shader.vertexShader = 'varying vec3 rest;\n' + shader.vertexShader.replace('#include <begin_vertex>',
      '#include <begin_vertex>\nrest=(position-vec3(5593.,9248.,9301.))*.000194938;');
    shader.fragmentShader = `uniform float uTime,uGlass;uniform vec3 uAccent;varying vec3 rest;\n` + shader.fragmentShader
      .replace('#include <emissivemap_fragment>', `#include <emissivemap_fragment>
        float up=-rest.z, front=rest.y;
        float crown=smoothstep(.47,.58,up+.10*smoothstep(.0,-.4,front));
        float fres=pow(1.-abs(dot(normalize(vViewPosition),normal)),2.2);
        float seam=exp(-pow((up-.49-.10*smoothstep(.0,-.4,front))/.01,2.));
        float scan=pow(.5+.5*sin(up*140.-uTime*2.5),18.)*crown;
        diffuseColor.a=mix(1.,.05+.4*fres,crown*uGlass);
        diffuseColor.rgb=mix(diffuseColor.rgb,vec3(.25,.45,.7),crown*uGlass);
        totalEmissiveRadiance+=uAccent*(seam*1.2+scan*.25+fres*crown*.5)*uGlass+vec3(.2,.5,.8)*fres*(1.-crown)*.08;`);
  };
  face.scene.getObjectByName('teeth').children[0].material = new T.MeshStandardMaterial({color: 0xc9ccd0, metalness: .2, roughness: .4});
  // Eyes: glowing irises that follow the gaze.
  const eyeParts = [], irisMaterial = new T.MeshStandardMaterial({color: 0x0a6f86, emissive: 0x0bc7e6, emissiveIntensity: .8, roughness: .2});
  const sphere = (segments) => new T.SphereGeometry(1, segments, Math.round(segments * .75));
  const oval = (parent, mat, x, y, z, w, h, d, segments = 28) => { const m = new T.Mesh(sphere(segments), mat); m.position.set(x, y, z); m.scale.set(w, h, d); parent.add(m); return m; };
  // Eyes, tears and the brain live in faceRoot: metres, upright, centred on the head.
  const faceGroup = faceRoot;
  scene.updateMatrixWorld(true);
  const box = new T.Box3();
  for (const name of ['eyeLeft', 'eyeRight']) {
    const original = face.scene.getObjectByName(name).children[0];
    box.setFromObject(original);
    const center = faceRoot.worldToLocal(box.getCenter(new T.Vector3())); original.visible = false;
    const r = box.getSize(world).x / 2;
    const pivot = new T.Group(); pivot.position.copy(center); faceGroup.add(pivot); eyeParts.push(pivot);
    oval(pivot, new T.MeshStandardMaterial({color: 0xe9eef5, roughness: .25}), 0, 0, 0, r, r, r);
    oval(pivot, new T.MeshBasicMaterial({color: 0x06303c}), 0, 0, r * .9, r * .39, r * .39, r * .12, 20);
    oval(pivot, irisMaterial, 0, 0, r * .93, r * .36, r * .36, r * .12, 20);
    oval(pivot, new T.MeshBasicMaterial({color: 0x010306}), 0, 0, r * 1.0, r * .15, r * .15, r * .06, 12);
    oval(pivot, new T.MeshBasicMaterial({color: 0xffffff}), -r * .12, r * .12, r * 1.05, r * .05, r * .05, r * .03, 8);
  }
  // A dark mouth cavity behind the teeth, so an open mouth is never see-through.
  {
    const teeth = face.scene.getObjectByName('teeth').children[0];
    box.setFromObject(teeth);
    const c = faceRoot.worldToLocal(box.getCenter(new T.Vector3())), size = box.getSize(new T.Vector3());
    oval(faceRoot, new T.MeshBasicMaterial({color: 0x0a0d12}), c.x, c.y, c.z - size.z * .35, size.x * .42, size.y * .55, size.z * .45, 16);
  }
  // Tears for crying: glowing drops run down under each eye, one after the other.
  const tearMaterial = new T.MeshStandardMaterial({color: 0xa8f6ff, emissive: 0x29d3ff, emissiveIntensity: 1.4, roughness: .08, transparent: true, opacity: 0, depthWrite: false});
  const tears = eyeParts.map(eye => {
    const r = eye.children[0].scale.x;
    const x = eye.position.x * 1.02, y = eye.position.y - r * 1.25, z = eye.position.z + r * 2.7;
    const drop = oval(faceGroup, tearMaterial.clone(), x, y, z, r * .26, r * .4, r * .2, 10);
    drop.visible = false; drop.renderOrder = 4;
    return {drop, x, y, z, r};
  });

  // The brain inside the glass cranium.
  const headBrain = new T.Points(brainCloud(high ? 3600 : 1500, 7), brainMaterial(0x6fe8ff, high ? .003 : .0045));
  headBrain.renderOrder = 1;
  const cranium = new T.Group(); faceGroup.add(cranium);
  // In the rig's own (pre-scale) coordinates: above the brows, centred over the ears.
  const local = new T.Box3().setFromObject(rigHead).applyMatrix4(faceRoot.matrixWorld.clone().invert());
  const lsize = local.getSize(new T.Vector3()), lcenter = local.getCenter(new T.Vector3());
  cranium.position.set(lcenter.x, local.max.y - lsize.y * .33, lcenter.z - lsize.z * .12);
  cranium.scale.setScalar(lsize.x * .74);
  const craniumWidth = lsize.x * .74 * .9;
  cranium.add(headBrain);

  // ---------- The nervous system, glowing inside the glass body ----------
  // Points along the spine, the arms and the ribs, each carried by one bone (so they move with
  // the body). Light pulses run along them: out from the head while Hamroh speaks or works.
  pose(0, {yaw: 0, pitch: 0, roll: 0}, {nod: 0});
  body.scene.updateMatrixWorld(true);
  const joint = name => bones[boneIndex(name)].getWorldPosition(new T.Vector3());
  const nerveRnd = random(77), nervePoints = [], nerveHost = [], nerveDist = [], nerveRand = [];
  const addPath = (names, count, radius, startDist) => {
    const points = names.map(joint), curve = new T.CatmullRomCurve3(points), length = curve.getLength();
    for (let i = 0; i < count; i++) {
      const t = nerveRnd(), p = curve.getPointAt(t);
      const seg = Math.min(names.length - 2, Math.floor(t * (names.length - 1)));
      p.x += (nerveRnd() - .5) * radius; p.y += (nerveRnd() - .5) * radius; p.z += (nerveRnd() - .5) * radius;
      nervePoints.push(p); nerveHost.push(bones[boneIndex(names[seg])]);
      nerveDist.push(startDist + t * length); nerveRand.push(nerveRnd());
    }
    return startDist + length;
  };
  const spineNames = ['Head', 'Neck1', 'Neck', 'Spine3', 'Spine2', 'Spine1', 'Spine', 'Hips'];
  const nerveScale = high ? 1 : .45;
  addPath(spineNames, Math.round(700 * nerveScale), .022, 0);
  const shoulderDist = joint('Head').distanceTo(joint('Spine3'));
  for (const side of ['Left', 'Right']) {
    addPath(['Spine3', side + 'Shoulder', side + 'Arm', side + 'ForeArm', side + 'Hand'], Math.round(380 * nerveScale), .018, shoulderDist);
  }
  const nerveCount = nervePoints.length, nerveLocal = new Float32Array(nerveCount * 3);
  const inverse = new T.Matrix4();
  nervePoints.forEach((p, i) => {
    inverse.copy(nerveHost[i].matrixWorld).invert();
    const l = p.clone().applyMatrix4(inverse); nerveLocal.set([l.x, l.y, l.z], i * 3);
  });
  const nerveGeometry = new T.BufferGeometry();
  nerveGeometry.setAttribute('position', new T.BufferAttribute(new Float32Array(nerveCount * 3), 3));
  nerveGeometry.setAttribute('aDist', new T.BufferAttribute(new Float32Array(nerveDist), 1));
  nerveGeometry.setAttribute('aRand', new T.BufferAttribute(new Float32Array(nerveRand), 1));
  const nerveSpeak = {value: 0};
  const nerveMaterial = new T.ShaderMaterial({transparent: true, depthWrite: false, blending: T.AdditiveBlending,
    uniforms: {uTime: time, uAccent: accent, uFlow: flowPower, uSpeak: nerveSpeak, uPixel: {value: 1}},
    vertexShader: `attribute float aDist,aRand;uniform float uTime,uFlow,uSpeak,uPixel;varying float vA;
      void main(){float out1=pow(fract(aDist*2.2-uTime*(.35+uSpeak*.9)),14.);
        float in1=pow(fract(aDist*1.6+uTime*(.25+uFlow*.8)+.5),18.);
        vA=(.18+.25*sin(uTime*2.+aRand*30.))+out1*(.6+uSpeak*2.2)+in1*uFlow*1.6;
        vec4 mv=modelViewMatrix*vec4(position,1.);gl_PointSize=(.0035+.003*aRand)*(1.+out1)*uPixel/-mv.z;gl_Position=projectionMatrix*mv;}`,
    fragmentShader: `uniform vec3 uAccent;varying float vA;void main(){float d=length(gl_PointCoord-.5);
      gl_FragColor=vec4(mix(uAccent,vec3(1.),.35)*smoothstep(.5,.0,d)*vA,1.);}`,
  });
  const nerves = new T.Points(nerveGeometry, nerveMaterial);
  nerves.frustumCulled = false; nerves.renderOrder = 1; scene.add(nerves);
  const nervePosition = nerveGeometry.attributes.position, nerveTmp = new T.Vector3();
  const updateNerves = () => {
    for (let i = 0; i < nerveCount; i++) {
      nerveTmp.set(nerveLocal[i * 3], nerveLocal[i * 3 + 1], nerveLocal[i * 3 + 2]).applyMatrix4(nerveHost[i].matrixWorld);
      nervePosition.setXYZ(i, nerveTmp.x, nerveTmp.y, nerveTmp.z);
    }
    nervePosition.needsUpdate = true;
  };

  // ---------- Agent brains and the streams that feed the head ----------
  const brains = agents.map((agent, i) => {
    const points = new T.Points(brainCloud(high ? 1300 : 420, 100 + i), brainMaterial(agent.color, high ? .0035 : .005));
    const holder = new T.Group(); holder.add(points); scene.add(holder);
    const halo = new T.Mesh(new T.RingGeometry(.62, .64, 64), new T.MeshBasicMaterial({color: agent.color, transparent: true, opacity: .25, blending: T.AdditiveBlending, depthWrite: false, side: T.DoubleSide}));
    holder.add(halo);
    return {holder, points, halo, color: new T.Color(agent.color), active: 0, offset: 0, spin: random(i + 9)() * 6};
  });
  const PER_STREAM = high ? 90 : 40, streamCount = Math.max(1, brains.length);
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
  const LINE = 48;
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

  // Dust drifting in the light, and sparks rising where the body dissolves.
  const dustCount = high ? 520 : 200, dust = new Float32Array(dustCount * 3), dustRand = new Float32Array(dustCount);
  {
    const rnd = random(5);
    for (let i = 0; i < dustCount; i++) { dust.set([(rnd() - .5) * 3, waist - .2 + rnd() * 1.4, (rnd() - .6) * 1.6], i * 3); dustRand[i] = rnd(); }
  }
  const dustGeometry = new T.BufferGeometry();
  dustGeometry.setAttribute('position', new T.BufferAttribute(dust, 3));
  dustGeometry.setAttribute('aRand', new T.BufferAttribute(dustRand, 1));
  const dustMaterial = new T.ShaderMaterial({transparent: true, depthWrite: false, blending: T.AdditiveBlending,
    uniforms: {uTime: time, uPixel: {value: 1}, uWaist: {value: waist}, uAccent: accent},
    vertexShader: `attribute float aRand;uniform float uTime,uPixel,uWaist;varying float vA;
      void main(){vec3 p=position;float rise=fract(aRand*7.+uTime*(.02+.03*aRand));
        bool spark=aRand<.35;
        if(spark){p=vec3((aRand-.17)*1.4,uWaist+.02+rise*.35,.02+sin(aRand*50.)*.08);vA=(1.-rise)*.9;}
        else{p.y+=sin(uTime*.2+aRand*30.)*.05;p.x+=cos(uTime*.15+aRand*20.)*.05;vA=.18+.2*sin(uTime+aRand*40.);}
        vec4 mv=modelViewMatrix*vec4(p,1.);gl_PointSize=(spark?.005:.0035)*(.5+aRand)*uPixel/-mv.z;gl_Position=projectionMatrix*mv;}`,
    fragmentShader: `uniform vec3 uAccent;varying float vA;void main(){float d=length(gl_PointCoord-.5);
      gl_FragColor=vec4(mix(uAccent,vec3(1.),.4)*smoothstep(.5,.0,d)*vA,1.);}`,
  });
  const dustPoints = new T.Points(dustGeometry, dustMaterial); dustPoints.frustumCulled = false; scene.add(dustPoints);

  // Two thin rings of light behind the head.
  const rings = [];
  for (const [r, opacity] of [[.21, .35], [.26, .18]]) {
    const ring = new T.Mesh(new T.RingGeometry(r, r + .0025, 128, 1, 0, Math.PI * 1.7),
      new T.MeshBasicMaterial({color: 0x56d8ff, transparent: true, opacity, blending: T.AdditiveBlending, depthWrite: false}));
    scene.add(ring); rings.push(ring);
  }

  // ---------- Camera and layout ----------
  const headWorld = new T.Vector3(), brainWorld = new T.Vector3();
  let width = 1, height = 1, pixel = 1;
  const layout = {size: .15, slots: []};
  const composer = high && bloom !== 'off' ? new EffectComposer(renderer) : null;
  let bloomPass = null;
  if (composer) {
    composer.addPass(new RenderPass(scene, camera));
    bloomPass = new UnrealBloomPass(new T.Vector2(256, 256), .8, .5, .6);
    composer.addPass(bloomPass);
    composer.addPass(new OutputPass());
  }
  // Bloom is earned: on with a GPU (or when asked), off on slow software rendering.
  let glowOn = bloom === 'on', frames = 0, slow = 0, lastNow = 0;
  const resize = () => {
    const w = Math.max(1, canvas.clientWidth), h = Math.max(1, canvas.clientHeight);
    const ratio = Math.min(2, devicePixelRatio || 1), budget = high ? 2.2e6 : 1.1e6;
    pixel = Math.min(ratio, Math.sqrt(budget / (w * h)));
    width = Math.round(w * pixel); height = Math.round(h * pixel);
    renderer.setSize(width, height, false);
    composer?.setSize(width, height);
    camera.aspect = w / h;
    const top = headBox.max.y + .1, aspect = w / h, headY = genoCenter.y;
    const portrait = agents.length > 0 && aspect < .8;
    let halfH, cy;
    if (portrait) {
      // Tall phone screens: the figure fills the height and the brains ring the head in an arc.
      halfH = (top + .5 - waist) * .56;
      cy = top + .5 - halfH * .98;
    } else {
      // Wide screens: the bust with the head near the top, the brains in two columns beside it.
      const halfW = agents.length ? .62 : .36;
      halfH = Math.max(halfW / aspect, (top - waist) * .48);
      cy = top - halfH * (agents.length ? .78 : .86);
    }
    const distance = halfH / Math.tan(T.MathUtils.degToRad(camera.fov / 2));
    camera.position.set(0, cy, distance); camera.lookAt(0, cy, 0); camera.updateProjectionMatrix();
    const visibleW = halfH * aspect;
    layout.size = portrait ? Math.min(.1, visibleW * .27) : .15;
    layout.slots = agents.map((_, i) => {
      const side = i % 2 ? 1 : -1, row = Math.floor(i / 2);
      if (portrait) {
        // One arc over the head, left to right: 4 2 0 | 1 3 5 (the first agents nearest the top).
        const angle = side * (.3 + row * .6), rx = visibleW * .8, ry = Math.min(.32, rx * 1.05);
        return new T.Vector3(Math.sin(angle) * rx, headY + .1 + Math.cos(angle) * ry, -.05);
      }
      const x = side * Math.min(visibleW * .74, .78), y = top - .12 - row * Math.min(.36, halfH * .48);
      return new T.Vector3(x, y, -.05);
    });
    const unit = height / (2 * Math.tan(T.MathUtils.degToRad(camera.fov / 2)));
    for (const b of brains) b.points.material.uniforms.uPixel.value = unit;
    headBrain.material.uniforms.uPixel.value = unit;
    streamMaterial.uniforms.uPixel.value = unit; dustMaterial.uniforms.uPixel.value = unit; nerveMaterial.uniforms.uPixel.value = unit;
  };
  resize();
  const observer = new ResizeObserver(resize); observer.observe(canvas);

  const weights = skin.morphTargetInfluences, ids = skin.morphTargetDictionary;
  const set = (name, value) => { if (ids[name] !== undefined) weights[ids[name]] = T.MathUtils.clamp(value, 0, 1); };
  const anchors = brains.map(() => ({x: 0, y: 0}));
  const projected = new T.Vector3();
  const control = new T.Vector3();
  let last = 0;
  // Additive points pile up when a brain is small on screen: dim them by their on-screen size.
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
    // Colour of the moment: the answering agent's, else Hamroh's cyan.
    const tint = activeIndex >= 0 && brains[activeIndex] ? brains[activeIndex].color : new T.Color(0x3fe0ff);
    accent.value.lerp(tint, Math.min(1, dt * 3));
    flowPower.value += ((p.flow ?? 0) + (activeIndex >= 0 ? .6 : 0) - flowPower.value) * Math.min(1, dt * 2);
    voice.value = p.jaw;
    glass.value = 1;

    pose(now, {yaw: p.x, pitch: p.y + d * .3 - bounce * .08, roll: p.roll + d * .05 - s * .02 + cry * .03 * Math.sin(now * 2.1)}, {nod: d * .12});
    for (const eye of eyeParts) eye.rotation.set(-(p.eyeY * .24 + d * .09), p.eyeX * .33, 0, 'YXZ');

    weights.fill(0);
    set('browInnerUp', d * .98 + s * .1); set('jawForward', a * .52);
    set('jawOpen', p.jaw * .78 + s * .29 + d * .074 + laugh * .18 + bounce * .3);
    set('mouthFunnel', p.roundness * .67); set('mouthPucker', p.roundness * .23 + d * .14);
    set('mouthShrugLower', d * .76); set('mouthRollLower', a * .33);
    for (const side of ['L', 'R']) {
      const sideSet = (key, v) => set(key + '_' + side, v);
      sideSet('mouthSmile', s * (side === 'L' ? 1 : .92)); sideSet('cheekSquint', s * .94 + a * .12);
      sideSet('mouthDimple', s * .49); sideSet('mouthUpperUp', s * .39 + a * .16);
      sideSet('eyeSquint', s * .45 + a * .68 + laugh * .35 + cry * .4); sideSet('eyeBlink', p.blink + d * .12 + cry * .18);
      sideSet('browDown', a * (side === 'L' ? 1 : .89) + d * .17);
      sideSet('noseSneer', a * .61); sideSet('mouthPress', a * .9);
      sideSet('mouthFrown', d * .98 + a * .22); sideSet('browOuterUp', s * .17);
      sideSet('eyeWide', p.attention * .13);
    }
    tears.forEach((tear, i) => {
      const fall = (now * .55 + i * .5) % 1;
      tear.drop.visible = cry > .05;
      tear.drop.material.opacity = Math.min(1, cry * 1.4) * (1 - fall * .7);
      tear.drop.position.set(tear.x + fall * tear.r * .3 * Math.sign(tear.x), tear.y - fall * tear.r * 5, tear.z + fall * tear.r * .6);
    });
    irisMaterial.emissive.copy(accent.value).multiplyScalar(.9);

    scene.updateMatrixWorld(true);
    updateNerves(); nerveSpeak.value += (Math.min(1, p.jaw * 2 + p.attention * .3) - nerveSpeak.value) * Math.min(1, dt * 3);
    // The head's brain: brightest while thinking or hearing an agent.
    const hb = headBrain.material.uniforms;
    hb.uTime.value = now; hb.uColor.value.copy(accent.value).lerp(new T.Color(0xffffff), .15);
    hb.uFlow.value = flowPower.value; hb.uActive.value = .35 + p.attention * .3 + (activeIndex >= 0 ? .5 : 0);
    headBrain.rotation.y = Math.sin(now * .3) * .08;
    headBrain.getWorldPosition(headWorld);
    hb.uGain.value = gainFor(craniumWidth, headWorld, headBrain.geometry.attributes.position.count);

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
      u.uTime.value = now; u.uActive.value = brain.active; u.uFlow.value = flowPower.value;
      u.uGain.value = gainFor(layout.size * .9, brain.holder.position, brain.points.geometry.attributes.position.count) * (1 + brain.active * .5);
      // Data flows from every brain all the time; the answering one floods its stream.
      brain.offset += dt * (.12 + flowPower.value * .15 + brain.active * .55);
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
      // Where the label goes: just under the brain, in canvas fractions.
      projected.copy(brainWorld); projected.y -= layout.size * .72; projected.project(camera);
      anchors[i].x = (projected.x + 1) / 2; anchors[i].y = (1 - projected.y) / 2;
    });
    rings.forEach((ring, i) => {
      ring.position.set(headWorld.x, headWorld.y - .02, headWorld.z - .22 - i * .03);
      ring.rotation.set(0, 0, now * (i ? -.15 : .22));
      ring.material.color.copy(accent.value);
    });
    rim.color.copy(accent.value);

    // Frame pacing decides whether the bloom is affordable.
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
    tearMaterial.dispose(); sky.dispose(); environment.dispose(); composer?.dispose(); renderer.dispose();
  }};
}
