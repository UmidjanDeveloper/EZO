/**
 * Mouth shapes from Optimus's own voice, so the humanoid's lips follow the sounds it says
 * (any language, Uzbek included) instead of only opening and closing with the loudness.
 *
 * Each moment of the voice's spectrum gives its first two formants (the resonances that tell vowels
 * apart): a high first formant opens the jaw ("a"), a low second formant rounds the lips ("o",
 * "u", "o'"), a high second formant spreads them ("i", "e"); hiss above 3.5 kHz shows the teeth
 * ("s", "sh", "ch", "z", "f"), and a dip in the level closes the lips ("m", "b", "p", pauses).
 */
export interface MouthShape {
  /** Jaw opening for open vowels. */
  open: number;
  /** Rounded, pushed-forward lips. */
  round: number;
  /** Lips spread sideways. */
  wide: number;
  /** Teeth close together, lips apart. */
  fricative: number;
  /** Lips pressed together. */
  closed: number;
}

/**
 * What one moment of voice sounds like: its first two formants (the resonances that tell vowels
 * apart), how much of it is hiss, and how loud it is (any unit; only ratios matter).
 */
export interface VoiceFeatures {
  f1: number;
  f2: number;
  hiss: number;
  energy: number;
}

export const SILENT_MOUTH: MouthShape = { open: 0, round: 0, wide: 0, fricative: 0, closed: 1 };

function smoothstep(a: number, b: number, x: number): number {
  const t = Math.min(1, Math.max(0, (x - a) / (b - a)));
  return t * t * (3 - 2 * t);
}

/**
 * Features from a power spectrum given bin by bin. Speech loses about 6 dB per octave, so each
 * bin is weighed by its frequency (pre-emphasis) before the formants are looked for.
 */
function features(count: number, hzAt: (i: number) => number, powerAt: (i: number) => number): VoiceFeatures {
  let energy = 0, voiced = 0, hissy = 0, f1Sum = 0, f1Weight = 0;
  for (let i = 0; i < count; i++) {
    const hz = hzAt(i), power = powerAt(i);
    if (hz < 150 || hz >= 8000 || !(power > 0)) continue;
    energy += power;
    const emphasised = power * (hz / 500);
    if (hz < 3200) voiced += emphasised;
    else if (hz >= 3500) hissy += emphasised;
    if (hz >= 200 && hz < 1000) {
      const w = emphasised * emphasised;
      f1Sum += w * hz; f1Weight += w;
    }
  }
  const f1 = f1Weight ? f1Sum / f1Weight : 0;
  // The second formant: the lowest clear peak of the spectral envelope above the first (a higher
  // third formant can be as strong, but it is not the one that tells "o" from "e").
  const from = Math.max(750, f1 + 250), to = 2800;
  const envelope: { hz: number; level: number }[] = [];
  for (let i = 0; i < count; i++) {
    const hz = hzAt(i);
    if (hz < from - 150 || hz >= to + 150) continue;
    let sum = 0, n = 0;
    for (let j = i; j >= 0 && hz - hzAt(j) <= 140; j--) { sum += (powerAt(j) || 0) * (hzAt(j) / 500); n++; }
    for (let j = i + 1; j < count && hzAt(j) - hz <= 140; j++) { sum += (powerAt(j) || 0) * (hzAt(j) / 500); n++; }
    envelope.push({ hz, level: n ? sum / n : 0 });
  }
  let strongest = 0;
  for (const point of envelope) if (point.hz >= from && point.hz < to) strongest = Math.max(strongest, point.level);
  let f2 = 0;
  for (let k = 1; k < envelope.length - 1 && strongest > 0; k++) {
    const { hz, level } = envelope[k];
    if (hz < from || hz >= to || level < strongest * 0.3) continue;
    if (level >= envelope[k - 1].level && level >= envelope[k + 1].level) { f2 = hz; break; }
  }
  return { f1, f2, hiss: voiced + hissy ? hissy / (voiced + hissy) : 0, energy };
}

/** In-place radix-2 FFT (re/im of length 2^k). */
function fft(re: Float32Array, im: Float32Array): void {
  const n = re.length;
  for (let i = 1, j = 0; i < n; i++) {
    let bit = n >> 1;
    for (; j & bit; bit >>= 1) j ^= bit;
    j ^= bit;
    if (i < j) {
      [re[i], re[j]] = [re[j], re[i]];
      [im[i], im[j]] = [im[j], im[i]];
    }
  }
  for (let size = 2; size <= n; size <<= 1) {
    const step = (-2 * Math.PI) / size;
    for (let start = 0; start < n; start += size) {
      for (let k = 0; k < size / 2; k++) {
        const cos = Math.cos(step * k), sin = Math.sin(step * k);
        const a = start + k, b = a + size / 2;
        const tr = re[b] * cos - im[b] * sin, ti = re[b] * sin + im[b] * cos;
        re[b] = re[a] - tr; im[b] = im[a] - ti;
        re[a] += tr; im[a] += ti;
      }
    }
  }
}

/** Features from raw samples (the newest 512, or fewer rounded down to a power of two). */
export function voiceFromSamples(samples: Float32Array, sampleRate: number): VoiceFeatures {
  let n = 512;
  while (n > samples.length) n >>= 1;
  const re = new Float32Array(n), im = new Float32Array(n);
  const offset = samples.length - n;
  for (let i = 0; i < n; i++) re[i] = samples[offset + i] * (0.5 - 0.5 * Math.cos((2 * Math.PI * i) / (n - 1)));
  fft(re, im);
  return features(n / 2, (k) => (k * sampleRate) / n, (k) => re[k] * re[k] + im[k] * im[k]);
}

/**
 * Features from an analyser's byte spectrum (0..255 over `minDb`..`maxDb`), whose bins span
 * `fromHz`..`toHz` evenly: ElevenLabs hands out 100–8000 Hz this way.
 */
export function voiceFromBytes(bytes: Uint8Array, fromHz: number, toHz: number, minDb = -100, maxDb = -30): VoiceFeatures {
  const width = (toHz - fromHz) / bytes.length;
  return features(bytes.length, (i) => fromHz + (i + 0.5) * width,
    (i) => (bytes[i] ? 10 ** ((minDb + (bytes[i] / 255) * (maxDb - minDb)) / 10) : 0));
}

/** The shape one moment of voice asks for (`level` is how loud it is against recent speech, 0..1). */
export function shapeFromVoice(voice: VoiceFeatures, level: number): MouthShape {
  if (voice.energy <= 0 || level <= 0.02) return { ...SILENT_MOUTH };
  const fricative = smoothstep(0.35, 0.65, voice.hiss);
  // A high first formant opens the jaw ("a"); a low second formant rounds the lips ("o", "u");
  // a high second formant spreads them ("i", "e").
  const open = smoothstep(400, 720, voice.f1) * (1 - fricative * 0.7);
  const round = (1 - smoothstep(1050, 1450, voice.f2)) * (1 - smoothstep(620, 800, voice.f1)) * (1 - fricative);
  const wide = smoothstep(1550, 2050, voice.f2) * (1 - fricative * 0.5);
  // Nasals and plosives ("m", "b", "p") are much quieter than vowels: the lips close.
  const closed = 1 - smoothstep(0.1, 0.35, level);
  return { open, round, wide, fricative, closed };
}

/**
 * Follows the voice over time: loudness is measured against the recent peak (so quiet and loud
 * voices both move the lips fully), and each shape eases in fast and out a little slower, the
 * way lips move between sounds.
 */
export function createMouthTracker() {
  let peak = 1e-9, last = 0;
  const shape: MouthShape = { ...SILENT_MOUTH };
  return {
    update(voice: VoiceFeatures, now: number): MouthShape {
      const dt = last ? Math.min(0.1, Math.max(0, (now - last) / 1000)) : 1 / 60;
      last = now;
      peak = Math.max(voice.energy, peak * Math.exp(-dt / 1.5));
      const target = shapeFromVoice(voice, Math.sqrt(voice.energy / peak));
      for (const key of Object.keys(shape) as (keyof MouthShape)[]) {
        const rate = target[key] > shape[key] ? 28 : 16;
        shape[key] += (target[key] - shape[key]) * Math.min(1, dt * rate);
      }
      return { ...shape };
    },
    reset() {
      peak = 1e-9; last = 0;
      Object.assign(shape, SILENT_MOUTH);
    },
  };
}
