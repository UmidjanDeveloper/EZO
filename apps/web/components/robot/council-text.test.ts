import { describe, expect, it } from "vitest";
import { councilText } from "./council-text";

/** Every key, recursively, with functions marked: the three languages must carry the same words. */
function shape(value: unknown): unknown {
  if (typeof value === "function") return "fn";
  if (Array.isArray(value)) return value.map(() => "item");
  if (value && typeof value === "object") return Object.fromEntries(Object.entries(value).map(([k, v]) => [k, shape(v)]));
  return typeof value;
}

describe("council stage words", () => {
  it("has the same keys in Uzbek, Russian and English", () => {
    expect(shape(councilText("ru"))).toEqual(shape(councilText("uz")));
    expect(shape(councilText("en"))).toEqual(shape(councilText("uz")));
  });
  it("fills counts into the spoken report", () => {
    expect(councilText("uz").brief.report.tasks(3, 1)).toContain("3 ta");
    expect(councilText("ru").brief.report.tasks(3, undefined)).toBe("Просроченных поручений: 3. Со сроком сегодня: 0.");
    expect(councilText("en").meeting.save(2)).toBe("Save the minutes and 2 assignments");
  });
});
