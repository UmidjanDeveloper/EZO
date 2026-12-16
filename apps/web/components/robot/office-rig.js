import * as T from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { armPose, stepPose, handCurl, transitionPose } from "./stride";
import { createBrains, drawBrains } from "./brain-layer";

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
    const left = Math.max(74, 238 - 0.235 * y) + Math.max(0, y - 646) * .59,
      right = Math.min(388, 251 + 0.2 * y);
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
  const [reference, model] = await Promise.all([
    loader.loadAsync("/humanoid/council.webp"),
    new GLTFLoader().loadAsync("/humanoid/studio.glb"),
  ]);
  const textures = [reference];
  if (signal.aborted) {
    textures.forEach((t) => t.dispose());
    return;
  }
  for (const tex of textures) tex.colorSpace = T.SRGBColorSpace;

  const smallScreen = Boolean(options.brains?.low || canvas.clientWidth <= 600);
  // Software rasterization shares CPU time with speech detection. Avoid MSAA
  // on slow adapters, including browsers that redact the renderer string.
  const accelerated = canvas.getContext("webgl2", {
    antialias: !smallScreen, alpha: false, failIfMajorPerformanceCaveat: true,
  });
  const gl = accelerated || canvas.getContext("webgl2", { antialias: false, alpha: false });
  if (!gl) {
    textures.forEach((t) => t.dispose());
    return;
  }
  const info = gl.getExtension("WEBGL_debug_renderer_info");
  const software = !accelerated || (info && /swiftshader|llvmpipe|softpipe|software/i.test(gl.getParameter(info.UNMASKED_RENDERER_WEBGL)));
  const compactGPU = smallScreen || software;
  const pixelBudget = software ? 360000 : compactGPU ? 850000 : 2200000;
  const renderer = new T.WebGLRenderer({ canvas, context: gl, antialias: !compactGPU });
  const scene = new T.Scene(),
    camera = new T.OrthographicCamera(-836, 836, 470, -470, 1, 6000);
  scene.background = new T.Color(0x09121f);
  camera.position.z = 3000;

  // GLTF uses top-origin UVs. Keep the waving flag on the original texture.
  const coating = reference.clone();
  coating.flipY = false;
  coating.needsUpdate = true;
  textures.push(coating);
  const porcelain = new T.MeshPhysicalMaterial({
    map: coating, color: 0xbfc3cc, metalness: .15, roughness: .37,
    clearcoat: compactGPU ? 0 : .32, clearcoatRoughness: .28,
    emissiveMap: coating, emissive: 0xffffff, emissiveIntensity: .49,
  });
  model.scene.traverse(part => {
    if (part.isMesh && part.material.name === "Porcelain") part.material = porcelain;
  });
  const steel = new T.MeshStandardMaterial({ color: 0x34445b, metalness: 0.58, roughness: 0.38, side: T.DoubleSide });
  const ceramic = new T.MeshPhysicalMaterial({
    color: 0xe1e6fa,
    metalness: 0.23,
    roughness: 0.3,
    clearcoat: compactGPU ? 0 : 0.68,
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
  const keyLight=add(scene, new T.DirectionalLight(0xffe1bb, 2.3), -500, 900, 400);
  add(scene, new T.DirectionalLight(0x68bfff, 3.2), 700, 300, -300);
  // Wall washers with a warm key and cool fill, independent of the avatar.
  const office = node(scene);
  const lights = [
    add(office, new T.PointLight(0xffbd79, 115000, 850), 381, -90, -510),
    add(office, new T.PointLight(0xffcf99, 102000, 840), 1288, -137, -510),
    add(office, new T.PointLight(0xb2ceff, 135000, 1050), 838, 170, -420),
    add(office, new T.PointLight(0xffd1a1, 49000, 590), 1410, -275, -198),
  ];
  // Keep the shader's light count fixed while the cabinet fades.
  for (const light of lights) {
    light.userData.powerAtRest = light.intensity;
    if (compactGPU) office.remove(light);
    else scene.add(light);
  }
  function mount(parent, name) {
    const part = model.scene.getObjectByName(name);
    if (!part) throw new Error("Missing studio joint " + name);
    part.position.set(0, 0, 0);
    part.scale.setScalar(1000);
    parent.add(part);
    return part;
  }
  // No photographic backplate behind the moving figure.
  const cabinet = mount(office, "Cabinet");
  const finishes = new Map();
  cabinet.traverse((o) => {
    if (!o.isMesh) return;
    o.material = o.material.clone();
    if (o.material.name === "Foliage") o.material.side = T.DoubleSide;
    finishes.set(o.material, o.material.color.clone());
  });
  const cloth = flag(reference);
  add(office, cloth.mesh, 0, 0, -300);
  // The polished desk picks up the moving blue light from the visor and wrist LEDs.
  const reflection = new T.ShaderMaterial({
    transparent: true, depthWrite: false, blending: T.AdditiveBlending,
    uniforms: { intensity: { value: 0 }, offset: { value: 0 }, surface: { value: reference } },
    vertexShader: "varying vec2 q; void main(){q=uv;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}",
    fragmentShader: `varying vec2 q; uniform float intensity, offset; uniform sampler2D surface;
      void main(){
        float x=q.x-.5-offset;
        float band=exp(-x*x*205.)+.55*exp(-((abs(x)-.265)*(abs(x)-.265))*1150.);
        float y=1.-q.y;
        float m=1.-smoothstep(.42,.5,abs(x));
        vec2 uv=vec2(.506+.604*x,1.-(1165.-y*133.)/1241.);
        vec3 reflected=texture2D(surface,uv,2.8+y).rgb;
        vec3 tint=vec3(.12,.55,1.)*band*intensity;
        gl_FragColor=vec4(tint+reflected*.54,m*smoothstep(.0,.16,y)*(1.-.75*y));
      }`
  });
  add(office,new T.Mesh(new T.PlaneGeometry(1010,86),reflection),846,-909,739);
  const robot = node(scene, 846, -600, 0);
  const chest = node(robot);
  mount(chest, "Torso");
  const head = node(chest, 0, 287, 85);
  mount(head, "Helmet");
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
  const arms = [],
    legs = [];
  for (const side of [-1, 1]) {
    const tag = side < 0 ? "L" : "R";
    const shoulder = node(chest, side * 284, 99, 15);
    mount(shoulder, "Upper" + tag);
    const elbow = node(shoulder, side * 115, -280, 112);
    mount(elbow, "Fore" + tag);
    const wrist = node(elbow, -side * 255, -31, 102);
    const closedHand = mount(wrist, "Palm" + tag);
    arms.push({ shoulder, elbow, wrist, side, closedHand });
    const hip = node(robot,side*105,-331,0);
    hip.rotation.order = "ZXY";
    mount(hip,"Thigh"+tag);
    const knee = node(hip,0,-385,0);
    mount(knee,"Shin"+tag);
    const ankle = node(knee,0,-389,0);
    mount(ankle,"Boot"+tag);
    legs.push({hip,knee,ankle,side});
  }
  const waist = node(robot,0,-230,0);
  mount(waist,"Pelvis");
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
  let previousTime = performance.now()/1000,
    gesture = 0,
    aim = 0,
    turn = 0,
    speech = 0,
    entrance = 0,
    framing = 0,
    lastPresentation, lastTarget, lastKind = "point", lastX = .6, lastY = .5,
    cueTime = -10, palm = 0, pitch = 0, yaw = 0;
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
  // Emit in world space from the tabletop. Share the existing WebGL context.
  const count=compactGPU?140:480;
  const buffer=new T.BufferGeometry();
  const dust=new T.BufferAttribute(new Float32Array(count*3),3);
  buffer.setAttribute("position",dust);
  const photons=add(scene,new T.Points(buffer,new T.PointsMaterial({
    transparent:true,depthWrite:false,blending:T.AdditiveBlending,color:0x63ecff,size:compactGPU?2:3,
  })));
  photons.frustumCulled=false;
  let shot=0, lastSpeech=-10;
  let lastWidth = 0,
    lastHeight = 0,
    lastFull;
  function draw(p) {
    const w = canvas.clientWidth,
      h = canvas.clientHeight;
    if (!w || !h || gl.isContextLost() || document.hidden) return;
    const panel = host?.querySelector('[data-briefing="true"]');
    const presenting = Boolean(panel);
    const compact = w / h <= 0.94;
    const requested = presenting || canvas.dataset.full === "true";

    const reduced = canvas.dataset.motion === "reduced";
    // The avatar simulation caps a frame at 100 ms. Use the same real-time
    // clock as the CSS panel so a slow GPU cannot leave the face behind it.
    const now = performance.now() / 1000;
    const elapsed = Math.max(0, Math.min(1, now - previousTime));
    previousTime = now;
    const ease = reduced ? 1 : 1 - Math.exp(-elapsed * 6);
    speech += ((reduced ? 0 : Math.min(1,p.jaw*2.5)) - speech)*(1-Math.exp(-elapsed*5));
    if(p.jaw>.09)lastSpeech=now;
    shot=T.MathUtils.damp(shot, !requested && entrance===0 && !reduced && now-lastSpeech<.8 ? 1 : 0,1.45,elapsed);
    if(reduced)shot=0;
    const sky=host?.querySelector("[data-sky]")?.dataset.sky;
    const rainy=sky==="rain";
    const daylight=sky==="sun"?3.3:sky==="night"?1.22:rainy?1.6:2.3;
    keyLight.intensity=T.MathUtils.damp(keyLight.intensity,requested?2.3:daylight,3,elapsed);
    keyLight.color.setHex(requested?0xffe1bb:sky==="sun"?0xffd495:sky==="night"||rainy?0x9ebeff:0xffe1bb);
    if (presenting !== lastPresentation) {
      turn = 0;
      delete canvas.dataset.turn;
    }
    if (!requested) delete canvas.dataset.turn;
    entrance = reduced ? Number(requested) : T.MathUtils.clamp(entrance + elapsed * (requested ? 1/2.05 : -1/1.25), 0, 1);
    const full = requested || entrance > 0;
    studio.visible = full;
    framing = T.MathUtils.damp(framing, Number(presenting), 8, elapsed);
    if (reduced || !full || Math.abs(framing - Number(presenting)) < .001) framing = Number(presenting);
    const reveal = T.MathUtils.smoothstep(entrance,0.06,0.62);
    const motion = transitionPose(entrance);
    const { swing, walk, bodyY, reach } = motion;
    robot.position.set(846 + motion.x, motion.y, motion.z);
    shadow.position.set(robot.position.x, -1836, robot.position.z + 40);
    const beam = panel?.querySelector("svg[data-ray]");
    const target = panel?.querySelector("canvas[data-aim]") ?? panel?.querySelector("[data-aim]");
    const box = target?.getBoundingClientRect();
    if (box) {
      const origin = canvas.getBoundingClientRect();
      lastX = (box.left - origin.left + box.width * Number(target.dataset.aimX ?? .1)) / w;
      lastY = (box.top - origin.top + box.height * Number(target.dataset.aimY ?? .5)) / h;
      lastKind = panel.dataset.gesture ?? "point";
      if (lastTarget !== target) cueTime = now;
    }
    lastTarget = target;
    const tx = lastX * w, ty = lastY * h;
    const goal = target ? T.MathUtils.smoothstep(entrance, .62, .97) : 0;
    gesture = reduced || !full ? goal : T.MathUtils.lerp(gesture, goal, Math.min(1, elapsed * 9));
    if (Math.abs(gesture - goal) < .002) gesture = goal;
    palm += (Number(lastKind === "explain") - palm) * ease;
    const accent = reduced ? 0 : Math.sin(Math.PI * Math.min(1, (now - cueTime) / .75)) ** 2 * gesture;
    if (w !== lastWidth || h !== lastHeight || full !== lastFull || lastPresentation !== presenting) {
      lastPresentation = presenting;
      lastWidth = w;
      lastHeight = h;
      lastFull = full;
      renderer.setPixelRatio(Math.min(devicePixelRatio, compactGPU ? 1.45 : 1.6, Math.sqrt(pixelBudget / (w * h))));
      renderer.setSize(w, h, false);
    }
    {
      // Interpolate in viewport space so dismissing a document does not
      // teleport the figure back to the centre, especially on a phone.
      const seated = Math.min(h / 941, w / T.MathUtils.clamp(1350 * w / h, 1020, 1672));
      const standing = Math.min(h / 2360, w / 1310);
      const briefing = compact ? Math.min(h / 4240, w / 1500) : Math.min(h / 2350, w / 3320);
      const scale = T.MathUtils.lerp(seated, T.MathUtils.lerp(standing, briefing, framing), reveal);
      camera.zoom=1+shot*.048;
      camera.left = -w / scale / 2;
      camera.right = -camera.left;
      camera.top = h / scale / 2;
      camera.bottom = -camera.top;
      const offset = (compact ? .18 : .334) * w / scale;
      camera.position.x = T.MathUtils.lerp(836, 846 + offset * framing, reveal);
      camera.position.y = T.MathUtils.lerp(
        T.MathUtils.clamp(h / seated / 2 - 941, -470.5, -320.5),
        -740 - (compact ? .245 * h / scale * framing : 0),
        reveal,
      );
      camera.position.y -= motion.forward * .83 * T.MathUtils.smoothstep(entrance, .06, .24);
      camera.rotation.x = -.085 * reveal;
      // Arc around the face while preserving the framing and pointer projection.
      const angle=shot*.036*(1-reveal);
      camera.rotation.y=angle;
      camera.position.x+=Math.sin(angle)*2770;
      camera.position.y+=shot*20;
      camera.updateProjectionMatrix();
    }
    const t = canvas.dataset.motion === "reduced" ? 0 : p.time;
    // Clear the desk before the walking rig crosses its front edge.
    office.visible = entrance < .22;
    if (!office.visible) for (const lamp of lights) lamp.intensity = 0;
    if(office.visible){
      cloth.wave(t);
      const light = 1 - T.MathUtils.smoothstep(entrance, 0, .22) * .97;
      cloth.mesh.material.color.setScalar(light);
      for (const lamp of lights) lamp.intensity = lamp.userData.powerAtRest * light;
      finishes.forEach((color, m) => {
        m.color.copy(color).multiplyScalar(light);
        m.emissiveIntensity = light;
      });
      reflection.uniforms.intensity.value=light*(.06+speech*.13);
      reflection.uniforms.offset.value=p.x*.023;
    }
    waist.visible = floor.visible = rim.visible = full;
    chest.rotation.x = motion.lean;
    chest.rotation.y = 0.045 * swing;
    chest.rotation.z = -0.023 * swing;
    // Stay square to the audience. Only an explicit drag rotates the whole model.
    turn = full && !presenting ? T.MathUtils.lerp(turn, Number(canvas.dataset.turn || 0), ease) : 0;
    robot.rotation.y = turn + motion.yaw;
    for (const { hip, knee, ankle, side, contact: footShadow } of legs) {
      hip.visible = full;
      if (!full) continue;
      const pose = stepPose(walk, side, motion.yaw, bodyY, motion.forward);
      hip.rotation.set(pose.hip, 0, pose.roll);
      knee.rotation.x = pose.knee;
      ankle.quaternion.copy(hip.quaternion).multiply(knee.quaternion).invert();
      ankle.getWorldPosition(footPosition);
      footShadow.position.set(footPosition.x, -1835, footPosition.z + 58);
      footShadow.scale.setScalar(1 - pose.lift / 180);
    }
    // Eyes acquire the target before the neck finishes turning. Avoid jaw-driven head bob.
    const focus = target ? reveal : 0;
    const horizontal = T.MathUtils.clamp((lastX - (compact ? .32 : .166)) * 1.5, -.95, .95);
    const vertical = T.MathUtils.clamp((lastY - (compact ? .14 : .34)) * 1.6, -.9, .95);
    const desiredYaw = T.MathUtils.lerp(p.x * .25, horizontal * .47, focus);
    const desiredPitch = T.MathUtils.lerp(p.y * .16, vertical * .38, focus);
    yaw += (desiredYaw - yaw) * ease;
    pitch += (desiredPitch - pitch) * ease;
    if (Math.abs(desiredYaw - yaw) < .001) yaw = desiredYaw;
    if (Math.abs(desiredPitch - pitch) < .001) pitch = desiredPitch;
    head.rotation.set(pitch - motion.lean * .55 + .043 * accent, yaw, full ? 0 : p.roll);
    eyes.forEach((eye, i) => {
      eye.scale.y = Math.max(.045, 1 - p.blink) * (1 + .27 * p.laugh - .8 * p.sad);
      eye.position.x = (i ? 58 : -54) + T.MathUtils.lerp(p.eyeX, horizontal, focus) * 7;
      eye.position.y = 77 - T.MathUtils.lerp(p.eyeY, vertical, focus) * 6;
      eye.rotation.z = (i ? 1 : -1) * (-p.sad * 0.32 + p.anger * 0.2);
    });
    const gap = Math.max(p.jaw * 0.8, p.mouth?.open || 0, p.laugh * 0.56) * (1 - (p.mouth?.closed ?? 0));
    lip.position.y = 20 - gap * 4;
    lip.visible = gap > 0.035;
    smile.visible = !lip.visible;
    lip.scale.set(30 + 6 * (p.mouth?.wide ?? 0) - 11 * (p.mouth?.round ?? 0), 1 + 10 * gap, 2);
    smile.scale.y = 1 + p.smile;

    for (const { shoulder, elbow, wrist, side } of arms) {
      const pose = armPose(side, reach, swing);
      shoulder.rotation.x = pose.pitch;
      shoulder.rotation.z = pose.shoulder;
      elbow.rotation.z = pose.elbow;
      wrist.rotation.z = 0;
      wrist.rotation.x = pose.wrist;
    }
    const arm = arms[1];
    hand.visible = gesture > 0.3;
    arm.closedHand.visible = !hand.visible;
    if (beam && (!gesture || !target)) beam.style.opacity = "0";
    if (gesture > 0) {
      const shoulderX = w * (compact ? 0.32 : 0.166) + (284 * w) / (camera.right - camera.left);
      const shoulderY = h * (compact ? 0.255 : 0.5) - (494 * h) / (camera.top - camera.bottom);
      const angle = Math.atan2(shoulderY - ty, Math.max(w * 0.01, tx - shoulderX));
      aim += (T.MathUtils.clamp(angle, compact ? -1.55 : -0.65, 0.48) - aim) * ease;
      arm.shoulder.rotation.x *= 1 - gesture;
      arm.shoulder.rotation.z = T.MathUtils.lerp(arm.shoulder.rotation.z, 0.45 + 0.4 * aim + .066 * accent, gesture);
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
          joint.rotation.y = -gesture * T.MathUtils.lerp(
            handCurl("point", digit, index), handCurl("explain", digit, index), palm,
          );
          joint.rotation.z = palm * gesture * (.04 - digit * .024);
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

    const projecting=presenting&&entrance<1;
    photons.visible=!reduced&&(projecting||(!full&&rainy));
    if(photons.visible){
      const lift=T.MathUtils.smoothstep(entrance,0,.88);
      photons.material.opacity=projecting ? .85*Math.sin(Math.PI*entrance):.34;
      for(let i=0;i<count;i++){
        const u=i*.618033989%1,v=i*.75487766%1;
        if(projecting){
          const r=Math.sqrt(v)*(180+lift*740);
          const a=u*6.283+lift*2;
          dust.setXYZ(i,845+Math.cos(a)*r+lift*1060,-810+Math.sin(a)*r*.23+lift*(v*920-380),550+Math.sin(a)*r*.45);
        }else{
          const drop=(v+now*(.39+u*.35))%1;
          dust.setXYZ(i,(i%2?1250:0)+u*410-drop*50,-940*drop,-210+v*85);
        }
      }
      dust.needsUpdate=true;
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
        if (o.isMesh || o.isPoints) {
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
