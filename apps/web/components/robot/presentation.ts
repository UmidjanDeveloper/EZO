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
  if (/bayonnoma|yigilishlar|протокол|meeting minutes/.test(q)) return "meetings";
  if (/(xatirchi|хатирчи|khatirchi).*(holat|korsat|bugun|xarita|ҳолат|харита|состояни|today|map)/.test(q))
    return "district";
}
export function findProject(view: View, projects: DistrictProject[]) {
  const matches = projects.filter((p) => {
    const name = [p.name, ...(p.aliases ?? [])].join(" ").toLowerCase();
    if (view === "budget") return /budje|byudje|budget|бюджет/.test(name);
    if (view === "unemployment") return /ishsizlik|unemployment|ишсизлик|безработиц/.test(name);
    return view === "risk" || view === "district";
  });
  if (view === "risk" || view === "district")
    return matches.sort((a, b) => (b.summary?.behind ?? 0) - (a.summary?.behind ?? 0))[0]?.id;
  return matches.length === 1 ? matches[0].id : undefined;
}

import type { DistrictSnapshot } from "@ezo/shared";
import villages from "../../lib/geo/xatirchi-villages.json";
import { key } from "./brief";

// Never infer unemployment from a job-creation project's completion percentage.
export function rates(snapshot?: DistrictSnapshot | null) {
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
