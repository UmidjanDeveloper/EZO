import { expect, it } from "vitest";
import { areaTemplate, parseAreas } from "./area-rates";

it("validates a blank template and separates explicit zeros from missing values", () => {
  expect(parseAreas(areaTemplate)).toEqual({ areas: [], errors: [] });
  expect(parseAreas("Mustaqillik MFY\t5,2%\nUyshun\t0\nToshquloq\t")).toEqual({
    areas: [
      { name: "Mustaqillik", percent: 5.2 },
      { name: "Uyshun", percent: 0 },
    ],
    errors: [],
  });
});
it("returns row numbers for unknown, duplicate, invalid and extra columns", () => {
  expect(parseAreas("Mustaqillik;2\nмустақиллик;3\nNoma’lum;7\nUyshun;101\nSangijuman;2;9").errors).toEqual([
    2, 3, 4, 5,
  ]);
});
