import { presentationFor } from "./presentation";

export function atlasIntent(text: string) {
  const q = text
    .toLowerCase()
    .replace(/[‘’ʻʼ`']/g, "")
    .replace(/\s+/g, " ")
    .trim();
  // Keep legal evidence, external research and actions out of the local viewer.
  if (
    presentationFor(text) === "laws" ||
    /telegram|yubor|jonat|vazifa|topshiriq|internet|rasmiy manba|yangilik|ob[- ]?havo|ochma|korsatma|bank kart|plastik kart|погод|weather/.test(
      q,
    )
  )
    return;
  const place = /[xh]at[iı]rch[iy]|khatirchi|хатирчи|янгиработ|yangirabot|tuman|mahalla/.test(q);
  const display =
    /korsat|korsin|chiqar|ochib|(?:^| )och(?:$|[.!?, ])|otkaz|namoyish|покаж|кўрсат|чиқар|show|open/.test(q);
  if (
    /ssenariy|simulyat|сценари|scenario|(?:bandlik|ish orin).*(?:ajrat|sarfl|yonaltir)|(?:ajrat|sarfl|yonaltir).*bandlik/.test(
      q,
    )
  )
    return "decision";
  if (/prognoz|bashorat|forecast|прогноз/.test(q) && /ishsizlik|безработиц|unemployment/.test(q))
    return "trend";
  if (!display && /nima|qachon|yaratilganmi|bormi|degani|what is|что такое/.test(q)) return;
  if (
    /(?:kocha|bino|улиц|здани|куча|кўча|buildings?|streets?)/.test(q) &&
    (display || /3\s*[dд]/.test(q)) &&
    (place || /3\s*[dд]|atlas/.test(q))
  )
    return "blocks";
  const twin = /raqamli\s*eg[iy]za[kg]|рақамли\s*эгиза[кг]|digital twin|цифрово[йг] двойник/.test(q);
  const atlas = /(?:^|\s)(?:atlas|атлас)(?:ni|ни|ga|га)?(?:$|[ .!?,])/.test(q);
  const map =
    /(?:^|\s)(?:[xh]arita|харита|карта|karta|map\b)|(?:3|uch|три)\s*[- ]?[dд]\s*(?:karta|xarita|model|карта|харита)/.test(
      q,
    );
  const localStatus =
    place &&
    /(?:bugungi|hozirgi|umumiy|бугунги|ҳозирги)\s+(?:holat|ahvol|ҳолат|аҳвол)|tumani(?:ning)? (?:holat|ahvol)|tuman holat/.test(
      q,
    );
  if (
    twin ||
    atlas ||
    localStatus ||
    (map &&
      (place ||
        /3\s*[dд]|uch d/.test(q) ||
        (/^(?:hamroh[ ,]+)?(?:xarita|harita|karta)(?:ni)?\s/.test(q) && display)))
  )
    return "map";
}

export function atlasResponse(text: string) {
  const tab = atlasIntent(text);
  if (tab === "map")
    return "Xatirchining 69 ta mahallasi xaritada. Mahallani tanlasangiz, oxirgi ishsizlik hisoboti va sanasini ko‘rasiz. Sanasi eski hisobot bugungi holatni tasdiqlamaydi.";
  if (tab === "blocks")
    return "Yangirabot markazidagi 34 ta bino konturi va yo‘llarni ko‘rsatyapman. Qamrov qisman, balandliklar shartli.";
  if (tab === "trend")
    return "Ishsizlik prognozi oynasini ochdim. Hisoblash uchun kamida 30 kunlik davrdagi to‘rtta hisobot kerak.";
  if (tab === "decision")
    return "Bandlik bo‘yicha uchta shartli ssenariyni ochdim. Budjet, xarajat va zaxirani o‘zgartirib natijalarni solishtiring.";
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
