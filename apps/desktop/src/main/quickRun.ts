import { controlVideo } from "./playback";
import { openTelegram, openWebsite } from "./browserLaunch";
import { app, BrowserWindow, dialog, shell, session } from "electron";
import { execFile } from "node:child_process";
import { promisify } from "node:util";
import path from "node:path";
import type { Quick } from "./quick";

let player: BrowserWindow | null = null;
let generation = 0;
export async function runQuick(cmd: Quick, active: () => boolean) {
  if (!active()) return "Bekor qilindi";
  if (cmd.kind === "playback") {
    if (!player || player.isDestroyed() || !player.webContents.getURL().startsWith("https://www.youtube.com/"))
      return "Hamroh oynasida YouTube videosi yo‘q. «YouTube’da Xatirchi haqida video och» deb ayting.";
    const win = player;
    const result = await win.webContents.executeJavaScriptInIsolatedWorld(1001, [
      {code: "(" + controlVideo.toString() + ")(" + JSON.stringify(cmd) + ")"},
    ]).catch(() => "Videoni boshqarib bo‘lmadi.");
    return active() && win === player && !win.isDestroyed() ? String(result) : "Bekor qilindi";
  }
  if (cmd.kind === "telegramApp") return openTelegram(active);
  if (cmd.kind === "website") return openWebsite(cmd);
  if (cmd.kind === "youtubeHome") {
    await shell.openExternal("https://www.youtube.com/");
    return "YouTube bosh sahifasi brauzerga yuborildi.";
  }
  if (cmd.kind === "telegram" || cmd.kind === "telegramReport") {
    const { telegramAction, linkedTelegram } = await import("./messenger");
    if (!active()) return "Bekor qilindi";
    if (cmd.kind === "telegram" && cmd.text && !linkedTelegram()) {
      await shell.openExternal(
        "tg://resolve?domain=" + encodeURIComponent(cmd.username) + "&text=" + encodeURIComponent(cmd.text),
      );
      return "Telegram Desktop’ga qoralama uzatildi. Hisobot uchun sozlamalarda Telegramni ulang.";
    }
    return cmd.kind === "telegram"
      ? telegramAction("prepare", { username: cmd.username, reply: cmd.text }, active)
      : telegramAction("report", {}, active);
  }
  if (cmd.kind === "word" || cmd.kind === "document") {
    const extensions =
      cmd.kind === "word"
        ? ["docx"]
        : ["excel", "eksel", "xlsx"].includes(cmd.format)
          ? ["xlsx", "csv"]
          : ["txt", "csv", "pdf"].includes(cmd.format)
            ? [cmd.format]
            : ["docx", "pdf", "xlsx", "csv", "txt"];
    // Only query the current saved Word document. No recursive disk access.
    const current =
      cmd.kind === "document"
        ? ""
        : await promisify(execFile)(
            "powershell.exe",
            [
              "-NoProfile",
              "-NonInteractive",
              "-Command",
              "[Console]::OutputEncoding=[Text.Encoding]::UTF8; $d=[Runtime.InteropServices.Marshal]::GetActiveObject('Word.Application').ActiveDocument; if($d.Saved -and $d.Path){$d.FullName}",
            ],
            { windowsHide: true, timeout: 3500 },
          )
            .then((r) => r.stdout.trim())
            .catch(() => "");
    if (!active()) return "Bekor qilindi";
    let file: string | undefined;
    if (/^[a-z]:\\.*\.docx$/i.test(current)) file = current;
    else {
      const choice = await dialog.showOpenDialog({
        title: "Tahlil uchun hujjatni tanlang",
        properties: ["openFile"],
        filters: [{ name: "Hujjat", extensions }],
      });
      file = choice.filePaths[0];
    }
    if (!file || !active() || !extensions.includes(path.extname(file).slice(1).toLowerCase())) return "Bekor qilindi";
    const root = app.isPackaged ? process.resourcesPath : app.getAppPath();
    try {
      const { stdout } = await promisify(execFile)(
        path.join(root, "voice-runtime", "python.exe"),
        ["-B", path.join(root, "voice", "document.py"), file],
        { windowsHide: true, timeout: 12000, maxBuffer: 65536 },
      );
      return path.basename(file) + "\n" + JSON.parse(stdout);
    } catch {
      return "Hujjat o‘qilmadi. Fayl shifrlangan, katta yoki shikastlangan bo‘lishi mumkin.";
    }
  }
  const id = ++generation;
  const yt = cmd.kind === "youtube";
  const origin = yt ? "https://www.youtube.com" : "https://music.yandex.ru";
  const url =
    origin + (yt ? "/results?search_query=" : cmd.query ? "/search?text=" : "/") + encodeURIComponent(cmd.query);
  if (player && !player.isDestroyed()) player.close();
  const media = session.fromPartition("hamroh-media");
  media.setPermissionRequestHandler((_w, _p, cb) => cb(false));
  media.setPermissionCheckHandler(() => false);
  const win = (player = new BrowserWindow({
    width: 1080,
    height: 720,
    autoHideMenuBar: true,
    webPreferences: {
      session: media,
      sandbox: true,
      contextIsolation: true,
      nodeIntegration: false,
      autoplayPolicy: "no-user-gesture-required",
    },
  }));
  const wc = win.webContents;
  wc.setWindowOpenHandler(() => ({ action: "deny" }));
  wc.on("will-navigate", (event, target) => {
    if (!target.startsWith("https://")) event.preventDefault();
  });
  // Fixed selectors only. No command text or account data enters the page script.
  const timeout = setTimeout(() => {
    if (!win.isDestroyed()) wc.stop();
  }, 20000);
  try {
    await win.loadURL(url);
  } finally {
    clearTimeout(timeout);
  }
  const script = yt
    ? `document.querySelector('ytd-video-renderer a#video-title[href^="/watch"]')`
    : `document.querySelector('[class*="Track"] button[aria-label^="Слушать"],button[aria-label="Воспроизвести"],button[aria-label="Play"],.button-play')`;
  for (let i = 0; i < 18 && active() && generation === id && !win.isDestroyed(); i++) {
    if (new URL(wc.getURL()).origin !== origin) break;
    const clicked = await wc
      .executeJavaScriptInIsolatedWorld(1001, [
        { code: `(()=>{const el=${script};if(!el)return false;el.click();return true})()` },
      ])
      .catch(() => false);
    if (clicked) return "Tanlangan natijani ochish buyrug‘i berildi.";
    await new Promise((r) => setTimeout(r, 350));
  }
  return "Sahifa ochildi. Avtomatik ijro tasdiqlanmadi. Kirish yoki Play tugmasi kerak bo‘lishi mumkin.";
}
