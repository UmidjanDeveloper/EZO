import { existsSync } from "node:fs";
import { spawn } from "node:child_process";
import path from "node:path";
import { shell } from "electron";
import type { Website } from "./browserCommand";

export function chromePath() {
  for (const root of [process.env.ProgramFiles, process.env["ProgramFiles(x86)"], process.env.LOCALAPPDATA]) {
    if (!root || !path.isAbsolute(root)) continue;
    const candidate = path.join(root, "Google", "Chrome", "Application", "chrome.exe");
    if (existsSync(candidate)) return candidate;
  }
  return null;
}
function newTab(url: string): Promise<void> {
  const exe = chromePath();
  if (!exe) return Promise.reject(new Error("Chrome not found"));
  return new Promise((resolve, reject) => {
    const child = spawn(exe, ["--new-tab", url], { detached: true, stdio: "ignore", shell: false });
    child.once("error", reject);
    child.once("spawn", () => {
      child.unref();
      resolve();
    });
  });
}
export async function openWebsite(cmd: Website, launch = newTab) {
  const host = new URL(cmd.url).hostname;
  if (cmd.chrome) {
    try {
      await launch(cmd.url);
      return host + " Chrome’da ochish uchun yuborildi.";
    } catch {
      await shell.openExternal(cmd.url);
      return "Chrome ishga tushmadi. " + host + " standart brauzerga yuborildi.";
    }
  }
  await shell.openExternal(cmd.url);
  return host + " brauzerga yuborildi.";
}
