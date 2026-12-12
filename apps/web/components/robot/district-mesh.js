import * as T from "three";
import villages from "../../lib/geo/xatirchi-villages.json";

// Extrude the same village boundary rings used by the sign-in map. Nested
// rings are cut out of their containing shape, rather than filled twice.
function outlines(path) {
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
    return { mesh, face, color: [0x137fa4, 0x1697ac, 0x146f99, 0x107693][i % 4] };
  });
  function draw() {
    renderer.render(scene, camera);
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
    focus(name) {
      for (const { mesh, face, color } of areas) {
        mesh.position.z = mesh.name === name ? 70 : 0;
        face.color.setHex(mesh.name === name ? 0xffc764 : color);
      }
      draw();
    },
    dispose() {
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
