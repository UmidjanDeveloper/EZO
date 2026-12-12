import { describe, it, expect } from "vitest";
import type { GovTask, DistrictPerson } from "@ezo/shared";
import { localDate, priorities, progress, parseTasks, compareYears } from "./brief";

describe("council brief", () => {
  it("uses Tashkent and excludes closed work", () => {
    const d = localDate(new Date("2026-05-01T20:00:00Z"));
    expect(d).toBe("2026-05-02");
    expect(
      priorities(
        [
          { status: "open", due_on: d },
          { status: "done", due_on: d },
          { status: "open", due_on: null },
        ] as GovTask[],
        d,
      ),
    ).toHaveLength(1);
  });
  it("compares the same portion of each year", () => {
    const rows = ["2025-01-01", "2025-12-31", "2026-02-03"].map((done_on) => ({
      status: "done",
      done_on,
    })) as GovTask[];
    expect(compareYears(rows, "2026-03-15").map((r) => r.total)).toEqual([1, 1]);
  });
  it("weights work by target and never guesses location", () => {
    const rows = [
      { area: "Mustaqillik MFY", done: 1, target: 1 },
      { area: "Мустақиллик", done: 1, target: 9 },
      { area: "Mustaqil", done: 3, target: 5 },
    ] as DistrictPerson[];
    expect(progress(rows)).toEqual([{ name: "Mustaqillik", percent: 20 }]);
  });
  it("blocks invalid deadlines and preserves manual assignments", () => {
    expect(parseTasks("Hisobot | Aliyev | 2026-02-30")).toBeNull();
    expect(parseTasks("Hisobot | Aliyev | 2026-02-28")).toEqual([
      { title: "Hisobot", assignee: "Aliyev", due_on: "2026-02-28" },
    ]);
  });
});
