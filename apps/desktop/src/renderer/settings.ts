import { initMessaging } from "./messaging";
// Settings window: server, token (write-only), language, revocable permissions and allowed folders.

type AppId = "calculator" | "notepad" | "paint" | "explorer";

interface DesktopSettings {
  apiUrl: string;
  language: "uz" | "en" | "ru";
  allowedFolders: string[];
  apps: Record<AppId, boolean>;
  allowTyping: boolean;
  allowScreen: boolean;
  allowVolume: boolean;
  speakReplies: boolean;
  followUp: boolean;
  allowMicrophone: boolean;
  lowPower: boolean;
  onboarded: boolean;
  voiceVolume: number;
  clapListening: boolean;
  clapStartsListening: boolean;
  shortcut: string;
  conversationId: string | null;
  jarvisFolder: string | null;
  jarvisDeviceId: string | null;
  allowPcControl: boolean;
}

type SettingsStrings = Record<string, string>;

type MessagingBridge = Parameters<typeof initMessaging>[0];
interface SettingsBridge extends MessagingBridge {
  login(email: string, password: string, otp: string): Promise<{ message: string; otp?: boolean; ok?: boolean }>;
  logout(): Promise<boolean>;
  local(action: string, extra?: boolean): void;
  state(fn: (value: { mode: string; message: string; installed: boolean; owner: boolean }) => void): void;
  level(fn: (value: number) => void): void;
  get(): Promise<{
    settings: DesktopSettings;
    hasToken: boolean;
    secureStorage: boolean;
    shortcuts: string[];
    platform: string;
    strings: SettingsStrings;
    languages: { code: DesktopSettings["language"]; label: string }[];
  }>;
  save(patch: Partial<DesktopSettings>): Promise<DesktopSettings>;
  setToken(token: string | null): Promise<boolean>;
  addFolder(): Promise<DesktopSettings>;
  removeFolder(folder: string): Promise<DesktopSettings>;
  forgetConversation(): Promise<DesktopSettings>;
  test(): Promise<{ ok: boolean; message: string }>;
  jarvisChooseFolder(): Promise<DesktopSettings>;
  jarvisClearFolder(): Promise<DesktopSettings>;
  jarvisPair(): Promise<{ ok: boolean; code?: string; message: string }>;
  jarvisUnpair(): Promise<DesktopSettings>;
  jarvisStatus(): Promise<{ paired: boolean; status: string; message?: string }>;
  diagnostics(): Promise<Record<string, unknown>>;
}

const bridge = (window as unknown as { ezoSettings: SettingsBridge }).ezoSettings;
const byId = <T extends HTMLElement>(id: string) => document.getElementById(id) as T;
const FLAGS = [
  "allowVolume",
  "allowTyping",
  "allowScreen",
  "speakReplies",
  "followUp",
  "allowMicrophone",
  "lowPower",
  "clapListening",
  "clapStartsListening",
  "allowPcControl",
] as const;
let t: SettingsStrings = {};
let secure = true;
let pairingPoll: number | undefined;

const fmt = (key: string, values: Record<string, string> = {}) =>
  (t[key] ?? key).replace(/\{(\w+)\}/g, (match, name: string) => values[name] ?? match);

function applyStrings(): void {
  for (const node of document.querySelectorAll<HTMLElement>("[data-i18n]")) node.textContent = fmt(node.dataset.i18n!);
}

function renderFolders(settings: DesktopSettings): void {
  const list = byId<HTMLUListElement>("folders");
  list.replaceChildren(
    ...settings.allowedFolders.map((folder) => {
      const item = document.createElement("li");
      item.textContent = folder;
      const remove = document.createElement("button");
      remove.className = "secondary";
      remove.textContent = fmt("removeFolder");
      remove.addEventListener("click", async () => renderFolders(await bridge.removeFolder(folder)));
      item.append(remove);
      return item;
    }),
  );
  if (settings.allowedFolders.length === 0) {
    const empty = document.createElement("li");
    empty.textContent = fmt("noFolders");
    list.append(empty);
  }
}

function tokenState(hasToken: boolean): void {
  byId("tokenState").textContent = !secure
    ? fmt("noSecureStorage")
    : hasToken
      ? fmt("tokenSaved")
      : fmt("tokenMissing");
}

async function renderJarvis(settings: DesktopSettings): Promise<void> {
  byId("jarvisFolder").textContent = settings.jarvisFolder ?? fmt("jarvisFolderNone");
  const state = byId("jarvisState");
  window.clearInterval(pairingPoll);
  if (!settings.jarvisDeviceId) {
    state.textContent = fmt("jarvisNotPaired");
    return;
  }
  const status = await bridge.jarvisStatus();
  state.textContent =
    status.status === "paired"
      ? fmt("jarvisPaired")
      : status.status === "pending"
        ? fmt("jarvisPending")
        : (status.message ?? fmt("jarvisStatus", { status: status.status }));
  // While the owner confirms the code in the web app, the state refreshes by itself.
  if (status.status === "pending") pairingPoll = window.setInterval(() => void renderJarvis(settings), 5000);
}

async function init(): Promise<void> {
  const { settings, hasToken, secureStorage, shortcuts, strings, languages, platform } = await bridge.get();
  if (platform === "win32") {
    initLab();
    initMessaging(bridge);
  }
  const account = byId<HTMLFormElement>("account");
  const exit = byId<HTMLButtonElement>("logout");
  const info = byId("accountStatus");
  account.hidden = hasToken;
  exit.hidden = !hasToken;
  info.textContent = hasToken ? "Ulanish ma’lumotlari saqlangan." : "";
  account.onsubmit = async (event) => {
    event.preventDefault();
    const btn = byId<HTMLButtonElement>("signIn");
    const pw = byId<HTMLInputElement>("password");
    const otp = byId<HTMLInputElement>("otp");
    btn.disabled = true;
    info.textContent = "Ulanmoqda…";
    try {
      const result = await bridge.login(byId<HTMLInputElement>("email").value, pw.value, otp.value);
      info.textContent = result.message;
      if (result.otp) {
        otp.hidden = false;
        otp.value = "";
        otp.focus();
        return;
      }
      pw.value = "";
      otp.value = "";
      if (result.ok) {
        account.hidden = true;
        exit.hidden = false;
        const current = await bridge.get();
        byId<HTMLInputElement>("apiUrl").value = current.settings.apiUrl;
        tokenState(true);
        await renderJarvis(current.settings);
      }
    } catch {
      info.textContent = "Ulanish amalga oshmadi.";
    } finally {
      btn.disabled = false;
    }
  };
  exit.onclick = async () => {
    exit.disabled = true;
    if (await bridge.logout()) location.reload();
    else exit.disabled = false;
  };
  t = strings;
  secure = secureStorage;
  document.documentElement.lang = settings.language;
  applyStrings();
  // First run: a short welcome at the top, until the owner closes it.
  const welcome = byId("welcome");
  welcome.hidden = settings.onboarded;
  byId("welcomeStep3").textContent = fmt("welcomeStep3", { shortcut: settings.shortcut.replace("Control", "Ctrl") });
  byId("welcomeDone").addEventListener("click", async () => {
    await bridge.save({ onboarded: true });
    welcome.hidden = true;
  });
  byId<HTMLInputElement>("apiUrl").value = settings.apiUrl;
  tokenState(hasToken);
  const language = byId<HTMLSelectElement>("language");
  language.replaceChildren(
    ...languages.map((l) => {
      const option = document.createElement("option");
      option.value = l.code;
      option.textContent = l.label;
      option.selected = l.code === settings.language;
      return option;
    }),
  );
  language.addEventListener("change", async () => {
    await bridge.save({ language: language.value as DesktopSettings["language"] });
    t = (await bridge.get()).strings;
    document.documentElement.lang = language.value;
    applyStrings();
    renderFolders((await bridge.get()).settings);
    tokenState((await bridge.get()).hasToken);
    void renderJarvis((await bridge.get()).settings);
  });
  for (const box of document.querySelectorAll<HTMLInputElement>("input[data-app]")) {
    const app = box.dataset.app as AppId;
    box.checked = settings.apps[app];
    box.addEventListener("change", async () => {
      const current = (await bridge.get()).settings;
      await bridge.save({ apps: { ...current.apps, [app]: box.checked } });
    });
  }
  for (const flag of FLAGS) {
    const box = byId<HTMLInputElement>(flag);
    box.checked = settings[flag];
    box.addEventListener("change", () => void bridge.save({ [flag]: box.checked }));
  }
  // Diagnostics: the pill's numbers, as plain text the owner can paste back (no images, audio or landmarks).
  const renderDiagnostics = async () => {
    const report = await bridge.diagnostics();
    byId("diagnosticsText").textContent = diagnosticsReport(report);
  };
  byId("diagnosticsRefresh").addEventListener("click", () => void renderDiagnostics());
  byId("diagnostics").addEventListener("toggle", () => {
    if ((byId("diagnostics") as HTMLDetailsElement).open) void renderDiagnostics();
  });
  byId("diagnosticsCopy").addEventListener("click", async () => {
    await renderDiagnostics();
    try {
      await navigator.clipboard.writeText(byId("diagnosticsText").textContent ?? "");
      byId("diagnosticsState").textContent = fmt("diagnosticsCopied");
    } catch {
      byId("diagnosticsState").textContent = "—";
    }
  });
  const volume = byId<HTMLInputElement>("voiceVolume");
  volume.value = String(settings.voiceVolume);
  volume.addEventListener("change", () => void bridge.save({ voiceVolume: Number(volume.value) }));
  const select = byId<HTMLSelectElement>("shortcut");
  select.replaceChildren(
    ...shortcuts.map((s) => {
      const option = document.createElement("option");
      option.value = s;
      option.textContent = s.replace("Control", "Ctrl");
      option.selected = s === settings.shortcut;
      return option;
    }),
  );
  select.addEventListener("change", () => void bridge.save({ shortcut: select.value }));
  renderFolders(settings);

  byId("saveServer").addEventListener("click", async () => {
    const saved = await bridge.save({ apiUrl: byId<HTMLInputElement>("apiUrl").value.trim() });
    byId<HTMLInputElement>("apiUrl").value = saved.apiUrl;
    const token = byId<HTMLInputElement>("token").value.trim();
    if (token) {
      const ok = await bridge.setToken(token);
      byId<HTMLInputElement>("token").value = "";
      tokenState(ok);
    }
    const out = byId("testResult");
    out.textContent = fmt("saved");
    out.className = "ok";
  });
  byId("clearToken").addEventListener("click", async () => {
    await bridge.setToken(null);
    tokenState(false);
    location.reload();
  });
  byId("test").addEventListener("click", async () => {
    const out = byId("testResult");
    out.textContent = fmt("testing");
    out.className = "";
    const result = await bridge.test();
    out.textContent = result.message;
    out.className = result.ok ? "ok" : "bad";
  });
  byId("addFolder").addEventListener("click", async () => renderFolders(await bridge.addFolder()));
  void renderJarvis(settings);
  byId("jarvisChoose").addEventListener("click", async () => void renderJarvis(await bridge.jarvisChooseFolder()));
  byId("jarvisClear").addEventListener("click", async () => void renderJarvis(await bridge.jarvisClearFolder()));
  byId("jarvisPair").addEventListener("click", async () => {
    const out = byId("jarvisCode");
    out.textContent = fmt("pairing");
    const result = await bridge.jarvisPair();
    out.textContent = result.ok ? fmt("code", { code: result.code ?? "", message: result.message }) : result.message;
    void renderJarvis((await bridge.get()).settings);
  });
  byId("jarvisUnpair").addEventListener("click", async () => {
    byId("jarvisCode").textContent = "";
    void renderJarvis(await bridge.jarvisUnpair());
  });
  byId("newConversation").addEventListener("click", async () => {
    await bridge.forgetConversation();
    byId("testResult").textContent = fmt("newConversationDone");
    byId("testResult").className = "ok";
  });
}

void init();

/** Plain-text report: one key per line, nested objects flattened; nothing but numbers and words. */
function diagnosticsReport(report: Record<string, unknown>): string {
  const lines: string[] = ["Hamroh Windows diagnostics"];
  const walk = (prefix: string, value: unknown) => {
    if (value && typeof value === "object" && !Array.isArray(value)) {
      for (const [key, inner] of Object.entries(value as Record<string, unknown>))
        walk(prefix ? `${prefix}.${key}` : key, inner);
    } else lines.push(`${prefix}: ${Array.isArray(value) ? value.join(",") : String(value ?? "—")}`);
  };
  walk("", report);
  return lines.join("\n");
}

function initLab() {
  byId("voiceLab").hidden = false;
  const start = byId<HTMLButtonElement>("vStart"),
    stop = byId<HTMLButtonElement>("vStop"),
    owner = byId<HTMLButtonElement>("vOwner"),
    extra = byId<HTMLInputElement>("vExtra"),
    level = byId<HTMLProgressElement>("vLevel");
  let ready = false,
    profile = false;
  bridge.level((v) => (level.value = v));
  bridge.state((s) => {
    const idle = s.mode === "idle";
    ready = s.installed;
    profile = s.owner;
    byId("vMessage").textContent = s.message;
    byId("vBadge").textContent = (profile ? "Voice ID · " : "") + (idle ? "Kutish" : "● Mikrofon");
    start.hidden = !idle;
    stop.hidden = idle;
    extra.disabled = !idle;
    start.disabled = !ready;
    owner.hidden = !idle || (!ready && !profile);
    owner.textContent = profile ? "Profilni o‘chirish" : "Ovozimni tanitish";
    if (idle) {
      level.value = 0;
      extra.checked = false;
    }
  });
  start.onclick = () => {
    if (!ready) return;
    if (
      confirm(
        "Mikrofon oynani kichraytirganda ham tinglaydi. YouTube va GitHub bosh sahifalari «Hamroh» demasdan ham ochiladi. " +
          (profile ? "Ovoz filtri xato qilishi mumkin." : "Yaqindagi har kim ruxsat berilgan buyruqlarni ayta oladi.") +
          " Boshlaymizmi?",
      )
    )
      bridge.local("listen", extra.checked);
  };
  stop.onclick = () => bridge.local("stop");
  owner.onclick = () => {
    if (
      confirm(
        profile
          ? "Ovoz profilini o‘chirasizmi? Keyingi seansda hammaning ovozi qabul qilinadi."
          : "Uchta iborani bittadan o‘qing. Ovoz belgilarini shu Windows hisobida shifrlab saqlashga rozimisiz? Audio saqlanmaydi.",
      )
    )
      bridge.local(profile ? "forget" : "enroll");
  };
  bridge.local("status");
}
