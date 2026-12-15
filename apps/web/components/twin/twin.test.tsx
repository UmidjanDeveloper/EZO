import type { TwinOverview } from "@ezo/shared";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { dictionaries } from "@/lib/i18n/messages";
import { ceiling, frame, parseFigures, parseObjects, ramp, reasonText, sparkline, valueAt } from "./model";
import { AreaPanel, FlatMap, ProblemList, sceneState } from "./TwinPage";

const t = dictionaries.uz.twin;

const twin: TwinOverview = {
  areas: ["Mustaqillik", "Navbahor"],
  indicators: [
    {
      key: "unemployment",
      dates: ["2026-11-01", "2026-12-01"],
      latest: "2026-12-01",
      reported: 2,
      average: 5.5,
      max: { area: "Mustaqillik", value: 9 },
      sources: ["Statistika"],
    },
  ],
  series: {
    unemployment: {
      Mustaqillik: [
        ["2026-11-01", 3],
        ["2026-12-01", 9],
      ],
      Navbahor: [["2026-12-01", 2]],
    },
  },
  features: [
    {
      id: "f1",
      area: "Mustaqillik",
      kind: "gas",
      name: "Gaz tarmog‘i",
      status: "problem",
      note: "Bosim past",
      source: "Hokimlik",
      observed_on: "2026-12-01",
    },
  ],
  problems: [
    {
      area: "Mustaqillik",
      score: 6,
      reasons: [
        { code: "rising", indicator: "unemployment", value: 9, previous: 3, since: "2026-11-01", on: "2026-12-01" },
        { code: "feature", kind: "gas", name: "Gaz tarmog‘i", note: "Bosim past", on: "2026-12-01" },
      ],
    },
  ],
  generated_at: "2026-12-15T08:00:00Z",
};

describe("twin model", () => {
  it("uses the report in force on a day and never interpolates", () => {
    const rows = twin.series.unemployment!.Mustaqillik;
    expect(valueAt(rows, "2026-10-01")).toBeNull();
    expect(valueAt(rows, "2026-11-20")).toEqual(["2026-11-01", 3]);
    const early = frame(twin, "unemployment", "2026-11-15");
    expect([...early.entries()]).toEqual([["Mustaqillik", 3]]);
    expect(ceiling(twin, "unemployment")).toBe(9);
  });

  it("colours calm to alarm and parses Excel pastes in any script", () => {
    expect(ramp(0)).toBe("#16a3b8");
    expect(ramp(1)).toBe("#ef4444");
    const { rows, bad } = parseFigures("Mahalla;Qiymat\nМустақиллик\t4,5\nNavbahor MFY;12%\nAtlantida;3\nGuliston;140", true);
    expect(rows).toEqual([
      { area: "Mustaqillik", value: 4.5 },
      { area: "Navbahor", value: 12 },
    ]);
    expect(bad).toEqual([4, 5]);
    const objects = parseObjects("Guliston;maktab;12-maktab;yaxshi\nUyshun;gaz;Tarmoq;muammo;Bosim past\nSaroy;kosmodrom;X;ok");
    expect(objects.rows.map((r) => [r.area, r.kind, r.status])).toEqual([
      ["Guliston", "school", "ok"],
      ["Uyshun", "gas", "problem"],
    ]);
    expect(objects.bad).toEqual([3]);
    expect(sparkline([["a", 1], ["b", 3]], 100, 20)).toBe("0.0,18.0 100.0,2.0");
  });

  it("explains every flag in words a reader can check", () => {
    expect(reasonText(twin.problems[0].reasons[0], t)).toBe("Ishsizlik 3% → 9% (01.11.2026 dan 01.12.2026 gacha)");
    expect(reasonText(twin.problems[0].reasons[1], t)).toBe("Gaz: Gaz tarmog‘i — muammo (Bosim past)");
  });
});

describe("twin page parts", () => {
  it("colours reported mahallas, dims the rest, and pulses the flagged ones", () => {
    const state = sceneState(twin, "unemployment", "2026-12-01", new Set(["gas"]), null);
    expect(state.areas.Mustaqillik).toEqual({ share: 1, color: "#ef4444" });
    expect(state.areas.Guliston.share).toBeNull();
    expect(state.features).toEqual([{ area: "Mustaqillik", status: "problem" }]);
    const html = renderToStaticMarkup(<FlatMap state={state} choose={() => {}} label="Xatirchi" />);
    expect(html.match(/<path/g)).toHaveLength(69);
    expect(html).toContain("twin-pulse");
  });

  it("lists problems with reasons and opens a mahalla with its history and a question for Hamroh", () => {
    const list = renderToStaticMarkup(<ProblemList problems={twin.problems} t={t} choose={() => {}} />);
    expect(list).toContain("Mustaqillik");
    expect(list).toContain("Ishsizlik 3% → 9%");
    const panel = renderToStaticMarkup(
      <AreaPanel twin={twin} area="Mustaqillik" indicator="unemployment" t={t} manager close={() => {}} removed={() => {}} />,
    );
    expect(panel).toContain("01.11.2026: 3 · 01.12.2026: 9");
    expect(panel).toContain("Bosim past");
    expect(panel).toContain(
      `href="/?ask=${encodeURIComponent("Mustaqillik mahallasida ishsizlik nega 9%? Sabablari va nima qilish kerak?")}"`,
    );
  });
});
