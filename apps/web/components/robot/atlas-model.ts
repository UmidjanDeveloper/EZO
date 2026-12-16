import { atlasCommand, LOCAL_KINDS, type AtlasCommand } from "@/lib/intent/command";

type Tab = "map" | "blocks" | "trend" | "decision";
const TABS: Partial<Record<AtlasCommand["kind"], Tab>> = {
  streets: "blocks",
  forecast: "trend",
  compare: "trend",
  simulate: "decision",
};

/** The Atlas tab the words open (undefined: not an Atlas command, or "close the map"). */
export function atlasIntent(text: string): Tab | undefined {
  const command = atlasCommand(text);
  if (!command || command.kind === "close") return;
  return TABS[command.kind] ?? "map";
}

/**
 * What Hamroh says on the device for a UI-only command. Commands about the district's
 * figures (status, problem areas, an indicator, a mahalla, objects, a comparison or a
 * forecast) return nothing here: their words come from the API's dated rows, so the screen
 * and the voice say the same numbers.
 */
export function atlasResponse(text: string) {
  const command = atlasCommand(text);
  if (!command || !LOCAL_KINDS.includes(command.kind)) return;
  if (command.kind === "close") return "Xaritani yopdim.";
  if (command.kind === "back") return "Oldingi mahallaga qaytdim.";
  if (command.kind === "streets")
    return "Yangirabot markazidagi 34 ta bino konturi va yo‘llarni ko‘rsatyapman. Qamrov qisman, balandliklar shartli.";
  if (command.kind === "simulate")
    return "Bandlik bo‘yicha uchta shartli ssenariyni ochdim. Budjet, xarajat va zaxirani o‘zgartirib natijalarni solishtiring.";
  return "Xatirchining 69 ta mahallasi xaritada. Mahallani tanlasangiz, oxirgi ishsizlik hisoboti va sanasini ko‘rasiz. Sanasi eski hisobot bugungi holatni tasdiqlamaydi.";
}
export function budgetMillions(text: string) {
  const m = text
    .toLowerCase()
    .replace(/(\d)\s+(?=\d{3}\b)/g, "$1")
    .match(/(?:^|[^\d-])(\d+(?:[.,]\d+)?)\s*(milliard|mlrd|million|mln)\b/);
  if (!m) return;
  const n = Number(m[1].replace(",", ".")) * (/^(milliard|mlrd)$/.test(m[2]) ? 1000 : 1);
  return n > 0 && n <= 1e8 ? n : undefined;
}
export function scenarios(budget: number, unit: number, reserve: number) {
  if (
    ![budget, unit, reserve].every(Number.isFinite) ||
    budget <= 0 ||
    budget > 1e8 ||
    unit < 0.01 ||
    unit > 1e8 ||
    reserve < 0 ||
    reserve >= 100
  )
    return [];
  const available = (budget * (100 - reserve)) / 100;
  return [120, 100, 80].map((factor, i) => {
    const cost = (unit * factor) / 100;
    const jobs = Math.floor(available / cost + 1e-10);
    return {
      name: ["Qimmatlashuv", "Asosiy", "Tejamkor"][i],
      cost,
      jobs,
      spent: jobs * cost,
      balance: Math.max(0, available - jobs * cost),
    };
  });
}
export type Row = [string, number];
// Robust day-based Theil–Sen slope over the last 12 distinct observations.
export function forecast(rows: Row[]) {
  const data = [
    ...new Map(
      rows.filter(
        ([date, v]) =>
          Number.isFinite(v) &&
          v >= 0 &&
          v <= 100 &&
          /^\d{4}-\d\d-\d\d$/.test(date) &&
          Number.isFinite(Date.parse(date)) &&
          new Date(date).toISOString().startsWith(date),
      ),
    ),
  ]
    .sort(([a], [b]) => a.localeCompare(b))
    .slice(-12);
  const latest = data.at(-1);
  if (!latest || data.length < 4 || Date.parse(latest[0]) - Date.parse(data[0][0]) < 30 * 86400000) return;
  const changes = data
    .flatMap(([d, v], i) =>
      data
        .slice(i + 1)
        .map(([day, value]) => ((value - v) * 30 * 86400000) / (Date.parse(day) - Date.parse(d))),
    )
    .sort((a, b) => a - b);
  const mid = changes.length / 2;
  const delta = (changes[Math.floor(mid)] + changes[Math.ceil(mid) - 1]) / 2;
  const next = Math.min(100, Math.max(0, latest[1] + delta));
  return {
    data,
    latest,
    next,
    day: new Date(Date.parse(latest[0]) + 30 * 86400000).toISOString().slice(0, 10),
    mixed: changes[0] < 0 && changes.at(-1)! > 0,
  };
}
export function important(text: string) {
  const lines = text.match(/[^.!?\n]+[.!?]?/g) ?? [];
  return (
    lines.find((line) =>
      /majbur|muddat|shart|taqiql|belgilan|lozim|zimmasiga|topshir|tasdiqlan/i.test(line),
    ) ?? lines[0]
  );
}
