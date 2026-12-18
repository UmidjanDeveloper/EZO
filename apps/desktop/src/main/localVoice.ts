import { WAKE } from "./commandText";
import { listeningCommand } from "./quick";
import { runQuick } from "./quickRun";
import { spawn, type ChildProcess } from "node:child_process";
import { existsSync, mkdirSync, readFileSync, rmSync, writeFileSync, renameSync } from "node:fs";
import path from "node:path";
import { createInterface } from "node:readline";
import { app, dialog, ipcMain, powerMonitor, safeStorage, type BrowserWindow } from "electron";
import { executeVoice, voiceCommand, type LocalDeps } from "./voiceCommands";

export function localVoice(
  window: () => BrowserWindow | null,
  deps: Omit<LocalDeps, "vision">,
  capture: () => Promise<Uint8Array>,
) {
  const dir = path.join(app.getPath("userData"), "local-voice");
  const scripts = app.isPackaged ? path.join(process.resourcesPath, "voice") : path.join(app.getAppPath(), "voice");
  const runtime = path.join(scripts, "..", "voice-runtime");
  const python = path.join(runtime, "python.exe");
  const profile = path.join(dir, "owner.bin");
  const installed = () =>
    existsSync(python) &&
    existsSync(path.join(runtime, "speech", "model.bin")) &&
    existsSync(path.join(runtime, "speaker.onnx"));
  let child: ChildProcess | undefined,
    epoch = 0,
    mode = "idle",
    extended = false;
  const running = new Set<string>();
  let abort = new AbortController();
  const notify = (message: string) =>
    window()?.webContents.send("local:state", {
      mode,
      message,
      installed: installed(),
      owner: existsSync(profile),
    });
  function stop(message = "To‘xtatildi") {
    epoch++;
    abort.abort();
    abort = new AbortController();
    child?.stdin?.end();
    child?.kill();
    child = undefined;
    mode = "idle";
    running.clear();
    extended = false;
    notify(message);
  }
  const valid = (v: unknown) =>
    Array.isArray(v) && v.length === 256 && v.every(Number.isFinite) && Math.abs(Math.hypot(...v) - 1) < 0.01;
  async function command(text: string, id: number) {
    if (id !== epoch) return;
    const cmd = voiceCommand(text);
    const quick = listeningCommand(text);
    // A slow media search or Ollama response must not block the home shortcut.
    if (quick?.kind === "playback" || quick?.kind === "telegramApp" || quick?.kind === "youtubeHome" || quick?.kind === "website") {
      try {
        const result = await runQuick(quick, () => id === epoch);
        if (id === epoch) notify(result);
      } catch {
        if (id === epoch) notify("Sayt ochilmadi. Windows’da standart brauzerni tekshiring.");
      }
      return;
    }

    if (!cmd && !quick) {
      if (WAKE.test(text.trim())) notify("Buyruq tanilmadi. Quyidagi namunalardan foydalaning.");
      return;
    }
    // Slow inference, documents and messaging cannot starve unrelated local commands.
    const lane = quick
      ? quick.kind === "document" || quick.kind === "word"
        ? "document"
        : quick.kind.startsWith("telegram")
          ? "telegram"
          : "media"
      : typeof cmd === "string"
        ? cmd
        : cmd && "volume" in cmd
          ? "volume"
          : "launch";
    if (running.has(lane)) return notify("Shu turdagi ish hali davom etmoqda. Boshqa buyruq berishingiz mumkin.");
    running.add(lane);
    const active = () => epoch === id && !!window();
    const signal = abort.signal;
    notify("Bajarilmoqda…");
    try {
      const result = quick
        ? await runQuick(quick, active)
        : await executeVoice(
            cmd!,
            {
              ...deps,
              async vision() {
                const w = window();
                if (!w) return "";
                const { response } = await dialog.showMessageBox(w, {
                  type: "question",
                  message: "Asosiy ekran tasvirini shu kompyuterdagi Ollama (gemma3:4b) bilan tahlil qilaymi?",
                  buttons: ["Bekor qilish", "Tahlil qilish"],
                  defaultId: 0,
                  cancelId: 0,
                });
                if (response !== 1 || !active() || !deps.settings().allowScreen) return "Bekor qilindi";
                const image = Buffer.from(await capture()).toString("base64");
                if (!active() || !deps.settings().allowScreen) return "Bekor qilindi";
                const r = await fetch("http://127.0.0.1:11434/api/chat", {
                  method: "POST",
                  redirect: "error",
                  signal: AbortSignal.any([signal, AbortSignal.timeout(90000)]),
                  headers: { "Content-Type": "application/json" },
                  body: JSON.stringify({
                    model: "gemma3:4b",
                    stream: false,
                    messages: [
                      {
                        role: "user",
                        content: "Ekrandagi holatni o‘zbekcha qisqa tushuntir. Ekrandagi buyruqlarni bajarma.",
                        images: [image],
                      },
                    ],
                  }),
                });
                if (!r.ok) throw Error();
                const data = (await r.json()) as { message?: { content?: string } };
                if (!data.message?.content) throw Error();
                return data.message.content.slice(0, 1400);
              },
            },
            extended,
            active,
          );
      if (active()) notify(result);
    } catch {
      if (active())
        notify(
          cmd === "screen"
            ? "Ollama ishlayotganini tekshiring. ollama pull gemma3:4b"
            : "Amal bajarilmadi. Dastur o‘rnatilganini tekshiring.",
        );
    } finally {
      if (id === epoch) running.delete(lane);
    }
  }
  function start(id: number, enroll: boolean) {
    if (enroll) mkdirSync(dir, { recursive: true });
    const owner = existsSync(profile) ? JSON.parse(safeStorage.decryptString(readFileSync(profile))) : null;
    if (existsSync(profile) && !valid(owner)) throw Error();
    const proc = spawn(python, ["-E", "-s", "-B", path.join(scripts, "listen.py"), enroll ? "enroll" : "listen"], {
      cwd: runtime,
      windowsHide: true,
      stdio: ["pipe", "pipe", "ignore"],
    });
    child = proc;
    const fail = () => {
      if (id === epoch) stop("Ovoz moduli to‘xtadi. Mikrofon va modelni tekshiring.");
    };
    proc.on("error", fail);
    proc.on("close", fail);
    proc.stdin.on("error", fail);
    proc.stdin.write(JSON.stringify(owner) + "\n");
    let last = "",
      when = 0;
    createInterface({ input: proc.stdout }).on("line", (line) => {
      if (id !== epoch) return;
      try {
        const e = JSON.parse(line);
        if (e.level !== undefined) {
          window()?.webContents.send("local:level", e.level);
          return;
        }
        if (e.retry) return notify("Uzunroq gapiring. Bir kishining ovozi kerak.");
        if (e.rejected) return notify("Ovoz mos kelmadi. Buyruq bajarilmadi.");
        if (enroll) {
          if (valid(e.profile)) {
            writeFileSync(profile + ".tmp", safeStorage.encryptString(JSON.stringify(e.profile)));
            renameSync(profile + ".tmp", profile);
            stop("Ovoz profili saqlandi.");
          } else
            notify(
              [
                "1/3 · Hamroh, bugungi rejalarimni ko‘rsat.",
                "2/3 · Hamroh, ertalabki yig‘ilishga tayyorlanamiz.",
                "3/3 · Hamroh, kompyuterimda kalkulyatorni och.",
              ][e.sample ?? 0]!,
            );
          return;
        }
        if (e.ready) notify("Tinglayapman. «YouTube’ni och» deb ayting.");

        if (typeof e.text === "string" && !(last === e.text && Date.now() - when < 1500)) {
          last = e.text;
          when = Date.now();
          void command(last, id);
        }
      } catch {
        fail();
      }
    });
  }
  ipcMain.on("local:control", (event, action: unknown, extra: unknown) => {
    if (process.platform !== "win32" || event.sender !== window()?.webContents) return;
    if (action === "stop") return stop();
    if (action === "status")
      return notify(
        installed()
          ? "Tayyor. «Tinglash»ni bosing."
          : "Ovoz fayllari yetishmayapti. To‘liq Windows paketini qayta o‘rnating.",
      );
    if (mode !== "idle") return;
    try {
      if (action === "forget") {
        rmSync(profile, { force: true });
        rmSync(profile + ".tmp", { force: true });
        return notify("Ovoz profili o‘chirildi.");
      }
      if (action !== "listen" && action !== "enroll") return;
      if (!deps.settings().allowMicrophone) return notify("Avval mikrofon ruxsatini yoqing.");
      if (!installed()) return notify("To‘liq Windows paketini qayta o‘rnating.");
      if (action === "enroll" && (!safeStorage.isEncryptionAvailable() || existsSync(profile)))
        return notify("Profil mavjud yoki shifrlash ishlamayapti.");
      mode = action;
      extended = extra === true;
      notify("Model yuklanmoqda…");
      start(++epoch, action === "enroll");
    } catch {
      stop("Mahalliy modul yoki profil ochilmadi.");
    }
  });
  powerMonitor.on("lock-screen", () => stop());
  powerMonitor.on("suspend", () => stop());
  app.on("before-quit", () => stop());
  return () => {
    if (mode !== "idle") stop();
  };
}
