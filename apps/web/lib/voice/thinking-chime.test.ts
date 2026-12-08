import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { CHIME_DELAY_MS, CHIME_EVERY_MS, startThinkingChime } from "./thinking-chime";

function fakeAudio() {
  const tones: number[] = [];
  const param = () => ({ value: 0, setValueAtTime: vi.fn(), exponentialRampToValueAtTime: vi.fn() });
  const audio = {
    state: "running",
    currentTime: 0,
    destination: {},
    createOscillator: () => {
      const tone = { type: "", frequency: param(), connect: vi.fn(), start: vi.fn(), stop: vi.fn() };
      return new Proxy(tone, {
        get: (target, key) => {
          if (key === "start") return () => tones.push(target.frequency.value);
          return target[key as keyof typeof target];
        },
      });
    },
    createGain: () => ({ gain: param(), connect: vi.fn() }),
  };
  return { audio: audio as unknown as AudioContext, tones };
}

beforeEach(() => vi.useFakeTimers());
afterEach(() => vi.useRealTimers());

it("stays silent for a quick request", () => {
  const { audio, tones } = fakeAudio();
  const stop = startThinkingChime(audio);
  vi.advanceTimersByTime(CHIME_DELAY_MS - 100);
  stop();
  vi.advanceTimersByTime(10_000);
  expect(tones).toEqual([]);
});

it("ting-tings while Optimus works and stops at once when it is done", () => {
  const { audio, tones } = fakeAudio();
  const stop = startThinkingChime(audio);
  vi.advanceTimersByTime(CHIME_DELAY_MS + CHIME_EVERY_MS * 2 + 10);
  expect(tones.length).toBe(6); // three "ting-ting"s, two notes each
  expect(tones.slice(0, 2)).toEqual([1046.5, 1318.5]);
  stop();
  vi.advanceTimersByTime(10_000);
  expect(tones.length).toBe(6);
});

it("respects a muted voice and a missing audio context", () => {
  const { audio, tones } = fakeAudio();
  const stop = startThinkingChime(audio, () => 0);
  vi.advanceTimersByTime(5_000);
  stop();
  expect(tones).toEqual([]);
  expect(() => startThinkingChime(null)()).not.toThrow();
});
