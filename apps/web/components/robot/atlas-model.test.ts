import { it, expect } from "vitest";
import { atlasIntent, budgetMillions, forecast, scenarios } from "./atlas-model";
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
