import * as T from "three";
import { RoundedBoxGeometry } from "three/examples/jsm/geometries/RoundedBoxGeometry.js";
import { RoomEnvironment } from "three/examples/jsm/environments/RoomEnvironment.js";

// World units are relative to the seated figure. Each moving part pivots at its joint.
export function council(canvas) {
  const context = canvas.getContext("webgl2", { alpha: true, antialias: true });
  if (!context) return;
  const renderer = new T.WebGLRenderer({ canvas, context, alpha: true, antialias: true });
  const scene = new T.Scene(),
    camera = new T.PerspectiveCamera(32, 1, 0.1, 60);
  const room = new RoomEnvironment(),
    generator = new T.PMREMGenerator(renderer);
  const environment = generator.fromScene(room, 0.04);
  room.dispose();
  generator.dispose();
  scene.environment = environment.texture;
  scene.environmentIntensity = 0.65;
  const shell = (color, metalness = 0.55, roughness = 0.28) =>
    new T.MeshStandardMaterial({ color, metalness, roughness });
  const white = shell(0xbacbdf, 0.49, 0.41),
    steel = shell(0x536c82, 0.86),
    dark = shell(0x101b2e, 0.7),
    glass = shell(0x010511, 0.52, 0.34);
  glass.envMapIntensity = 0.09;
  const led = new T.MeshBasicMaterial({ color: 0x63eaff }),
    ice = new T.MeshBasicMaterial({ color: 0xe1ffff });
  function add(parent, object, x, y, z) {
    object.position.set(x, y, z);
    parent.add(object);
    return object;
  }
  const joint = (parent, x, y, z) => add(parent, new T.Group(), x, y, z);
  function mesh(parent, geometry, material, x, y, z) {
    return add(parent, new T.Mesh(geometry, material), x, y, z);
  }
  const sphere = new T.SphereGeometry(1, 32, 20);
  function oval(parent, m, x, y, z, w, h, d) {
    const part = mesh(parent, sphere, m, x, y, z);
    part.scale.set(w, h, d);
    return part;
  }
  function plate(parent, m, x, y, z, w, h, d, r) {
    return mesh(parent, new RoundedBoxGeometry(w, h, d, 3, r), m, x, y, z);
  }
  function disk(parent, m, x, y, z, r, h) {
    return mesh(parent, new T.CylinderGeometry(r, r, h, 40), m, x, y, z);
  }
  function ring(parent, m, x, y, z, r, t) {
    return mesh(parent, new T.TorusGeometry(r, t, 8, 48), m, x, y, z);
  }
  scene.add(new T.HemisphereLight(0xf3faff, 0x536780, 1.15));
  add(scene, new T.DirectionalLight(0xfff6eb, 1.55), -4, 6, 4);
  add(scene, new T.DirectionalLight(0x44cfff, 4), 3, 3, -4);
  add(scene, new T.DirectionalLight(0x527afa, 3), -4, 2, -3);
  const body = joint(scene, 0, 0, 0);
  oval(body, dark, 0, -0.57, 0, 1.21, 1.36, 0.59);
  plate(body, white, 0, -0.36, 0, 2.36, 1.72, 1.34, 0.59);
  plate(body, dark, 0, -0.56, 0.58, 0.81, 0.94, 0.23, 0.11);
  ring(body, steel, 0, -0.44, 0.707, 0.285, 0.033);
  ring(body, led, 0, -0.44, 0.743, 0.236, 0.012);
  for (const s of [-1, 1]) plate(body, ice, s * 0.086, -0.44, 0.74, 0.042, 0.23, 0.02, 0.01);
  plate(body, led, 0, -0.44, 0.74, 0.16, 0.034, 0.02, 0.01);
  for (let i = 0; i < 6; i++)
    disk(body, i === 1 ? led : i % 2 ? steel : dark, 0, 0.48 + i * 0.088, 0, i === 0 ? 0.55 : 0.395, 0.078);
  const head = joint(body, 0, 1.06, 0);
  plate(head, white, 0, 0.63, 0, 1.87, 1.94, 1.68, 0.78);
  plate(head, steel, 0, 0.608, 0.27, 1.862, 1.46, 1.31, 0.62);
  plate(head, glass, 0, 0.608, 0.36, 1.831, 1.419, 1.24, 0.61);
  plate(head, led, 0, 1.41, 0.582, 0.34, 0.035, 0.045, 0.017);
  const lips = oval(head, led, 0, 0.35, 1.001, 0.19, 0.013, 0.021);
  const smileGeometry = new T.TorusGeometry(0.36, 0.014, 8, 32, 1.27);
  const smile = mesh(head, smileGeometry, led, 0, 0.69, 1.006);
  smile.rotation.z = -Math.PI / 2 - 0.635;
  const eyes = [],
    arms = [];
  for (const s of [-1, 1]) {
    const ear = joint(head, 0.93 * s, 0.55, 0);
    ear.rotation.y = (s * Math.PI) / 2;
    for (const [m, r, z] of [
      [dark, 0.37, 0],
      [steel, 0.32, 0.06],
      [led, 0.272, 0.09],
      [white, 0.245, 0.105],
    ]) {
      disk(ear, m, 0, 0, z, r, 0.075).rotation.x = Math.PI / 2;
    }
    const eye = joint(head, s * 0.375, 0.76, 0.984);
    eyes.push(eye);
    ring(eye, led, 0, 0, 0, 0.102, 0.016);
    ring(eye, ice, 0, 0, 0.003, 0.082, 0.006);
    oval(eye, ice, 0, 0, 0, 0.045, 0.049, 0.017);
    oval(eye, ice, -0.044, 0.041, 0.013, 0.017, 0.017, 0.012);
    const shoulder = joint(body, s * 1.31, -0.17, 0);
    oval(shoulder, dark, 0, 0, 0, 0.444, 0.466, 0.447);
    oval(shoulder, white, 0.09 * s, 0.038, 0.012, 0.445, 0.464, 0.48);
    plate(shoulder, steel, 0.18 * s, -0.67, 0, 0.54, 1.14, 0.52, 0.24).rotation.z = s * 0.18;
    plate(shoulder, white, 0.22 * s, -0.58, 0.06, 0.6, 0.78, 0.6, 0.24).rotation.z = s * 0.18;
    const arm = joint(shoulder, 0.28 * s, -1.14, 0.1);
    arms.push(arm);
    oval(arm, dark, 0, 0, 0, 0.341, 0.35, 0.34);
    const forearm = joint(arm, 0, 0, 0);
    forearm.rotation.y = -s * 0.72;
    plate(forearm, white, 0, 0, 0.73, 0.632, 0.595, 1.41, 0.28);
    for (const [z, m] of [
      [1.32, steel],
      [1.39, led],
      [1.44, dark],
    ])
      disk(forearm, m, 0, 0, z, 0.215, 0.059).rotation.x = Math.PI / 2;
    const hand = joint(forearm, 0, 0, 1.7);
    hand.rotation.y = s * 0.28;
    plate(hand, dark, 0, 0, 0, 0.52, 0.26, 0.55, 0.121);
    plate(hand, white, 0, 0.108, 0, 0.503, 0.115, 0.417, 0.05);
    for (let i = 0; i < 4; i++) {
      const finger = joint(hand, (i - 1.5) * 0.126, 0, 0.22);
      finger.rotation.x = 0.18;
      for (let j = 0; j < 3; j++)
        plate(finger, j === 1 ? steel : white, 0, -j * j * 0.014, 0.078 + j * 0.145, 0.112, 0.129, 0.14, 0.045);
    }
    oval(hand, steel, -s * 0.298, -0.024, 0.076, 0.092, 0.112, 0.21);
  }
  const desk = plate(scene, shell(0x07172e, 0.45, 0.51), 0, -1.77, 1, 20, 0.245, 6, 0.1);
  desk.rotation.x = 0.025;
  const shade = document.createElement("canvas");
  shade.width = shade.height = 128;
  const ctx = shade.getContext("2d");
  const gradient = ctx.createRadialGradient(64, 64, 0, 64, 64, 64);
  gradient.addColorStop(0, "#000914ed");
  gradient.addColorStop(1, "#00091400");
  ctx.fillStyle = gradient;
  ctx.fillRect(0, 0, 128, 128);
  const texture = new T.CanvasTexture(shade);
  const shadow = new T.MeshBasicMaterial({ map: texture, transparent: true, depthWrite: false });
  for (const s of [-1, 1]) {
    const contact = mesh(scene, new T.PlaneGeometry(2.7, 3.3), shadow, s * 0.96, -1.606, 1);
    contact.rotation.x = -Math.PI / 2 + 0.025;
  }
  for (const r of [1.16, 1.24]) ring(scene, led, 0, -1.6, 1.71, r, 0.006).rotation.x = Math.PI / 2;
  let width = 0,
    height = 0;
  function draw(p) {
    const w = canvas.clientWidth,
      h = canvas.clientHeight;
    if (!w || !h) return;
    if (w !== width || h !== height) {
      width = w;
      height = h;
      renderer.setPixelRatio(Math.min(devicePixelRatio, w < 700 ? 1.4 : 1.65));
      renderer.setSize(w, h, false);
      camera.aspect = w / h;
      const span = camera.aspect <= 1.1 ? Math.max(8.8, 4.75 / camera.aspect) : 6.4;
      camera.position.set(0, 1.48, span / (2 * Math.tan((16 * Math.PI) / 180)));
      camera.lookAt(0, 0.38, 0);
      camera.updateProjectionMatrix();
      if (camera.aspect <= 1.1) camera.projectionMatrix.elements[9] = Math.max(0.115, 0.61 - 5 / span);
    }
    const t = canvas.dataset.motion === "reduced" ? 0 : p.time;
    body.position.y = 0.018 * Math.sin(t * 1.8);
    head.rotation.set(
      0.31 * p.y + 0.06 * p.attention + 0.015 * Math.cos(t * 1.4),
      0.49 * p.x,
      p.roll + 0.01 * Math.sin(t),
    );
    eyes.forEach((eye, i) => {
      eye.position.x = (i ? 1 : -1) * 0.375 + p.eyeX * 0.044;
      eye.position.y = 0.76 - 0.037 * p.eyeY;
      eye.scale.y = Math.max(0.05, (1 - p.blink) * (1 - 0.64 * p.laugh));
      eye.rotation.z = (i ? 1 : -1) * (-0.35 * (p.sad + p.cry) + p.anger);
    });
    const opening = p.mouth ? p.mouth.open * (1 - p.mouth.closed) : p.jaw;
    lips.scale.set(
      0.20 + 0.08 * p.smile + 0.08 * p.laugh - 0.06 * (p.mouth?.round ?? p.roundness) + 0.05 * (p.mouth?.wide ?? 0),
      0.019 + 0.104 * opening + 0.065 * p.laugh,
      0.026,
    );
    lips.position.y = 0.35 - 0.027 * opening;
    smile.visible = p.laugh > 0.2 || p.smile > 0.5;
    lips.visible = !smile.visible || opening > 0.08;
    smile.scale.y = 1 + 0.1 * p.laugh;
    arms.forEach((arm, i) => {
      const presenting = p.agent >= 0 && p.agent % 2 === i;
      arm.rotation.x = T.MathUtils.lerp(
        arm.rotation.x,
        presenting ? -0.42 - 0.04 * Math.sin(t * 2) : -0.01,
        canvas.dataset.motion === "reduced" ? 1 : 0.13,
      );
    });
    renderer.render(scene, camera);
  }
  const geometries = new Set(),
    materials = new Set();
  scene.traverse((o) => {
    if (o.isMesh) {
      geometries.add(o.geometry);
      materials.add(o.material);
    }
  });
  return {
    draw,
    anchors: [],
    vertices: [...geometries].reduce((n, g) => n + g.attributes.position.count, 0),
    dispose() {
      geometries.forEach((g) => g.dispose());
      materials.forEach((m) => m.dispose());
      texture.dispose();
      environment.dispose();
      renderer.dispose();
    },
  };
}
