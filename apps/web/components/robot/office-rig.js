import * as T from "three";
import { armPose, stepPose } from "./stride";
import { createBrains, drawBrains } from "./brain-layer";

// Rings describe the silhouette and depth of each armour plate. The front UVs
// are in the original office camera's coordinates. The rear is brushed metal.
function armour(rows, origin, atlas, metal, horizontal = false) {
  const positions = [],
    uv = [],
    front = [],
    back = [];
  const segments = 48;
  for (const [i, [along, left, right, depth]] of rows.entries()) {
    for (let j = 0; j <= segments; j++) {
      const theta = Math.PI * ((j / segments) * 2 - 0.5);
      const across = (left + right) / 2 + (Math.sin(theta) * (right - left)) / 2;
      const x = horizontal ? along : across,
        y = horizontal ? across : along;
      positions.push(x - origin[0], origin[1] - y, depth * Math.cos(theta));
      uv.push(x / 1672, 1 - (y + 300) / 1241);
      if (i && j) {
        const a = i * (segments + 1) + j,
          b = a - segments - 1;
        const indices = j <= segments / 2 ? front : back;
        indices.push(a - 1, b - 1, b, a - 1, b, a);
      }
    }
  }
  const geometry = new T.BufferGeometry();
  geometry.setAttribute("position", new T.Float32BufferAttribute(positions, 3));
  geometry.setAttribute("uv", new T.Float32BufferAttribute(uv, 2));
  geometry.setIndex([...front, ...back]);
  geometry.addGroup(0, front.length, 0);
  geometry.addGroup(front.length, back.length, 1);
  geometry.computeVertexNormals();
  return new T.Mesh(geometry, [atlas, metal]);
}

function flag(texture) {
  const cloth = new T.PlaneGeometry(1, 1, 32, 50);
  const position = cloth.attributes.position;
  const tint = new Float32Array(position.count * 3);
  cloth.setAttribute("color", new T.BufferAttribute(tint, 3));
  const mesh = new T.Mesh(cloth, new T.MeshBasicMaterial({ map: texture, vertexColors: true, side: T.DoubleSide }));
  const rest = [];
  for (let i = 0; i < position.count; i++) {
    const u = cloth.attributes.uv.getX(i),
      v = 1 - cloth.attributes.uv.getY(i);
    const y = 840 * v;
    const left = Math.max(71, 238 - 0.235 * y),
      right = Math.min(393, 251 + 0.2 * y);
    const x = left + u * (right - left);
    cloth.attributes.uv.setXY(i, x / 1672, 1 - (300 + y) / 1241);
    rest.push([x, y, u, v]);
  }
  function wave(t) {
    rest.forEach(([x, y, u, v], i) => {
      const gust = 0.65 + 0.24 * Math.sin(t * .57 - v) + 0.11 * Math.cos(t * 1.12);
      const phase = 8 * u - 4 * v - t * 1.55 + .44 * Math.sin(t * .75 + u);
      const edge = Math.sin(Math.PI * u) * v * gust;
      const dz = 22 * edge * Math.sin(phase) + 6 * edge * Math.cos(phase * 1.7);
      position.setXYZ(i, x + dz * 0.31, -y + dz * 0.09, dz);
      const light = 1 + 0.13 * edge * Math.cos(phase);
      tint.fill(light, i * 3, i * 3 + 3);
    });
    position.needsUpdate = true;
    cloth.attributes.color.needsUpdate = true;
  }
  wave(0);
  cloth.computeBoundingSphere();
  return { mesh, wave };
}

/**
 * @param {HTMLCanvasElement} canvas
 * @param {AbortSignal} signal
 * @param {{ brains?: { layer: HTMLCanvasElement, agents: readonly { id: string, color: string }[], low?: boolean } }} [options]
 *   With `brains`, the agents' brains float in an arc over the head on that 2D layer (above the
 *   WebGL canvas) in the desk view, lit and streaming into the head when their agent answers.
 */
export async function createOfficeRig(canvas, signal, options = {}) {
  const loader = new T.TextureLoader();
  const textures = await Promise.all(
    ["council", "office", "office-left", "office-right"].map((name) => loader.loadAsync("/humanoid/" + name + ".webp")),
  );
  if (signal.aborted) {
    textures.forEach((t) => t.dispose());
    return;
  }
  for (const tex of textures) tex.colorSpace = T.SRGBColorSpace;
  const [reference, room, roomLeft, roomRight] = textures;
  const gl = canvas.getContext("webgl2", { antialias: true, alpha: false });
  if (!gl) {
    textures.forEach((t) => t.dispose());
    return;
  }
  const renderer = new T.WebGLRenderer({ canvas, context: gl, antialias: true });
  const scene = new T.Scene(),
    camera = new T.OrthographicCamera(-836, 836, 470, -470, 1, 6000);
  scene.background = new T.Color(0x09121f);
  camera.position.z = 3000;
  const atlas = new T.MeshBasicMaterial({ map: reference, side: T.DoubleSide });
  const steel = new T.MeshStandardMaterial({ color: 0x34445b, metalness: 0.58, roughness: 0.38, side: T.DoubleSide });
  const ceramic = new T.MeshPhysicalMaterial({
    color: 0xe1e6fa,
    metalness: 0.23,
    roughness: 0.3,
    clearcoat: 0.68,
    clearcoatRoughness: 0.18,
  });
  const blue = new T.MeshBasicMaterial({ color: 0x49cfff });
  const white = new T.MeshBasicMaterial({ color: 0xebffff });
  function add(parent, obj, x = 0, y = 0, z = 0) {
    parent.add(obj);
    obj.position.set(x, y, z);
    return obj;
  }
  function node(parent, ...xyz) {
    return add(parent, new T.Group(), ...xyz);
  }
  function ellipsoid(parent, material, x, y, z, w, h, d) {
    const part = add(parent, new T.Mesh(new T.SphereGeometry(1, 32, 20), material), x, y, z);
    part.scale.set(w, h, d);
    return part;
  }
  add(scene, new T.HemisphereLight(0xc3e2ff, 0x405174, 1.75));
  add(scene, new T.DirectionalLight(0xffe1bb, 2.3), -500, 900, 400);
  add(scene, new T.DirectionalLight(0x68bfff, 3.2), 700, 300, -300);
  const office = node(scene);
  add(office, new T.Mesh(new T.PlaneGeometry(1672, 1241), new T.MeshBasicMaterial({ map: room })), 836, -320.5, -400);
  // The room continued to both sides (fading into shadow), so a wide screen shows no empty bars.
  add(office, new T.Mesh(new T.PlaneGeometry(640, 1241), new T.MeshBasicMaterial({ map: roomLeft })), -320, -320.5, -400);
  add(office, new T.Mesh(new T.PlaneGeometry(640, 1241), new T.MeshBasicMaterial({ map: roomRight })), 1992, -320.5, -400);
  // No wall emblem: the owner asked for the room without the gold relief.
  const cloth = flag(reference);
  add(office, cloth.mesh, 0, 0, -300);
  // The polished desk picks up the moving blue light from the visor and wrist LEDs.
  const reflection = new T.ShaderMaterial({
    transparent: true, depthWrite: false, blending: T.AdditiveBlending,
    uniforms: { intensity: { value: 0 }, offset: { value: 0 } },
    vertexShader: "varying vec2 q; void main(){q=uv;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}",
    fragmentShader: `varying vec2 q; uniform float intensity, offset;
      void main(){
        float x=q.x-.5-offset;
        float band=exp(-x*x*205.)+.55*exp(-((abs(x)-.265)*(abs(x)-.265))*1150.);
        gl_FragColor=vec4(.12,.55,1.,band*intensity*sin(3.14159*q.y));
      }`
  });
  add(office,new T.Mesh(new T.PlaneGeometry(1010,86),reflection),846,-898,-200);
  const robot = node(scene, 846, -600, 0);
  const chest = node(robot);
  const limb = (parent, rows, x, y, z, across = false) =>
    add(parent, armour(rows, [846, 600], atlas, steel, across), x, y, z);
  limb(
    chest,
    [
      [382, 778, 913, 41],
      [409, 709, 982, 100],
      [440, 620, 1072, 126],
      [527, 633, 1060, 158],
      [649, 634, 1057, 155],
      [739, 675, 1014, 130],
      [783, 695, 994, 109],
      [805, 755, 932, 65],
    ],
    0,
    0,
    0,
  );
  limb(
    chest,
    [
      [311, 784, 906, 50],
      [367, 776, 916, 66],
      [416, 748, 945, 85],
      [441, 770, 920, 69],
    ],
    0,
    0,
    65,
  );
  const head = node(chest, 0, 287, 85);
  limb(
    head,
    [
      [42, 844, 848, 1],
      [47, 810, 884, 39],
      [60, 778, 915, 72],
      [85, 742, 949, 99],
      [117, 721, 968, 117],
      [163, 701, 989, 135],
      [237, 711, 982, 132],
      [285, 729, 963, 115],
      [323, 762, 930, 89],
      [352, 806, 887, 52],
      [364, 843, 849, 2],
    ],
    0,
    -287,
    0,
  );
  for (const s of [-1, 1]) {
    const x = 846 + s * 141;
    limb(
      head,
      [
        [154, x - 7, x + 7, 12],
        [182, x - 16, x + 16, 46],
        [245, x - 16, x + 16, 46],
        [276, x - 7, x + 7, 9],
      ],
      0,
      -287,
      0,
    );
  }
  const eyes = [];
  for (const x of [-54, 58]) {
    const eye = node(head, x, 77, 137);
    eyes.push(eye);
    const arc = new T.QuadraticBezierCurve3(
      new T.Vector3(-24, 0, 0),
      new T.Vector3(0, 28, 0),
      new T.Vector3(24, 0, 0),
    );
    for (const r of [14, 8, 4, 2.8]) {
      const material =
        r < 3
          ? white
          : new T.MeshBasicMaterial({
              color: 0x008aff,
              transparent: true,
              opacity: r === 4 ? 0.94 : r === 8 ? 0.28 : 0.11,
              depthWrite: false,
              blending: T.AdditiveBlending,
            });
      add(eye, new T.Mesh(new T.TubeGeometry(arc, 24, r, 8, false), material));
    }
  }
  const lip = ellipsoid(head, blue, 1, 20, 124, 30, 1, 2);
  const curve = new T.QuadraticBezierCurve3(
    new T.Vector3(-30, 0, 0),
    new T.Vector3(0, -15, 0),
    new T.Vector3(30, 0, 0),
  );
  const smile = add(
    head,
    new T.Mesh(new T.TubeGeometry(curve, 32, 1, 8, false), new T.MeshBasicMaterial({ color: 0x194567 })),
    1,
    24,
    124,
  );
  // Turned armour sections use a separate inner bearing at each joint.
  function shell(parent, y, z, profile, material = ceramic, depth = 1) {
    const points = profile.map(([r, h]) => new T.Vector2(r, h));
    const part = add(parent, new T.Mesh(new T.LatheGeometry(points, 32), material), 0, y, z);
    part.scale.z = depth;
    return part;
  }
  const arms = [],
    legs = [];
  for (const side of [-1, 1]) {
    const reflect = (rows) => (side < 0 ? rows : rows.map(([y, a, b, d]) => [y, 1692 - b, 1692 - a, d]));
    const shoulder = node(chest, side * 284, 99, 15);
    const upper = node(shoulder, -side * 284, -99, 0);
    limb(
      upper,
      reflect([
        [423, 558, 608, 20],
        [445, 506, 635, 61],
        [490, 475, 625, 86],
        [550, 455, 607, 77],
        [624, 446, 577, 62],
        [717, 401, 526, 62],
        [780, 390, 493, 46],
        [810, 420, 463, 16],
      ]),
      0,
      0,
      38,
    );
    const elbow = node(upper, side * 399, -181, 112);
    const rows = [
      [370, 783, 802, 4],
      [386, 749, 825, 32],
      [423, 727, 853, 62],
      [475, 722, 857, 67],
      [610, 760, 858, 51],
      [696, 778, 859, 42],
      [723, 794, 850, 24],
    ];
    const mirror = (profile) => (side < 0 ? profile : profile.map(([x, a, b, d]) => [1692 - x, a, b, d]));
    limb(elbow, mirror(rows), -side * 399, 181, 72, true);
    const wrist = node(elbow, -side * 255, -31, 102);
    const closedHand = limb(
      wrist,
      mirror([
        [690, 803, 843, 21],
        [731, 771, 857, 44],
        [791, 745, 861, 56],
        [840, 741, 867, 64],
        [867, 758, 861, 46],
        [887, 798, 850, 22],
      ]),
      -side * 144,
      212,
      side < 0 ? 25 : 0,
      true,
    );
    arms.push({ shoulder, elbow, wrist, side, closedHand });
    const hip = node(robot, side * 105, -331, 0);

    ellipsoid(hip, steel, 0, -4, 0, 100, 103, 95);
    shell(hip, -190, 0, [
      [0, -155],
      [62, -152],
      [70, -145],
      [96, 64],
      [96, 93],
      [85, 119],
      [0, 130],
    ]);
    shell(
      hip,
      -190,
      0,
      [
        [70, -135],
        [72, -130],
        [74, -120],
        [70, -116],
      ],
      steel,
    );
    shell(
      hip,
      -190,
      0,
      [
        [72, -114],
        [73, -109],
      ],
      blue,
    );
    ellipsoid(hip, steel, side * 74, -174, 58, 13, 90, 8);
    ellipsoid(hip, blue, side * 74, -174, 66, 4, 70, 4);
    const knee = node(hip, 0, -385, 0);
    const ankle = node(knee, 0, -389, 0);
    hip.rotation.order = "ZXY";
    legs.push({ hip, knee, ankle, side });
    ellipsoid(knee, steel, 0, 0, 0, 83, 93, 88);
    ellipsoid(knee, ceramic, 0, -8, 71, 72, 74, 38);
    ellipsoid(knee, blue, 0, -25, 108, 39, 4, 5);
    shell(
      knee,
      -215,
      -6,
      [
        [0, -156],
        [64, -153],
        [70, -143],
        [82, 61],
        [77, 119],
        [64, 135],
        [0, 138],
      ],
      ceramic,
      1.14,
    );
    shell(
      knee,
      -215,
      -6,
      [
        [67, -139],
        [71, -136],
        [72, -118],
        [68, -112],
      ],
      steel,
      1.16,
    );
    shell(
      knee,
      -215,
      -6,
      [
        [71, -116],
        [72, -109],
      ],
      blue,
      1.16,
    );
    ellipsoid(knee, steel, 0, -193, 84, 32, 104, 9);
    ellipsoid(knee, blue, 0, -193, 93, 4, 76, 4);
    ellipsoid(knee, steel, 0, -389, 0, 70, 71, 67);
    ellipsoid(ankle, ceramic, 0, -57, 67, 104, 61, 157);
    ellipsoid(ankle, steel, 0, -94, 67, 106, 26, 158);
  }
  const waist = node(robot, 0, -230, 0);
  shell(
    waist,
    0,
    0,
    [
      [0, -108],
      [180, -93],
      [169, -25],
      [151, 17],
      [153, 69],
      [0, 76],
    ],
    steel,
    0.8,
  );
  shell(
    waist,
    0,
    0,
    [
      [156, 16],
      [161, 20],
      [161, 26],
      [154, 30],
    ],
    blue,
    0.88,
  );
  for (let i = 0; i < 3; i++)
    shell(
      waist,
      32 + i * 13,
      0,
      [
        [154, 0],
        [166, 3],
        [163, 11],
        [153, 13],
      ],
      steel,
      0.88,
    );
  shell(
    waist,
    -56,
    0,
    [
      [0, -60],
      [143, -58],
      [187, -25],
      [183, 17],
      [170, 26],
      [0, 27],
    ],
    ceramic,
    0.81,
  );
  ellipsoid(waist, steel, 0, 27, 149, 154, 67, 39);
  for (let i = 0; i < 3; i++) ellipsoid(waist, i === 1 ? blue : ceramic, 0, 6 + i * 22, 187, 85 - i * 12, 4, 2);

  const floor = add(scene, new T.Mesh(new T.CircleGeometry(450, 80), steel), 846, -1839, 0);
  floor.rotation.x = -Math.PI / 2;
  const rim = add(scene, new T.Mesh(new T.TorusGeometry(430, 4, 8, 96), blue), 846, -1837, 0);
  rim.rotation.x = -Math.PI / 2;
  // Each finger bends around its own knuckles. Local +X follows the extended index finger.
  const hand = node(arms[1].wrist);
  ellipsoid(hand, steel, 42, 0, 0, 60, 47, 27);
  ellipsoid(hand, ceramic, 41, 0, 16, 52, 45, 19);
  const fingers = [];
  for (let digit = 0; digit < 4; digit++) {
    const root = node(hand, 85, 32 - digit * 21, 0);
    let joint = root;
    const joints = [];
    for (const length of [34, 25, 19]) {
      joints.push(joint);
      ellipsoid(joint, steel, 0, 0, 0, 11, 10, 10);
      ellipsoid(joint, ceramic, length * 0.5, 0, 0, length * 0.56, 9.5, 10);
      joint = node(joint, length, 0, 0);
    }
    fingers.push({ joints, tip: joint });
  }
  const thumb = ellipsoid(hand, ceramic, 57, -34, 31, 35, 12, 13);
  thumb.rotation.z = 0.56;
  const emitter = ellipsoid(fingers[0].tip, blue, 0, 0, 0, 7, 7, 7);
  const studio = node(scene);
  const halo = new T.MeshBasicMaterial({ color: 0x5fcfff, transparent: true, opacity: 0.22 });
  for (const radius of [542, 561, 655]) {
    add(studio, new T.Mesh(new T.TorusGeometry(radius, 1.4, 6, 128), halo), 846, -697, -440);
  }
  for (let i = 0; i < 3; i++) {
    const ring = add(studio, new T.Mesh(new T.TorusGeometry(480 + i * 86, 2, 6, 96), halo), 846, -1836, 0);
    ring.rotation.x = -Math.PI / 2;
  }
  const backdrop = new T.ShaderMaterial({
    depthWrite: false,
    vertexShader:
      "varying vec2 point; void main(){point=position.xy; gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}",
    fragmentShader: `varying vec2 point; void main(){
      float glow=exp(-length(point*vec2(1.,.82))/800.);
      vec2 grid=abs(fract(point/100.+.5)-.5);
      float dots=1.-smoothstep(.01,.023,length(grid));
      gl_FragColor=vec4(vec3(.017,.035,.071)+vec3(.06,.27,.40)*glow+vec3(.04,.16,.21)*dots,1.);
    }`,
  });
  add(studio, new T.Mesh(new T.PlaneGeometry(18000, 9000), backdrop), 846, -720, -750);
  const pointer = new T.Vector3();
  // The agents' brains, drawn in 2D over the WebGL picture (the same glass brains as the 2D stage).
  const brainLayer = options.brains?.layer ?? null;
  const brainContext = brainLayer?.getContext("2d") ?? null;
  const brains = brainContext ? createBrains(options.brains.agents, Boolean(options.brains.low)) : [];
  const anchors = brains.map(() => ({ x: 0.5, y: 0.5, hidden: true }));
  const probe = new T.Vector3();
  /** A point of the office picture (its pixels) on the screen, in CSS pixels. */
  function onScreen(x, y, w, h) {
    probe.set(x, 300 - y, 0).project(camera);
    return { x: ((probe.x + 1) * w) / 2, y: ((1 - probe.y) * h) / 2 };
  }
  function drawBrainLayer(p, w, h, show) {
    if (!brainContext) return;
    const ratio = Math.min(devicePixelRatio || 1, options.brains.low ? 1.5 : 2);
    const width = Math.round(w * ratio),
      height = Math.round(h * ratio);
    if (brainLayer.width !== width || brainLayer.height !== height) {
      brainLayer.width = width;
      brainLayer.height = height;
    }
    brainContext.setTransform(1, 0, 0, 1, 0, 0);
    brainContext.clearRect(0, 0, width, height);
    anchors.forEach((anchor) => (anchor.hidden = !show));
    if (!show) return;
    brainContext.setTransform(ratio, 0, 0, ratio, 0, 0);
    const view = { width: w, height: h, scale: w / (camera.right - camera.left) };
    const { spots, size } = drawBrains(brainContext, brains, view, onScreen(846, 535, w, h), onScreen(846, 355, w, h),
      onScreen(846, 424, w, h), p.time, p.agent ?? -1, p.flow ?? 0);
    spots.forEach((spot, i) => {
      anchors[i].x = spot.x / w;
      anchors[i].y = (spot.y + size * 0.42) / h;
    });
  }
  let previousTime = 0,
    gesture = 0,
    aim = 0,
    turn = 0,
    speech = 0,
    entrance = 1,
    enteredAt = 0,
    lastPresentation;
  // A projected contact shadow keeps the feet grounded during the approach.
  const contact = new T.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    side: T.DoubleSide,
    vertexShader:
      "varying vec2 q; void main(){q=uv*2.-1.;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}",
    fragmentShader:
      "varying vec2 q;void main(){gl_FragColor=vec4(.0,.01,.03,.78*(1.-smoothstep(.05,1.,length(q))));}",
  });
  const shadow = add(studio, new T.Mesh(new T.PlaneGeometry(720, 670), contact), 846, -1836, 40);
  shadow.rotation.x = -Math.PI / 2;
  for (const leg of legs) {
    leg.contact = add(studio, new T.Mesh(new T.PlaneGeometry(300, 425), contact.clone()));
    leg.contact.rotation.x = -Math.PI / 2;
  }
  const footPosition = new T.Vector3();
  // The stage wrapper holds the evidence panels next to the image layer that holds the canvas.
  const host = canvas.closest("[data-hamroh-stage]") ?? canvas.parentElement;
  let lastWidth = 0,
    lastHeight = 0,
    lastFull;
  function draw(p) {
    const w = canvas.clientWidth,
      h = canvas.clientHeight;
    if (!w || !h) return;
    const panel = host?.querySelector('[data-briefing="true"]');
    const presenting = Boolean(panel);
    const compact = w / h <= 0.94;
    const full = presenting || canvas.dataset.full === "true";
    studio.visible = full;
    const reduced = canvas.dataset.motion === "reduced";
    // The avatar simulation caps a frame at 100 ms. Use the same real-time
    // clock as the CSS panel so a slow GPU cannot leave the face behind it.
    const now = performance.now() / 1000;
    const elapsed = Math.max(0, Math.min(1, now - previousTime));
    previousTime = now;
    const ease = reduced ? 1 : 1 - Math.exp(-elapsed * 6);
    speech += ((reduced ? 0 : Math.min(1,p.jaw*2.5)) - speech)*(1-Math.exp(-elapsed*5));
    if (presenting !== lastPresentation) {
      gesture = aim = turn = 0;
      delete canvas.dataset.turn;
      if (presenting) enteredAt = lastFull ? now - 2.05 : now;
    }
    if (!full) delete canvas.dataset.turn;
    entrance = reduced || !presenting ? 1 : T.MathUtils.clamp((now - enteredAt) / 2.05, 0, 1);
    const reveal = T.MathUtils.smoothstep(entrance,0.06,0.62);
    const lift = 1 - T.MathUtils.smoothstep(entrance, 0.12, 0.54);
    const walk = T.MathUtils.smoothstep(entrance, 0.40, 1);
    const swing = walk >= 1 ? 0 : Math.sin(walk * Math.PI * 2);
    const bodyY = -625 - 18 * Math.sin(Math.PI * walk) ** 2 - 140 * lift;
    robot.position.set(846 + 112 * (1 - walk) * reveal, T.MathUtils.lerp(-600, bodyY, reveal), -225 * (1 - walk));
    shadow.position.set(robot.position.x, -1836, robot.position.z + 40);
    gesture = presenting ? T.MathUtils.smoothstep(entrance, 0.54, 0.98) : 0;
    const beam = panel?.querySelector("svg[data-ray]");
    const target = panel?.querySelector("canvas[data-aim]") ?? panel?.querySelector("[data-aim]");
    const origin = panel ? canvas.getBoundingClientRect() : null;
    const box = target?.getBoundingClientRect();
    const tx = box ? box.left - origin.left + box.width * Number(target.dataset.aimX ?? 0.1) : w * 0.6;
    const ty = box ? box.top - origin.top + box.height * Number(target.dataset.aimY ?? 0.5) : h * 0.5;
    if (w !== lastWidth || h !== lastHeight || full !== lastFull || lastPresentation !== presenting) {
      lastPresentation = presenting;
      lastWidth = w;
      lastHeight = h;
      lastFull = full;
      renderer.setPixelRatio(Math.min(devicePixelRatio, 1.6, Math.sqrt(2600000 / (w * h))));
      renderer.setSize(w, h, false);
    }
    {
      const scale = presenting
        ? compact
          ? Math.min(h / 4240, w / 1500)
          : Math.min(h / 2350, w / 3320)
        : full
          ? Math.min(h / 2360, w / 1310)
          : Math.min(h / 941, w / T.MathUtils.clamp((1350 * w) / h, 1020, 1672));
      camera.left = -w / scale / 2;
      camera.right = -camera.left;
      camera.top = h / scale / 2;
      camera.bottom = -camera.top;
      camera.position.x = presenting ? 846 + ((compact ? 0.18 : 0.334) * w) / scale : full ? 846 : 836;
      camera.position.y = full ? -995 : Math.max(-470.5, Math.min(-320.5, h / scale / 2 - 941));
      camera.rotation.x = full ? -0.085 : 0;
      if (full) camera.position.y += 255;
      if (presenting && compact) camera.position.y = 255 - 995 - (0.245 * h) / scale;
      if(presenting && reveal<1){
        const seated = Math.min(h/941,w/T.MathUtils.clamp(1350*w/h,1020,1672));
        const zoom = T.MathUtils.lerp(seated,scale,reveal);
        camera.left=-w/zoom/2; camera.right=-camera.left;
        camera.top=h/zoom/2; camera.bottom=-camera.top;
        camera.position.x=T.MathUtils.lerp(836,camera.position.x,reveal);
        camera.position.y=T.MathUtils.lerp(T.MathUtils.clamp(h/seated/2-941,-470.5,-320.5),camera.position.y,reveal);
        camera.rotation.x*=reveal;
      }
      camera.updateProjectionMatrix();
    }
    const t = canvas.dataset.motion === "reduced" ? 0 : p.time;
    office.visible = !full || reveal<.62;
    if(office.visible){
      cloth.wave(t);
      const light=presenting?1-T.MathUtils.smoothstep(entrance,0,.34)*.97:1;
      for(const obj of office.children) obj.material.color?.setScalar(light);
      reflection.uniforms.intensity.value=light*(.06+speech*.13);
      reflection.uniforms.offset.value=p.x*.023;
    }
    waist.visible = floor.visible = rim.visible = full;
    chest.rotation.x = 0.15 * lift*reveal;
    chest.rotation.y = 0.045 * swing;
    chest.rotation.z = -0.023 * swing;
    // Stay square to the audience. Only an explicit drag rotates the whole model.
    turn = full && !presenting ? T.MathUtils.lerp(turn, Number(canvas.dataset.turn || 0), ease) : 0;
    robot.rotation.y = turn - 0.38 * (1 - walk)*reveal;
    for (const { hip, knee, ankle, side, contact: footShadow } of legs) {
      hip.visible = full;
      if (!full) continue;
      const pose = stepPose(walk, side, presenting ? robot.rotation.y : 0, bodyY);
      hip.rotation.x = T.MathUtils.lerp(pose.hip, -0.92, lift);
      hip.rotation.z = pose.roll;
      knee.rotation.x = T.MathUtils.lerp(pose.knee, 1.52, lift);
      ankle.quaternion.copy(hip.quaternion).multiply(knee.quaternion).invert();
      ankle.getWorldPosition(footPosition);
      footShadow.position.set(footPosition.x, -1835, footPosition.z + 58);
      footShadow.scale.setScalar(1 - pose.lift / 180);
    }
    const nod = p.attention * 0.037 * Math.sin(t * 3.25) + p.jaw * 0.026;
    const emphasis = Math.sin(t * 2.6) * 0.024 * p.jaw;
    chest.position.y = 0;
    head.rotation.set(
      (presenting ? 0.24 * (ty / h - 0.35) : p.y * 0.14) + nod,
      presenting ? (0.12+0.28*tx/w)*reveal + emphasis : p.x * 0.24,
      full ? 0 : p.roll,
    );
    eyes.forEach((eye, i) => {
      eye.scale.y = Math.max(0.045, 1 - p.blink) * (1 + 0.27 * p.laugh - 0.8 * p.sad);
      eye.position.x = (i ? 58 : -54) + (presenting ? 1 : p.eyeX) * 7;
      eye.position.y = 77 - (presenting ? (ty / h - 0.35) * 2 : p.eyeY) * 6;
      eye.rotation.z = (i ? 1 : -1) * (-p.sad * 0.32 + p.anger * 0.2);
    });
    const gap = Math.max(p.jaw * 0.8, p.mouth?.open || 0, p.laugh * 0.56) * (1 - (p.mouth?.closed ?? 0));
    lip.position.y = 20 - gap * 4;
    lip.visible = gap > 0.035;
    smile.visible = !lip.visible;
    lip.scale.set(30 + 6 * (p.mouth?.wide ?? 0) - 11 * (p.mouth?.round ?? 0), 1 + 10 * gap, 2);
    smile.scale.y = 1 + p.smile;
    const reach = full ? reveal : 0;
    for (const { shoulder, elbow, wrist, side } of arms) {
      const pose = armPose(side, reach, swing);
      shoulder.rotation.x = pose.pitch;
      shoulder.rotation.z = pose.shoulder;
      elbow.rotation.z = pose.elbow;
      wrist.rotation.z = 0;
      wrist.rotation.x = pose.wrist;
    }
    const arm = arms[1];
    hand.visible = presenting && gesture > 0.3;
    arm.closedHand.visible = !hand.visible;
    if (presenting) {
      const shoulderX = w * (compact ? 0.32 : 0.166) + (284 * w) / (camera.right - camera.left);
      const shoulderY = h * (compact ? 0.255 : 0.5) - (494 * h) / (camera.top - camera.bottom);
      const angle = Math.atan2(shoulderY - ty, Math.max(w * 0.01, tx - shoulderX));
      aim += (T.MathUtils.clamp(angle, compact ? -1.55 : -0.65, 0.48) - aim) * ease;
      arm.shoulder.rotation.x *= 1 - gesture;
      arm.shoulder.rotation.z = T.MathUtils.lerp(arm.shoulder.rotation.z, 0.45 + 0.4 * aim, gesture);
      arm.elbow.rotation.z = T.MathUtils.lerp(arm.elbow.rotation.z, 3.2 + 0.6 * aim, gesture);
      // Aim from the wrist in screen space so the extended finger and ray stay aligned.
      camera.updateMatrixWorld();
      arm.wrist.getWorldPosition(pointer).project(camera);
      const wristX = (pointer.x + 1) * w * 0.5;
      const wristY = (1 - pointer.y) * h * 0.5;
      const direction = Math.atan2(wristY - ty, tx - wristX);
      const wristAngle = T.MathUtils.clamp(direction - arm.shoulder.rotation.z - arm.elbow.rotation.z, -4.56, -2.68);
      arm.wrist.rotation.z = wristAngle * gesture;
      fingers.forEach(({ joints }, digit) =>
        joints.forEach((joint, index) => {
          joint.rotation.y = digit === 0 ? 0 : -gesture * (0.59 + index * 0.29 + digit * 0.06);
        }),
      );
      if (beam && target) {
        emitter.getWorldPosition(pointer).project(camera);
        const x = (pointer.x + 1) * w * 0.5,
          y = (1 - pointer.y) * h * 0.5;
        beam.style.opacity = String(Math.max(0, (gesture - 0.7) / 0.3));
        beam.querySelector("path").setAttribute("d", "M" + x + " " + y + " L" + tx + " " + ty);
        beam.querySelector("g").setAttribute("transform", "translate(" + tx + " " + ty + ")");
      }
    }

    renderer.render(scene, camera);
    drawBrainLayer(p, w, h, !full);
  }
  return {
    draw,
    anchors,
    vertices: cloth.mesh.geometry.attributes.position.count,
    dispose() {
      const materials = new Set();
      scene.traverse((o) => {
        if (o.isMesh) {
          o.geometry.dispose();
          for (const m of [o.material].flat()) materials.add(m);
        }
      });
      materials.forEach((m) => m.dispose());
      textures.forEach((t) => t.dispose());
      renderer.dispose();
      brainContext?.clearRect(0, 0, brainLayer.width, brainLayer.height);
    },
  };
}
