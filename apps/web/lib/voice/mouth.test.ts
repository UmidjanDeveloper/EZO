import { describe, expect, it } from "vitest";
import { createMouthTracker, shapeFromVoice, voiceFromBytes, voiceFromSamples } from "./mouth";

const RATE = 24000;

/** A sung vowel: a 140 Hz voice whose harmonics are shaped by two formant resonances. */
function vowel(f1: number, f2: number): Float32Array {
  const out = new Float32Array(1024);
  const resonance = (f: number, centre: number, width: number) => 1 / (1 + ((f - centre) / width) ** 2);
  for (let k = 1; 140 * k < 5000; k++) {
    const f = 140 * k, gain = (resonance(f, f1, 90) + 0.7 * resonance(f, f2, 120)) / k;
    for (let i = 0; i < out.length; i++) out[i] += gain * Math.sin((2 * Math.PI * f * i) / RATE + k);
  }
  return out;
}

/** Hiss: many high tones (3.5–8 kHz), like "s". */
function hiss(): Float32Array {
  const out = new Float32Array(1024);
  for (let f = 3600; f < 8000; f += 97) for (let i = 0; i < out.length; i++) out[i] += 0.05 * Math.sin((2 * Math.PI * f * i) / RATE + f);
  return out;
}

const shapeOf = (samples: Float32Array) => shapeFromVoice(voiceFromSamples(samples, RATE), 1);

describe("mouth shapes from the voice", () => {
  it("opens the jaw for 'a'", () => {
    const a = shapeOf(vowel(850, 1250));
    expect(a.open).toBeGreaterThan(0.6);
    expect(a.round).toBeLessThan(0.3);
  });

  it("rounds the lips for 'u' and 'o'", () => {
    const u = shapeOf(vowel(320, 800)), o = shapeOf(vowel(500, 900));
    expect(u.round).toBeGreaterThan(0.6);
    expect(u.open).toBeLessThan(0.4);
    expect(o.round).toBeGreaterThan(0.5);
    expect(o.open).toBeGreaterThan(u.open);
  });

  it("spreads the lips for 'i'", () => {
    const i = shapeOf(vowel(300, 2400));
    expect(i.wide).toBeGreaterThan(0.6);
    expect(i.round).toBeLessThan(0.2);
  });

  it("shows the teeth for 's'", () => {
    expect(shapeOf(hiss()).fricative).toBeGreaterThan(0.6);
  });

  it("closes the lips when the voice drops (m, b, p) and in silence", () => {
    expect(shapeFromVoice(voiceFromSamples(vowel(850, 1250), RATE), 0.05).closed).toBe(1);
    expect(shapeOf(new Float32Array(512)).closed).toBe(1);
  });

  it("reads an analyser's byte spectrum the same way (ElevenLabs: 100–8000 Hz)", () => {
    const bytes = new Uint8Array(1024);
    const binOf = (hz: number) => Math.round(((hz - 100) / 7900) * 1024);
    // "a": a strong first formant near 800 Hz and a second one near 1250 Hz.
    for (let b = binOf(700); b < binOf(900); b++) bytes[b] = 230;
    for (let b = binOf(1150); b < binOf(1350); b++) bytes[b] = 215;
    const a = shapeFromVoice(voiceFromBytes(bytes, 100, 8000), 1);
    expect(a.open).toBeGreaterThan(0.6);
    expect(a.round).toBeLessThan(0.3);
  });

  it("eases between sounds instead of snapping", () => {
    const tracker = createMouthTracker();
    const a = voiceFromSamples(vowel(850, 1250), RATE);
    const first = tracker.update(a, 1000);
    let later = first;
    for (let t = 1016; t < 1400; t += 16) later = tracker.update(a, t);
    expect(first.open).toBeLessThan(later.open);
    expect(later.open).toBeGreaterThan(0.6);
  });
});
