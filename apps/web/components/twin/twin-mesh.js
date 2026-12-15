import * as T from "three";
import villages from "../../lib/geo/xatirchi-villages.json";
import { outlines } from "../robot/district-mesh";

// Xatirchi's 69 mahallas as lit 3D blocks: height and colour carry the chosen figure,
// problem areas pulse with a beacon and a name tag, objects sit on top as small gems.
// The page decides every colour and height share; this file only draws and animates.

const BASE = 8;
const RISE = 230;
const NONE = 4;
const STATUS = { ok: 0x34d399, problem: 0xef4444, building: 0xfbbf24 };

function glowTexture() {
  const c = document.createElement("canvas");
  c.width = c.height = 256;
  const g = c.getContext("2d");
  const grad = g.createRadialGradient(128, 128, 0, 128, 128, 128);
  grad.addColorStop(0, "rgba(56,189,248,0.35)");
  grad.addColorStop(0.45, "rgba(14,116,144,0.12)");
  grad.addColorStop(1, "rgba(2,6,23,0)");
  g.fillStyle = grad;
  g.fillRect(0, 0, 256, 256);
  return new T.CanvasTexture(c);
}

function tag(text) {
  const c = document.createElement("canvas");
  const g = c.getContext("2d");
  const font = "600 34px system-ui, -apple-system, Segoe UI, sans-serif";
  g.font = font;
  const w = Math.ceil(g.measureText(text).width) + 44;
  c.width = w;
  c.height = 60;
  g.font = font;
  g.fillStyle = "rgba(127,29,29,0.92)";
  g.strokeStyle = "rgba(254,202,202,0.9)";
  g.lineWidth = 3;
  g.beginPath();
  g.roundRect(2, 2, w - 4, 56, 28);
  g.fill();
  g.stroke();
  g.fillStyle = "#fff";
  g.textBaseline = "middle";
  g.fillText(text, 22, 31);
  const texture = new T.CanvasTexture(c);
  texture.colorSpace = T.SRGBColorSpace;
  const sprite = new T.Sprite(new T.SpriteMaterial({ map: texture, depthTest: false, transparent: true }));
  sprite.scale.set(w * 0.9, 54, 1);
  sprite.renderOrder = 10;
  return sprite;
}

export function mountTwin(canvas, { choose, hover }) {
  const renderer = new T.WebGLRenderer({ canvas, antialias: true, alpha: true, powerPreference: "high-performance" });
  renderer.setPixelRatio(Math.min(1.75, devicePixelRatio));
  renderer.toneMapping = T.ACESFilmicToneMapping;
  renderer.outputColorSpace = T.SRGBColorSpace;
  const scene = new T.Scene();
  scene.fog = new T.Fog(0x020617, 2600, 5200);
  const camera = new T.PerspectiveCamera(36, 1, 10, 9000);
  camera.up.set(0, 0, 1);
  const view = { r: 1300, polar: 0.8, azimuth: -1.95 };

  scene.add(new T.HemisphereLight(0xa5f3fc, 0x0b1020, 1.1));
  const sun = new T.DirectionalLight(0xffffff, 1.9);
  sun.position.set(500, -700, 1400);
  scene.add(sun);
  const rim = new T.DirectionalLight(0x38bdf8, 0.8);
  rim.position.set(-900, 800, 300);
  scene.add(rim);

  const glow = glowTexture();
  const floor = new T.Mesh(
    new T.CircleGeometry(1500, 96),
    new T.MeshBasicMaterial({ map: glow, transparent: true, depthWrite: false }),
  );
  floor.position.z = -2;
  scene.add(floor);
  const grid = new T.GridHelper(3000, 60, 0x0e7490, 0x0f2a3a);
  grid.rotation.x = Math.PI / 2;
  grid.position.z = -3;
  grid.material.transparent = true;
  grid.material.opacity = 0.35;
  scene.add(grid);

  const group = new T.Group();
  scene.add(group);
  const edge = new T.LineBasicMaterial({ color: 0x9be9ff, transparent: true, opacity: 0.32 });
  const edgeHot = new T.LineBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0.95 });
  const areas = villages.map((v) => {
    const geo = new T.ExtrudeGeometry(outlines(v.d), { depth: 1, bevelEnabled: false });
    const face = new T.MeshStandardMaterial({ color: 0x1e3a4c, roughness: 0.42, metalness: 0.18, emissive: 0x000000 });
    const side = new T.MeshStandardMaterial({ color: 0x0f2533, roughness: 0.6, metalness: 0.1 });
    const mesh = new T.Mesh(geo, [face, side]);
    mesh.name = v.name;
    const lines = new T.LineSegments(new T.EdgesGeometry(geo, 40), edge);
    mesh.add(lines);
    group.add(mesh);
    geo.computeBoundingBox();
    const centre = geo.boundingBox.getCenter(new T.Vector3());
    const marker = new T.Vector3(centre.x, centre.y, 1);
    const points = geo.attributes.position;
    let best = Infinity;
    for (let j = 0; j < points.count; j += 3) {
      if (points.getZ(j) < 1 || points.getZ(j + 1) < 1 || points.getZ(j + 2) < 1) continue;
      const x = (points.getX(j) + points.getX(j + 1) + points.getX(j + 2)) / 3;
      const y = (points.getY(j) + points.getY(j + 1) + points.getY(j + 2)) / 3;
      const d = Math.hypot(x - centre.x, y - centre.y);
      if (d < best) {
        best = d;
        marker.set(x, y, 1);
      }
    }
    mesh.scale.z = NONE;
    return { name: v.name, mesh, face, side, lines, marker, from: NONE, to: NONE };
  });
  const byName = new Map(areas.map((a) => [a.name, a]));

  // Problem beacons: an expanding ring, a light column and a name tag.
  const ringGeo = new T.RingGeometry(14, 19, 56);
  const beamGeo = new T.CylinderGeometry(2.2, 2.2, 1, 12, 1, true);
  beamGeo.rotateX(Math.PI / 2);
  beamGeo.translate(0, 0, 0.5);
  let beacons = [];
  function clearBeacons() {
    for (const b of beacons) {
      scene.remove(b.group);
      b.ring.material.dispose();
      b.beam.material.dispose();
      b.label.material.map.dispose();
      b.label.material.dispose();
    }
    beacons = [];
  }

  // Objects as gems on top of their mahalla, coloured by state.
  const gemGeo = new T.OctahedronGeometry(7);
  let gems = null;
  let gemPlaces = [];

  const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
  let selected = null;
  let hovered = null;
  let tween = { start: 0, ms: reduced ? 0 : 700 };
  let lastInput = performance.now();
  let frame = 0;
  let visible = true;
  let zoomed = false;

  function top(area) {
    return area.mesh.scale.z;
  }

  function placeCamera() {
    const { r, polar, azimuth } = view;
    camera.position.set(r * Math.sin(polar) * Math.cos(azimuth), r * Math.sin(polar) * Math.sin(azimuth), r * Math.cos(polar));
    camera.lookAt(0, 0, 40);
  }

  function placeDecorations(now) {
    for (const b of beacons) {
      const h = top(b.area);
      const p = b.area.marker;
      b.group.position.set(p.x, p.y, h + 1);
      const cycle = reduced ? 0.35 : ((now / 1600 + b.phase) % 1);
      b.ring.scale.setScalar(1 + cycle * 2.4);
      b.ring.material.opacity = 0.85 * (1 - cycle);
      b.beam.scale.z = 160 + (reduced ? 0 : Math.sin(now / 400 + b.phase * 6) * 18);
      b.label.position.set(0, 0, 190 + Math.min(b.rank, 2) * 46);
    }
    if (gems) {
      const m = new T.Matrix4();
      const spin = reduced ? 0 : now / 900;
      gemPlaces.forEach((g, i) => {
        const h = top(g.area);
        const angle = (i % 6) * ((Math.PI * 2) / 6) + spin * 0.3;
        const ring = g.slot === 0 ? 0 : 16 + Math.floor(g.slot / 6) * 12;
        m.makeRotationZ(spin + i);
        m.setPosition(g.area.marker.x + Math.cos(angle) * ring, g.area.marker.y + Math.sin(angle) * ring, h + 12);
        gems.setMatrixAt(i, m);
      });
      gems.instanceMatrix.needsUpdate = true;
    }
  }

  function render(now) {
    const fraction = tween.ms ? Math.min(1, (now - tween.start) / tween.ms) : 1;
    const eased = 1 - (1 - fraction) ** 3;
    for (const a of areas) a.mesh.scale.z = a.from + (a.to - a.from) * eased;
    if (!reduced && now - lastInput > 4500) view.azimuth += 0.0009;
    placeCamera();
    placeDecorations(now);
    renderer.render(scene, camera);
    return fraction < 1;
  }

  function loop(now) {
    frame = 0;
    const moving = render(now);
    const animate = !reduced || moving;
    if (visible && animate) frame = requestAnimationFrame(loop);
  }
  function wake() {
    if (!frame && visible) frame = requestAnimationFrame(loop);
  }

  const resize = new ResizeObserver(() => {
    const w = canvas.clientWidth;
    const h = canvas.clientHeight;
    if (!w || !h) return;
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    // Fit the district to the frame until the reader zooms; portrait phones need more distance.
    if (!zoomed) view.r = Math.min(3200, 1250 * Math.max(1, 1.35 / camera.aspect));
    camera.updateProjectionMatrix();
    wake();
  });
  resize.observe(canvas);
  const onVisibility = () => {
    visible = document.visibilityState === "visible";
    if (visible) wake();
  };
  document.addEventListener("visibilitychange", onVisibility);

  const ray = new T.Raycaster();
  function pick(e) {
    const rect = canvas.getBoundingClientRect();
    ray.setFromCamera(
      new T.Vector2(((e.clientX - rect.left) / rect.width) * 2 - 1, 1 - ((e.clientY - rect.top) / rect.height) * 2),
      camera,
    );
    const hit = ray.intersectObjects(
      areas.map((a) => a.mesh),
      false,
    )[0];
    return hit ? hit.object.name : null;
  }

  function paintEmphasis() {
    for (const a of areas) {
      const hot = a.name === selected;
      a.face.emissiveIntensity = hot ? 0.55 : a.name === hovered ? 0.3 : 0.08;
      a.lines.material = hot ? edgeHot : edge;
    }
  }

  const pointers = new Map();
  let drag = null;
  canvas.onpointerdown = (e) => {
    canvas.setPointerCapture(e.pointerId);
    pointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
    lastInput = performance.now();
    drag = { x: e.clientX, y: e.clientY, polar: view.polar, azimuth: view.azimuth, moved: false, r: view.r };
    if (pointers.size === 2) {
      const [a, b] = [...pointers.values()];
      drag.pinch = Math.hypot(a.x - b.x, a.y - b.y);
    }
    wake();
  };
  canvas.onpointermove = (e) => {
    lastInput = performance.now();
    if (pointers.has(e.pointerId)) pointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
    if (drag && pointers.size === 2 && drag.pinch) {
      const [a, b] = [...pointers.values()];
      zoomed = true;
      view.r = T.MathUtils.clamp((drag.r * drag.pinch) / Math.max(20, Math.hypot(a.x - b.x, a.y - b.y)), 700, 3200);
      drag.moved = true;
    } else if (drag) {
      const dx = e.clientX - drag.x;
      const dy = e.clientY - drag.y;
      if (Math.hypot(dx, dy) > 5) drag.moved = true;
      view.azimuth = drag.azimuth - dx * 0.006;
      view.polar = T.MathUtils.clamp(drag.polar - dy * 0.004, 0.18, 1.32);
    } else if (e.pointerType === "mouse") {
      const name = pick(e);
      if (name !== hovered) {
        hovered = name;
        paintEmphasis();
        canvas.style.cursor = name ? "pointer" : "grab";
      }
      hover(name, e.clientX, e.clientY);
    }
    wake();
  };
  const end = (e) => {
    pointers.delete(e.pointerId);
    if (drag && !drag.moved && pointers.size === 0) {
      const name = pick(e);
      if (name) choose(name);
    }
    if (pointers.size === 0) drag = null;
  };
  canvas.onpointerup = end;
  canvas.onpointercancel = end;
  canvas.onpointerleave = () => {
    if (hovered) {
      hovered = null;
      paintEmphasis();
      wake();
    }
    hover(null, 0, 0);
  };
  canvas.onwheel = (e) => {
    e.preventDefault();
    lastInput = performance.now();
    zoomed = true;
    view.r = T.MathUtils.clamp(view.r * (1 + Math.sign(e.deltaY) * 0.08), 700, 3200);
    wake();
  };

  return {
    /**
     * state.areas: { [name]: { share: 0…1 | null, color: "#rrggbb" } }
     * state.problems: names flagged by the rules (strongest first)
     * state.features: [{ area, status }]
     */
    update(state) {
      const now = performance.now();
      for (const a of areas) {
        const info = state.areas[a.name];
        a.from = a.mesh.scale.z;
        a.to = info && info.share != null ? BASE + info.share * RISE : NONE;
        const colour = new T.Color(info?.color ?? "#1e3a4c");
        a.face.color.copy(colour);
        a.face.emissive.copy(colour);
        a.side.color.copy(colour).multiplyScalar(0.5);
      }
      tween = { start: now, ms: reduced ? 0 : 700 };
      selected = state.selected ?? null;
      paintEmphasis();

      clearBeacons();
      state.problems.slice(0, 12).forEach((name, i) => {
        const area = byName.get(name);
        if (!area) return;
        const g = new T.Group();
        const strong = i < 3;
        const ring = new T.Mesh(
          ringGeo,
          new T.MeshBasicMaterial({
            color: strong ? 0xff4d4d : 0xfbbf24,
            transparent: true,
            side: T.DoubleSide,
            blending: T.AdditiveBlending,
            depthWrite: false,
          }),
        );
        const beam = new T.Mesh(
          beamGeo,
          new T.MeshBasicMaterial({
            color: strong ? 0xff6b6b : 0xfcd34d,
            transparent: true,
            opacity: 0.55,
            blending: T.AdditiveBlending,
            depthWrite: false,
          }),
        );
        const label = tag(name);
        label.visible = strong || name === selected;
        g.add(ring, beam, label);
        scene.add(g);
        beacons.push({ group: g, ring, beam, label, area, phase: i * 0.17, rank: i });
      });

      if (gems) {
        scene.remove(gems);
        gems.material.dispose();
        gems.dispose();
        gems = null;
      }
      const slots = new Map();
      gemPlaces = [];
      for (const f of state.features) {
        const area = byName.get(f.area);
        if (!area) continue;
        const slot = slots.get(f.area) ?? 0;
        if (slot >= 12) continue;
        slots.set(f.area, slot + 1);
        gemPlaces.push({ area, slot, status: f.status });
      }
      if (gemPlaces.length) {
        gems = new T.InstancedMesh(
          gemGeo,
          new T.MeshStandardMaterial({ roughness: 0.25, metalness: 0.4, emissiveIntensity: 0.6, emissive: 0x111111 }),
          gemPlaces.length,
        );
        gemPlaces.forEach((g, i) => gems.setColorAt(i, new T.Color(STATUS[g.status] ?? STATUS.ok)));
        scene.add(gems);
      }
      wake();
    },
    focus(name) {
      selected = name;
      paintEmphasis();
      for (const b of beacons) b.label.visible = b.area.name === name || beacons.indexOf(b) < 3;
      lastInput = performance.now();
      wake();
    },
    dispose() {
      cancelAnimationFrame(frame);
      resize.disconnect();
      document.removeEventListener("visibilitychange", onVisibility);
      canvas.onpointerdown = canvas.onpointermove = canvas.onpointerup = canvas.onpointercancel = null;
      canvas.onpointerleave = canvas.onwheel = null;
      clearBeacons();
      if (gems) {
        gems.material.dispose();
        gems.dispose();
      }
      for (const a of areas) {
        a.mesh.geometry.dispose();
        a.lines.geometry.dispose();
        a.face.dispose();
        a.side.dispose();
      }
      ringGeo.dispose();
      beamGeo.dispose();
      gemGeo.dispose();
      edge.dispose();
      edgeHot.dispose();
      floor.geometry.dispose();
      floor.material.dispose();
      glow.dispose();
      grid.geometry.dispose();
      grid.material.dispose();
      renderer.dispose();
    },
  };
}
