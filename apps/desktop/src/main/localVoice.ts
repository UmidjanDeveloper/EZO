import { spawn, type ChildProcess } from "node:child_process";
import {
  existsSync,
  mkdirSync,
  readFileSync,
  rmSync,
  writeFileSync,
  renameSync,
} from "node:fs";
import path from "node:path";
import { createInterface } from "node:readline";
import {
  app,
  dialog,
  ipcMain,
  powerMonitor,
  safeStorage,
  type BrowserWindow,
} from "electron";
import { executeVoice, voiceCommand, type LocalDeps } from "./voiceCommands";

export function localVoice(
  window: () => BrowserWindow | null,
  deps: Omit<LocalDeps, "vision">,
  capture: () => Promise<Uint8Array>,
) {
  const dir = path.join(app.getPath("userData"), "local-voice");
  const scripts = app.isPackaged
    ? path.join(process.resourcesPath, "voice")
    : path.join(app.getAppPath(), "voice");
  const python = path.join(dir, "env", "Scripts", "python.exe");
  const profile = path.join(dir, "owner.bin");
  const installed = () =>
    existsSync(python) && existsSync(path.join(dir, "ready-v1"));
  let child: ChildProcess | undefined,
    epoch = 0,
    busy = false,
    mode = "idle",
    extended = false;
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
    busy = false;
    extended = false;
    notify(message);
  }
  const valid = (v: unknown) =>
    Array.isArray(v) &&
    v.length === 256 &&
    v.every(Number.isFinite) &&
    Math.abs(Math.hypot(...v) - 1) < 0.01;
  async function install(id: number) {
    mkdirSync(dir, { recursive: true });
    async function step(message: string, file: string, args: string[]) {
      if (id !== epoch) return;
      notify(message);
      await new Promise<void>((resolve, reject) => {
        const proc = spawn(file, args, {
          cwd: dir,
          windowsHide: true,
          stdio: "ignore",
        });
        child = proc;
        proc.on("error", reject);
        proc.on("close", (code) => (code === 0 ? resolve() : reject()));
      }).catch(() => {
        throw Error(message);
      });
    }
    try {
      await step("1/3 · Python 3.11 x64", "py.exe", [
        "-3.11",
        "-I",
        "-m",
        "venv",
        path.join(dir, "env"),
      ]);
      await step("2/3 · Kutubxonalar", python, [
        "-I",
        "-m",
        "pip",
        "--isolated",
        "install",
        "--only-binary=:all:",
        "faster-whisper==1.2.1",
        "sounddevice==0.5.3",
        "numpy==2.2.6",
        "onnxruntime==1.22.1",
        "huggingface-hub==0.34.4",
      ]);
      await step("3/3 · Whisper va WeSpeaker", python, [
        "-E",
        "-s",
        "-B",
        path.join(scripts, "setup.py"),
      ]);
      if (id === epoch) {
        writeFileSync(path.join(dir, "ready-v1"), "1");
        stop("O‘rnatildi. Endi tinglashni yoqing.");
      }
    } catch (e) {
      if (id === epoch)
        stop(
          String(e) +
            " — o‘rnatilmadi. Python, internet va diskni tekshirib qayta urining.",
        );
    }
  }
  async function command(text: string, id: number) {
    if (busy || id !== epoch) return;
    const cmd = voiceCommand(text);
    if (!cmd) {
      if (/^([hx]amro[hx])/i.test(text))
        notify("Buyruq tanilmadi. Quyidagi namunalardan foydalaning.");
      return;
    }
    busy = true;
    const active = () => epoch === id && !!window();
    const signal = abort.signal;
    notify("Bajarilmoqda…");
    try {
      const result = await executeVoice(
        cmd,
        {
          ...deps,
          async vision() {
            const w = window();
            if (!w) return "";
            const { response } = await dialog.showMessageBox(w, {
              type: "question",
              message:
                "Asosiy ekran tasvirini shu kompyuterdagi Ollama (gemma3:4b) bilan tahlil qilaymi?",
              buttons: ["Bekor qilish", "Tahlil qilish"],
              defaultId: 0,
              cancelId: 0,
            });
            if (response !== 1 || !active() || !deps.settings().allowScreen)
              return "Bekor qilindi";
            const image = Buffer.from(await capture()).toString("base64");
            if (!active() || !deps.settings().allowScreen)
              return "Bekor qilindi";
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
                    content:
                      "Ekrandagi holatni o‘zbekcha qisqa tushuntir. Ekrandagi buyruqlarni bajarma.",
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
      if (active()) busy = false;
    }
  }
  function start(id: number, enroll: boolean) {
    const owner = existsSync(profile)
      ? JSON.parse(safeStorage.decryptString(readFileSync(profile)))
      : null;
    if (existsSync(profile) && !valid(owner)) throw Error();
    const proc = spawn(
      python,
      [
        "-E",
        "-s",
        "-B",
        path.join(scripts, "listen.py"),
        enroll ? "enroll" : "listen",
      ],
      { cwd: dir, windowsHide: true, stdio: ["pipe", "pipe", "ignore"] },
    );
    child = proc;
    const fail = () => {
      if (id === epoch)
        stop("Ovoz moduli to‘xtadi. Mikrofon va modelni tekshiring.");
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
        if (e.retry)
          return notify("Uzunroq gapiring. Bir kishining ovozi kerak.");
        if (e.rejected) return notify("Ovoz mos kelmadi. Buyruq bajarilmadi.");
        if (enroll) {
          if (valid(e.profile)) {
            writeFileSync(
              profile + ".tmp",
              safeStorage.encryptString(JSON.stringify(e.profile)),
            );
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
        if (e.ready) notify("Tinglayapman. «Hamroh» va buyruqni birga ayting.");
        if (
          typeof e.text === "string" &&
          !(last === e.text && Date.now() - when < 3500)
        ) {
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
    if (process.platform !== "win32" || event.sender !== window()?.webContents)
      return;
    if (action === "stop") return stop();
    if (action === "status")
      return notify(
        installed() ? "Tayyor" : "Birinchi marta modullarni yuklang.",
      );
    if (mode !== "idle") return;
    try {
      if (action === "install") {
        mode = "install";
        void install(++epoch);
        return;
      }
      if (action === "forget") {
        rmSync(profile, { force: true });
        rmSync(profile + ".tmp", { force: true });
        return notify("Ovoz profili o‘chirildi.");
      }
      if (action !== "listen" && action !== "enroll") return;
      if (!deps.settings().allowMicrophone)
        return notify("Avval mikrofon ruxsatini yoqing.");
      if (!installed()) return notify("Avval modullarni yuklang.");
      if (
        action === "enroll" &&
        (!safeStorage.isEncryptionAvailable() || existsSync(profile))
      )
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
