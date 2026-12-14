import type { DistrictProject } from "@ezo/shared";
export type View = "tasks" | "compare" | "budget" | "unemployment" | "risk" | "district" | "laws" | "meetings";
export function presentationFor(input: string): View | undefined {
  const q = input.toLowerCase().replace(/[‘’ʻʼ`']/g, "");
  if (/(?:lex\.?uz|qarori|modda|модда|постановлен|decree)/.test(q)) return "laws";
  if (/budje|byudje|бюджет|budget/.test(q)) return "budget";
  if (/ishsizlik|ишсизлик|безработиц|unemployment/.test(q)) return "unemployment";
  if (/muammoli (hudud|mahalla)|ortda qol|проблемн.+район|at.risk/.test(q)) return "risk";
  if (/otgan yil|avvalgi yil|ўтган йил|прошл.+год|last year/.test(q)) return "compare";
  if (/bajarmagan|topshiriq|муддат|просроч|overdue/.test(q)) return "tasks";
  if (/bayonnoma|yigilish|тақвим|календар|совещани|протокол|meeting|agenda/.test(q)) return "meetings";
  if (/(xatirchi|хатирчи|khatirchi).*(holat|korsat|bugun|xarita|ҳолат|харита|состояни|today|map)/.test(q))
    return "district";
}
export function findProject(view: View, projects: DistrictProject[]) {
  const matches = projects.filter((p) => {
    const name = [p.name, ...(p.aliases ?? [])].join(" ").toLowerCase();
    if (view === "budget") return /budje|byudje|budget|бюджет/.test(name);
    if (view === "unemployment") return p.has_unemployment || /ishsizlik|unemployment|ишсизлик|безработиц/.test(name);
    return view === "risk" || view === "district";
  });
  if (view === "unemployment") {
    const available = matches.filter((p) => p.has_unemployment);
    if (available.length === 1) return available[0].id;
  }
  if (view === "risk" || view === "district")
    return matches
      .filter((p) => view !== "risk" || (p.summary?.behind ?? 0) > 0)
      .sort(
        (a, b) =>
          Number(Boolean(a.last_sync_error)) - Number(Boolean(b.last_sync_error)) ||
          (b.summary?.behind ?? 0) - (a.summary?.behind ?? 0) ||
          Number(Boolean(b.has_unemployment)) - Number(Boolean(a.has_unemployment)) ||
          Number(Boolean(b.summary?.target)) - Number(Boolean(a.summary?.target)),
      )[0]?.id;
  return matches.length === 1 ? matches[0].id : undefined;
}

import type { DistrictSnapshot } from "@ezo/shared";
import villages from "../../lib/geo/xatirchi-villages.json";
import { key } from "./brief";

// Never infer unemployment from a job-creation project's completion percentage.
export function rates(snapshot?: Pick<DistrictSnapshot, "tables"> | null) {
  const tables = (snapshot?.tables ?? []).flatMap((table) => {
    const headers = table.columns.map((x) => x.trim().toLowerCase());
    const areas = headers.flatMap((h, i) =>
      /^(?:mahalla|mfy|маҳалла|мфй|neighbourhood|neighborhood)(?: nomi| номи)?$/.test(h) ? [i] : [],
    );
    const fields = headers.flatMap((h, i) =>
      /^(?:ishsizlik(?: darajasi)?|ишсизлик(?: даражаси)?|уровень безработицы|unemployment(?: rate)?)[ ,(]*(?:%|foiz|фоиз)\)?$/.test(
        h,
      )
        ? [i]
        : [],
    );
    return areas.length === 1 && fields.length === 1 ? [{ rows: table.rows, area: areas[0], field: fields[0] }] : [];
  });
  if (tables.length !== 1) return [];
  const { rows, area, field } = tables[0];
  const result = new Map<string, number>();
  for (const row of rows) {
    const label = key(String(row[area]).trim());
    const names = villages.filter((v) => key(v.name) === label || key(v.id) === label);
    if (names.length !== 1) continue;
    const n = String(row[field]).trim().replace(",", ".").replace(/\s*%$/, "");
    if (!/^\d+(?:\.\d+)?$/.test(n) || Number(n) > 100) continue;
    if (result.has(names[0].name)) return [];
    result.set(names[0].name, Number(n));
  }
  return Array.from(result, ([name, percent]) => ({ name, percent })).sort((a, b) => b.percent - a.percent);
}

export function changes(snapshot?: DistrictSnapshot | null) {
  const previous = snapshot?.previous;
  if (!previous?.observed_on || !snapshot?.observed_on || previous.observed_on >= snapshot.observed_on) return [];
  const before = new Map(rates(previous).map((row) => [row.name, row.percent]));
  return rates(snapshot)
    .flatMap((row) => {
      const old = before.get(row.name);
      if (old == null) return [];
      return [{ ...row, delta: Math.round((row.percent - old) * 100) / 100 }];
    })
    .sort((a, b) => b.delta - a.delta);
}
