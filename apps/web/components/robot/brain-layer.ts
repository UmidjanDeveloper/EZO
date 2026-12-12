/**
 * The six agents' brains: glass shells with glowing folds that float in an arc over Hamroh's head
 * and stream light into it when their agent answers. Shared by the 2D desk portrait and the 3D rig
 * (which draws them on a 2D layer over its WebGL canvas).
 */

export type Point = { x: number; y: number };
/** The screen in CSS pixels and how many of them one pixel of the office picture takes. */
export type BrainView = { width: number; height: number; scale: number };
export type Brain = {
  id: string; color: string; rgb: [number, number, number];
  halo: HTMLCanvasElement; sprite: HTMLCanvasElement; sparks: Float32Array; lit: number;
};

const clamp = (value: number, low: number, high: number) => Math.min(high, Math.max(low, value));
const mix = (a: number, b: number, t: number) => a + (b - a) * t;

/** A seeded random generator, so every load builds the same brains. */
export function random(seed: number) {
  let s = seed >>> 0;
  return () => ((s = (s * 1664525 + 1013904223) >>> 0) / 4294967296);
}

/** The brain drawing (the same one as /humanoid/brain.svg): one hemisphere, mirrored for the other. */
export const BRAIN_VIEW = { width: 200, height: 124 } as const;
const BRAIN_SHELL = "M96 25 Q91 11 76 16 Q67 11 57 19 Q45 17 38 29 Q23 30 23 45 Q12 52 18 65 Q11 75 25 84 Q26 96 42 97 Q50 108 64 103 Q78 109 86 98 Q96 96 96 84 Z";
const BRAIN_FOLDS = "M78 16 Q75 29 64 30 Q50 32 49 42 Q48 51 35 53 Q26 54 24 61 M94 32 Q80 25 76 38 Q72 48 86 48 Q95 49 97 57 M55 21 Q61 33 53 42 M38 30 Q41 39 32 45 Q27 48 19 47 M18 69 Q30 63 43 68 Q54 74 59 64 Q63 55 70 54 Q75 52 77 57 M29 86 Q35 76 45 80 Q53 83 52 95 Q53 103 59 105 M92 67 Q78 60 72 71 Q66 84 77 88 Q86 93 83 100 M63 73 Q56 82 62 89 Q67 96 65 103 M94 84 Q87 76 81 79 M58 52 Q62 42 69 43";

/** One agent's brain drawn once: a glass shell with glowing folds in the agent's colour. */
export function brainSprite(color: string, resolution: number): HTMLCanvasElement {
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
export function brainSparks(count: number, seed: number): Float32Array {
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

export function rgb(hex: string): [number, number, number] {
  const n = parseInt(hex.replace("#", ""), 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}

/** A soft round light, drawn once and stamped for every glow. */
export function haloSprite(): HTMLCanvasElement {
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
export function tinted(sprite: HTMLCanvasElement, color: string): HTMLCanvasElement {
  const out = document.createElement("canvas");
  out.width = sprite.width; out.height = sprite.height;
  const ctx = out.getContext("2d")!;
  ctx.drawImage(sprite, 0, 0);
  ctx.globalCompositeOperation = "source-in";
  ctx.fillStyle = color;
  ctx.fillRect(0, 0, out.width, out.height);
  return out;
}


export function createBrains(agents: readonly { id: string; color: string }[], low: boolean): Brain[] {
  const halo = haloSprite();
  return agents.map((agent, i) => ({
    ...agent,
    rgb: rgb(agent.color),
    halo: tinted(halo, agent.color),
    sprite: brainSprite(agent.color, low ? 1.2 : 2),
    sparks: brainSparks(low ? 40 : 80, 11 + i * 7),
    lit: 0,
  }));
}

/** Where the brains float: an arc over the head (head and top of the helmet in screen pixels). */
export function brainSpots(view: BrainView, head: Point, top: Point, n: number, time: number): { spots: Point[]; size: number } {
  const bob = (i: number) => Math.sin(time * .8 + i * 1.7) * 3 * Math.max(view.scale, .5);
  // Leave the stage's own header (name and status on the left, close and settings on the right)
  // clear: on a narrow screen it spans the width; on a wide one the brains fit between.
  const header = view.width < 900 ? clamp(view.height * .15, 34, 130) : 40;
  // Larger on an upright phone, and on a wide screen where the whole desk makes the room small.
  const boost = view.height > view.width * 1.2 ? 1.3 : view.width > view.height * 1.3 ? 1.2 : 1;
  const size = clamp(Math.min(132 * view.scale * boost, view.width / 5.6), 44, 130);
  // A wide screen has room beside the head (the flag, the plant): the arc spreads into it.
  const wide = view.width > view.height * 1.3;
  const rx = Math.min(480 * view.scale * (wide ? 1.45 : 1), view.width / 2 - size * .62);
  // Never over the helmet itself (about 150 picture pixels either side of its centre).
  const clear = 150 * view.scale + size * .5;
  // Even indices on the left, odd on the right (the order the labels and head turns expect).
  const side = (i: number) => (i % 2 ? 1 : -1), rank = (i: number) => Math.min(2, Math.floor(i / 2));
  // An arc over the head, its lowest pair beside the head.
  const cy = head.y - 18 * view.scale;
  const room = cy - (size * .55 + header);
  const ry = clamp(room / Math.cos(.28), Math.max(top.y - head.y, 0) + size, 330 * view.scale * (view.height > view.width * 1.2 ? 2.4 : 1));
  const spots = Array.from({ length: n }, (_, i) => {
    const angle = [.28, .82, 1.32][rank(i)];
    const dx = wide ? Math.max(rx * Math.sin(angle), clear) : rx * Math.sin(angle);
    return { x: head.x + side(i) * dx, y: cy - ry * Math.cos(angle) + bob(i) };
  });
  return { spots, size };
}

/** A floating glass brain; brighter, bigger and sparking with a sweeping wave when its agent answers. */
export function drawBrain(ctx: CanvasRenderingContext2D, b: Brain, spot: Point, size: number, time: number, flow: number) {
  const lit = b.lit;
  const w = size * (1 + .12 * lit), h = w * BRAIN_VIEW.height / BRAIN_VIEW.width;
  const x = spot.x - w / 2, y = spot.y - h / 2;
  const unit = w / BRAIN_VIEW.width;
  const pad = 18 * unit;
  ctx.save();
  ctx.globalCompositeOperation = "lighter";
  ctx.globalAlpha = .12 + .6 * lit + .08 * flow;
  ctx.drawImage(b.halo, spot.x - w * 1.05, spot.y - h * 1.2, w * 2.1, h * 2.4);
  ctx.globalCompositeOperation = "source-over";
  ctx.globalAlpha = .5 + .5 * lit;
  ctx.drawImage(b.sprite, x - pad, y - pad, w + pad * 2, h + pad * 2);
  if (lit > .02) {
    ctx.globalCompositeOperation = "lighter";
    ctx.globalAlpha = lit * (.35 + .25 * Math.sin(time * 6));
    ctx.drawImage(b.sprite, x - pad, y - pad, w + pad * 2, h + pad * 2);
  }
  // Sparks: they twinkle at rest; a wave of light sweeps across while the agent works.
  ctx.globalCompositeOperation = "lighter";
  ctx.fillStyle = "#ffffff";
  const sweep = ((time * (.35 + .5 * flow + .6 * lit)) % 1) * 1.6 - .3;
  const sparks = b.sparks;
  for (let i = 0; i < sparks.length; i += 3) {
    const sx = sparks[i], sy = sparks[i + 1], rnd = sparks[i + 2];
    const twinkle = Math.max(0, Math.sin(time * (1.1 + rnd * 2.6) + rnd * 40));
    const wave = Math.exp(-Math.pow(sx / BRAIN_VIEW.width - sweep, 2) * 60);
    const a = clamp(twinkle * (.12 + .3 * lit) + wave * (.15 + .85 * lit), 0, 1);
    if (a < .03) continue;
    ctx.globalAlpha = a;
    const d = Math.max(1, unit * (1.6 + 1.6 * wave * lit));
    ctx.fillRect(x + sx * unit - d / 2, y + sy * unit - d / 2, d, d);
  }
  ctx.restore();
}

/** The stream from a brain into the head: a faint thread, flowing with light when it answers. */
export function drawStream(ctx: CanvasRenderingContext2D, b: Brain, index: number, from: Point, to: Point, size: number, scale: number, time: number, flow: number) {
  const start = { x: from.x, y: from.y + size * .32 };
  const control = { x: mix(start.x, to.x, .7), y: Math.min(start.y, to.y) - 40 * scale };
  const curve = (t: number): Point => ({
    x: (1 - t) * (1 - t) * start.x + 2 * (1 - t) * t * control.x + t * t * to.x,
    y: (1 - t) * (1 - t) * start.y + 2 * (1 - t) * t * control.y + t * t * to.y,
  });
  const lit = b.lit;
  ctx.save();
  ctx.globalCompositeOperation = "lighter";
  ctx.strokeStyle = b.color;
  ctx.globalAlpha = .07 + .3 * lit + .05 * flow;
  ctx.lineWidth = Math.max(1, (1 + 1.5 * lit) * scale * 1.4);
  ctx.beginPath();
  ctx.moveTo(start.x, start.y);
  ctx.quadraticCurveTo(control.x, control.y, to.x, to.y);
  ctx.stroke();
  // Pulses of light running into the head.
  const pulses = lit > .05 ? 7 : flow > .1 ? 2 : 1;
  const speed = .22 + .5 * lit + .35 * flow;
  for (let k = 0; k < pulses; k++) {
    const t = (time * speed + k / pulses + index * .13) % 1;
    const p = curve(t);
    const r = (3 + 5 * lit) * Math.max(scale, .45);
    ctx.globalAlpha = (lit > .05 ? .9 * lit : .35) * Math.sin(t * Math.PI);
    ctx.drawImage(b.halo, p.x - r * 3, p.y - r * 3, r * 6, r * 6);
  }
  ctx.restore();
}

/** Lights each brain towards its target (1 for the answering agent), then draws streams and brains. */
export function drawBrains(ctx: CanvasRenderingContext2D, brains: Brain[], view: BrainView, head: Point, top: Point, forehead: Point, time: number, active: number, flow: number) {
  const { spots, size } = brainSpots(view, head, top, brains.length, time);
  brains.forEach((b, i) => { b.lit += ((i === active ? 1 : 0) - b.lit) * .08; });
  brains.forEach((b, i) => drawStream(ctx, b, i, spots[i], forehead, size, view.scale, time, flow));
  brains.forEach((b, i) => drawBrain(ctx, b, spots[i], size, time, flow));
  return { spots, size };
}
