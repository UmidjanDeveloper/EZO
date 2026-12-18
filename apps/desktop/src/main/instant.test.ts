import { it, expect, vi } from "vitest";
import { quickCommand, listeningCommand } from "./quick";
import { endOfSpeech } from "../renderer/endOfSpeech";
import { runQuick } from "./quickRun";
const launch = vi.hoisted(() => vi.fn());
vi.mock("electron", () => ({ shell: { openExternal: launch } }));

it.each([
  "YouTube ni och",
  "Hamroh, YouTube’ni och!",
  "Yutubni och.",
  "You Tube och",
  "Ҳамроҳ, ютубни оч",
  "Hamro, Yutup ni ochib ber",
  "YouTube-ni oching",
])("uses the same fixed home URL for voice and keyboard: %s", async (text) => {
  const cmd = listeningCommand(text);
  expect(cmd).toEqual({ kind: "youtubeHome" });
  expect(quickCommand(text)).toEqual(cmd);
  launch.mockClear();
  await runQuick(cmd!, () => true);
  expect(launch).toHaveBeenCalledExactlyOnceWith("https://www.youtube.com/");
});
it.each([
  "YouTubeni ochma",
  "YouTube ni ochmang",
  "YouTube",
  "telegramda @example yoz: x",
  "YouTube da yangiliklar och",
  "YouTubeni och va o‘chir",
  "youtube.com.evil ni och",
])("does not dispatch ambient speech: %s", (text) => expect(listeningCommand(text)).toBeNull());
it("preserves named searches with a wake word", () =>
  expect(listeningCommand("Hamroh, YouTube’da Samarqand och")).toEqual({ kind: "youtube", query: "Samarqand" }));
it("does not submit microphone noise, and waits for trailing silence", () => {
  const check = endOfSpeech();
  for (let t = 20; t <= 1200; t += 20) expect(check(t === 40 ? 0.8 : 0, t)).toBe(false);
  for (let t = 1220; t <= 2140; t += 20) expect(check(t <= 1640 ? 0.7 : 0, t)).toBe(false);
  expect(check(0, 2160)).toBe(true);
});

import { openWebsite } from "./browserLaunch";
it.each([
  "chromdan githubni och",
  "Chrome’dan GitHub’ni och",
  "Hamroh, xromda git hab ni ochib ber",
  "GitHub saytini Chrome orqali och",
  "Chromedan github.com ni och",
  "Google Chrome orqali Git Hub ni oching",
])("routes %s straight to Chrome", async (text) => {
  const cmd = quickCommand(text);
  expect(cmd).toEqual({ kind: "website", chrome: true, url: "https://github.com/" });
  expect(listeningCommand(text)).toEqual(cmd);
  const chrome = vi.fn(async () => {});
  if (cmd?.kind === "website") await openWebsite(cmd, chrome);
  expect(chrome).toHaveBeenCalledExactlyOnceWith("https://github.com/");
});
it("uses the normal browser only if Chrome could not launch", async () => {
  launch.mockClear();
  const msg = await openWebsite({ kind: "website", chrome: true, url: "https://github.com/" }, async () => {
    throw Error();
  });
  expect(launch).toHaveBeenCalledExactlyOnceWith("https://github.com/");
  expect(msg).toContain("standart");
});
it.each([
  "chromdan githubni ochma",
  "githubni qanday ochaman?",
  "chrome orqali file:///c:/test och",
  "chromdan --flag.com och",
  "chrome orqali user@other.com och",
  "chromdan a.com & dir och",
  "Chrome orqali http://github.com och",
])("does not navigate for %s", (input) => expect(quickCommand(input)).toBeNull());
it("requires the wake word for other domains", () => {
  expect(listeningCommand("example.uz ni och")).toBeNull();
  expect(listeningCommand("Hamroh example.uz ni och")).toEqual({
    kind: "website",
    chrome: false,
    url: "https://example.uz/",
  });
});

import { openTelegram } from "./browserLaunch";
import { voiceCommand } from "./voiceCommands";
import path from "node:path";

it.each([
  "Hamroq Telegramni och.",
  "telegramni och",
  "Xamroq, Tele gram ni ochib ber!",
  "Ҳамроқ, Телеграмни оч",
  "Iltimos, Telegram’ni oching",
])("opens the desktop client for %s", (input) => {
  expect(quickCommand(input)).toEqual({ kind: "telegramApp" });
  expect(listeningCommand(input)).toEqual(quickCommand(input));
});
it.each(["Hamroq, Xromdan YouTube'ni och", "Hamroq, Xromdan YouTube'ni och.", "Xamroq, Xromdan You Tube ni ochib ber"])(
  "opens YouTube in Chrome for %s",
  (input) => {
    expect(quickCommand(input)).toEqual({ kind: "website", chrome: true, url: "https://www.youtube.com/" });
    expect(listeningCommand(input)).toEqual(quickCommand(input));
  },
);
it("keeps web requests separate and handles ASR spelling for apps", () => {
  expect(listeningCommand("Xromdan Telegramni och")).toEqual({
    kind: "website",
    chrome: true,
    url: "https://web.telegram.org/",
  });
  expect(quickCommand("Telegram Webni och")).toMatchObject({ kind: "website", chrome: false });
  expect(voiceCommand("Hamroq, kalkulatorni och.")).toEqual({ app: "calculator" });
});
it.each([
  "Hamroq Telegramni ochma",
  "Telegramni qanday ochaman?",
  "Hamroq, Telegramni och va yoz",
  "Telegramni ochish kerakmi?",
])("ignores %s", (input) => expect(quickCommand(input)).toBeNull());
it("launches only a fixed desktop client and falls back to web on failure", async () => {
  launch.mockClear();
  const start = vi.fn(async () => {});
  const env = { APPDATA: path.resolve("test") };
  await openTelegram(() => true, start, env);
  expect(start).toHaveBeenCalledExactlyOnceWith(path.join(env.APPDATA, "Telegram Desktop", "Telegram.exe"), []);
  expect(launch).not.toHaveBeenCalled();
  await openTelegram(
    () => true,
    async () => {
      throw Error();
    },
    env,
  );
  expect(launch).toHaveBeenCalledExactlyOnceWith("https://web.telegram.org/");
});
it("does not fall through to web after cancellation", async () => {
  launch.mockClear();
  let active = true;
  await openTelegram(
    () => active,
    async () => {
      active = false;
      throw Error();
    },
    { APPDATA: path.resolve("test") },
  );
  expect(launch).not.toHaveBeenCalled();
});
it("releases the idle timeout only after sustained speech", () => {
  const start = vi.fn();
  const check = endOfSpeech(start);
  for (let t = 20; t <= 1000; t += 20) check(t === 20 ? 1 : 0, t);
  expect(start).not.toHaveBeenCalled();
  for (let t = 1020; t <= 1400; t += 20) check(0.8, t);
  expect(start).toHaveBeenCalledTimes(1);
});
