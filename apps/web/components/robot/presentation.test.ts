import { expect, it } from "vitest";
import { resolveStage, presentationFor, rates, findProject, changes } from "./presentation";
import type { DistrictSnapshot, DistrictProject } from "@ezo/shared";
it.each([
  ["Qaysi mahallalarda ishsizlik yuqori?", "unemployment"],
  ["Budjet ijrosi qanday?", "budget"],
  ["Qaysi rahbarlar topshiriqni bajarmagan?", "tasks"],
  ["Prezidentning 60-sonli qarorini tushuntir", "laws"],
  ["O‘tgan yil bilan solishtir", "compare"],
  ["Muammoli hududlarni ko‘rsat", "risk"],
  ["Hamroh, Xatirchining bugungi holatini ko‘rsat", "district"],
])("%s", (input, view) => expect(presentationFor(input)).toBe(view));
it("requires one unambiguous rate column and unique districts", () => {
  const table = {
    columns: ["Mahalla", "Ishsizlik darajasi (%)"],
    rows: [
      ["Mustaqillik MFY", "5,2%"],
      ["Unknown", "12"],
    ],
  };
  const snapshot = { tables: [table] } as DistrictSnapshot;
  expect(rates(snapshot)).toEqual([{ name: "Mustaqillik", percent: 5.2 }]);
  table.columns[1] = "Reja ijrosi %";
  expect(rates(snapshot)).toEqual([]);
  table.columns[1] = "Ishsizlik %";
  table.rows.push(["мустақиллик", "10"]);
  expect(rates(snapshot)).toEqual([]);
});
it("does not select an unrelated or ambiguous project", () => {
  const p = { id: "1", name: "Budjet" } as DistrictProject;
  expect(findProject("budget", [p, p])).toBeUndefined();
  expect(findProject("unemployment", [p])).toBeUndefined();
});

it("compares only named matching areas on distinct observation days", () => {
  const table = (n: number) => [{ name: "MFY", columns: ["Mahalla", "Ishsizlik, %"], rows: [["Mustaqillik", n]] }];
  const snapshot = {
    format: "platform",
    title: "Bandlik",
    source: "test",
    time: "",
    indicators: [],
    pages: {},
    tables: table(4.7),
    observed_on: "2026-12-12",
    previous: { time: "", indicators: [], tables: table(5.2), observed_on: "2026-12-11" },
  } as DistrictSnapshot;
  expect(changes(snapshot)).toEqual([{ name: "Mustaqillik", delta: -0.5, percent: 4.7 }]);
  expect(changes({ ...snapshot, observed_on: "2026-12-11" })).toEqual([]);
  expect(findProject("unemployment", [{ id: "1", name: "Bandlik", has_unemployment: true } as DistrictProject])).toBe(
    "1",
  );
});

it.each([
  "Xatirchida oxirgi qabul qilingan qarorlarni ko‘rsat",
  "Budjet haqidagi PQ-60",
  "5-bandni izohla",
  "Хатирчидаги охирги қарорлар",
  "Lex uz hujjatlari",
  "Prezident farmonlari",
])("routes %s to legislation before district analytics", input => {
  expect(presentationFor(input)).toBe("laws");
});

it("does not infer geography from a legal reply or offer to search Xatirchi", () => {
  const reply = "Oxirgi qabul qilingan qarorlar ko‘p. Xatirchi tumaniga tegishli hujjatlarni qidiraymi?";
  for (const agent of [undefined, "legal_research"] as const)
    expect(resolveStage(undefined, agent, reply, false).agent).toBe("legal_research");
  expect(resolveStage("laws", "district", reply, false).agent).toBe("legal_research");
  expect(resolveStage("district", "legal_research", reply, true).view).toBe("laws");
  expect(resolveStage(undefined, undefined, "Xatirchida havo yaxshi", false).agent).toBeUndefined();
  expect(presentationFor("Barqaror budjet")).toBe("budget");
});

it.each([
  "Bu masalada qaror sizniki.",
  "Ertaga qaror qilamiz, kelishdikmi?",
  "Qonuniy yo‘l bilan hal qilamiz.",
  "Это вполне законно.",
])("keeps everyday %s off the Lex.uz panel", text => {
  expect(presentationFor(text)).toBeUndefined();
  expect(resolveStage(undefined, undefined, text, false).agent).toBeUndefined();
});

it.each([
  "Prezident qarorini tushuntir",
  "Vazirlar Mahkamasining yangi qarori",
  "60-sonli qaror nima deydi?",
  "Mehnat qonuni 4-modda",
  "Президент қарори",
])("still opens Lex.uz for the act in %s", text => {
  expect(presentationFor(text)).toBe("laws");
});
