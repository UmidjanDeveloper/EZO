import * as THREE from "three";

/*
 * The sign-in artwork: a few thousand points of light that gather into Hamroh's core
 * (a turning sphere), then pour out into the district — 70 columns of light, one per
 * mahalla, each as tall as its own pace — and gather back. The pointer pushes the points
 * aside. Reduced motion shows the core still.
 */

const MAHALLAS = 70;
const PER_COLUMN = 64;
const COUNT = MAHALLAS * PER_COLUMN;
const CYCLE = 10; // seconds: core, pour out, district, gather
const HOLD = 3.2;
const MOVE = 1.8;

function seeded(seed) {
  let s = seed >>> 0;
  return () => {
    s = (s * 1664525 + 1013904223) >>> 0;
    return s / 4294967296;
  };
}

function shapes() {
  const random = seeded(7);
  const core = new Float32Array(COUNT * 3);
  const district = new Float32Array(COUNT * 3);
  const seed = new Float32Array(COUNT);
  const lift = new Float32Array(COUNT);
  const warm = new Float32Array(COUNT);
  const golden = Math.PI * (3 - Math.sqrt(5));

  // The core: an even sphere (Fibonacci lattice) with a slightly ragged skin.
  for (let i = 0; i < COUNT; i += 1) {
    const y = 1 - (i / (COUNT - 1)) * 2;
    const r = Math.sqrt(1 - y * y);
    const a = golden * i;
    const radius = 1.32 + (random() - 0.5) * 0.08;
    core.set([Math.cos(a) * r * radius, y * radius, Math.sin(a) * r * radius], i * 3);
    seed[i] = random();
  }

  // The district: 70 mahallas on a staggered grid (10 × 7). Each is a hexagonal footprint
  // on the ground with a column of light rising from it, as tall as the mahalla's pace;
  // the few that lag behind glow amber.
  const cols = 10;
  const rows = 7;
  const step = 0.36;
  const FOOT = 18;
  const heights = Array.from({ length: MAHALLAS }, () => 0.22 + random() ** 1.5 * 1.4);
  const lagging = [...heights].sort((a, b) => a - b)[7];
  for (let m = 0; m < MAHALLAS; m += 1) {
    const c = m % cols;
    const row = Math.floor(m / cols);
    const x = (c - (cols - 1) / 2) * step + (row % 2 ? step / 2 : 0);
    const z = (row - (rows - 1) / 2) * step;
    const height = heights[m];
    for (let k = 0; k < PER_COLUMN; k += 1) {
      const i = m * PER_COLUMN + k;
      warm[i] = height <= lagging ? 1 : 0;
      if (k < FOOT) {
        // Hexagon outline, points walked evenly along its six edges.
        const along = (k / FOOT) * 6;
        const side = Math.floor(along);
        const f = along - side;
        const a0 = (side / 6) * Math.PI * 2 + Math.PI / 6;
        const a1 = ((side + 1) / 6) * Math.PI * 2 + Math.PI / 6;
        const r = 0.14;
        district.set(
          [x + r * (Math.cos(a0) * (1 - f) + Math.cos(a1) * f), -0.6, z + r * (Math.sin(a0) * (1 - f) + Math.sin(a1) * f)],
          i * 3,
        );
        lift[i] = 0;
        continue;
      }
      const along = (k - FOOT) / (PER_COLUMN - FOOT - 1);
      const angle = random() * Math.PI * 2;
      // The column thins upwards and ends in a bright cap.
      const spread = (k > PER_COLUMN - 7 ? 0.02 : 0.05 * (1 - along * 0.5)) * Math.sqrt(random());
      district.set(
        [x + Math.cos(angle) * spread, -0.6 + Math.min(along, 1) * height, z + Math.sin(angle) * spread],
        i * 3,
      );
      lift[i] = k > PER_COLUMN - 7 ? 1.2 : along;
    }
  }
  return { core, district, seed, lift, warm };
}

const vertex = /* glsl */ `
  uniform float uTime;
  uniform float uMix;
  uniform float uSize;
  uniform vec3 uPointer;
  attribute vec3 aDistrict;
  attribute float aSeed;
  attribute float aLift;
  attribute float aWarm;
  varying float vGlow;
  varying float vLift;
  varying float vWarm;

  void main() {
    // Each point leaves a little earlier or later, so the shape pours instead of snapping.
    float t = clamp(uMix * 1.35 - aSeed * 0.35, 0.0, 1.0);
    t = t * t * (3.0 - 2.0 * t);
    vec3 p = mix(position, aDistrict, t);
    // On the way, points swirl outwards.
    float travel = sin(t * 3.14159);
    p.xz += vec2(cos(aSeed * 40.0 + uTime), sin(aSeed * 40.0 + uTime)) * travel * 0.55;
    p += 0.018 * vec3(sin(uTime * 1.7 + aSeed * 31.0), cos(uTime * 1.3 + aSeed * 17.0), sin(uTime * 1.1 + aSeed * 23.0));

    vec4 world = modelMatrix * vec4(p, 1.0);
    vec3 away = world.xyz - uPointer;
    float push = exp(-dot(away, away) * 5.0) * 0.42;
    world.xyz += normalize(away + 1e-4) * push;

    vec4 view = viewMatrix * world;
    gl_Position = projectionMatrix * view;
    // A data pulse runs up the columns; on the core the points twinkle.
    float pulse = smoothstep(0.92, 1.0, sin(aLift * 9.0 - uTime * 3.2 + aSeed * 6.0));
    float twinkle = 0.55 + 0.45 * sin(uTime * 2.3 + aSeed * 60.0);
    vGlow = mix(twinkle, 0.5 + pulse * 1.4, t) + push * 2.0;
    vWarm = aWarm * t;
    vLift = mix(0.35 + 0.65 * (position.y / 2.6 + 0.5), aLift, t);
    gl_PointSize = uSize * (0.75 + vGlow * 0.5 + max(aLift - 1.0, 0.0) * 4.0 * t) / -view.z;
  }
`;

const fragment = /* glsl */ `
  varying float vGlow;
  varying float vLift;
  varying float vWarm;

  void main() {
    float d = length(gl_PointCoord - 0.5);
    float disc = smoothstep(0.5, 0.0, d);
    vec3 deep = vec3(0.16, 0.62, 0.58);
    vec3 mint = vec3(0.78, 0.98, 0.91);
    vec3 color = mix(deep, mint, clamp(vLift * 0.8 + vGlow * 0.25, 0.0, 1.0));
    color = mix(color, vec3(1.0, 0.66, 0.32), vWarm * 0.85);
    gl_FragColor = vec4(color * (0.55 + vGlow * 0.6), disc * disc * 0.9);
  }
`;

function mixAt(seconds) {
  const t = seconds % CYCLE;
  if (t < HOLD) return 0;
  if (t < HOLD + MOVE) return (t - HOLD) / MOVE;
  if (t < HOLD * 2 + MOVE) return 1;
  return 1 - (t - HOLD * 2 - MOVE) / MOVE;
}

export function mountSignInScene(canvas) {
  const renderer = new THREE.WebGLRenderer({ canvas, alpha: true, antialias: false, powerPreference: "low-power" });
  const ratio = Math.min(window.devicePixelRatio, 1.75);
  renderer.setPixelRatio(ratio);

  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(36, 1, 0.1, 30);
  camera.position.set(0, 0.55, 6.4);
  camera.lookAt(0, -0.05, 0);

  const { core, district, seed, lift, warm } = shapes();
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute("position", new THREE.BufferAttribute(core, 3));
  geometry.setAttribute("aDistrict", new THREE.BufferAttribute(district, 3));
  geometry.setAttribute("aSeed", new THREE.BufferAttribute(seed, 1));
  geometry.setAttribute("aLift", new THREE.BufferAttribute(lift, 1));
  geometry.setAttribute("aWarm", new THREE.BufferAttribute(warm, 1));
  const material = new THREE.ShaderMaterial({
    vertexShader: vertex,
    fragmentShader: fragment,
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    uniforms: {
      uTime: { value: 0 },
      uMix: { value: 0 },
      uSize: { value: 30 * ratio },
      uPointer: { value: new THREE.Vector3(99, 99, 99) },
    },
  });
  const form = new THREE.Points(geometry, material);
  scene.add(form);

  // The pointer, on the plane through the middle of the form.
  const ray = new THREE.Raycaster();
  const plane = new THREE.Plane(new THREE.Vector3(0, 0, 1), 0);
  const aim = new THREE.Vector2(0, 0);
  const tilt = new THREE.Vector2(0, 0);
  const hit = new THREE.Vector3();
  let inside = false;
  function onPointer(event) {
    const box = canvas.getBoundingClientRect();
    const x = ((event.clientX - box.left) / box.width) * 2 - 1;
    const y = -((event.clientY - box.top) / box.height) * 2 + 1;
    inside = Math.abs(x) <= 1.2 && Math.abs(y) <= 1.2;
    aim.set(Math.max(-1, Math.min(1, x)), Math.max(-1, Math.min(1, y)));
    ray.setFromCamera(new THREE.Vector2(x, y), camera);
    if (inside && ray.ray.intersectPlane(plane, hit)) material.uniforms.uPointer.value.copy(hit);
    else material.uniforms.uPointer.value.set(99, 99, 99);
  }
  function onLeave() {
    inside = false;
    aim.set(0, 0);
    material.uniforms.uPointer.value.set(99, 99, 99);
  }

  const reduced = window.matchMedia("(prefers-reduced-motion: reduce)");
  let animation = 0;
  let previous = 0;
  function render(time) {
    const seconds = reduced.matches ? 0 : time * 0.001;
    const mix = mixAt(seconds);
    material.uniforms.uTime.value = seconds;
    material.uniforms.uMix.value = mix;
    tilt.lerp(aim, 0.06);
    form.rotation.y = seconds * (0.22 - mix * 0.12) + tilt.x * 0.35;
    form.rotation.x = mix * 0.36 - tilt.y * 0.2;
    renderer.render(scene, camera);
    if (!canvas.dataset.rendered) canvas.dataset.rendered = "true";
  }
  function tick(time) {
    if (time - previous > 16) {
      render(time);
      previous = time;
    }
    animation = requestAnimationFrame(tick);
  }
  function sync() {
    cancelAnimationFrame(animation);
    if (!document.hidden && !reduced.matches) animation = requestAnimationFrame(tick);
    else if (!document.hidden) render(0);
  }
  const observer = new ResizeObserver(() => {
    const { clientWidth: width, clientHeight: height } = canvas;
    if (!width || !height) return;
    camera.aspect = width / height;
    // Keep the whole district in view on a narrow panel.
    camera.position.z = width / height < 1.2 ? 7.6 : 6.4;
    camera.updateProjectionMatrix();
    renderer.setSize(width, height, false);
    render(previous);
  });
  observer.observe(canvas);
  window.addEventListener("pointermove", onPointer, { passive: true });
  document.addEventListener("pointerleave", onLeave);
  document.addEventListener("visibilitychange", sync);
  reduced.addEventListener("change", sync);
  sync();

  return () => {
    observer.disconnect();
    cancelAnimationFrame(animation);
    window.removeEventListener("pointermove", onPointer);
    document.removeEventListener("pointerleave", onLeave);
    document.removeEventListener("visibilitychange", sync);
    reduced.removeEventListener("change", sync);
    geometry.dispose();
    material.dispose();
    renderer.dispose();
  };
}
