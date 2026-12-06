import { afterEach, expect, it, vi } from "vitest";
import { HybridSpeech } from "./hybrid-speech";

const flush = () => new Promise((resolve) => setTimeout(resolve, 0));
afterEach(() => vi.useRealTimers());

function make() {
  const options = { synthesize: vi.fn(async (text: string, signal: AbortSignal) => { if (signal.aborted) throw new Error("cancelled"); return text; }), play: vi.fn(), error: vi.fn(), idle: vi.fn() };
  return { speech: new HybridSpeech(options), ...options };
}

it("synthesizes a completed phrase before Gemini finishes the full turn", async () => {
  const test = make();
  test.speech.append("Assalomu alaykum, Umidjon. ");
  await flush();
  expect(test.synthesize).toHaveBeenCalledWith("Assalomu alaykum, Umidjon.", expect.any(AbortSignal));
  test.speech.append("Hozir sizni tinglayapman");
  test.speech.finish();
  await flush();
  expect(test.play.mock.calls.map(([text]) => text)).toEqual(["Assalomu alaykum, Umidjon.", "Hozir sizni tinglayapman"]);
});

it("does not split a decimal, repeats no text, and limits chunks without spaces", async () => {
  const test = make();
  test.speech.append("Harorat hozir 12.5 daraja. ");
  test.speech.finish(); test.speech.finish();
  await flush();
  expect(test.synthesize.mock.calls.map(([text]) => text)).toEqual(["Harorat hozir 12.5 daraja."]);
  test.speech.begin(); test.speech.append("a".repeat(500)); test.speech.finish();
  await flush();
  expect(test.synthesize.mock.calls.slice(1).map(([text]) => text.length)).toEqual([240, 240, 20]);
});

it("cancels an in-flight request and discards late audio on interruption", async () => {
  const test = make();
  let resolve!: (text: string) => void;
  test.synthesize.mockImplementationOnce(() => new Promise<string>((done) => { resolve = done; }));
  test.speech.append("This sentence will be interrupted.");
  await flush();
  const signal = test.synthesize.mock.calls[0][1];
  test.speech.cancel(); resolve("stale audio");
  await flush();
  expect(signal.aborted).toBe(true);
  expect(test.play).not.toHaveBeenCalled();
  test.speech.append("This is the next answer."); test.speech.finish();
  await flush();
  expect(test.play).toHaveBeenCalledWith("This is the next answer.");
});

it("reports TTS errors without substituting another provider", async () => {
  const test = make();
  test.synthesize.mockRejectedValueOnce(new Error("voice unavailable"));
  test.speech.append("This speech request must fail.");
  await flush();
  expect(test.error).toHaveBeenCalledOnce();
  expect(test.play).not.toHaveBeenCalled();
});

it("applies the text budget per answer, not cumulatively across a call", async () => {
  const test = make();
  for (let i = 0; i < 30; i++) {
    test.speech.begin(); test.speech.append("This is a new answer with enough words. ".repeat(4)); test.speech.finish();
    await flush();
  }
  expect(test.error).not.toHaveBeenCalled();
});
