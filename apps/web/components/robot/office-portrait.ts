/**
 * Hamroh at its desk: the painted office stage (a white robot with a black visor, the flag, the gold
 * hokimiyat emblem on the wall) brought to life on a 2D canvas. The picture itself never warps; on
 * top of it the visor's glowing eyes and mouth are drawn live (blinks, moods, speech), the blue
 * lights of the armour breathe with the voice, and the six agents' brains float in an arc above the
 * head, each lighting up and streaming into the head when that agent answers.
 */

export interface Pose {
  x: number; y: number; eyeX: number; eyeY: number; jaw: number; roundness: number;
  roll: number; blink: number; smile: number; sad: number; anger: number; attention: number;
  /** 0..1: laughing (open, bouncing smile) and crying (sad face with tears). */
  laugh: number; cry: number; time: number;
  /** Index of the answering agent's brain (-1: none). */
  agent?: number;
  /** 0..1: Hamroh is gathering (thinking or working): every stream flows faster. */
  flow?: number;
  /** The lips' shape from Hamroh's voice while it speaks (each 0..1). */
  mouth?: { open: number; round: number; wide: number; fricative: number; closed: number };
}
export interface Portrait {
  /** How many sparks the brains hold (a size measure for the performance budget). */
  vertices: number;
  /** Where each agent's label goes, as fractions of the canvas (updated by draw). */
  anchors: { x: number; y: number }[];
  draw(pose: Pose): void;
  dispose(): void;
}

/** The stage picture and its measured landmarks (pixels of /humanoid/office.webp). */
const STAGE = { width: 1672, height: 1241 } as const;
/**
 * The room continued to the left and right (the slatted wall, the cabinet, the desk and the rest of
 * the laptop), fading into shadow: a wide screen shows the whole desk instead of a cropped close-up.
 */
const SIDES = { left: "/humanoid/office-left.webp", right: "/humanoid/office-right.webp", width: 640 } as const;
/** The room without the head, the head as its own cut-out, and the blue lights of each. */
const GLOW = { src: "/humanoid/office-glow.webp", x: 455, y: 471 } as const;
const HEAD_LAYER = { src: "/humanoid/office-head.webp", x: 683, y: 338 } as const;
const HEAD_GLOW = { src: "/humanoid/office-head-glow.webp", x: 683, y: 413 } as const;
/** The head turns and nods about the top of the neck, just under the chin. */
const PIVOT = { x: 846, y: 640 } as const;
const EYES = [{ x: 791.6, y: 527 }, { x: 904, y: 527 }] as const;
const EYE = { width: 51, height: 19, stroke: 5.6 } as const;
const MOUTH = { x: 847, y: 591, width: 62 } as const;
const HEAD = { x: 846, y: 535, top: 355, forehead: 424 } as const;
/** What each layout keeps in view: the whole desk scene with the brains, or the robot alone. */
const FOCUS = {
  /** Down to the desk's front edge: the chest's emblem, the hands, the notebook and the laptop. */
  agents: { x0: 330, x1: 1360, y0: 60, y1: 1241, top: true },
  /** A phone held upright: the robot fills the width (the elbows may touch the edges). */
  upright: { x0: 425, x1: 1267, y0: 60, y1: 1160, top: true },
  solo: { x0: 560, x1: 1130, y0: 330, y1: 1000 },
} as const;

type Agent = { id: string; color: string };
type Layout = { width: number; height: number; scale: number; x: number; y: number };
type Point = { x: number; y: number };

const clamp = (value: number, low: number, high: number) => Math.min(high, Math.max(low, value));
const mix = (a: number, b: number, t: number) => a + (b - a) * t;

function load(src: string, signal: AbortSignal): Promise<HTMLImageElement> {
  return new Promise((resolve, reject) => {
    const image = new Image();
    image.decoding = "async";
    image.onload = () => resolve(image);
    image.onerror = () => reject(new Error(`image ${src}`));
    signal.addEventListener("abort", () => reject(new DOMException("aborted", "AbortError")), { once: true });
    image.src = src;
  });
}

/** A seeded random generator, so every load builds the same brains. */
function random(seed: number) {
  let s = seed >>> 0;
  return () => ((s = (s * 1664525 + 1013904223) >>> 0) / 4294967296);
}

/** The brain drawing (the same one as /humanoid/brain.svg): one hemisphere, mirrored for the other. */
const BRAIN_VIEW = { width: 200, height: 124 } as const;
const BRAIN_SHELL = "M96 25 Q91 11 76 16 Q67 11 57 19 Q45 17 38 29 Q23 30 23 45 Q12 52 18 65 Q11 75 25 84 Q26 96 42 97 Q50 108 64 103 Q78 109 86 98 Q96 96 96 84 Z";
const BRAIN_FOLDS = "M78 16 Q75 29 64 30 Q50 32 49 42 Q48 51 35 53 Q26 54 24 61 M94 32 Q80 25 76 38 Q72 48 86 48 Q95 49 97 57 M55 21 Q61 33 53 42 M38 30 Q41 39 32 45 Q27 48 19 47 M18 69 Q30 63 43 68 Q54 74 59 64 Q63 55 70 54 Q75 52 77 57 M29 86 Q35 76 45 80 Q53 83 52 95 Q53 103 59 105 M92 67 Q78 60 72 71 Q66 84 77 88 Q86 93 83 100 M63 73 Q56 82 62 89 Q67 96 65 103 M94 84 Q87 76 81 79 M58 52 Q62 42 69 43";

/** One agent's brain drawn once: a glass shell with glowing folds in the agent's colour. */
function brainSprite(color: string, resolution: number): HTMLCanvasElement {
  const pad = 18, k = resolution;
  const sprite = document.createElement("canvas");
  sprite.width = Math.round((BRAIN_VIEW.width + pad * 2) * k);
  sprite.height = Math.round((BRAIN_VIEW.height + pad * 2) * k);
  const ctx = sprite.getContext("2d")!;
  const shell = new Path2D(BRAIN_SHELL), folds = new Path2D(BRAIN_FOLDS);
  for (const mirror of [false, true]) {
    ctx.setTransform(k, 0, 0, k, pad * k, pad * k);
    if (mirror) ctx.transform(-1, 0, 0, 1, BRAIN_VIEW.width, 0);
    const fill = ctx.createLinearGradient(0, 0, 0, BRAIN_VIEW.height);
    fill.addColorStop(0, color + "40");
    fill.addColorStop(1, color + "12");
    ctx.fillStyle = fill;
    ctx.fill(shell);
    ctx.lineCap = "round"; ctx.lineJoin = "round";
    ctx.shadowColor = color; ctx.shadowBlur = 9 * k;
    ctx.strokeStyle = color; ctx.lineWidth = 2.6;
    ctx.stroke(shell);
    ctx.globalAlpha = .8; ctx.lineWidth = 1.9;
    ctx.stroke(folds);
    ctx.globalAlpha = 1; ctx.shadowBlur = 0;
    ctx.strokeStyle = "rgba(255,255,255,.55)"; ctx.lineWidth = .9;
    ctx.stroke(shell);
    ctx.globalAlpha = .45;
    ctx.stroke(folds);
    ctx.globalAlpha = 1;
  }
  return sprite;
}

/** Sparks scattered inside the brain shell (x, y in the drawing's units, then a random phase). */
function brainSparks(count: number, seed: number): Float32Array {
  const probe = document.createElement("canvas").getContext("2d")!;
  const shell = new Path2D(BRAIN_SHELL);
  const rnd = random(seed), out = new Float32Array(count * 3);
  for (let i = 0, tries = 0; i < count && tries < count * 40; tries++) {
    const x = rnd() * 100, y = rnd() * BRAIN_VIEW.height;
    if (!probe.isPointInPath(shell, x, y)) continue;
    out.set([rnd() < .5 ? x : BRAIN_VIEW.width - x, y, rnd()], i * 3);
    i++;
  }
  return out;
}

function rgb(hex: string): [number, number, number] {
  const n = parseInt(hex.replace("#", ""), 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}

/** A soft round light, drawn once and stamped for every glow. */
function haloSprite(): HTMLCanvasElement {
  const sprite = document.createElement("canvas");
  sprite.width = sprite.height = 128;
  const ctx = sprite.getContext("2d")!;
  const gradient = ctx.createRadialGradient(64, 64, 0, 64, 64, 64);
  gradient.addColorStop(0, "rgba(255,255,255,1)");
  gradient.addColorStop(.25, "rgba(255,255,255,.45)");
  gradient.addColorStop(.6, "rgba(255,255,255,.1)");
  gradient.addColorStop(1, "rgba(255,255,255,0)");
  ctx.fillStyle = gradient;
  ctx.fillRect(0, 0, 128, 128);
  return sprite;
}

/** The halo tinted with one colour (a white sprite multiplied by the colour). */
function tinted(sprite: HTMLCanvasElement, color: string): HTMLCanvasElement {
  const out = document.createElement("canvas");
  out.width = sprite.width; out.height = sprite.height;
  const ctx = out.getContext("2d")!;
  ctx.drawImage(sprite, 0, 0);
  ctx.globalCompositeOperation = "source-in";
  ctx.fillStyle = color;
  ctx.fillRect(0, 0, out.width, out.height);
  return out;
}

/**
 * Where the picture goes: the focus area always fits. Space left above or below is filled by
 * continuing the wall and the desk; on a wide screen the room continues to the sides.
 */
function layoutFor(width: number, height: number, focus: { x0: number; x1: number; y0: number; y1: number; top?: boolean }): Layout {
  const fw = focus.x1 - focus.x0, fh = focus.y1 - focus.y0;
  const scale = Math.min(width / fw, height / fh);
  let x = width / 2 - scale * (focus.x0 + focus.x1) / 2;
  if (scale * STAGE.width >= width) x = clamp(x, width - scale * STAGE.width, 0);
  const tall = scale * STAGE.height;
  let y: number;
  // Too tall for the screen: the agents' stage keeps its top (the brains need the room over the
  // head, the hands may go); the robot alone stays centred.
  if (tall >= height) y = clamp(focus.top ? -scale * focus.y0 : height / 2 - scale * (focus.y0 + focus.y1) / 2, height - tall, 0);
  // A tall screen (a phone upright): the desk sits near the bottom and the wall rises above it.
  else y = height - tall - Math.min((height - tall) * .3, height * .07);
  return { width, height, scale, x, y };
}

// The supplied 1672 × 941 composition begins 300 pixels down the extended office
// artwork. Keep the desk in frame, revealing more wall on taller displays.
function councilLayout(width: number, height: number): Layout {
  const scale = Math.min(height / 941, width / clamp(1350 * width / height, 1020, STAGE.width));
  const x = (width - STAGE.width * scale) / 2;
  const extra = Math.max(0, height - STAGE.height * scale);
  const y = height - STAGE.height * scale - extra * .48;
  return { width, height, scale, x, y };
}

export async function createPortrait(
  canvas: HTMLCanvasElement,
  signal: AbortSignal,
  options: { council?: boolean; quality?: "high" | "low"; agents?: readonly Agent[]; bloom?: "auto" | "on" | "off" } = {},
): Promise<Portrait> {
  const ctx = canvas.getContext("2d", { alpha: false });
  if (!ctx) throw new Error("2d canvas unavailable");
  const [stage, glow, headImage, headGlow, reference] = await Promise.all([
    load("/humanoid/office.webp", signal), load(GLOW.src, signal), load(HEAD_LAYER.src, signal), load(HEAD_GLOW.src, signal),
    options.council ? load("/humanoid/council.webp", signal) : null,
  ]);
  const agents = options.agents ?? [];
  const low = options.quality === "low";
  const halo = haloSprite();
  const brains = agents.map((agent, i) => ({
    ...agent,
    rgb: rgb(agent.color),
    halo: tinted(halo, agent.color),
    sprite: brainSprite(agent.color, low ? 1.2 : 2),
    sparks: brainSparks(low ? 40 : 80, 11 + i * 7),
    lit: 0,
  }));
  const blue = tinted(halo, "#3aa8ff");
  // Dust in the office air: a few slow motes catching the light.
  const dustRandom = random(5);
  const dust = Array.from({ length: reference ? 0 : low ? 14 : 28 }, () => ({ x: dustRandom(), y: dustRandom() * .75, r: .6 + dustRandom() * 1.4, s: dustRandom() }));
  const anchors = agents.map(() => ({ x: .5, y: .1 }));
  /** Where the head is this frame (its offset in picture pixels and its tilt about the pivot). */
  const head = { dx: 0, dy: 0, angle: 0, px: 0, py: 0, scale: 1 };
  /** A screen point on the still picture's head, carried to where the head is now. */
  const onHead = (p: Point): Point => {
    const cos = Math.cos(head.angle), sin = Math.sin(head.angle);
    const x = p.x - head.px, y = p.y - head.py;
    return { x: head.px + head.dx * head.scale + x * cos - y * sin, y: head.py + head.dy * head.scale + x * sin + y * cos };
  };
  let disposed = false;
  // The side panels are only needed on wide screens: fetched in the background, and joined with the
  // picture into one wider plate the first time a layout leaves room beside it.
  let sides: Promise<HTMLImageElement[]> | null = null;
  let wide: HTMLCanvasElement | null = null;
  function wideStage(): HTMLCanvasElement | null {
    if (wide) return wide;
    sides ??= Promise.all([load(SIDES.left, signal), load(SIDES.right, signal)]);
    sides.then(([left, right]) => {
      if (wide || disposed) return;
      const plate = document.createElement("canvas");
      plate.width = STAGE.width + 2 * SIDES.width; plate.height = STAGE.height;
      const c = plate.getContext("2d");
      if (!c) return;
      c.drawImage(left, 0, 0);
      c.drawImage(stage, SIDES.width, 0);
      c.drawImage(right, SIDES.width + STAGE.width, 0);
      wide = plate;
    }, () => { /* without the panels the room just fades to the background */ });
    return null;
  }

  function size(): number {
    const dpr = Math.min(window.devicePixelRatio || 1, low ? 1.5 : 2);
    const w = Math.max(1, Math.round(canvas.clientWidth * dpr)), h = Math.max(1, Math.round(canvas.clientHeight * dpr));
    if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h; }
    return dpr;
  }

  /** The picture, plus the wall continued upward and the desk downward where the screen is taller. */
  function drawStage(view: Layout) {
    const { scale, y } = view;
    // (A few pixels of gap are only the camera's drift: no need for the wide plate on a phone.)
    const plate = view.x > 4 || view.x + STAGE.width * scale < view.width - 4 ? wideStage() : null;
    const source = plate ?? stage;
    const x = plate ? view.x - SIDES.width * scale : view.x;
    const w = source.width * scale, h = STAGE.height * scale;
    if (y > 0) {
      ctx!.drawImage(source, 0, 0, source.width, 2, x, 0, w, y + 1);
      const shade = ctx!.createLinearGradient(0, 0, 0, y + 1);
      shade.addColorStop(0, "rgba(4,6,9,.94)");
      shade.addColorStop(1, "rgba(4,6,9,.18)");
      ctx!.fillStyle = shade;
      ctx!.fillRect(0, 0, view.width, y + 1);
    }
    const bottom = y + h;
    if (bottom < view.height) {
      ctx!.drawImage(source, 0, STAGE.height - 2, source.width, 2, x, bottom - 1, w, view.height - bottom + 1);
      const fadeEnd = reference ? Math.min(view.height, bottom + 90 * scale) : view.height;
      const shade = ctx!.createLinearGradient(0, bottom, 0, fadeEnd);
      shade.addColorStop(0, "rgba(3,4,6,.25)");
      shade.addColorStop(1, reference ? "#050608" : "rgba(3,4,6,.9)");
      ctx!.fillStyle = shade;
      ctx!.fillRect(0, bottom - 1, view.width, view.height - bottom + 1);
    }
    ctx!.drawImage(source, x, y, w, h);
    // The original room has a gold relief to the right of the helmet. The moving-head
    // background omits it. Restore just this area, keeping the neck free to move.
    if (reference) {
      ctx!.drawImage(reference, 1040, 332, 252, 226,
        view.x + 1040 * scale, y + 332 * scale, 252 * scale, 226 * scale);
    }
    // Soften the seams where the picture meets the continued wall and desk.
    if (bottom < view.height) {
      const seam = ctx!.createLinearGradient(0, bottom - 70 * scale, 0, bottom);
      seam.addColorStop(0, "rgba(3,4,6,0)");
      seam.addColorStop(1, "rgba(3,4,6,.25)");
      ctx!.fillStyle = seam;
      ctx!.fillRect(0, bottom - 70 * scale, view.width, 70 * scale);
    }
    if (y > 0) {
      const seam = ctx!.createLinearGradient(0, y, 0, y + 60 * scale);
      seam.addColorStop(0, "rgba(4,6,9,.18)");
      seam.addColorStop(1, "rgba(4,6,9,0)");
      ctx!.fillStyle = seam;
      ctx!.fillRect(0, y, view.width, 60 * scale);
    }
  }

  const at = (view: Layout, px: number, py: number): Point => ({ x: view.x + px * view.scale, y: view.y + py * view.scale });

  /** One eye: a glowing arc on the visor, shaped by the mood. */
  function eye(view: Layout, side: 0 | 1, pose: Pose, shift: Point, bounce: number) {
    const centre = at(view, EYES[side].x + shift.x, EYES[side].y + shift.y + bounce);
    const s = view.scale;
    const half = EYE.width / 2 * s;
    const open = 1 - clamp(pose.blink, 0, 1);
    const laugh = clamp(pose.laugh, 0, 1), sad = clamp(Math.max(pose.sad, pose.cry), 0, 1);
    // The happy arch (^): a round cap with steep ends, taller when laughing, flat when blinking.
    const arch = EYE.height * s * (1 + .25 * laugh + .08 * clamp(pose.attention, 0, 1)) * mix(.06, 1, open);
    // Sad: the arch flattens into a drooping line with the inner end raised.
    const inner = side === 0 ? 1 : -1;
    const lift = sad * 8 * s;
    const ends = centre.y + arch * .5;
    const p0 = { x: centre.x - half, y: ends + (inner < 0 ? -lift : lift * .5) };
    const p3 = { x: centre.x + half, y: ends + (inner > 0 ? -lift : lift * .5) };
    const rise = mix(arch * 1.28, arch * .25, sad);
    const c1 = { x: centre.x - half * mix(.92, .45, sad), y: ends - rise };
    const c2 = { x: centre.x + half * mix(.92, .45, sad), y: ends - rise };
    // Anger (hard work) slants the arcs inward a touch.
    const tilt = clamp(pose.anger, 0, 1) * 4 * s;
    p0.y += side === 0 ? -tilt : tilt; p3.y += side === 0 ? tilt : -tilt;
    c1.y += side === 0 ? -tilt * .5 : tilt * .5; c2.y += side === 0 ? tilt * .5 : -tilt * .5;
    const stroke = EYE.stroke * s * (1 + .15 * laugh) * mix(.8, 1, open);
    const path = new Path2D();
    path.moveTo(p0.x, p0.y);
    path.bezierCurveTo(c1.x, c1.y, c2.x, c2.y, p3.x, p3.y);
    ctx!.save();
    ctx!.lineCap = "round";
    ctx!.globalCompositeOperation = "lighter";
    ctx!.globalAlpha = .55 + .25 * clamp(pose.attention, 0, 1);
    ctx!.drawImage(blue, centre.x - half * 1.9, centre.y - half * 1.25, half * 3.8, half * 2.5);
    ctx!.globalAlpha = 1;
    ctx!.globalCompositeOperation = "source-over";
    ctx!.shadowColor = "rgba(30,140,255,1)";
    ctx!.shadowBlur = 14 * s;
    ctx!.strokeStyle = "rgba(60,160,255,.7)";
    ctx!.lineWidth = stroke * 1.45;
    ctx!.stroke(path);
    ctx!.shadowBlur = 5 * s;
    ctx!.strokeStyle = "rgb(236,252,255)";
    ctx!.lineWidth = stroke;
    ctx!.stroke(path);
    ctx!.restore();
  }

  /** Tears: glowing drops running down the visor under each eye. */
  function tears(view: Layout, pose: Pose, shift: Point) {
    const cry = clamp(pose.cry, 0, 1);
    if (cry < .02) return;
    const s = view.scale;
    ctx!.save();
    ctx!.globalCompositeOperation = "lighter";
    for (let side = 0; side < 2; side++) {
      for (let k = 0; k < 2; k++) {
        const phase = (pose.time * .55 + side * .37 + k * .5) % 1;
        const start = at(view, EYES[side].x + shift.x + (side ? 20 : -20), EYES[side].y + shift.y + 14);
        const yy = start.y + phase * 70 * s;
        const r = (3.2 + 1.2 * Math.sin(phase * Math.PI)) * s;
        ctx!.globalAlpha = cry * Math.sin(phase * Math.PI) * .95;
        ctx!.drawImage(blue, start.x - r * 4, yy - r * 4, r * 8, r * 8);
        ctx!.fillStyle = "rgb(205,240,255)";
        ctx!.beginPath();
        ctx!.moveTo(start.x, yy - r * 2.2);
        ctx!.quadraticCurveTo(start.x + r * 1.1, yy - r * .2, start.x, yy + r);
        ctx!.quadraticCurveTo(start.x - r * 1.1, yy - r * .2, start.x, yy - r * 2.2);
        ctx!.fill();
      }
    }
    ctx!.restore();
  }

  /** The mouth: the faint smile line of the picture, lighting up and opening while Hamroh speaks. */
  function mouth(view: Layout, pose: Pose, shift: Point, bounce: number) {
    const s = view.scale;
    const m = pose.mouth;
    const open = clamp(m ? Math.max(m.open, pose.jaw * .8) : pose.jaw, 0, 1);
    const round = clamp(m?.round ?? pose.roundness * .5, 0, 1), wide = clamp(m?.wide ?? 0, 0, 1);
    const laugh = clamp(pose.laugh, 0, 1), sad = clamp(Math.max(pose.sad, pose.cry), 0, 1);
    const smile = clamp(pose.smile, 0, 1);
    const centre = at(view, MOUTH.x + shift.x * .5, MOUTH.y + shift.y * .4 + bounce);
    const speak = clamp(open * 1.6, 0, 1);
    const half = (MOUTH.width / 2) * s * (1 + .25 * wide - .3 * round + .15 * laugh) * mix(1, .85, speak * round);
    const gap = (open * 15 + laugh * 9) * s;
    const curve = (7 + 5 * smile + 4 * laugh - 13 * sad) * s;
    ctx!.save();
    ctx!.lineCap = "round";
    if (gap > .8 * s) {
      // An open, glowing mouth: a flat top and a round bottom (wider when laughing).
      const path = new Path2D();
      path.moveTo(centre.x - half, centre.y - gap * .15);
      path.quadraticCurveTo(centre.x, centre.y + curve * .6 - gap * .15, centre.x + half, centre.y - gap * .15);
      path.quadraticCurveTo(centre.x + half * .2, centre.y + curve + gap * 1.15, centre.x, centre.y + curve * .55 + gap);
      path.quadraticCurveTo(centre.x - half * .2, centre.y + curve + gap * 1.15, centre.x - half, centre.y - gap * .15);
      ctx!.globalCompositeOperation = "lighter";
      ctx!.globalAlpha = .35 + .5 * speak;
      ctx!.drawImage(blue, centre.x - half * 1.8, centre.y - half * .9 + gap * .4, half * 3.6, half * 1.8 + gap);
      ctx!.globalCompositeOperation = "source-over";
      ctx!.globalAlpha = 1;
      ctx!.shadowColor = "rgba(40,150,255,.9)";
      ctx!.shadowBlur = 12 * s;
      ctx!.fillStyle = `rgba(150,220,255,${(.45 + .45 * speak).toFixed(3)})`;
      ctx!.fill(path);
      ctx!.shadowBlur = 0;
      ctx!.strokeStyle = "rgba(225,248,255,.9)";
      ctx!.lineWidth = 2.2 * s;
      ctx!.stroke(path);
    } else {
      // At rest: the soft curve of the picture, a little brighter with a smile.
      const path = new Path2D();
      path.moveTo(centre.x - half, centre.y - curve * .15);
      path.quadraticCurveTo(centre.x, centre.y + curve * 1.1, centre.x + half, centre.y - curve * .15);
      ctx!.shadowColor = "rgba(40,140,255,.8)";
      ctx!.shadowBlur = (2 + 8 * smile) * s;
      ctx!.strokeStyle = `rgba(${Math.round(mix(38, 120, smile))},${Math.round(mix(66, 190, smile))},${Math.round(mix(104, 255, smile))},${(.5 + .35 * smile).toFixed(3)})`;
      ctx!.lineWidth = 2.6 * s;
      ctx!.stroke(path);
    }
    ctx!.restore();
  }

  /** Where the brains float: an arc over the head, wider and taller where the screen has room. */
  function brainSpots(view: Layout, time: number): { spots: Point[]; size: number } {
    const head = at(view, HEAD.x, HEAD.y);
    const top = at(view, HEAD.x, HEAD.top);
    const n = brains.length;
    const bob = (i: number) => Math.sin(time * .8 + i * 1.7) * 3 * Math.max(view.scale, .5);
    // Leave the stage's own header (name and status on the left, close and settings on the right)
    // clear: on a narrow screen it spans the width; on a wide one the brains fit between.
    const header = view.width < 900 ? clamp(view.height * .15, 34, 130) : 40;
    // Larger on an upright phone, and on a wide screen where the whole desk makes the room small.
    const boost = view.height > view.width * 1.2 ? 1.3 : view.width > view.height * 1.3 ? 1.2 : 1;
    const size = clamp(Math.min(132 * view.scale * boost, view.width / 5.6), 44, 130);
    const rx = () => Math.min(480 * view.scale, view.width / 2 - size * .62);
    // Even indices on the left, odd on the right (the order the labels and head turns expect).
    const side = (i: number) => (i % 2 ? 1 : -1), rank = (i: number) => Math.min(2, Math.floor(i / 2));
    // An arc over the head, its lowest pair beside the head.
    const cy = head.y - 18 * view.scale;
    const room = cy - (size * .55 + header);
    const ry = clamp(room / Math.cos(.28), Math.max(top.y - head.y, 0) + size, 330 * view.scale * (view.height > view.width * 1.2 ? 2.4 : 1));
    const arc = Array.from({ length: n }, (_, i) => {
      const angle = [.28, .82, 1.32][rank(i)];
      return { x: head.x + side(i) * rx() * Math.sin(angle), y: cy - ry * Math.cos(angle) };
    });
    return { spots: arc.map((p, i) => ({ x: p.x, y: p.y + bob(i) })), size };
  }

  /** A floating glass brain; brighter, bigger and sparking with a sweeping wave when its agent answers. */
  function brain(index: number, spot: Point, size: number, time: number, flow: number) {
    const b = brains[index];
    const lit = b.lit;
    const w = size * (1 + .12 * lit), h = w * BRAIN_VIEW.height / BRAIN_VIEW.width;
    const x = spot.x - w / 2, y = spot.y - h / 2;
    const unit = w / BRAIN_VIEW.width;
    const pad = 18 * unit;
    ctx!.save();
    ctx!.globalCompositeOperation = "lighter";
    ctx!.globalAlpha = .12 + .6 * lit + .08 * flow;
    ctx!.drawImage(b.halo, spot.x - w * 1.05, spot.y - h * 1.2, w * 2.1, h * 2.4);
    ctx!.globalCompositeOperation = "source-over";
    ctx!.globalAlpha = .5 + .5 * lit;
    ctx!.drawImage(b.sprite, x - pad, y - pad, w + pad * 2, h + pad * 2);
    if (lit > .02) {
      ctx!.globalCompositeOperation = "lighter";
      ctx!.globalAlpha = lit * (.35 + .25 * Math.sin(time * 6));
      ctx!.drawImage(b.sprite, x - pad, y - pad, w + pad * 2, h + pad * 2);
    }
    // Sparks: they twinkle at rest; a wave of light sweeps across while the agent works.
    ctx!.globalCompositeOperation = "lighter";
    ctx!.fillStyle = "#ffffff";
    const sweep = ((time * (.35 + .5 * flow + .6 * lit)) % 1) * 1.6 - .3;
    const sparks = b.sparks;
    for (let i = 0; i < sparks.length; i += 3) {
      const sx = sparks[i], sy = sparks[i + 1], rnd = sparks[i + 2];
      const twinkle = Math.max(0, Math.sin(time * (1.1 + rnd * 2.6) + rnd * 40));
      const wave = Math.exp(-Math.pow(sx / BRAIN_VIEW.width - sweep, 2) * 60);
      const a = clamp(twinkle * (.12 + .3 * lit) + wave * (.15 + .85 * lit), 0, 1);
      if (a < .03) continue;
      ctx!.globalAlpha = a;
      const d = Math.max(1, unit * (1.6 + 1.6 * wave * lit));
      ctx!.fillRect(x + sx * unit - d / 2, y + sy * unit - d / 2, d, d);
    }
    ctx!.restore();
  }

  /** The stream from a brain into the head: a faint thread, flowing with light when it answers. */
  function stream(view: Layout, index: number, from: Point, size: number, time: number, flow: number) {
    const b = brains[index];
    const to = onHead(at(view, HEAD.x, HEAD.forehead));
    const start = { x: from.x, y: from.y + size * .32 };
    const control = { x: mix(start.x, to.x, .7), y: Math.min(start.y, to.y) - 40 * view.scale };
    const curve = (t: number): Point => ({
      x: (1 - t) * (1 - t) * start.x + 2 * (1 - t) * t * control.x + t * t * to.x,
      y: (1 - t) * (1 - t) * start.y + 2 * (1 - t) * t * control.y + t * t * to.y,
    });
    const lit = b.lit;
    ctx!.save();
    ctx!.globalCompositeOperation = "lighter";
    ctx!.strokeStyle = b.color;
    ctx!.globalAlpha = .07 + .3 * lit + .05 * flow;
    ctx!.lineWidth = Math.max(1, (1 + 1.5 * lit) * view.scale * 1.4);
    ctx!.beginPath();
    ctx!.moveTo(start.x, start.y);
    ctx!.quadraticCurveTo(control.x, control.y, to.x, to.y);
    ctx!.stroke();
    // Pulses of light running into the head.
    const pulses = lit > .05 ? 7 : flow > .1 ? 2 : 1;
    const speed = .22 + .5 * lit + .35 * flow;
    for (let k = 0; k < pulses; k++) {
      const t = (time * speed + k / pulses + index * .13) % 1;
      const p = curve(t);
      const r = (3 + 5 * lit) * Math.max(view.scale, .45);
      ctx!.globalAlpha = (lit > .05 ? .9 * lit : .35) * Math.sin(t * Math.PI);
      ctx!.drawImage(b.halo, p.x - r * 3, p.y - r * 3, r * 6, r * 6);
    }
    ctx!.restore();
  }

  function draw(pose: Pose) {
    if (disposed) return;
    const dpr = size();
    const width = canvas.width / dpr, height = canvas.height / dpr;
    ctx!.setTransform(dpr, 0, 0, dpr, 0, 0);
    const base = layoutFor(width, height, !agents.length ? FOCUS.solo : height > width * 1.2 ? FOCUS.upright : FOCUS.agents);
    // A slow, barely visible camera drift keeps the room alive without bending the picture.
    const drift = 1 + .006 * (.5 + .5 * Math.sin(pose.time * .21));
    const view: Layout = reference ? councilLayout(width, height) : { ...base, scale: base.scale * drift, x: base.x - (drift - 1) * HEAD.x * base.scale + 2 * Math.sin(pose.time * .17), y: base.y - (drift - 1) * HEAD.y * base.scale };
    ctx!.fillStyle = "#050608";
    ctx!.fillRect(0, 0, width, height);
    drawStage(view);

    const flow = clamp(pose.flow ?? 0, 0, 1);
    const speaking = clamp(pose.mouth ? Math.max(pose.mouth.open, pose.jaw) : pose.jaw, 0, 1);
    // The armour's blue lights breathe, brighten with the voice and pulse while thinking.
    ctx!.save();
    ctx!.globalCompositeOperation = "lighter";
    const glowAlpha = clamp(.12 + .1 * Math.sin(pose.time * 1.7) + .55 * speaking + .25 * flow * (.5 + .5 * Math.sin(pose.time * 5)), 0, 1);
    ctx!.globalAlpha = glowAlpha;
    ctx!.drawImage(glow, view.x + GLOW.x * view.scale, view.y + GLOW.y * view.scale, glow.width * view.scale, glow.height * view.scale);
    ctx!.restore();

    // Dust motes drifting through the light.
    ctx!.save();
    ctx!.globalCompositeOperation = "lighter";
    for (const mote of dust) {
      const x = ((mote.x + pose.time * .004 * (mote.s + .3)) % 1) * width;
      const y = ((mote.y + .03 * Math.sin(pose.time * .3 + mote.s * 9)) % 1) * height;
      ctx!.globalAlpha = .1 + .12 * Math.sin(pose.time * (.6 + mote.s) + mote.s * 20);
      ctx!.fillStyle = "#ffe3a8";
      ctx!.beginPath(); ctx!.arc(x, y, mote.r, 0, Math.PI * 2); ctx!.fill();
    }
    ctx!.restore();

    // The head moves on its own: it sways at rest, turns and lifts towards the pointer or the brain
    // that answers, tilts as it listens, nods a little with its words and shakes when it laughs.
    const t = pose.time, laugh = clamp(pose.laugh, 0, 1);
    const turn = clamp(pose.x, -1.2, 1.2), lift = clamp(pose.y, -1.2, 1.2);
    const bounce = laugh * Math.abs(Math.sin(t * 11));
    head.dx = turn * 9 + 1.8 * Math.sin(t * .47);
    head.dy = lift * 4 + speaking * 1.6 * Math.sin(t * 7.5) - bounce * 3 + .8 * Math.sin(t * .9);
    head.angle = clamp(turn * .042 + (pose.roll ?? 0) + .014 * Math.sin(t * .33) + laugh * .02 * Math.sin(t * 5.5) - clamp(pose.cry, 0, 1) * .03, -.09, .09);
    const pivot = at(view, PIVOT.x, PIVOT.y);
    head.px = pivot.x; head.py = pivot.y; head.scale = view.scale;
    ctx!.save();
    ctx!.translate(pivot.x + head.dx * view.scale, pivot.y + head.dy * view.scale);
    ctx!.rotate(head.angle);
    ctx!.translate(-pivot.x, -pivot.y);
    ctx!.drawImage(headImage, view.x + HEAD_LAYER.x * view.scale, view.y + HEAD_LAYER.y * view.scale, headImage.width * view.scale, headImage.height * view.scale);
    ctx!.globalCompositeOperation = "lighter";
    ctx!.globalAlpha = glowAlpha;
    ctx!.drawImage(headGlow, view.x + HEAD_GLOW.x * view.scale, view.y + HEAD_GLOW.y * view.scale, headGlow.width * view.scale, headGlow.height * view.scale);
    ctx!.globalCompositeOperation = "source-over";
    ctx!.globalAlpha = 1;
    // Eyes and mouth on the visor: the gaze slides within it (eyeY > 0 looks down).
    const shift = { x: clamp(pose.eyeX * 9 + turn * 1.5, -12, 12), y: clamp(pose.eyeY * 6 + lift, -8, 6) };
    eye(view, 0, pose, shift, 0);
    eye(view, 1, pose, shift, 0);
    tears(view, pose, shift);
    mouth(view, pose, shift, 0);
    ctx!.restore();

    if (brains.length) {
      const { spots, size: brainSize } = brainSpots(view, pose.time);
      const active = pose.agent ?? -1;
      brains.forEach((b, i) => { b.lit += ((i === active ? 1 : 0) - b.lit) * .08; });
      brains.forEach((_, i) => stream(view, i, spots[i], brainSize, pose.time, flow));
      brains.forEach((_, i) => brain(i, spots[i], brainSize, pose.time, flow));
      spots.forEach((spot, i) => {
        anchors[i].x = spot.x / width;
        anchors[i].y = (spot.y + brainSize * .42) / height;
      });
    }
  }

  return {
    vertices: brains.reduce((sum, b) => sum + b.sparks.length / 3, 0) || 1,
    anchors,
    draw,
    dispose() { disposed = true; },
  };
}
