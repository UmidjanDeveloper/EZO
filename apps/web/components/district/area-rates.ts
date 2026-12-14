import villages from "@/lib/geo/xatirchi-villages.json";
import { key } from "../robot/brief";
export const areaTemplate = "\uFEFFMahalla;Ishsizlik %\r\n" + villages.map((v) => v.name + ";").join("\r\n");
export const areaCount = villages.length;

// The template allows semicolons and pasted Excel tabs, including decimal commas.
// Blank percentages are missing observations, never a measured zero.
export function parseAreas(source: string) {
  const areas: { name: string; percent: number }[] = [];
  const seen = new Set<string>();
  const errors: number[] = [];
  const lines = source.replace(/^\uFEFF/, "").split(/\r?\n/);
  for (const [index, line] of lines.entries()) {
    if (!line.trim()) continue;
    const cells = line.split(/[;\t]/).map((v) => v.trim().replace(/^"(.*)"$/, "$1"));
    if (index === 0 && cells.length === 2 && /^mahalla$/i.test(cells[0]) && /^ishsizlik\s*%$/i.test(cells[1]))
      continue;
    const label = key(cells[0]);
    const matches = villages.filter((v) => key(v.name) === label || key(v.id) === label);
    const raw = cells[1]?.replace(/\s*%$/, "").replace(",", ".");
    if (
      cells.length !== 2 ||
      matches.length !== 1 ||
      seen.has(matches[0]?.name) ||
      (raw && (!/^\d+(?:\.\d+)?$/.test(raw) || Number(raw) > 100))
    ) {
      errors.push(index + 1);
      continue;
    }
    seen.add(matches[0].name);
    if (raw) areas.push({ name: matches[0].name, percent: Number(raw) });
  }
  return { areas, errors };
}
