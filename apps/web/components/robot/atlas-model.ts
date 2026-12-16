export function atlasIntent(text: string) {
  const q = text.toLowerCase().replace(/[‘’ʻʼ`']/g, "");
  if (/lex\.?uz|qarori|modda|farmon|qonun|kodeks|bandi|закон|статья/.test(q)) return;
  if (
    /ssenariy|simulyat|сценари|scenario|(?:bandlik|ish orin).*(?:ajrat|sarfl|yonaltir)|(?:ajrat|sarfl|yonaltir).*bandlik/.test(
      q,
    )
  )
    return "decision";
  if (/prognoz|bashorat|forecast|прогноз/.test(q) && /ishsizlik|безработиц|unemployment/.test(q))
    return "trend";
  if (/atlas|raqamli egizak|digital twin|цифровой двойник/.test(q)) return "map";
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
