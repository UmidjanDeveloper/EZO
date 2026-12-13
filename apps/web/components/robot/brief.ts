import type { DistrictPerson, GovTask } from "@ezo/shared";
import villages from "../../lib/geo/xatirchi-villages.json";

export function localDate(now = new Date()) {
  return new Intl.DateTimeFormat("sv-SE", { timeZone: "Asia/Tashkent" }).format(now);
}

export function priorities(tasks: GovTask[], day: string) {
  return tasks
    .filter((t) => t.status === "open" && t.due_on && t.due_on <= day)
    .sort((a, b) => a.due_on!.localeCompare(b.due_on!));
}

export const key = (s: string) =>
  s
    .toLowerCase()
    .replace(/[‘’ʻʼ`']/g, "")
    .replace(/\s+(mfy|мфй|mahallasi)$/i, "")
    .trim();
export function progress(rows: DistrictPerson[]) {
  const totals = new Map<string, { done: number; target: number }>();
  for (const row of rows) {
    const area = key(row.area.trim());
    const match = villages.filter((v) => area && (key(v.name) === area || key(v.id) === area));
    if (match.length !== 1 || !(row.target > 0) || !(row.done >= 0)) continue;
    const name = match[0].name;
    const sum = totals.get(name) ?? { done: 0, target: 0 };
    totals.set(name, { done: sum.done + row.done, target: sum.target + row.target });
  }
  return Array.from(totals, ([name, { done, target }]) => ({
    name,
    percent: Math.round((1000 * done) / target) / 10,
  })).sort((a, b) => a.percent - b.percent);
}

export function compareYears(tasks: GovTask[], day: string) {
  const year = Number(day.slice(0, 4));
  return [year - 1, year].map((y) => ({
    year: y,
    total: tasks.filter(
      (t) => t.status === "done" && t.done_on?.startsWith(y + "-") && t.done_on.slice(5) <= day.slice(5),
    ).length,
  }));
}

export function parseTasks(text: string) {
  const rows = text
    .split("\n")
    .filter((line) => line.trim())
    .map((line) => {
      const [title, assignee = "", date = "", ...extra] = line.split("|").map((cell) => cell.trim());
      if (
        extra.length ||
        title.length < 3 ||
        title.length > 2000 ||
        assignee.length > 160 ||
        (date &&
          (!/^\d{4}-\d\d-\d\d$/.test(date) ||
            !Number.isFinite(Date.parse(date)) ||
            new Date(date).toISOString().slice(0, 10) !== date))
      )
        return null;
      return { title, assignee, due_on: date || null };
    });
  return rows.length > 30 || rows.includes(null) ? null : rows.filter((row) => row !== null);
}
