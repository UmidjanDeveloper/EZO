import * as T from "three";
import villages from "../../lib/geo/xatirchi-villages.json";

// Extrude the same village boundary rings used by the sign-in map. Nested
// rings are cut out of their containing shape, rather than filled twice.
export function outlines(path) {
  const rings = path
    .split("Z")
    .map((part) => part.trim().replace(/^M/, ""))
    .filter(Boolean)
    .map((part) =>
      part.split("L").map((pair) => {
        const [x, y] = pair.trim().split(/\s+/).map(Number);
        return new T.Vector2(x - 818, 375 - y);
      }),
    );
  const shapes = [];
  for (const ring of rings.sort((a, b) => Math.abs(T.ShapeUtils.area(b)) - Math.abs(T.ShapeUtils.area(a)))) {
    const point = ring[0];
    const outer = shapes.find(({ points }) => {
      let inside = false;
      for (let i = 0, j = points.length - 1; i < points.length; j = i++) {
        const a = points[i],
          b = points[j];
        if (a.y > point.y !== b.y > point.y && point.x < ((b.x - a.x) * (point.y - a.y)) / (b.y - a.y) + a.x)
          inside = !inside;
      }
      return inside;
    });
    if (outer) outer.shape.holes.push(new T.Path(ring));
    else shapes.push({ points: ring, shape: new T.Shape(ring) });
  }
  return shapes.map((entry) => entry.shape);
}

export function mountDistrict(canvas, choose) {
  const renderer = new T.WebGLRenderer({ canvas, antialias: true, alpha: true });
  renderer.setPixelRatio(Math.min(2, devicePixelRatio));
  const camera = new T.OrthographicCamera(-600, 600, 400, -400, 1, 5000);
  camera.position.z = 2300;
  const scene = new T.Scene(),
    group = new T.Group();
  scene.add(group);
  group.rotation.x = -0.57;
  group.rotation.z = -0.12;
  const side = new T.MeshBasicMaterial({ color: 0x096084 });
  const line = new T.LineBasicMaterial({ color: 0x99f3ff, transparent: true, opacity: 0.75 });
  const areas = villages.map((v, i) => {
    const geo = new T.ExtrudeGeometry(outlines(v.d), { depth: 46, bevelEnabled: false });
    const face = new T.MeshBasicMaterial({ color: 0x13809a });
    const mesh = new T.Mesh(geo, [face, side]);
    mesh.name = v.name;
    mesh.add(new T.LineSegments(new T.EdgesGeometry(geo, 40), line));
    group.add(mesh);
    // Aim at a point on the top surface, including concave villages whose
    // bounding-box centre can be outside their boundary.
    geo.computeBoundingBox();
    const centre = geo.boundingBox.getCenter(new T.Vector3());
    const marker = centre.clone();
    const points = geo.attributes.position;
    let best = Infinity;
    for (let j = 0; j < points.count; j += 3) {
      if (points.getZ(j) < 46 || points.getZ(j + 1) < 46 || points.getZ(j + 2) < 46) continue;
      const x = (points.getX(j) + points.getX(j + 1) + points.getX(j + 2)) / 3;
      const y = (points.getY(j) + points.getY(j + 1) + points.getY(j + 2)) / 3;
      const distance = Math.hypot(x - centre.x, y - centre.y);
      if (distance < best) {
        best = distance;
        marker.set(x, y, 46);
      }
    }
    return { mesh, face, marker, color: [0x137fa4, 0x1697ac, 0x146f99, 0x107693][i % 4] };
  });
  let selected, frame;
  const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
  function draw() {
    renderer.render(scene, camera);
    if (selected) {
      const screen = selected.marker.clone().applyMatrix4(selected.mesh.matrixWorld).project(camera);
      canvas.dataset.aimX = String((screen.x + 1) / 2);
      canvas.dataset.aimY = String((1 - screen.y) / 2);
    } else {
      canvas.dataset.aimX = "0.5";
      canvas.dataset.aimY = "0.5";
    }
  }
  const resize = new ResizeObserver(() => {
    const w = canvas.clientWidth,
      h = canvas.clientHeight;
    if (!w || !h) return;
    renderer.setSize(w, h, false);
    const unit = Math.max(1200 / w, 870 / h);
    camera.right = (w * unit) / 2;
    camera.left = -camera.right;
    camera.top = (h * unit) / 2;
    camera.bottom = -camera.top;
    camera.updateProjectionMatrix();
    draw();
  });
  resize.observe(canvas);
  let start;
  canvas.onpointerdown = (e) => {
    canvas.setPointerCapture(e.pointerId);
    start = { x: e.clientX, y: e.clientY, turn: group.rotation.z, tilt: group.rotation.x };
  };
  canvas.onpointermove = (e) => {
    if (!start) return;
    group.rotation.z = start.turn + (e.clientX - start.x) * 0.01;
    group.rotation.x = T.MathUtils.clamp(start.tilt + (e.clientY - start.y) * 0.01, -1.15, 0);
    draw();
  };
  canvas.onpointercancel = () => {
    start = null;
  };
  canvas.onpointerup = (e) => {
    if (!start) return;
    const tap = Math.hypot(e.clientX - start.x, e.clientY - start.y) < 6;
    start = null;
    if (!tap) return;
    const rect = canvas.getBoundingClientRect(),
      ray = new T.Raycaster();
    ray.setFromCamera(
      new T.Vector2((2 * (e.clientX - rect.left)) / rect.width - 1, 1 - (2 * (e.clientY - rect.top)) / rect.height),
      camera,
    );
    const hit = ray.intersectObjects(group.children, false)[0];
    if (hit) choose(hit.object.name);
  };
  return {
    focus(name, values) {
      const measurements = new Map(values.map(({ name, percent }) => [name, percent]));
      selected = areas.find((a) => a.mesh.name === name);
      cancelAnimationFrame(frame);
      const from = areas.map((a) => a.mesh.scale.z);
      // Use a common base for every reported percentage. Selection changes colour only.
      const heights = areas.map(({ mesh }) =>
        measurements.size
          ? 1 + Math.min(100, measurements.get(mesh.name) ?? 0) * 0.022
          : mesh.name === name
            ? 2.6
            : 1,
      );
      for (const { mesh, face, color } of areas) {
        const value = measurements.get(mesh.name);
        if (mesh.name === name) face.color.setHex(0xffc764);
        else if (value != null) face.color.setHSL(0.62 - 0.17 * Math.min(1, value / 100), 0.83, 0.42);
        else face.color.setHex(measurements.size ? 0x24445c : color);
      }
      const startTime = performance.now();
      function rise() {
        const fraction = reduced ? 1 : Math.min(1, (performance.now() - startTime) / 440);
        areas.forEach(({ mesh }, i) => {
          mesh.scale.z = T.MathUtils.lerp(from[i], heights[i], 1 - (1 - fraction) ** 3);
        });
        draw();
        if (fraction < 1) frame = requestAnimationFrame(rise);
      }
      rise();
    },
    dispose() {
      cancelAnimationFrame(frame);
      resize.disconnect();
      canvas.onpointerdown = canvas.onpointermove = canvas.onpointerup = canvas.onpointercancel = null;
      group.traverse((o) => o.geometry?.dispose());
      areas.forEach((a) => a.face.dispose());
      side.dispose();
      line.dispose();
      renderer.dispose();
    },
  };
}
