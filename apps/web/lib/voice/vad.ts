/**
 * A tiny voice-activity detector: decides when the user started speaking and
 * when they stopped (a pause after speech). Pure, so it is unit-tested.
 */

export interface VadConfig {
  /** RMS level (0..1) that counts as speech. */
  threshold: number;
  /** Silence after speech that ends the utterance. */
  endSilenceMs: number;
  /** Give up if nothing is said for this long. */
  noSpeechMs: number;
  /** Hard limit for one utterance. */
  maxMs: number;
}

export const DEFAULT_VAD: VadConfig = { threshold: 0.02, endSilenceMs: 1200, noSpeechMs: 8000, maxMs: 45_000 };

export interface VadState {
  startedAt: number;
  speechAt: number | null;
  lastLoudAt: number | null;
}

export type VadAction = "continue" | "end" | "no-speech";

export function vadStart(now: number): VadState {
  return { startedAt: now, speechAt: null, lastLoudAt: null };
}

export function vadStep(state: VadState, rms: number, now: number, config: VadConfig = DEFAULT_VAD): [VadState, VadAction] {
  const loud = rms >= config.threshold;
  const next: VadState = loud
    ? { ...state, speechAt: state.speechAt ?? now, lastLoudAt: now }
    : state;
  if (now - next.startedAt >= config.maxMs) return [next, next.speechAt === null ? "no-speech" : "end"];
  if (next.speechAt === null) return [next, now - next.startedAt >= config.noSpeechMs ? "no-speech" : "continue"];
  if (!loud && next.lastLoudAt !== null && now - next.lastLoudAt >= config.endSilenceMs) return [next, "end"];
  return [next, "continue"];
}

export function rmsOf(samples: Float32Array): number {
  let sum = 0;
  for (const sample of samples) sum += sample * sample;
  return samples.length ? Math.sqrt(sum / samples.length) : 0;
}

/** Measured speaking time of an utterance (first speech to last loud moment), in seconds. */
export function speakingSeconds(state: VadState): number | null {
  if (state.speechAt === null || state.lastLoudAt === null) return null;
  return Math.round((state.lastLoudAt - state.speechAt) / 100) / 10;
}

/** Consume only new PCM from the analyser, even when rendering delays a poll.
 * Keep the wall-clock timeout active if a device suspends its audio clock. */
export function vadWindow(
  state: VadState,
  pcm: Float32Array,
  rate: number,
  frames: number,
  previous: number,
  now: number,
  config: VadConfig = DEFAULT_VAD,
): [VadState, VadAction] {
  const count = Math.min(pcm.length, Math.max(0, Math.round(frames)));
  if (!count) return vadStep(state, 0, now, config);
  const size = Math.max(1, Math.round(rate * 0.02));
  const start = Math.max(previous, now - count * 1000 / rate);
  let result: [VadState, VadAction] = [state, "continue"];
  for (let offset = 0; offset < count; offset += size) {
    const end = Math.min(count, offset + size);
    const rms = rmsOf(pcm.subarray(pcm.length - count + offset, pcm.length - count + end));
    const time = start + (now - start) * (offset + end) / (2 * count);
    result = vadStep(result[0], rms, time, config);
    if (result[1] !== "continue") break;
  }
  return result;
}
