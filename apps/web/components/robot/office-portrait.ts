/**
 * Hamroh at its desk: the painted office stage (a white robot with a black visor, the flag, the
 * laptop) brought to life on a 2D canvas. The picture itself never warps; on
 * top of it the visor's glowing eyes and mouth are drawn live (blinks, moods, speech), the blue
 * lights of the armour breathe with the voice, and the six agents' brains float in an arc above the
 * head, each lighting up and streaming into the head when that agent answers.
 */

import { createBrains, drawBrains, haloSprite, random, tinted, type Point } from "./brain-layer";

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
  anchors: { x: number; y: number; hidden?: boolean }[];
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
  const [stage, glow, headImage, headGlow] = await Promise.all([
    load("/humanoid/office.webp", signal), load(GLOW.src, signal), load(HEAD_LAYER.src, signal), load(HEAD_GLOW.src, signal),
  ]);
  const council = Boolean(options.council);
  const agents = options.agents ?? [];
  const low = options.quality === "low";
  const brains = createBrains(agents, low);
  const blue = tinted(haloSprite(), "#3aa8ff");
  // Dust in the office air: a few slow motes catching the light.
  const dustRandom = random(5);
  const dust = Array.from({ length: council ? 0 : low ? 14 : 28 }, () => ({ x: dustRandom(), y: dustRandom() * .75, r: .6 + dustRandom() * 1.4, s: dustRandom() }));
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
      const fadeEnd = council ? Math.min(view.height, bottom + 90 * scale) : view.height;
      const shade = ctx!.createLinearGradient(0, bottom, 0, fadeEnd);
      shade.addColorStop(0, "rgba(3,4,6,.25)");
      shade.addColorStop(1, council ? "#050608" : "rgba(3,4,6,.9)");
      ctx!.fillStyle = shade;
      ctx!.fillRect(0, bottom - 1, view.width, view.height - bottom + 1);
    }
    ctx!.drawImage(source, x, y, w, h);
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



  function draw(pose: Pose) {
    if (disposed) return;
    const dpr = size();
    const width = canvas.width / dpr, height = canvas.height / dpr;
    ctx!.setTransform(dpr, 0, 0, dpr, 0, 0);
    const base = layoutFor(width, height, !agents.length ? FOCUS.solo : height > width * 1.2 ? FOCUS.upright : FOCUS.agents);
    // A slow, barely visible camera drift keeps the room alive without bending the picture.
    const drift = 1 + .006 * (.5 + .5 * Math.sin(pose.time * .21));
    const view: Layout = council ? councilLayout(width, height) : { ...base, scale: base.scale * drift, x: base.x - (drift - 1) * HEAD.x * base.scale + 2 * Math.sin(pose.time * .17), y: base.y - (drift - 1) * HEAD.y * base.scale };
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
      const { spots, size: brainSize } = drawBrains(ctx!, brains, view, at(view, HEAD.x, HEAD.y), at(view, HEAD.x, HEAD.top),
        onHead(at(view, HEAD.x, HEAD.forehead)), pose.time, pose.agent ?? -1, flow);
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
