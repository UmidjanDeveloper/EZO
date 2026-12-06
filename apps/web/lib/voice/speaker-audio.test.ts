import { expect, it } from "vitest";
import { wav16k } from "./speaker-audio";

it("produces bounded mono PCM16 WAV at 16 kHz from browser audio", async () => {
  const samples = new Float32Array(48000).fill(0.5);
  const buffer = await wav16k(samples, 48000).arrayBuffer();
  const wav = new DataView(buffer);
  expect(buffer.byteLength).toBe(44 + 32000);
  expect(wav.getUint16(22, true)).toBe(1);
  expect(wav.getUint32(24, true)).toBe(16000);
  expect(wav.getInt16(44, true)).toBe(16384);
});
