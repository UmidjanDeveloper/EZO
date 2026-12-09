import * as THREE from "three";
import { RoomEnvironment } from "three/addons/environments/RoomEnvironment.js";

export function mountSignInScene(canvas) {
  const renderer = new THREE.WebGLRenderer({ canvas, alpha: true, antialias: true, powerPreference: "low-power" });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 1.5));
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.22;

  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(35, 1, 0.1, 25);
  camera.position.set(0, 0, 7.3);
  const baker = new THREE.PMREMGenerator(renderer);
  const room = new RoomEnvironment();
  const environment = baker.fromScene(room, 0.06);
  scene.environment = environment.texture;
  room.dispose();
  baker.dispose();

  scene.add(new THREE.HemisphereLight(0xe8fff8, 0x133a3f, 1.9));
  const key = new THREE.DirectionalLight(0xc9eee7, 3.4);
  key.position.set(-3.5, 4.5, 5);
  scene.add(key);

  const form = new THREE.Group();
  scene.add(form);
  const sea = new THREE.MeshStandardMaterial({ color: 0x338987, metalness: .58, roughness: .26 });
  const silver = new THREE.MeshStandardMaterial({ color: 0xc5ebe1, metalness: .58, roughness: .24 });
  const porcelain = new THREE.MeshStandardMaterial({ color: 0xe5f2e6, metalness: .33, roughness: .23 });

  const loop = new THREE.Mesh(new THREE.TorusKnotGeometry(.91, .26, 144, 16, 2, 3), sea);
  loop.rotation.set(.38, -.54, .3);
  form.add(loop);

  const ring = new THREE.Mesh(new THREE.TorusGeometry(1.52, .036, 8, 92), silver);
  ring.rotation.set(.85, -.38, -.54);
  form.add(ring);
  const outer = new THREE.Mesh(new THREE.TorusGeometry(1.72, .012, 6, 92), silver);
  outer.rotation.copy(ring.rotation);
  form.add(outer);

  const satellite = new THREE.Mesh(new THREE.SphereGeometry(.17, 20, 12), porcelain);
  satellite.position.set(1.18, -.5, .94);
  form.add(satellite);

  const reduced = window.matchMedia("(prefers-reduced-motion: reduce)");
  let animation = 0;
  let previous = 0;
  function render(time) {
    const seconds = reduced.matches ? 0 : time * .001;
    form.rotation.y = .2 + Math.sin(seconds * .47) * .34;
    form.rotation.z = -.14 + Math.sin(seconds * .6) * .095;
    form.position.y = Math.sin(seconds * 1.05) * .075;
    renderer.render(scene, camera);
    if (!canvas.dataset.rendered) canvas.dataset.rendered = "true";
  }
  function tick(time) {
    if (time - previous > 31) {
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
    camera.updateProjectionMatrix();
    renderer.setSize(width, height, false);
    render(previous);
  });
  observer.observe(canvas);
  document.addEventListener("visibilitychange", sync);
  reduced.addEventListener("change", sync);
  sync();

  return () => {
    observer.disconnect();
    cancelAnimationFrame(animation);
    document.removeEventListener("visibilitychange", sync);
    reduced.removeEventListener("change", sync);
    form.traverse((mesh) => { if (mesh.isMesh) mesh.geometry.dispose(); });
    sea.dispose();
    silver.dispose();
    porcelain.dispose();
    environment.dispose();
    renderer.dispose();
  };
}
