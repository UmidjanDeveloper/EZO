import { it, expect } from "vitest";
import { atlasIntent, budgetMillions, forecast, provenance, scenarios } from "./atlas-model";
it("keeps legislation out of simulation", () => {
  expect(atlasIntent("Qarori asosida bandlik ssenariysi")).toBeUndefined();
  expect(atlasIntent("5 milliard so‘mni bandlikka yo‘naltirsak")).toBe("decision");
  expect(atlasIntent("ishsizlik prognozi")).toBe("trend");
  expect(atlasIntent("ob-havo prognozi")).toBeUndefined();
  expect(budgetMillions("2,5 milliard")).toBe(2500);
  expect(budgetMillions("5 000 million so‘m")).toBe(5000);
});
it("respects reserve and rejects invalid costs", () => {
  expect(scenarios(5000, 50, 10).map((r) => r.jobs)).toEqual([75, 90, 112]);
  expect(scenarios(5000, 0, 0)).toEqual([]);
  expect(scenarios(5000, 50, 100)).toEqual([]);
});
it("requires history, orders dates, bounds percentages", () => {
  expect(forecast([])).toBeUndefined();
  const f = forecast([
    ["2026-01-31", 99],
    ["2026-01-01", 90],
    ["2026-01-11", 93],
    ["2026-01-21", 96],
  ]);
  expect(f?.next).toBe(100);
  expect(f?.day).toBe("2026-03-02");
});
import { readGeo } from "./atlas-geo";
it("accepts street geometry and rejects illegal coordinates", () => {
  const file = (x: number) =>
    JSON.stringify({
      type: "FeatureCollection",
      features: [
        {
          geometry: {
            type: "LineString",
            coordinates: [
              [x, 40],
              [66, 40],
            ],
          },
        },
      ],
    });
  expect(readGeo(file(65))[0].road).toBe(true);
  expect(() => readGeo(file(300))).toThrow();
});

import center from "../../lib/geo/yangirabot.json";
it("keeps the attributed Yangirabot extract readable", () => {
  const shapes = readGeo(JSON.stringify(center));
  expect(shapes.filter((f) => !f.road)).toHaveLength(34);
  expect(shapes.some((f) => f.name === "Zarafshon trakti")).toBe(true);
});

it.each([
  "Hamroh, Xatirchining raqamli egizagini ko‘rsat",
  "Xatirchi tumanining bugungi holatini ko‘rsat",
  "Xatirchining bugungi holati qanday?",
  "3D kartani och",
  "Hamroh, xaritani chiqar",
  "Хатирчи туманининг рақамли эгизагини кўрсат",
  "Xatirchi xaritasi",
])("opens Atlas for %s", (command) => expect(atlasIntent(command)).toBe("map"));
it.each([
  "Raqamli egizak nima?",
  "Xatirchi tumani ob-havosini ko‘rsat",
  "Xatirchi xaritasini Telegramga yubor",
  "Xatirchi xaritasi bo‘yicha 60-sonli qarorni ko‘rsat",
  "Bank kartamni ko‘rsat",
])("does not hijack %s", (command) => expect(atlasIntent(command)).toBeUndefined());

it("says where the map's figures and borders come from", () => {
  const base = { demo: false, sources: ["Bandlik bo‘limi"], newest: "2026-12-14", reported: 69, total: 69, generatedAt: "2026-12-16T08:00:00Z" };
  expect(provenance(base)).toBe(
    "Manba: Bandlik bo‘limi. Chegaralar: hokimiyat bergan mahallalar xaritasi (sxema, aniq koordinata emas).",
  );
  // An old report and a partial one are said so; nothing is filled in.
  const old = provenance({ ...base, newest: "2026-11-01", reported: 12 });
  expect(old).toContain("diqqat: oxirgi hisobot 45 kun oldin (2026-11-01)");
  expect(old).toContain("qamrov 12/69 — qolgan mahallalarda hisobot yo‘q");
  expect(provenance({ ...base, sources: [] })).toContain("Manba: ko‘rsatilmagan");
  // No report: no figures on the map. Sample figures never pass for real ones.
  expect(provenance({ ...base, newest: undefined, reported: 0 })).toMatch(/^Hisobot yuklanmagan: xaritada raqam ko‘rsatilmaydi\./);
  expect(provenance({ ...base, demo: true })).toMatch(/^Namuna raqamlar — haqiqiy hisobot emas\./);
});

const monthly = (values: number[]) =>
  values.map((v, i) => [new Date(Date.UTC(2026, 0, 1) + i * 30 * 86400000).toISOString().slice(0, 10), v] as [string, number]);
it("back-tests the forecast on the mahalla's own past, like the API", () => {
  // The same series and numbers as apps/api/tests/unit/test_twin_forecast.py.
  const steady = forecast(monthly([5, 5.5, 6, 6.5, 7, 7.5, 8, 8.5, 9]))!;
  expect([steady.next, steady.day, steady.checks, steady.mae, steady.naiveMae]).toEqual([9.5, "2026-09-28", 6, 0, 0.5]);
  expect([steady.low, steady.high, steady.confidence]).toEqual([9.5, 9.5, "high"]);
  expect(forecast(monthly([5, 5.5, 6, 6.5, 7, 7.5]))!.confidence).toBe("medium");
  const noisy = forecast(monthly([6, 7, 6, 7, 6, 7, 6]))!;
  expect(noisy.mae! >= noisy.naiveMae!).toBe(true);
  expect([noisy.confidence, noisy.mixed]).toEqual(["low", true]);
  expect(noisy.low! < noisy.high!).toBe(true);
  const short = forecast(monthly([5, 5.2, 5.1, 5.6]))!;
  expect([short.checks, short.low, short.high, short.confidence]).toEqual([1, null, null, "low"]);
});
