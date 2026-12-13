import { expect, it } from "vitest";
import { presentationFor, rates, findProject } from "./presentation";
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
