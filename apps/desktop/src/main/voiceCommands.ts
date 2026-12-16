import { normalize, type AppId, type VolumeChange } from "./intents";
import type { DesktopSettings } from "./settings";
import type { Actions } from "./actions";

const apps: Record<string, AppId> = {
  kalkulyator: "calculator",
  kalkulator: "calculator",
  hisoblagich: "calculator",
  bloknot: "notepad",
  paint: "paint",
  peynt: "paint",
  provodnik: "explorer",
  "fayl menejeri": "explorer",
};
const targets = {
  word: "winword",
  excel: "excel",
  powerpoint: "powerpnt",
  chrome: "chrome",
  lex: "https://lex.uz/",
  hamroh: "https://987.uz/",
  gov: "https://gov.uz/",
} as const;
const aliases: Record<string, keyof typeof targets> = {
  word: "word",
  vord: "word",
  excel: "excel",
  eksel: "excel",
  "power point": "powerpoint",
  powerpoint: "powerpoint",
  chrome: "chrome",
  xrom: "chrome",
  "lex.uz": "lex",
  "leks uz": "lex",
  "lex uz": "lex",
  "gov.uz": "gov",
  "gov uz": "gov",
  "987.uz": "hamroh",
  "hamroh sayti": "hamroh",
};
type Command =
  | { app: AppId }
  | { volume: VolumeChange }
  | { target: keyof typeof targets }
  | "screen"
  | "clock"
  | "meeting";

export function voiceCommand(raw: string): Command | null {
  const wake = /^(?:hamroh|hamrox|hamro[hx]jon|xamroh)[ ,!:.—-]+(.+)$/.exec(
    normalize(raw),
  );
  if (!wake) return null;
  const s = wake[1]!.replace(/[.!?]+$/, "").trim();
  if (/^(?:hozir )?soat (?:necha|nechi)$/.test(s)) return "clock";
  if (/^yig'ilish (rejimini yoq|uchun tayyorla)$/.test(s)) return "meeting";
  if (/^ekran(?:ni|imni) (?:tushuntir|tahlil qil)$/.test(s)) return "screen";
  const volume = /^ovoz(?:ni)? (ko'tar|oshir|pasaytir|kamaytir|o'chir)$/.exec(
    s,
  )?.[1];
  if (volume)
    return {
      volume:
        volume === "o'chir"
          ? "mute"
          : /oshir|ko'tar/.test(volume)
            ? "up"
            : "down",
    };
  const name =
    /^(.+?)(?: sayti)?(?:[' -]?(?:ni|ga))? (?:och|ochib ber|ishga tushir|kir)$/.exec(
      s,
    )?.[1];
  if (!name) return null;
  if (Object.hasOwn(apps, name)) return { app: apps[name]! };
  if (Object.hasOwn(aliases, name)) return { target: aliases[name]! };
  return null;
}

export interface LocalDeps {
  settings(): DesktopSettings;
  actions: Pick<Actions, "openApp" | "changeVolume">;
  launch(id: string): Promise<void>;
  site(url: string): Promise<void>;
  vision(): Promise<string>;
}

export async function executeVoice(
  cmd: Command,
  d: LocalDeps,
  extended: boolean,
  active: () => boolean,
) {
  const s = d.settings();
  const denied = "Sozlamalarda bu amal uchun ruxsat bering.";
  if (!active()) return "To‘xtatildi";
  if (cmd === "clock")
    return new Intl.DateTimeFormat("uz-UZ", {
      hour: "2-digit",
      minute: "2-digit",
    }).format(new Date());
  if (cmd === "screen") return s.allowScreen ? d.vision() : denied;
  if (cmd === "meeting") {
    if (!extended || !s.apps.notepad)
      return "Office va Bloknot uchun ruxsat bering.";
    await d.launch(targets.powerpoint);
    if (!active() || !d.settings().apps.notepad)
      return "PowerPoint ishga tushirildi. Bloknot ochilmadi.";
    try {
      await d.actions.openApp("notepad");
    } catch {
      return "PowerPoint ishga tushirildi. Bloknot ochilmadi.";
    }
    return "PowerPoint va Bloknot ishga tushirildi.";
  }
  if ("volume" in cmd) {
    if (!s.allowVolume) return denied;
    await d.actions.changeVolume(cmd.volume);
    return "Ovoz tugmasi bosildi.";
  }
  if ("app" in cmd) {
    if (!s.apps[cmd.app]) return denied;
    await d.actions.openApp(cmd.app);
    return "Dasturga ochish buyrug‘i berildi.";
  }
  if (!extended) return denied;
  const dest = targets[cmd.target];
  if (dest.startsWith("https://")) await d.site(dest);
  else await d.launch(dest);
  return cmd.target + " · ochish buyrug‘i berildi.";
}
