/**
 * The figure's geometry: every glowing point of Optimus's head, shoulders and the
 * landscape behind them, built once on the CPU. Animation happens in the
 * vertex shader, so this module is pure and unit-tested.
 *
 * Units: the head is about 1.3 tall, y points up, z towards the viewer.
 * Original Optimus design (procedural contour lines + particles), see
 * docs/devices/HUMANOID.md.
 */
import { clamp, createRandom, gaussian, smoothstep } from "./random";

export const KIND = {
  head: 0, // contour rings of the head
  body: 1, // neck rings and the arcs over the shoulders and chest
  outline: 2, // the bright silhouette edge
  halo: 3, // spray of particles around the head
  vein: 4, // warm lines rising through the neck
  core: 5, // soft glow sprites in the face: Optimus's "voice"
  terrain: 6, // particle mountains behind the figure
  emblem: 7, // the small light on the chest
  eye: 8, // eye outline, iris and pupil (extra = local eye coordinates)
  lid: 9, // upper eyelid line (closes with the blink)
  brow: 10, // eyebrow arcs
  mouth: 11, // lips and the jaw line below them
  orbit: 12, // segmented instrument arcs behind the head
  pulse: 13, // expanding rings over the sternum
} as const;
export type KindName = keyof typeof KIND;

export interface FigureOptions {
  quality: "high" | "low";
  /** Mountains behind the figure (off for small views such as the desktop pill). */
  terrain: boolean;
  mountainScene?: boolean;
  /** Reference-style contour face, without illustrative eyes/lips. */
  style?: "expressive" | "holographic";
  seed?: number;
}

export interface Figure {
  count: number;
  /** x, y, z per point. */
  positions: Float32Array;
  /** kind, seed (0..1), brightness (0..1), warmth (0..1) per point. */
  data: Float32Array;
  /**
   * Two extra values per point. Head/body/outline: the surface normal (x, z).
   * Halo: drift direction (x, y). Vein: position along the vein (0..1), 0.
   * Eye/lid/brow: local coordinates u (-1..1 across) and v (-1..1 up). Mouth: u, lower (0/1).
   */
  extra: Float32Array;
  counts: Record<KindName, number>;
  /** Filled silhouette (x, y pairs, triangles) used to hide what is behind the figure. */
  silhouette: Float32Array;
  /** Interleaved x, y, z, light and slope depth for mountain surface triangles. */
  mountainFaces: Float32Array;
  /**
   * Pairs of point indices drawn as thin 1 px segments: neighbours along the same contour,
   * ridge or vein, so the lines read as continuous filaments rather than dotted rows.
   */
  lines: Uint32Array;
}

// Point kinds that are drawn along their own sequence as contour filaments, and the longest
// gap (in figure units) a segment may bridge before the line is considered broken.
const LINE_GAP: Partial<Record<KindName, number>> = {
  head: 0.03,
  body: 0.05,
  outline: 0.03,
  vein: 0.03,
  terrain: 0.25,
};

/** Segments between consecutive points of the same kind that lie close together. */
export function contourLines(positions: Float32Array, data: Float32Array, count: number): Uint32Array {
  const gaps = new Map<number, number>(Object.entries(LINE_GAP).map(([kind, gap]) => [KIND[kind as KindName], gap]));
  const pairs: number[] = [];
  const near = (a: number, b: number, gap: number) => {
    const dx = positions[a * 3]! - positions[b * 3]!;
    const dy = positions[a * 3 + 1]! - positions[b * 3 + 1]!;
    const dz = positions[a * 3 + 2]! - positions[b * 3 + 2]!;
    return dx * dx + dy * dy + dz * dz <= gap * gap;
  };
  let lastCrest = -1;
  for (let i = 1; i < count; i++) {
    const kind = data[i * 4]!;
    const gap = gaps.get(kind);
    if (gap === undefined) continue;
    if (kind === KIND.terrain) {
      // Ridges advance along x with dust below each crest: join crest to crest only
      // (crests are the bright points, dust stays at or below half brightness).
      if (data[i * 4 + 2]! <= 0.52) continue;
      if (positions[i * 3 + 2]! < -4.2) continue; // distant ranges stay as dust, not wires
      if (lastCrest >= 0 && near(lastCrest, i, gap)) pairs.push(lastCrest, i);
      lastCrest = i;
      continue;
    }
    if (data[(i - 1) * 4] === kind && near(i - 1, i, gap)) pairs.push(i - 1, i);
  }
  return new Uint32Array(pairs);
}

export const HEAD_CENTER = { x: 0, y: 0.62 } as const;
const HEAD_RX = 0.5;
const HEAD_RY = 0.66;
const HEAD_DEPTH = 0.56;
export const CHIN_Y = -0.04;
export const BOTTOM_Y = -1.8;
export const TOP_Y = 1.28;
const CHEST = { x: 0, y: -1.47 } as const;

// Head outline: half-width by height (crown, temples, cheekbones, jaw, chin).
const HEAD_KNOTS: readonly [number, number][] = [
  [1.28, 0],
  [1.25, 0.17],
  [1.18, 0.3],
  [1.05, 0.42],
  [0.9, 0.48],
  [0.72, 0.5],
  [0.55, 0.49],
  [0.38, 0.45],
  [0.22, 0.42],
  [0.1, 0.34],
  [0.02, 0.19],
  [-0.025, 0.07],
  [-0.04, 0],
];

function interpolate(knots: readonly [number, number][], y: number): number {
  if (y > knots[0]![0]) return 0;
  for (let i = 1; i < knots.length; i++) {
    const [y1, w1] = knots[i]!;
    const [y0, w0] = knots[i - 1]!;
    if (y >= y1) return w0 + (w1 - w0) * smoothstep(y0, y1, y);
  }
  return knots[knots.length - 1]![1];
}

/** Half-width of the head at height y (0 outside the head). */
export function headWidth(y: number): number {
  return y < CHIN_Y ? 0 : interpolate(HEAD_KNOTS, y);
}

function headDepth(y: number): number {
  const t = (y - HEAD_CENTER.y) / HEAD_RY;
  return t <= -1 || t >= 1 ? 0 : HEAD_DEPTH * Math.sqrt(1 - t * t);
}

// Neck and shoulders: half-width by height, smoothly interpolated between knots.
// A strong neck that flows into sloping trapezius lines and broad shoulders (no "stand").
const BODY_KNOTS: readonly [number, number][] = [
  [0.15, 0.33],
  [-0.08, 0.34],
  [-0.22, 0.4],
  [-0.34, 0.56],
  [-0.48, 0.84],
  [-0.64, 1.1],
  [-0.84, 1.3],
  [-1.1, 1.4],
  [-1.8, 1.47],
];

/** Half-width of the neck/torso at height y (0 above the neck). */
export function bodyWidth(y: number): number {
  return interpolate(BODY_KNOTS, y);
}

/** Visible half-width of the whole figure at height y. */
export function figureWidth(y: number): number {
  return Math.max(headWidth(y), bodyWidth(y));
}

/** Depth of the front surface of the neck/torso. */
function bodyFront(x: number, y: number): number {
  const w = bodyWidth(y);
  if (w <= 0) return 0;
  const u = clamp(x / w, -1, 1);
  return (y > -0.35 ? 0.85 * w : 0.48) * Math.sqrt(1 - u * u);
}

/** Face relief, pushed out along the front of the head. */
export function faceRelief(x: number, y: number): number {
  const g = (dx: number, sx: number, dy: number, sy: number) => Math.exp(-((dx / sx) ** 2 + (dy / sy) ** 2));
  const nose = 0.1 * g(x, 0.06, y - 0.52, 0.12);
  const brow = 0.035 * Math.exp(-(((y - 0.74) / 0.04) ** 2)) * Math.exp(-((x / 0.3) ** 2));
  const eyes = -0.04 * g(Math.abs(x) - 0.17, 0.08, y - 0.67, 0.05);
  const lips = 0.025 * g(x, 0.12, y - 0.33, 0.04);
  const chin = 0.03 * g(x, 0.12, y - 0.12, 0.07);
  return nose + brow + eyes + lips + chin;
}

/** How strongly a point of the face carries Optimus's warm "voice" light (0..1). */
export function faceWarmth(x: number, y: number, facing: number): number {
  return Math.exp(-((x / 0.3) ** 2 + ((y - 0.47) / 0.28) ** 2)) * smoothstep(0, 0.5, facing);
}

// --- value noise for the mountains -----------------------------------------------------------

function hash(x: number, y: number, seed: number): number {
  const s = Math.sin(x * 127.1 + y * 311.7 + seed * 74.7) * 43758.5453;
  return s - Math.floor(s);
}

function valueNoise(x: number, y: number, seed: number): number {
  const xi = Math.floor(x);
  const yi = Math.floor(y);
  const fx = x - xi;
  const fy = y - yi;
  const ux = fx * fx * (3 - 2 * fx);
  const uy = fy * fy * (3 - 2 * fy);
  const a = hash(xi, yi, seed);
  const b = hash(xi + 1, yi, seed);
  const c = hash(xi, yi + 1, seed);
  const d = hash(xi + 1, yi + 1, seed);
  return a + (b - a) * ux + (c - a) * uy + (a - b - c + d) * ux * uy;
}

/** Ridged multi-octave noise in 0..1: sharp mountain crests. */
export function ridges(x: number, y: number, seed: number): number {
  let sum = 0;
  let amp = 0.5;
  let freq = 1;
  let norm = 0;
  for (let octave = 0; octave < 4; octave++) {
    const n = 1 - Math.abs(2 * valueNoise(x * freq, y * freq, seed + octave) - 1);
    sum += amp * n * n;
    norm += amp;
    amp *= 0.5;
    freq *= 2.1;
  }
  return sum / norm;
}

// --- builder ---------------------------------------------------------------------------------

class Builder {
  positions: number[] = [];
  data: number[] = [];
  extra: number[] = [];
  counts: Record<KindName, number> = { head: 0, body: 0, outline: 0, halo: 0, vein: 0, core: 0, terrain: 0, emblem: 0, eye: 0, lid: 0, brow: 0, mouth: 0, orbit: 0, pulse: 0 };

  constructor(readonly random: () => number) {}

  push(kind: KindName, x: number, y: number, z: number, bright: number, warm: number, e0 = 0, e1 = 0): void {
    this.positions.push(x, y, z);
    this.data.push(KIND[kind], this.random(), clamp(bright, 0, 1), clamp(warm, 0, 1));
    this.extra.push(e0, e1);
    this.counts[kind] += 1;
  }
}

const FRONT_START = -0.22 * Math.PI; // rings cover the front and a little of the sides
const FRONT_END = 1.22 * Math.PI;

function addHead(b: Builder, spacing: number, density: number): void {
  const r = b.random;
  for (let y = TOP_Y - spacing * 0.6; y > CHIN_Y + 0.01; y -= spacing) {
    const w = headWidth(y);
    const d = headDepth(y);
    if (w < 0.02) continue;
    const arc = (FRONT_END - FRONT_START) * 0.5 * (w + d);
    const n = Math.max(8, Math.round(arc * density));
    for (let i = 0; i < n; i++) {
      const theta = FRONT_START + ((i + r() * 0.6) / n) * (FRONT_END - FRONT_START);
      const facing = Math.sin(theta);
      const x = w * Math.cos(theta) + (r() - 0.5) * 0.004;
      const relief = facing > 0 ? faceRelief(x, y) * facing : 0;
      const z = d * facing + relief;
      let nx = Math.cos(theta) / w;
      let nz = facing / Math.max(d, 1e-3);
      const len = Math.hypot(nx, nz) || 1;
      nx /= len;
      nz /= len;
      // Contours bend over the relief (brow, nose, lips) like lines projected onto a real face.
      const bend = relief * 0.25;
      b.push("head", x, y + bend + (r() - 0.5) * 0.003, z, 0.7 + 0.3 * r(), faceWarmth(x, y, facing), nx, nz);
    }
  }
}

/** Highest point of the neck/shoulder outline above x (the neck top under the head). */
function shoulderTop(x: number): number {
  const ax = Math.abs(x);
  if (ax <= bodyWidth(0.15)) return 0.15;
  let lo = BOTTOM_Y;
  let hi = 0.15;
  for (let i = 0; i < 30; i++) {
    const mid = (lo + hi) / 2;
    if (bodyWidth(mid) >= ax) lo = mid;
    else hi = mid;
  }
  return lo;
}

/**
 * Neck, shoulders and chest as one family of contour lines that follow the outline:
 * level under the jaw, sloping with the trapezius over the shoulders, and dipping a
 * little towards the sternum lower down.
 */
function addBodyContours(b: Builder, spacing: number, step: number): void {
  const r = b.random;
  const width = bodyWidth(BOTTOM_Y);
  for (let depth = spacing * 0.5; depth < 0.15 - BOTTOM_Y; depth += spacing) {
    const dip = 0.2 * smoothstep(0.35, 1.6, depth);
    for (let x0 = -width; x0 <= width; x0 += step) {
      const x = x0 + (r() - 0.5) * step * 0.5;
      const y = shoulderTop(x) - depth - dip * Math.exp(-((x / 0.6) ** 2)) + (r() - 0.5) * 0.003;
      const w = bodyWidth(y);
      if (y < BOTTOM_Y || Math.abs(x) > w - 0.01) continue;
      if (Math.abs(x) < headWidth(y) + 0.012) continue; // hidden behind the jaw
      const u = x / w;
      const sternum = Math.exp(-(((x / 0.35) ** 2) + ((y - CHEST.y) / 0.5) ** 2));
      b.push("body", x, y, bodyFront(x, y), 0.65 + 0.25 * r() + 0.25 * sternum, 0, u, Math.sqrt(Math.max(0, 1 - u * u)));
    }
  }
}

function addOutline(b: Builder, step: number): void {
  const r = b.random;
  for (let y = TOP_Y; y > BOTTOM_Y; y -= step) {
    const head = headWidth(y);
    const body = bodyWidth(y);
    const w = Math.max(head, body);
    if (w < 0.01) continue;
    for (const side of [-1, 1]) {
      const jitter = (r() - 0.5) * 0.006;
      b.push("outline", side * (w + jitter), y, 0.02, 0.75 + 0.25 * r(), 0, side, 0);
    }
  }
  // The crown: the head outline is nearly horizontal at the top, so sample it by angle too.
  for (let i = 0; i < 160; i++) {
    const x = -0.36 + 0.72 * (i / 159);
    let y = TOP_Y;
    while (headWidth(y) < Math.abs(x) && y > HEAD_CENTER.y) y -= 0.002;
    b.push("outline", x, y, 0.02, 0.8 + 0.2 * r(), 0, x / 0.5, 0);
  }
}

function addHalo(b: Builder, count: number): void {
  const r = b.random;
  for (let i = 0; i < count; i++) {
    if (i < count * 0.82) {
      // Around the head, densest over the crown like hair made of light.
      const a = Math.PI / 2 + gaussian(r) * (r() < 0.7 ? 0.7 : 1.5);
      const out = 1.0 + Math.abs(gaussian(r)) * 0.05 + (r() < 0.3 ? r() * 0.22 : 0);
      const x = HEAD_RX * Math.cos(a) * out;
      const y = HEAD_CENTER.y + HEAD_RY * Math.sin(a) * out;
      const dx = Math.cos(a) * 0.6;
      const dy = Math.sin(a) + 0.35;
      const len = Math.hypot(dx, dy) || 1;
      b.push("halo", x, y, (r() - 0.35) * 0.3, 0.35 + 0.65 * r(), 0, dx / len, dy / len);
    } else {
      // A few sparks rising off the shoulders.
      const x = (0.35 + r() * 0.9) * (r() < 0.5 ? -1 : 1);
      let y = -0.4;
      while (Math.abs(x) > bodyWidth(y) && y > BOTTOM_Y) y -= 0.02;
      b.push("halo", x, y + r() * 0.06, 0.05, 0.2 + 0.4 * r(), 0, x > 0 ? 0.3 : -0.3, 1);
    }
  }
}

function addVeins(b: Builder, step: number): void {
  const r = b.random;
  const paths: [number, number, number, number][] = [
    // start x, start y, end x, end y
    [-0.03, -1.4, -0.08, -0.02],
    [0.02, -1.4, 0.07, -0.04],
    [0, -1.42, -0.01, 0.0],
    [-0.04, -1.38, -0.5, -0.6],
    [0.04, -1.38, 0.52, -0.62],
    [-0.02, -1.0, -0.16, -0.2],
    [0.02, -1.05, 0.17, -0.18],
  ];
  for (const [x0, y0, x1, y1] of paths) {
    const length = Math.hypot(x1 - x0, y1 - y0);
    const n = Math.max(20, Math.round(length / step));
    let wander = 0;
    for (let i = 0; i <= n; i++) {
      const s = i / n;
      wander += (r() - 0.5) * 0.012;
      wander *= 0.96;
      const x = x0 + (x1 - x0) * s + wander + Math.sin(s * 9 + x0 * 40) * 0.012;
      const y = y0 + (y1 - y0) * s;
      b.push("vein", x, y, bodyFront(x, y) + 0.012, 0.6 + 0.4 * r(), 1, s, 0);
    }
  }
}

function addCore(b: Builder, count: number): void {
  const r = b.random;
  for (let i = 0; i < count; i++) {
    const x = gaussian(r) * 0.11;
    const y = 0.54 + gaussian(r) * 0.13; // between the eyes and the lips, leaving the mouth readable
    const w = headWidth(y);
    if (Math.abs(x) > w * 0.8) continue;
    const u = x / Math.max(w, 1e-3);
    const z = headDepth(y) * Math.sqrt(Math.max(0, 1 - u * u)) + faceRelief(x, y) + 0.02;
    const centre = Math.exp(-((x / 0.11) ** 2 + ((y - 0.54) / 0.13) ** 2));
    b.push("core", x, y, z, 0.4 + 0.6 * r(), centre);
  }
}

function addEmblem(b: Builder): void {
  // A small cluster of bright sparks where the veins meet, low on the sternum.
  const r = b.random;
  const z = bodyFront(CHEST.x, CHEST.y) + 0.02;
  for (let i = 0; i < 160; i++) {
    const a = r() * Math.PI * 2;
    const d = Math.abs(gaussian(r)) * 0.045;
    b.push("emblem", CHEST.x + Math.cos(a) * d, CHEST.y + 0.03 + Math.sin(a) * d * 1.3, z, 0.6 + 0.4 * r(), d < 0.02 ? 0.4 : 0, Math.cos(a), Math.sin(a));
  }
}

/** Depth of the front of the face at (x, y): the head surface plus its relief. */
export function faceZ(x: number, y: number): number {
  const w = headWidth(y);
  if (w <= 0) return 0;
  const u = clamp(x / w, -1, 1);
  const facing = Math.sqrt(Math.max(0, 1 - u * u));
  return headDepth(y) * facing + faceRelief(x, y) * facing;
}

/** Eye centres and size, shared with the shader's gaze offsets (face units). */
export const EYE = { x: 0.17, y: 0.675, rx: 0.082, ry: 0.046, iris: 0.034, pupil: 0.016 } as const;
export const MOUTH = { y: 0.33, halfWidth: 0.15 } as const;

/** Almond eye outline: fuller upper lid, flatter lower lid. */
export function eyeOutline(u: number, upper: boolean): number {
  const arc = Math.sqrt(Math.max(0, 1 - u * u));
  return upper ? arc : -0.62 * arc;
}

/**
 * Explicit facial features drawn over the contour rings: eyes with iris and pupil, upper
 * lids, brows and lips. Each point carries local coordinates so the shader can move the
 * iris with the gaze, close the lids, raise the brows and open the jaw with the voice.
 */
function addFeatures(b: Builder, density: number): void {
  const r = b.random;
  const lift = 0.018; // features sit just in front of the surface
  for (const side of [-1, 1]) {
    const cx = side * EYE.x;
    // Eye outline (upper and lower), brightness 0 → outline, warm channel tags the part.
    const n = Math.round(48 * density);
    for (let i = 0; i < n; i++) {
      const u = -1 + (2 * (i + r() * 0.5)) / n;
      for (const upper of [true, false]) {
        const v = eyeOutline(u, upper);
        const x = cx + u * EYE.rx;
        const y = EYE.y + v * EYE.ry;
        b.push("eye", x, y, faceZ(x, y) + lift, 0.75 + 0.25 * r(), 0, u, v);
      }
    }
    // Iris ring + fill, pupil fill. warm = 0.5 iris, 1 pupil.
    const irisRing = Math.round(40 * density);
    for (let i = 0; i < irisRing; i++) {
      const a = ((i + r() * 0.5) / irisRing) * Math.PI * 2;
      const u = (Math.cos(a) * EYE.iris) / EYE.rx;
      const v = (Math.sin(a) * EYE.iris) / EYE.ry;
      const x = cx + u * EYE.rx;
      const y = EYE.y + v * EYE.ry;
      b.push("eye", x, y, faceZ(x, y) + lift, 0.85 + 0.15 * r(), 0.5, u, v);
    }
    const irisFill = Math.round(90 * density);
    for (let i = 0; i < irisFill; i++) {
      const a = r() * Math.PI * 2;
      const rad = EYE.pupil + (EYE.iris - EYE.pupil) * Math.sqrt(r());
      const u = (Math.cos(a) * rad) / EYE.rx;
      const v = (Math.sin(a) * rad) / EYE.ry;
      const x = cx + u * EYE.rx;
      const y = EYE.y + v * EYE.ry;
      b.push("eye", x, y, faceZ(x, y) + lift, 0.35 + 0.45 * r(), 0.5, u, v);
    }
    const pupil = Math.round(50 * density);
    for (let i = 0; i < pupil; i++) {
      const a = r() * Math.PI * 2;
      const rad = EYE.pupil * Math.sqrt(r());
      const u = (Math.cos(a) * rad) / EYE.rx;
      const v = (Math.sin(a) * rad) / EYE.ry;
      const x = cx + u * EYE.rx;
      const y = EYE.y + v * EYE.ry;
      b.push("eye", x, y, faceZ(x, y) + lift, 0.9, 1, u, v);
    }
    // Upper lid: a second, slightly higher arc that comes down over the eye when blinking.
    const lid = Math.round(44 * density);
    for (let i = 0; i < lid; i++) {
      const u = -1.05 + (2.1 * (i + r() * 0.5)) / lid;
      const v = eyeOutline(clamp(u, -1, 1), true) * 1.12 + 0.08;
      const x = cx + u * EYE.rx;
      const y = EYE.y + v * EYE.ry;
      b.push("lid", x, y, faceZ(x, y) + lift * 1.2, 0.7 + 0.3 * r(), 0, u, v);
    }
    // Brow: an arch from the inner corner outwards, thicker in the middle.
    const brow = Math.round(60 * density);
    for (let i = 0; i < brow; i++) {
      const u = -1 + (2 * (i + r() * 0.5)) / brow; // -1 inner … 1 outer
      const x = side * (0.045 + 0.125 * (u + 1)); // |x| 0.045 (inner) … 0.295 (outer)
      const arch = 0.76 + 0.045 * Math.sin(((u + 1) / 2) * Math.PI) - 0.01 * u;
      const y = arch + (r() - 0.5) * 0.008;
      b.push("brow", x, y, faceZ(x, y) + lift, 0.6 + 0.4 * r(), 0, u, 0);
    }
  }
  // Lips: upper and lower lines; the lower line and the jaw move with the voice.
  const lips = Math.round(80 * density);
  for (let i = 0; i < lips; i++) {
    const u = -1 + (2 * (i + r() * 0.5)) / lips;
    const x = u * MOUTH.halfWidth;
    const bow = 0.012 * Math.cos(u * Math.PI * 1.5) * (1 - u * u); // cupid's bow hint
    const yUpper = MOUTH.y + 0.006 + bow * 0.5;
    const yLower = MOUTH.y - 0.012 - 0.01 * (1 - u * u);
    b.push("mouth", x, yUpper, faceZ(x, yUpper) + lift, 0.65 + 0.35 * r(), 0, u, 0);
    b.push("mouth", x, yLower, faceZ(x, yLower) + lift, 0.65 + 0.35 * r(), 0, u, 1);
  }
}

function addEars(b: Builder, high: boolean): void {
  const steps = high ? 40 : 26;
  for (const side of [-1, 1]) {
    for (const inner of [false, true]) {
      for (let i = 0; i <= steps; i++) {
        const t = i / steps;
        const y = (inner ? 0.60 : 0.66) - t * (inner ? 0.17 : 0.29);
        const curve = Math.sin(Math.PI * t) * (1.16 - 0.32 * t);
        const edge = headWidth(y) - 0.012 + curve * (inner ? 0.028 : 0.068);
        b.push("outline", side * edge, y, 0.02 + curve * 0.013, inner ? 0.35 : 0.77, 0);
      }
    }
  }
}

function addInstruments(b: Builder, high: boolean): void {
  for (let ring = 0; ring < 2; ring++) {
    const samples = high ? 280 : 185;
    const radius = 0.85 + ring * 0.135;
    for (let i = 0; i < samples; i++) {
      const turn = i / samples;
      const section = (turn * (ring ? 12 : 6)) % 1;
      if (section > (ring ? 0.37 : 0.77)) continue;
      const angle = turn * 2 * Math.PI;
      b.push("orbit", Math.cos(angle) * radius, 0.64 + Math.sin(angle) * radius * 0.87,
        -0.62, ring ? 0.32 : 0.39, ring, turn);
    }
  }
  const chestZ = bodyFront(CHEST.x, CHEST.y) + 0.03;
  for (let ring = 0; ring < 2; ring++) {
    const samples = high ? 128 : 85;
    for (let i = 0; i < samples; i++) {
      const angle = i / samples * Math.PI * 2;
      b.push("pulse", CHEST.x, CHEST.y + 0.03, chestZ, 0.65, ring,
        Math.cos(angle), Math.sin(angle));
    }
  }
}

function addTerrain(b: Builder, step: number, fill: number, seed: number): void {
  const r = b.random;
  // Ridge lines at increasing distance: bright crests with dust below them. Layer -1 is a
  // near range beside the shoulders, the brightest, as in a landscape lit from the figure.
  for (let layer = -1; layer < 5; layer++) {
    const near = layer < 0;
    const z = near ? -1.7 : -2.6 - layer * 1.5;
    const base = near ? -1.45 : -1.2 + layer * 0.14;
    const amp = near ? 0.75 : 1.0 + layer * 0.3;
    const dx = step * (near ? 0.9 : 1 + layer * 0.45);
    const reach = near ? 3.6 : 4 + layer * 1.6;
    for (let x = -reach; x <= reach; x += dx) {
      const px = x + (r() - 0.5) * dx;
      if (near && Math.abs(px) < 1.55) continue; // only beside the shoulders
      const sides = 0.2 + 0.8 * smoothstep(0.7, 2.6 + Math.max(0, layer) * 0.6, Math.abs(px)); // low behind the figure
      const ridge = ridges(px * 0.42 + layer * 3.1, layer * 7.3, seed);
      const crestY = base + amp * smoothstep(0.12, 0.62, ridge) * sides * 1.15;
      const lava = r() < 0.12 * sides ? 1 : 0;
      b.push("terrain", px, crestY, z, 0.55 + 0.45 * sides, lava);
      for (let k = 0; k < (near ? Math.min(fill, 1) : fill); k++) {
        const drop = Math.abs(gaussian(r)) * 0.35 * (0.4 + sides);
        const glint = r() < 0.02 ? 1 : 0; // occasional warm spark on the slopes
        b.push("terrain", px + (r() - 0.5) * dx * 3, crestY - drop, z + (r() - 0.5) * 0.4, Math.max(0.08, 0.5 - drop) * sides, glint);
      }
    }
  }
}

function addMountainRange(b: Builder, step: number, fill: number, seed: number): Float32Array {
  const r = b.random;
  const faces: number[] = [];
  // Layered mountain faces. Reuse the ridged noise for both the crest and the
  // contours below it so that the gold seams follow the rock instead of floating.
  for (let layer = 2; layer >= 0; layer--) {
    const z = -1.4 - layer * 1.02;
    const reach = 6.4 + layer * 1.3;
    // Desktop density keeps the whole voice-stage figure under the 50,000-point budget
    // (tests/e2e/specs/avatar-performance.spec.ts); the rock faces carry the detail.
    const dx = step * (fill === 3 ? 1.9 : 2.2) * (1 + layer * 0.23);
    const bands = fill === 3 ? 6 : 4;
    const crest = (x: number) => {
      const side = smoothstep(0.48, 1.82, Math.abs(x));
      const peak = (center: number, width: number) =>
        Math.max(0, 1 - Math.abs((x - center) / width));
      const left = peak(-2.06 - layer * 0.64, 1.16);
      const right = peak(2.18 + layer * 0.72, 1.33);
      const foothills = Math.max(peak(-3.47 - layer, 0.97), peak(3.63 + layer, 1.23));
      const profile = 0.84 * Math.max(left, right) + 0.35 * foothills;
      const detail = ridges(x * 1.18 + layer * 7, layer + 1.3, seed);
      return -1.43 + layer * 0.28 + side * (0.45 + profile + detail * 0.49);
    };

    // Triangulate the slopes behind their luminous points. Break up the surface
    // along the gullies so a range has separate lit and shadowed rock faces.
    const surface = (x: number, depth: number): [number, number, number] => {
      const shift = depth * 0.36 * Math.sign(x);
      const grain = ridges(x * 1.53, depth * 4.2 + layer * 2.8, seed + 9);
      const folds = (ridges(x * 4.5 - depth * 2.4, layer + 5, seed) - 0.5) * depth * 0.24;
      return [x, crest(x + shift) - depth * (1.0 + 0.39 * grain) + folds,
        z + depth * 0.34 - 0.045];
    };
    const meshBands = 17;
    const meshStep = 0.105 + layer * 0.02;
    for (let band = 0; band < meshBands; band++) {
      const upper = band / meshBands;
      const lower = (band + 1) / meshBands;
      for (let x = -reach; x < reach; x += meshStep) {
        const a = surface(x, upper);
        const b = surface(x + meshStep, upper);
        const c = surface(x, lower);
        const d = surface(x + meshStep, lower);
        const light = (slope: number, offset: number) =>
          (1 - layer * 0.16) * (0.32 + 0.60 * smoothstep(-0.095, 0.095, slope)
            + offset * 0.20);
        const l1 = light(b[1] - a[1], hash(x, band, seed));
        const l2 = light(d[1] - c[1], hash(x + 5, band, seed));
        faces.push(...a, l1, upper, ...b, l1, upper, ...c, l1, lower,
          ...b, l2, upper, ...d, l2, lower, ...c, l2, lower);
      }
    }

    for (let band = 0; band <= bands; band++) {
      const depth = band / bands;
      for (let x = -reach; x <= reach; x += dx) {
        const shift = depth * 0.36 * Math.sign(x);
        const crestX = x + shift;
        const grain = ridges(x * 1.53, depth * 4.2 + layer * 2.8, seed + 9);
        const y = crest(crestX) - depth * (1.0 + 0.39 * grain);
        const seam = band === Math.round(bands * (layer % 2 ? 0.39 : 0.57));
        const gold = seam ? 0.58 + grain * 0.42 : 0;
        const brightness = band === 0 ? 0.94 - layer * 0.07
          : seam ? 0.72 - layer * 0.07 : (0.13 + grain * 0.46) * (1 - depth * 0.55);
        b.push("terrain", x, y, z + depth * 0.34, brightness, gold);
        if ((band === 0 || seam) && r() < (fill === 3 ? 0.6 : 0.35)) {
          b.push(
            "terrain", x + (r() - 0.5) * dx * 2, y - r() * 0.065,
            z - 0.018, 0.17 + r() * 0.29, gold * r(),
          );
        }
      }
    }
  }
  return new Float32Array(faces);
}

/** Filled figure outline (triangles), slightly inside the bright edge. */
function silhouette(step: number): Float32Array {
  const out: number[] = [];
  let prev: [number, number] | null = null;
  for (let y = TOP_Y; y >= BOTTOM_Y - step; y -= step) {
    const w = figureWidth(Math.max(y, BOTTOM_Y)) * 0.985;
    if (prev) {
      const [py, pw] = prev;
      out.push(-pw, py, pw, py, -w, y, pw, py, w, y, -w, y);
    }
    prev = [y, w];
  }
  return new Float32Array(out);
}

export function buildFigure(options: FigureOptions): Figure {
  const high = options.quality === "high";
  const seed = options.seed ?? 2026;
  const b = new Builder(createRandom(seed));
  addHead(b, high ? 0.026 : 0.034, high ? 175 : 112);
  addBodyContours(b, high ? 0.034 : 0.05, high ? 0.011 : 0.02);
  addOutline(b, high ? 0.006 : 0.011);
  addHalo(b, high ? 5600 : 1200);
  addVeins(b, high ? 0.006 : 0.01);
  addCore(b, high ? 900 : 420);
  addEmblem(b);
  if (options.style !== "holographic") addFeatures(b, high ? 1 : 0.6);
  let mountainFaces: Float32Array = new Float32Array();
  if (options.terrain) {
    if (options.mountainScene) {
      if (options.style === "holographic") {
        addEars(b, high);
        addInstruments(b, high);
      }
      mountainFaces = addMountainRange(b, high ? 0.016 : 0.028, high ? 3 : 2, seed);
    } else {
      addTerrain(b, high ? 0.016 : 0.028, high ? 3 : 2, seed);
    }
  }
  const count = Object.values(b.counts).reduce((sum, n) => sum + n, 0);
  const positions = new Float32Array(b.positions);
  const data = new Float32Array(b.data);
  return {
    count,
    positions,
    data,
    extra: new Float32Array(b.extra),
    counts: b.counts,
    silhouette: silhouette(0.02),
    mountainFaces,
    lines: contourLines(positions, data, count),
  };
}
