import * as THREE from "three";

import villages from "../../lib/geo/xatirchi-villages.json";

/*
 * The sign-in artwork: a few thousand points of light hold as Hamroh's turning core (a
 * sphere), then pour out and settle into the map of Xatirchi tumani — the real borders of
 * its 69 villages, a faint fill inside each, and a small column of light over every
 * village. A gold scan sweeps out from the middle of the district, lifting each village's
 * column as it passes, then the points gather back. The pointer pushes points aside.
 * Reduced motion shows the map still. The columns are decoration, not data.
 */

const CORE_HOLD = 2.8;
const MOVE = 1.8;
const MAP_HOLD = 5.6;
const CYCLE = CORE_HOLD + MOVE + MAP_HOLD + MOVE;
const BORDER = 4600;
const FILL = 1700;
const COLUMN = 22;
const WIDTH = 4.7; // world units across the map

function seeded(seed) {
  let s = seed >>> 0;
  return () => {
    s = (s * 1664525 + 1013904223) >>> 0;
    return s / 4294967296;
  };
}

/** "M x y L x y … Z M …" → rings of [x, y]. */
function ringsOf(d) {
  return d
    .split("Z")
    .map((part) => part.trim().replace(/^M/, ""))
    .filter(Boolean)
    .map((part) => part.split("L").map((pair) => pair.trim().split(/\s+/).map(Number)));
}

/** Even-odd test over every ring, so enclaves and holes come out right. */
function inside(x, y, rings) {
  let hit = false;
  for (const ring of rings) {
    for (let i = 0, j = ring.length - 1; i < ring.length; j = i, i += 1) {
      const [xi, yi] = ring[i];
      const [xj, yj] = ring[j];
      if (yi > y !== yj > y && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) hit = !hit;
    }
  }
  return hit;
}

function area(rings) {
  let sum = 0;
  for (const ring of rings) {
    let a = 0;
    for (let i = 0, j = ring.length - 1; i < ring.length; j = i, i += 1) a += ring[j][0] * ring[i][1] - ring[i][0] * ring[j][1];
    sum += Math.abs(a) / 2;
  }
  return sum;
}

function shapes() {
  const random = seeded(7);
  const regions = villages.map((village) => {
    const rings = ringsOf(village.d);
    let minX = Infinity;
    let minY = Infinity;
    let maxX = -Infinity;
    let maxY = -Infinity;
    for (const ring of rings)
      for (const [x, y] of ring) {
        minX = Math.min(minX, x);
        minY = Math.min(minY, y);
        maxX = Math.max(maxX, x);
        maxY = Math.max(maxY, y);
      }
    return { rings, box: [minX, minY, maxX, maxY], area: area(rings) };
  });
  const minX = Math.min(...regions.map((r) => r.box[0]));
  const minY = Math.min(...regions.map((r) => r.box[1]));
  const maxX = Math.max(...regions.map((r) => r.box[2]));
  const maxY = Math.max(...regions.map((r) => r.box[3]));
  const scale = WIDTH / (maxX - minX);

  function sampleIn(region) {
    const [x0, y0, x1, y1] = region.box;
    for (let tries = 0; tries < 400; tries += 1) {
      const x = x0 + random() * (x1 - x0);
      const y = y0 + random() * (y1 - y0);
      if (inside(x, y, region.rings)) return [x, y];
    }
    return [(x0 + x1) / 2, (y0 + y1) / 2];
  }

  // A point inside each village to stand its column on: the inside sample nearest the
  // mean of its samples, so a curved village still gets a point within its borders.
  const anchors = regions.map((region) => {
    const samples = Array.from({ length: 40 }, () => sampleIn(region));
    const mx = samples.reduce((s, p) => s + p[0], 0) / samples.length;
    const my = samples.reduce((s, p) => s + p[1], 0) / samples.length;
    return samples.reduce((best, p) =>
      Math.hypot(p[0] - mx, p[1] - my) < Math.hypot(best[0] - mx, best[1] - my) ? p : best,
    );
  });
  // The scan starts from the middle of the district (by area), not the bounding box.
  const totalArea = regions.reduce((s, r) => s + r.area, 0);
  const cx = regions.reduce((s, r, i) => s + anchors[i][0] * r.area, 0) / totalArea;
  const cy = regions.reduce((s, r, i) => s + anchors[i][1] * r.area, 0) / totalArea;
  const offX = (minX + maxX) / 2;
  const offY = (minY + maxY) / 2;
  let reach = 0;
  for (const r of regions)
    for (const ring of r.rings) for (const [x, y] of ring) reach = Math.max(reach, Math.hypot(x - cx, y - cy));

  const district = [];
  const kind = [];
  const lift = [];
  const dist = [];
  // North is away from the viewer: svg y grows southwards, which is +z, towards the camera.
  function put(x, y, k, l, d, jitter = 0) {
    district.push(
      (x - offX) * scale + (random() - 0.5) * jitter,
      -0.15,
      (y - offY) * scale + (random() - 0.5) * jitter,
    );
    kind.push(k);
    lift.push(l);
    dist.push(d);
  }
  const away = (x, y) => Math.hypot(x - cx, y - cy) / reach;

  // Borders: points spread evenly along every village's outline.
  const segments = [];
  let perimeter = 0;
  for (const region of regions)
    for (const ring of region.rings)
      for (let i = 0; i < ring.length; i += 1) {
        const a = ring[i];
        const b = ring[(i + 1) % ring.length];
        const length = Math.hypot(b[0] - a[0], b[1] - a[1]);
        if (!length) continue;
        segments.push({ a, b, start: perimeter, length });
        perimeter += length;
      }
  let s = 0;
  for (let k = 0; k < BORDER; k += 1) {
    const at = ((k + random() * 0.8) / BORDER) * perimeter;
    while (s < segments.length - 1 && segments[s].start + segments[s].length < at) s += 1;
    const { a, b, start, length } = segments[s];
    const f = Math.min(1, (at - start) / length);
    const x = a[0] + (b[0] - a[0]) * f;
    const y = a[1] + (b[1] - a[1]) * f;
    put(x, y, 0, 0, away(x, y), 0.008);
  }

  // A faint fill inside each village, by area (at least a few points in the smallest).
  regions.forEach((region) => {
    const n = Math.max(4, Math.round((FILL * region.area) / totalArea));
    for (let k = 0; k < n; k += 1) {
      const [x, y] = sampleIn(region);
      put(x, y, 1, 0, away(x, y));
    }
  });

  // A column of light over every village; the last points form a bright cap.
  regions.forEach((_, v) => {
    const [x, y] = anchors[v];
    const d = away(x, y);
    for (let k = 0; k < COLUMN; k += 1) put(x, y, 2, k >= COLUMN - 4 ? 1 : k / (COLUMN - 4), d, 0.02);
  });

  // The core: an even sphere (Fibonacci lattice). Points are dealt to it in a shuffled
  // order, so every part of the map pours out of every part of the core.
  const count = kind.length;
  const order = Array.from({ length: count }, (_, i) => i);
  for (let i = count - 1; i > 0; i -= 1) {
    const j = Math.floor(random() * (i + 1));
    [order[i], order[j]] = [order[j], order[i]];
  }
  const core = new Float32Array(count * 3);
  const seed = new Float32Array(count);
  const golden = Math.PI * (3 - Math.sqrt(5));
  for (let n = 0; n < count; n += 1) {
    const i = order[n];
    const y = 1 - (n / (count - 1)) * 2;
    const r = Math.sqrt(1 - y * y);
    const a = golden * n;
    const radius = 1.32 + (random() - 0.5) * 0.08;
    core.set([Math.cos(a) * r * radius, y * radius, Math.sin(a) * r * radius], i * 3);
    seed[i] = random();
  }
  return {
    core,
    district: new Float32Array(district),
    seed,
    kind: new Float32Array(kind),
    lift: new Float32Array(lift),
    dist: new Float32Array(dist),
  };
}

const vertex = /* glsl */ `
  uniform float uTime;
  uniform float uMix;
  uniform float uScan;
  uniform float uSize;
  uniform vec3 uPointer;
  attribute vec3 aDistrict;
  attribute float aSeed;
  attribute float aKind;
  attribute float aLift;
  attribute float aDist;
  varying float vGlow;
  varying float vWarm;

  void main() {
    // The core turns on its own; the map holds still.
    float spin = uTime * 0.25;
    vec3 core = vec3(position.x * cos(spin) - position.z * sin(spin), position.y,
                     position.x * sin(spin) + position.z * cos(spin));
    // The scan: a ring moving out from the middle of the district.
    float wave = exp(-pow((aDist - uScan) * 6.0, 2.0));
    vec3 map = aDistrict;
    if (aKind > 1.5) map.y += aLift * (0.04 + 0.32 * wave);

    // Each point leaves a little earlier or later, so the shape pours instead of snapping.
    float t = clamp(uMix * 1.35 - aSeed * 0.35, 0.0, 1.0);
    t = t * t * (3.0 - 2.0 * t);
    vec3 p = mix(core, map, t);
    float travel = sin(t * 3.14159);
    p.xz += vec2(cos(aSeed * 40.0 + uTime), sin(aSeed * 40.0 + uTime)) * travel * 0.6;
    p.y += travel * (aSeed - 0.5) * 0.8;
    p += (0.016 - 0.012 * t) * vec3(sin(uTime * 1.7 + aSeed * 31.0), cos(uTime * 1.3 + aSeed * 17.0), sin(uTime * 1.1 + aSeed * 23.0));

    vec4 world = modelMatrix * vec4(p, 1.0);
    vec3 away = world.xyz - uPointer;
    float push = exp(-dot(away, away) * 5.0) * 0.4;
    world.xyz += normalize(away + 1e-4) * push;
    vec4 view = viewMatrix * world;
    gl_Position = projectionMatrix * view;

    float twinkle = 0.55 + 0.45 * sin(uTime * 2.3 + aSeed * 60.0);
    float base = aKind < 0.5 ? 0.8 : (aKind < 1.5 ? 0.3 : 0.4 + aLift * 0.4);
    float mapGlow = base + wave * (aKind < 1.5 ? 0.9 : 0.8);
    vGlow = mix(twinkle, mapGlow, t) + push * 2.0;
    vWarm = wave * t;
    float scale = aKind < 0.5 ? 0.62 : (aKind < 1.5 ? 0.55 : (aLift > 0.99 ? 1.15 : 0.7));
    gl_PointSize = uSize * mix(1.0, scale, t) * (0.75 + vGlow * 0.5) / -view.z;
  }
`;

const fragment = /* glsl */ `
  varying float vGlow;
  varying float vWarm;

  void main() {
    float d = length(gl_PointCoord - 0.5);
    float disc = smoothstep(0.5, 0.0, d);
    vec3 deep = vec3(0.16, 0.62, 0.58);
    vec3 mint = vec3(0.78, 0.98, 0.91);
    vec3 gold = vec3(1.0, 0.72, 0.36);
    vec3 color = mix(deep, mint, clamp(vGlow * 0.7, 0.0, 1.0));
    color = mix(color, gold, clamp(vWarm * 1.1, 0.0, 1.0));
    gl_FragColor = vec4(color * (0.5 + vGlow * 0.6), disc * disc * 0.9);
  }
`;

function mixAt(seconds) {
  const t = seconds % CYCLE;
  if (t < CORE_HOLD) return 0;
  if (t < CORE_HOLD + MOVE) return (t - CORE_HOLD) / MOVE;
  if (t < CORE_HOLD + MOVE + MAP_HOLD) return 1;
  return 1 - (t - CORE_HOLD - MOVE - MAP_HOLD) / MOVE;
}

export function mountSignInScene(canvas) {
  const renderer = new THREE.WebGLRenderer({ canvas, alpha: true, antialias: false, powerPreference: "low-power" });
  const ratio = Math.min(window.devicePixelRatio, 1.75);
  renderer.setPixelRatio(ratio);

  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(36, 1, 0.1, 30);
  camera.position.set(0, 0.55, 6.4);
  camera.lookAt(0, -0.05, 0);

  const { core, district, seed, kind, lift, dist } = shapes();
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute("position", new THREE.BufferAttribute(core, 3));
  geometry.setAttribute("aDistrict", new THREE.BufferAttribute(district, 3));
  geometry.setAttribute("aSeed", new THREE.BufferAttribute(seed, 1));
  geometry.setAttribute("aKind", new THREE.BufferAttribute(kind, 1));
  geometry.setAttribute("aLift", new THREE.BufferAttribute(lift, 1));
  geometry.setAttribute("aDist", new THREE.BufferAttribute(dist, 1));
  const material = new THREE.ShaderMaterial({
    vertexShader: vertex,
    fragmentShader: fragment,
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    uniforms: {
      uTime: { value: 0 },
      uMix: { value: 0 },
      uScan: { value: -1 },
      uSize: { value: 28 * ratio },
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
  function onPointer(event) {
    const box = canvas.getBoundingClientRect();
    const x = ((event.clientX - box.left) / box.width) * 2 - 1;
    const y = -((event.clientY - box.top) / box.height) * 2 + 1;
    const inside = Math.abs(x) <= 1.2 && Math.abs(y) <= 1.2;
    aim.set(Math.max(-1, Math.min(1, x)), Math.max(-1, Math.min(1, y)));
    ray.setFromCamera(new THREE.Vector2(x, y), camera);
    if (inside && ray.ray.intersectPlane(plane, hit)) material.uniforms.uPointer.value.copy(hit);
    else material.uniforms.uPointer.value.set(99, 99, 99);
  }
  function onLeave() {
    aim.set(0, 0);
    material.uniforms.uPointer.value.set(99, 99, 99);
  }

  const reduced = window.matchMedia("(prefers-reduced-motion: reduce)");
  let animation = 0;
  let previous = 0;
  function render(time) {
    const still = reduced.matches;
    const seconds = still ? 0 : time * 0.001;
    const mix = still ? 1 : mixAt(seconds);
    const eased = mix * mix * (3 - 2 * mix);
    material.uniforms.uTime.value = seconds;
    material.uniforms.uMix.value = mix;
    // One sweep every ~4.5 s, from just before the middle to just past the edge.
    material.uniforms.uScan.value = still ? -1 : ((seconds * 0.22) % 1) * 1.5 - 0.25;
    tilt.lerp(aim, 0.06);
    // The map lies on the ground; tip it towards the viewer so the district reads from above.
    form.rotation.x = eased * 1.12 - tilt.y * 0.15;
    form.rotation.y = tilt.x * 0.3 + Math.sin(seconds * 0.3) * 0.06 * eased;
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
