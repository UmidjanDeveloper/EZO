import { expect, it, vi, afterEach } from "vitest";
import { listeningCommand, quickCommand } from "./quick";
import { controlVideo } from "./playback";

const screenshot = "Hamroh, YouTubedagi videoni ozroq o'tkazib o'rtasiga qo'y.";
it.each([
  [screenshot, "fraction", 0.5],
  ["Hamroq, YouTube’dagi videoni o‘rtasiga o‘tkaz", "fraction", 0.5],
  ["Videoni 30 foizga o‘tkaz", "fraction", 0.3],
  ["Videoni 02:35 ga qo‘y", "seek", 155],
  ["Boshidan qo‘y", "seek", 0],
  ["Videoni o‘n besh soniya oldinga o‘tkaz", "move", 15],
  ["Videoni 2 daqiqa orqaga qaytar", "move", -120],
  ["Videoni ozroq o‘tkaz", "move", 10],
  ["Videoni to‘xtat", "pause", 0],
  ["Videoni davom ettir", "resume", 0],
  ["Videoni ovozini o‘chir", "mute", 0],
  ["Videoni ovozini yoq", "unmute", 0],
] as const)("routes %s to the existing player", (input, action, value) => {
  const cmd = { kind: "playback", action, value };
  expect(quickCommand(input)).toEqual(cmd);
  expect(listeningCommand("Hamroh, " + input.replace(/^Hamro[hq], /, ""))).toEqual(cmd);
});
it.each([
  "YouTubedagi videoni o‘rtasiga qo‘yma",
  "Videoni 101 foizga o‘tkaz",
  "Davom et",
  "O‘rtasiga qanday qo‘yaman?",
  "Videoni 1:72 ga qo‘y",
])("ignores %s", (text) => expect(quickCommand(text)).toBeNull());
afterEach(() => vi.unstubAllGlobals());
it("runs the serialized isolated-world handler and confirms position", async () => {
  const v = Object.assign(new EventTarget(), {
    currentTime: 12,
    duration: 224,
    currentSrc: "blob:video",
    seeking: false,
  });
  vi.stubGlobal("location", { origin: "https://www.youtube.com" });
  const ad = vi.fn(() => false);
  vi.stubGlobal("document", { querySelector: () => ({ querySelector: () => v, classList: { contains: ad } }) });
  const control = Function("return (" + controlVideo.toString() + ")")();
  const run = control(quickCommand(screenshot));
  v.dispatchEvent(new Event("seeked"));
  expect(await run).toContain("1:52");
  expect(v.currentTime).toBe(112);
  ad.mockReturnValue(true);
  expect(await control(quickCommand("Boshidan qo‘y"))).toContain("Reklama");
  expect(v.currentTime).toBe(112);
  vi.stubGlobal("location", { origin: "https://example.com" });
  expect(await control(quickCommand("Boshidan qo‘y"))).toContain("ochilmagan");
});
