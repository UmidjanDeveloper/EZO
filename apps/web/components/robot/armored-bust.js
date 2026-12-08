// Optimus’s ceramic humanoid. Voice and agent animation share the existing 3D stage.
import * as T from 'three';
import {GLTFLoader} from 'three/addons/loaders/GLTFLoader.js';
import {RoomEnvironment} from 'three/addons/environments/RoomEnvironment.js';
import {EffectComposer} from 'three/addons/postprocessing/EffectComposer.js';
import {RenderPass} from 'three/addons/postprocessing/RenderPass.js';
import {UnrealBloomPass} from 'three/addons/postprocessing/UnrealBloomPass.js';
import {OutputPass} from 'three/addons/postprocessing/OutputPass.js';
import {RoundedBoxGeometry} from 'three/addons/geometries/RoundedBoxGeometry.js';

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

// Only a few of the 52 facial poses contribute to a frame. Blending the
// active deltas avoids fetching all 52 texture layers for every vertex.
function facialBlend(geometry, weights) {
  const channels = ["position", "normal"].map(name => {
    const base = geometry.getAttribute(name);
    const unpack = attr => {
      const values = new Float32Array(attr.count * 3);
      for (let i = 0; i < attr.count; i++) {
        values[i*3] = attr.getX(i);
        values[i*3+1] = attr.getY(i);
        values[i*3+2] = attr.getZ(i);
      }
      return values;
    };
    const rest = unpack(base);
    const output = new T.BufferAttribute(rest.slice(), 3).setUsage(T.DynamicDrawUsage);
    const deltas = geometry.morphAttributes[name].map(unpack);
    geometry.setAttribute(name, output);
    return {rest, output, deltas};
  });
  geometry.morphAttributes = {};
  const previous = new Float32Array(weights.length);
  previous.fill(-1);
  return () => {
    if (weights.every((w,i) => Math.abs(w-previous[i]) < .002)) return;
    previous.set(weights);
    for (const {rest, output, deltas} of channels) {
      const result = output.array;
      result.set(rest);
      for (let pose=0; pose<weights.length; pose++) {
        if (weights[pose] < .002) continue;
        const delta=deltas[pose], weight=weights[pose];
        for (let i=0; i<result.length; i++) result[i]+=delta[i]*weight;
      }
      output.needsUpdate=true;
    }
  };
}

/**
 * Builds the stage on `canvas`. `quality` "low" (phones) builds lighter shapes and never blooms.
 * `agents` are the small brains: [{id, color}].
 */
export async function createPortrait(canvas, signal, {quality = 'high', agents = [], bloom = 'auto'} = {}) {
  const response = await fetch('/humanoid/face-rig.glb', {signal});
  if (!response.ok) throw new Error('Optimus face rig unavailable');
  const model = await new GLTFLoader().parseAsync(await response.arrayBuffer(), '');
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
  scene.environment = environment.texture; scene.environmentIntensity = .5;
  room.dispose(); pmrem.dispose();
  const lamp = (color, power, x, y, z) => { const l = new T.DirectionalLight(color, power); l.position.set(x, y, z); scene.add(l); return l; };
  lamp(0xfff0e2, 1.35, -2, 3.5, 2.5); lamp(0x8aabff, .55, 3, 1.2, 2.5); const rim = lamp(0x39e6ff, 1.2, 0, 2.2, -3);
  const time = {value: 0};
  const accent = new T.Color(0x3fe0ff);

  const ceramic = new T.MeshStandardMaterial({color: 0xd3d8de, metalness: .1, roughness: .42});
  const alloy = new T.MeshStandardMaterial({color: 0x778894, metalness: .78, roughness: .34});
  const graphite = new T.MeshStandardMaterial({color: 0x1b2630, metalness: .62, roughness: .43});
  const inset = new T.MeshStandardMaterial({color: 0x364753, metalness: .55, roughness: .48});
  const amber = new T.MeshStandardMaterial({color: 0x55412e, emissive: 0xf79b37, emissiveIntensity: .9});
  const glows = [];
  const bot = new T.Group(); scene.add(bot);
  function add(parent, geometry, material, x = 0, y = 0, z = 0) {
    const mesh = new T.Mesh(geometry, material);
    mesh.position.set(x, y, z); parent.add(mesh);
    return mesh;
  }
  function oval(parent, material, x, y, z, width, height, depth) {
    const mesh = add(parent, new T.SphereGeometry(1, seg(26), seg(18)), material, x, y, z);
    mesh.scale.set(width, height, depth);
    return mesh;
  }
  function cyan(parent, geometry, x, y, z) {
    const material = new T.MeshBasicMaterial({color: accent.clone(), toneMapped: false});
    glows.push(material);
    return add(parent, geometry, material, x, y, z);
  }
  function fastener(parent, x, y, z, radius) {
    const base = add(parent, new T.TorusGeometry(radius, radius * .22, 6, seg(18)), graphite, x, y, z);
    add(parent, new T.CircleGeometry(radius * .78, seg(18)), alloy, x, y, z + .001);
    return base;
  }
  function tube(parent, points, radius, material) {
    const path = new T.CatmullRomCurve3(points.map(point => new T.Vector3(...point)));
    add(parent, new T.TubeGeometry(path, seg(16), radius, 6, false), material);
  }

  // The torso: one ceramic shell lofted through a profile, square through the chest, round at the
  // neck. Its features are pressed into the surface and painted by the same masks: a deep dark collar
  // well around the neck, and two recesses low on the chest filled with a dark hexagonal mesh.
  const torso = new T.Group(); bot.add(torso);
  const body = new T.Group(); torso.add(body);
  const roundedRect = (px, py, bx, by, r) => {
    const qx = Math.abs(px) - bx + r, qy = Math.abs(py) - by + r;
    return Math.hypot(Math.max(qx, 0), Math.max(qy, 0)) + Math.min(Math.max(qx, qy), 0) - r;
  };
  const WELL = [0, 1.45, .105, .13, .07], RECESS = [.108, 1.165, .074, .06, .028];
  {
    const profile = new T.CatmullRomCurve3([ // half width, half depth, height
      [.214, .11, .98], [.22, .112, 1.06], [.232, .118, 1.14], [.24, .122, 1.22], [.244, .123, 1.3],
      [.243, .12, 1.35], [.232, .112, 1.38], [.2, .1, 1.396], [.15, .088, 1.41], [.11, .075, 1.425],
      [.085, .068, 1.44],
    ].map(point => new T.Vector3(...point)));
    const rings = high ? 40 : 24, around = high ? 96 : 56;
    const positions = [], pushes = [], index = [];
    for (let r = 0; r <= rings; r++) {
      const {x: w, y: d, z: y} = profile.getPoint(r / rings);
      const n = 2 + 1.6 * T.MathUtils.smoothstep(w, .1, .22);
      for (let j = 0; j <= around; j++) {
        const a = -Math.PI / 2 + j / around * Math.PI * 2, c = Math.cos(a), s = Math.sin(a);
        const x = w * Math.sign(c) * Math.abs(c) ** (2 / n);
        const z = d * Math.sign(s) * Math.abs(s) ** (2 / n);
        if (s > 0) {
          const well = 1 - T.MathUtils.smoothstep(roundedRect(x, y - WELL[1], WELL[2], WELL[3], WELL[4]), -.022, -.004);
          const recess = 1 - T.MathUtils.smoothstep(roundedRect(Math.abs(x) - RECESS[0], y - RECESS[1], RECESS[2], RECESS[3], RECESS[4]), -.006, .002);
          pushes.push(s * (.075 * well + .016 * recess));
        } else {
          pushes.push(0);
        }
        positions.push(x, y, z);
      }
    }
    for (let r = 0; r < rings; r++) {
      for (let j = 0; j < around; j++) {
        const a = r * (around + 1) + j, b = a + around + 1;
        index.push(a, b, a + 1, a + 1, b, b + 1);
      }
    }
    const geometry = new T.BufferGeometry();
    geometry.setAttribute('position', new T.Float32BufferAttribute(positions, 3));
    geometry.setIndex(index);
    // Normals come from the smooth shell before the well and recesses are pressed in: their walls are
    // painted dark, and the white surface around them keeps its shading instead of stepping.
    geometry.computeVertexNormals();
    const position = geometry.getAttribute('position');
    pushes.forEach((push, i) => position.setZ(i, position.getZ(i) - push));
    const shell = ceramic.clone();
    shell.onBeforeCompile = shader => {
      shader.vertexShader = 'varying vec3 vBody;\n' + shader.vertexShader.replace('#include <begin_vertex>',
        '#include <begin_vertex>\nvBody=position;');
      shader.fragmentShader = `varying vec3 vBody;
        float rrect(vec2 p,vec2 b,float r){vec2 q=abs(p)-b+r;return length(max(q,0.))+min(max(q.x,q.y),0.)-r;}
        float hexEdge(vec2 p){const vec2 s=vec2(1.,1.7320508);vec4 c=floor(vec4(p,p-vec2(.5,1.))/s.xyxy)+.5;
          vec4 h=vec4(p-c.xy*s,p-(c.zw+.5)*s);vec2 q=abs(dot(h.xy,h.xy)<dot(h.zw,h.zw)?h.xy:h.zw);return .5-max(dot(q,s*.5),q.x);}
        ` + shader.fragmentShader.replace('#include <color_fragment>', `#include <color_fragment>
        float x=vBody.x, ax=abs(x), y=vBody.y, z=vBody.z;
        vec3 dark=vec3(.05,.062,.075);
        // The flanks between the chest plate and the arms are the dark body underneath.
        float flank=(1.-smoothstep(.05,.075,z))*(1.-smoothstep(1.33,1.37,y));
        diffuseColor.rgb=mix(diffuseColor.rgb,dark*1.6,flank);
        float wd=rrect(vec2(x,y-${WELL[1]}),vec2(${WELL[2]},${WELL[3]}),${WELL[4]});
        float rd=rrect(vec2(ax-${RECESS[0]},y-${RECESS[1]}),vec2(${RECESS[2]},${RECESS[3]}),${RECESS[4]});
        float front=smoothstep(.04,.07,z);
        float seam=(1.-smoothstep(.0015,.0045,ax))*(1.-smoothstep(1.3,1.31,y))*front;
        seam=max(seam,(1.-smoothstep(.001,.004,abs(rd-.004)))*front);
        seam=max(seam,(1.-smoothstep(.001,.004,abs(y-1.03)))*front);
        diffuseColor.rgb*=1.-.75*seam;
        float well=1.-smoothstep(-.001,.002,wd);
        diffuseColor.rgb=mix(diffuseColor.rgb,dark*(.35+.5*smoothstep(-.02,0.,wd)),well);
        float recess=(1.-smoothstep(-.001,.002,rd))*front;
        if(recess>0.){
          float hexLine=1.-smoothstep(.035,.1,hexEdge(vec2(x,y)/.0105));
          vec3 mesh=mix(dark*.7,vec3(.2,.23,.26),hexLine*.8)*(.6+.4*smoothstep(-.035,-.008,rd));
          diffuseColor.rgb=mix(diffuseColor.rgb,mesh,recess);
        }
      `).replace('#include <roughnessmap_fragment>', `#include <roughnessmap_fragment>
        roughnessFactor=mix(roughnessFactor,1.,max(max(well,flank),recess*.6));`);
    };
    add(body, geometry, shell);
  }
  for (const side of [-1, 1]) {
    // Round sensors beside the well, amber slots toward the shoulders, the lights in each recess.
    fastener(body, side * .135, 1.3, .118, .016);
    const slot = add(body, new RoundedBoxGeometry(.062, .014, .01, 1, .004), graphite, side * .19, 1.352, .1);
    slot.rotation.set(0, side * .35, side * .14);
    const lamp = add(body, new T.BoxGeometry(.05, .006, .006), amber, side * .19, 1.352, .104);
    lamp.rotation.copy(slot.rotation);
    cyan(body, new T.SphereGeometry(.0055, 8, 6), side * .155, 1.2, .102);
    oval(body, amber, side * .108, 1.118, .1, .026, .009, .008);
    fastener(body, side * .03, 1.26, .121, .006);
    fastener(body, side * .2, 1.25, .108, .006).rotation.y = side * .45;
  }
  fastener(body, 0, 1.06, .112, .007);

  // The arms stand apart from the chest across a dark gap: a ceramic shoulder module with a bolt, a
  // joint with a cyan ring at the armpit, then the upper arm.
  for (const side of [-1, 1]) {
    const arm = new T.Group(); arm.position.set(side * .304, 0, 0); torso.add(arm);
    oval(arm, graphite, -side * .02, 1.26, 0, .05, .1, .06);
    add(arm, new RoundedBoxGeometry(.112, .21, .14, high ? 4 : 2, .045), ceramic, side * .004, 1.278, 0);
    fastener(arm, side * .014, 1.3, .071, .015);
    add(arm, new T.CylinderGeometry(.04, .04, .05, seg(20)), graphite, 0, 1.165, 0);
    const joint = add(arm, new T.TorusGeometry(.022, .006, 8, seg(24)), alloy, 0, 1.16, .042);
    cyan(arm, new T.TorusGeometry(.014, .003, 6, seg(24)), 0, 1.16, .047);
    joint.rotation.y = 0;
    add(arm, new RoundedBoxGeometry(.09, .2, .11, high ? 4 : 2, .035), ceramic, 0, 1.03, 0);
  }

  // The neck rises from the well: a dark column, a glowing cyan core behind three alloy bars, a
  // piston and a cable either side, and a bracket at its base.
  const neck = new T.Group(); neck.position.set(0, 1.43, 0); bot.add(neck);
  add(neck, new T.CylinderGeometry(.046, .054, .2, seg(24)), graphite, 0, .01, -.012);
  cyan(neck, new T.BoxGeometry(.016, .09, .004), 0, .0, .042);
  for (let i = 0; i < 3; i++) add(neck, new T.BoxGeometry(.03, .006, .008), alloy, 0, -.03 + i * .03, .046);
  add(neck, new T.BoxGeometry(.13, .014, .03), alloy, 0, -.055, .036);
  for (const side of [-1, 1]) {
    tube(neck, [[side * .062, -.08, .035], [side * .052, .0, .03], [side * .044, .09, .005]], .008, alloy);
    add(neck, new T.CylinderGeometry(.012, .012, .06, seg(12)), graphite, side * .06, -.045, .034).rotation.z = side * .1;
    tube(neck, [[side * .03, -.08, .02], [side * .036, .02, .036], [side * .03, .085, .02]], .006, graphite);
  }

  const head = new T.Group(); head.position.set(0, 1.52, 0); bot.add(head);
  const skull = new T.Group(); skull.position.set(0, .118, .014); skull.scale.setScalar(.163);
  skull.add(model.scene); head.add(skull);
  const face = model.scene.getObjectByName('head').children[0];
  face.material = ceramic.clone();
  face.material.onBeforeCompile = shader => {
    shader.vertexShader = 'varying vec3 vShell;\n' + shader.vertexShader.replace('#include <begin_vertex>',
      '#include <begin_vertex>\nvShell=(position-vec3(5593.,9248.,9301.))*.000194938;');
    shader.fragmentShader = 'varying vec3 vShell;\n' + shader.fragmentShader.replace('#include <color_fragment>', `#include <color_fragment>
      float x=abs(vShell.x), y=-vShell.z, front=vShell.y;
      float rear=1.-smoothstep(-.12,.02,front);
      float seam=abs(y-(.99-.08*(1.-smoothstep(.32,.55,x))));
      float inset=(1.-smoothstep(.003,.010,seam))*smoothstep(.06,.32,front)*(1.-smoothstep(.40,.55,x));
      float lipRegion=1.-smoothstep(.70,1.20,length(vec2(vShell.x/.275,(y+.40)/.175)));
      float inner=lipRegion*(1.-smoothstep(.37,.54,front));
      diffuseColor.rgb*=1.-.70*rear-.16*inset;
      diffuseColor.rgb=mix(diffuseColor.rgb,vec3(.032,.041,.050),inner*.95);
    `);
  };
  model.scene.getObjectByName('teeth').children[0].material = new T.MeshStandardMaterial({
    color: 0x828e92, roughness: .72,
  });
  model.scene.updateMatrixWorld(true);
  const eyes = [];
  for (const [i, name] of ['eyeLeft', 'eyeRight'].entries()) {
    const side = i ? 1 : -1;
    const original = model.scene.getObjectByName(name).children[0];
    original.geometry.computeBoundingBox();
    const center = original.localToWorld(original.geometry.boundingBox.getCenter(new T.Vector3()));
    const pivot = new T.Group(); pivot.position.copy(skull.worldToLocal(center)); skull.add(pivot);
    original.visible = false;
    oval(pivot, inset, 0, 0, 0, .187, .180, .185);
    oval(pivot, graphite, 0, 0, .177, .077, .075, .014);
    cyan(pivot, new T.TorusGeometry(.062, .007, 6, seg(28)), 0, 0, .192);
    for (let notch = 0; notch < 6; notch++) {
      const angle = notch * Math.PI / 3;
      cyan(pivot, new T.SphereGeometry(.009, 8, 5),
        .072 * Math.cos(angle), .072 * Math.sin(angle), .19);
    }
    eyes.push(pivot);
    const cap = oval(skull, graphite, side * .85, .27, -.33, .088, .35, .255);
    cap.rotation.z = side * .15;
    oval(skull, alloy, side * .905, .24, -.29, .046, .18, .125);
    const temple = cyan(skull, new T.SphereGeometry(.040, 10, 7), side * .74, .92, .16);
    temple.scale.set(.65, 1, .62);
  }
  const brainAnchor = new T.Object3D();
  brainAnchor.position.set(0, .92, .63); skull.add(brainAnchor);
  const weights = face.morphTargetInfluences;
  const target = face.morphTargetDictionary;
  const blendFace = facialBlend(face.geometry, weights);
  const morph = (name, value) => { weights[target[name]] = T.MathUtils.clamp(value, 0, 1); };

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
    // Only the lights bloom (they are drawn brighter than 1); white ceramic never does.
    bloomPass = new UnrealBloomPass(new T.Vector2(256, 256), .5, .4, 1.15);
    composer.addPass(bloomPass);
    composer.addPass(new OutputPass());
  }
  // Bloom is earned: on with a GPU (or when asked), off on slow software rendering.
  let glowOn = bloom === 'on', frames = 0, slow = 0, lastNow = 0;
  // Resolution is earned too: where frames come slowly the canvas draws fewer pixels, down to half.
  // A software renderer (no GPU, or a blocklisted one, as on many older office PCs) starts at half
  // resolution instead of spending its first seconds at full size before the pacing catches up.
  const gl = renderer.getContext(), debug = gl.getExtension('WEBGL_debug_renderer_info');
  const software = /swiftshader|llvmpipe|softpipe|software/i.test(
    `${gl.getParameter(gl.RENDERER)} ${debug ? gl.getParameter(debug.UNMASKED_RENDERER_WEBGL) : ''}`);
  let renderScale = software ? .5 : 1, paceLast = 0, paceRounds = 0;
  canvas.dataset.scale = renderScale.toFixed(2);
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
    body.scale.set(1 + breath * .004, 1, 1 + breath * .006);
    neck.position.y = 1.43 + breath * .003;
    head.position.y = 1.52 + breath * .003 - bounce * .006;
    head.rotation.set(-(p.y * .32) + d * .22 - bounce * .05, p.x * .5, p.roll + d * .04 + cry * .03 * Math.sin(now * 2.1) - s * .02, 'YXZ');

    // Preserve the voice-driven viseme inputs and apply them to the articulated face.
    speech += ((p.mouth ? 1 : 0) - speech) * Math.min(1, dt * 10);
    if (p.mouth) Object.assign(lips, p.mouth);
    const g = speech;
    const level = g * (.1 + .7 * lips.open + .25 * lips.round + .2 * lips.wide) * (1 - .85 * lips.closed) + (1 - g) * p.jaw;
    weights.fill(0);
    const jaw = T.MathUtils.clamp(level * .61 + bounce * .21 + s * .12, 0, 1);
    morph('jawOpen', jaw);
    morph('mouthFunnel', (g * lips.round + (1 - g) * p.roundness) * .68);
    morph('mouthPucker', g * lips.round * .25);
    // mouthClose only draws the lips together over an open jaw; past the jaw's opening it pushes the
    // lower lip up through the upper one, so it never exceeds the jaw.
    morph('mouthClose', Math.min(g * lips.closed * .75, jaw));
    morph('mouthShrugLower', d * .61);
    morph('browInnerUp', d * .83 + p.attention * .12);
    for (const side of ['L', 'R']) {
      morph('eyeBlink_' + side, p.blink + d * .12);
      morph('cheekSquint_' + side, s * .88);
      morph('browDown_' + side, a * .85);
      morph('mouthSmile_' + side, s * .94);
      morph('mouthFrown_' + side, d * .89);
      morph('eyeSquint_' + side, a * .53 + s * .22);
      morph('mouthUpperUp_' + side, s * .23 + g * lips.fricative * .15);
      morph('mouthStretch_' + side, g * lips.wide * .59);
    }
    blendFace();
    for (const eye of eyes) eye.rotation.set(-p.eyeY * .24, p.eyeX * .38, 0);
    for (const material of glows) material.color.copy(accent).multiplyScalar(glowOn && composer ? 2.4 : 1);

    scene.updateMatrixWorld(true);
    brainAnchor.getWorldPosition(headWorld);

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
    if (paces.length >= (paceRounds ? 20 : 6)) {
      paceRounds++;
      paces.sort((x, y) => x - y);
      const median = paces[paces.length >> 1];
      paces.length = 0;
      // The first round only ever lowers the resolution: its few frames include the fast ones before
      // the shaders settle.
      const next = median > 90 ? .5 : median > 45 ? Math.max(.5, renderScale * .75)
        : median < 20 && paceRounds > 1 ? Math.min(1, renderScale / .75) : renderScale;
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
    sky.dispose(); environment.dispose(); composer?.dispose(); renderer.dispose();
  }};
}
