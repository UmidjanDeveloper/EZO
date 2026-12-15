import type {
  TwinFeatureKind,
  TwinFeatureStatus,
  TwinIndicatorKey,
  TwinOverview,
  TwinReason,
} from "@ezo/shared";
import villages from "@/lib/geo/xatirchi-villages.json";
import { key } from "../robot/brief";

export const INDICATORS: TwinIndicatorKey[] = ["unemployment", "poverty", "tax_arrears", "population", "employment"];
export const KINDS: TwinFeatureKind[] = [
  "school",
  "kindergarten",
  "hospital",
  "clinic",
  "construction",
  "power",
  "gas",
  "water",
  "road",
];
/** Indicators where a larger number is worse: their ramp runs calm → alarm. */
export const WORSE_WHEN_HIGHER: TwinIndicatorKey[] = ["unemployment", "poverty", "tax_arrears"];

type Row = [string, number];

/** The figure in force on ``day``: the latest report on or before it (never interpolated). */
export function valueAt(rows: Row[] | undefined, day: string): Row | null {
  let found: Row | null = null;
  for (const row of rows ?? []) {
    if (row[0] > day) break;
    found = row;
  }
  return found;
}

/** Each mahalla's figure on ``day`` (absent when it had no report by then). */
export function frame(twin: TwinOverview, indicator: TwinIndicatorKey, day: string): Map<string, number> {
  const out = new Map<string, number>();
  for (const [area, rows] of Object.entries(twin.series[indicator] ?? {})) {
    const row = valueAt(rows, day);
    if (row) out.set(area, row[1]);
  }
  return out;
}

/** The highest figure ever reported, so heights stay comparable while history plays. */
export function ceiling(twin: TwinOverview, indicator: TwinIndicatorKey): number {
  let top = 0;
  for (const rows of Object.values(twin.series[indicator] ?? {})) for (const [, v] of rows) top = Math.max(top, v);
  return top;
}

const STOPS: [number, [number, number, number]][] = [
  [0, [22, 163, 184]], // calm teal
  [0.45, [56, 189, 148]],
  [0.7, [250, 204, 21]], // amber
  [1, [239, 68, 68]], // alarm red
];
const GOOD_STOPS: [number, [number, number, number]][] = [
  [0, [71, 85, 105]],
  [1, [56, 189, 248]],
];

/** Colour for a 0…1 share on the indicator's ramp, as #rrggbb. */
export function ramp(share: number, worseWhenHigher = true): string {
  const stops = worseWhenHigher ? STOPS : GOOD_STOPS;
  const t = Math.min(1, Math.max(0, Number.isFinite(share) ? share : 0));
  let i = 1;
  while (i < stops.length - 1 && t > stops[i][0]) i++;
  const [a, ca] = stops[i - 1];
  const [b, cb] = stops[i];
  const k = b === a ? 0 : (t - a) / (b - a);
  const mix = ca.map((c, j) => Math.round(c + (cb[j] - c) * k));
  return "#" + mix.map((c) => c.toString(16).padStart(2, "0")).join("");
}

export const NO_REPORT = "#1e3a4c";

export function fmt(value: number): string {
  return Number.isInteger(value) ? value.toLocaleString("en-US").replace(/,/g, " ") : value.toFixed(1);
}

const byKey = new Map(villages.flatMap((v) => [[key(v.name), v.name] as const, [key(v.id), v.name] as const]));

/** A pasted mahalla name in Latin, Cyrillic, with or without "MFY", to the map's name. */
export function areaName(text: string): string | null {
  return byKey.get(key(text.replace(/^"(.*)"$/, "$1"))) ?? null;
}

function cells(line: string) {
  return line.split(/[;\t]/).map((v) => v.trim().replace(/^"(.*)"$/, "$1"));
}

/** "Mahalla;Value" lines (Excel paste works: tabs and decimal commas). */
export function parseFigures(text: string, percent: boolean) {
  const rows: { area: string; value: number }[] = [];
  const bad: number[] = [];
  const seen = new Set<string>();
  for (const [index, line] of text.replace(/^﻿/, "").split(/\r?\n/).entries()) {
    if (!line.trim()) continue;
    const [name, raw = ""] = cells(line);
    const area = areaName(name);
    if (!area && index === 0 && /^(mahalla|махалля|махалла)$/i.test(name)) continue;
    const number = raw.replace(/\s/g, "").replace(/%$/, "").replace(",", ".");
    const value = Number(number);
    if (!area || seen.has(area) || !/^\d+(?:\.\d+)?$/.test(number) || (percent && value > 100)) {
      bad.push(index + 1);
      continue;
    }
    seen.add(area);
    rows.push({ area, value });
  }
  return { rows, bad };
}

const KIND_WORDS: [RegExp, TwinFeatureKind][] = [
  [/^(maktab|school|школа)/i, "school"],
  [/^(bog.?cha|mtt|kindergarten|детс|детский)/i, "kindergarten"],
  [/^(shifoxona|kasalxona|hospital|больниц)/i, "hospital"],
  [/^(poliklinika|qvp|oilaviy|clinic|поликлин|свп)/i, "clinic"],
  [/^(qurilish|construction|строй|стройка)/i, "construction"],
  [/^(elektr|svet|power|электр)/i, "power"],
  [/^(gaz|gas|газ)/i, "gas"],
  [/^(suv|ichimlik|water|вода|водо)/i, "water"],
  [/^(yo.?l|road|дорог)/i, "road"],
];
const STATUS_WORDS: [RegExp, TwinFeatureStatus][] = [
  [/^(muammo|nosoz|problem|bad|проблем|авар)/i, "problem"],
  [/^(qurilmoqda|qurilish|building|строится)/i, "building"],
  [/^(yaxshi|ok|soz|good|норма|хорош|$)/i, "ok"],
];

const normal = (s: string) => s.replace(/[‘’ʻʼ`']/g, "'");

/** "Mahalla;Type;Name;Status;Note" lines for objects. */
export function parseObjects(text: string) {
  const rows: { area: string; kind: TwinFeatureKind; name: string; status: TwinFeatureStatus; note: string }[] = [];
  const bad: number[] = [];
  const seen = new Set<string>();
  for (const [index, line] of text.replace(/^﻿/, "").split(/\r?\n/).entries()) {
    if (!line.trim()) continue;
    const [place, type = "", name = "", state = "", note = ""] = cells(line);
    const area = areaName(place);
    if (!area && index === 0 && /^(mahalla|махалля|махалла)$/i.test(place)) continue;
    const kind = KIND_WORDS.find(([re]) => re.test(normal(type)))?.[1];
    const status = STATUS_WORDS.find(([re]) => re.test(normal(state)))?.[1];
    const id = `${area}|${kind}|${name}`;
    if (!area || !kind || !status || name.length < 2 || seen.has(id)) {
      bad.push(index + 1);
      continue;
    }
    seen.add(id);
    rows.push({ area, kind, name: name.slice(0, 200), status, note: note.slice(0, 300) });
  }
  return { rows, bad };
}

export const figuresTemplate = "﻿Mahalla;Qiymat\r\n" + villages.map((v) => v.name + ";").join("\r\n");
export const objectsTemplate =
  "﻿Mahalla;Turi;Nomi;Holat;Izoh\r\n" + `${villages[0].name};maktab;1-maktab;yaxshi;\r\n`;

type Words = {
  indicators: Record<TwinIndicatorKey, string>;
  units: Record<TwinIndicatorKey, string>;
  kinds: Record<TwinFeatureKind, string>;
  reason: { high: string; rising: string; feature: string };
};

const fill = (template: string, values: Record<string, string>) =>
  template.replace(/\{(\w+)\}/g, (_, k: string) => values[k] ?? "");

const shortDay = (iso: string) => {
  const [y, mo, d] = iso.split("-");
  return d && mo && y ? `${d}.${mo}.${y}` : iso;
};

/** The one-line, checkable explanation of why a mahalla is flagged. */
export function reasonText(reason: TwinReason, t: Words): string {
  if (reason.code === "feature")
    return fill(t.reason.feature, {
      kind: t.kinds[reason.kind] ?? reason.kind,
      name: reason.name,
      note: reason.note ? ` (${reason.note})` : "",
    });
  const unit = t.units[reason.indicator] === "%" ? "%" : ` ${t.units[reason.indicator]}`;
  if (reason.code === "high")
    return fill(t.reason.high, {
      indicator: t.indicators[reason.indicator],
      value: fmt(reason.value),
      threshold: fmt(reason.threshold),
      unit,
      on: shortDay(reason.on),
    });
  return fill(t.reason.rising, {
    indicator: t.indicators[reason.indicator],
    value: fmt(reason.value),
    previous: fmt(reason.previous),
    unit,
    since: shortDay(reason.since),
    on: shortDay(reason.on),
  });
}

export { fill, shortDay };

/** Sparkline points ("x,y x,y …") for a mahalla's history in a w×h box. */
export function sparkline(rows: Row[], w: number, h: number): string {
  if (!rows.length) return "";
  const values = rows.map(([, v]) => v);
  const lo = Math.min(...values);
  const hi = Math.max(...values);
  const span = hi - lo || 1;
  return rows
    .map(([, v], i) => {
      const x = rows.length === 1 ? w / 2 : (i / (rows.length - 1)) * w;
      const y = h - 2 - ((v - lo) / span) * (h - 4);
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .join(" ");
}
