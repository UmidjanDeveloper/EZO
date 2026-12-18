// Settings bridge: the token can be written or cleared, but never read back.
import { contextBridge, ipcRenderer } from "electron";

contextBridge.exposeInMainWorld("ezoSettings", {
  tg: (action: string, args?: Record<string, string>) => ipcRenderer.invoke("tg:action", action, args),
  onTelegram: (fn: (value: unknown) => void, show: () => void) => {
    ipcRenderer.on("tg:view", (_, value) => fn(value));
    ipcRenderer.on("tg:show", () => show());
  },
  local: (action: string, extra: boolean) => ipcRenderer.send("local:control", action, extra),
  state: (fn: (value: unknown) => void) => ipcRenderer.on("local:state", (_, value) => fn(value)),
  level: (fn: (value: number) => void) => ipcRenderer.on("local:level", (_, value) => fn(value)),
  login: (email: string, password: string, otp: string) => ipcRenderer.invoke("account:login", email, password, otp),
  logout: () => ipcRenderer.invoke("account:logout"),
  get: () => ipcRenderer.invoke("settings:get"),
  save: (patch: unknown) => ipcRenderer.invoke("settings:save", patch),
  setToken: (token: string | null) => ipcRenderer.invoke("settings:token", token),
  addFolder: () => ipcRenderer.invoke("settings:add-folder"),
  removeFolder: (folder: string) => ipcRenderer.invoke("settings:remove-folder", folder),
  forgetConversation: () => ipcRenderer.invoke("settings:forget-conversation"),
  test: () => ipcRenderer.invoke("settings:test"),
  jarvisChooseFolder: () => ipcRenderer.invoke("jarvis:choose-folder"),
  jarvisClearFolder: () => ipcRenderer.invoke("jarvis:clear-folder"),
  jarvisPair: () => ipcRenderer.invoke("jarvis:pair"),
  jarvisUnpair: () => ipcRenderer.invoke("jarvis:unpair"),
  jarvisStatus: () => ipcRenderer.invoke("jarvis:status"),
  diagnostics: () => ipcRenderer.invoke("diag:get"),
});

ipcRenderer.on("local:show", () => window.scrollTo(0, 0));
