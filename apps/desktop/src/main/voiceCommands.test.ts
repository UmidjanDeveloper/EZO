import { it, expect, vi } from "vitest";
import { voiceCommand, executeVoice } from "./voiceCommands";
import { sanitizeSettings } from "./settings";

it.each([
  ["Hamroh, Lex.uz ni och!", { target: "lex" }],
  ["Hamroh, leks uz saytiga kir.", { target: "lex" }],
  ["Hamroh, Chrome’ni och", { target: "chrome" }],
  ["Hamroh kalkulyatorni ochib ber.", { app: "calculator" }],
  ["Hamroh, ovozni ko‘tar", { volume: "up" }],
  ["Hamroh soat necha?", "clock"],
  ["Hamroh, yig‘ilish rejimini yoq", "meeting"],
  ["Hamroh ekranni tushuntir", "screen"],
] as const)("recognizes %s", (input, result) =>
  expect(voiceCommand(input)).toEqual(result),
);
it.each([
  "Hamroh",
  "Chrome ni och",
  "Hamroh Chrome ni ochma",
  "Hamroh calc.exe & powershell och",
  "Hamroh, lex.uz.fake ni och",
  "Hamroh constructor och",
  "Hamroh, word och va faylni yubor",
  "Hamroh, ekranni tushuntirma",
])("rejects %s", (input) => expect(voiceCommand(input)).toBeNull());
function fixture() {
  const s = sanitizeSettings({});
  const actions = { openApp: vi.fn(), changeVolume: vi.fn() };
  return {
    s,
    d: {
      actions,
      settings: () => s,
      launch: vi.fn(),
      vision: vi.fn(),
      site: vi.fn(),
    },
  };
}
it("separates grants, requires the entire meeting permission set and suppresses cancelled actions", async () => {
  const { s, d } = fixture();
  for (const cmd of [
    "meeting",
    "screen",
    { app: "notepad" },
    { volume: "up" },
    { target: "lex" },
  ] as const)
    await executeVoice(cmd, d, false, () => true);
  for (const fn of [
    d.launch,
    d.vision,
    d.site,
    d.actions.openApp,
    d.actions.changeVolume,
  ])
    expect(fn).not.toHaveBeenCalled();
  await executeVoice("meeting", d, false, () => true);
  expect(d.launch).not.toHaveBeenCalled();
  s.apps.notepad = true;
  await executeVoice("meeting", d, true, () => false);
  expect(d.launch).not.toHaveBeenCalled();
  await executeVoice("meeting", d, true, () => true);
  expect(d.launch).toHaveBeenCalledWith("powerpnt");
  expect(d.actions.openApp).toHaveBeenCalledWith("notepad");
  await executeVoice({ target: "lex" }, d, true, () => true);
  expect(d.site).toHaveBeenCalledWith("https://lex.uz/");
});
