import { describe, expect, it } from "vitest";
import { atlasResponse } from "@/components/robot/atlas-model";
import { atlasCommand, findArea, nextHistory, resolveArea } from "./command";

// The same table as the API's tests/unit/test_atlas_command.py: both routers must agree.
const EXPECTED: [string, string, string?][] = [
  ["Xatirchining raqamli egizagini ko‘rsat", "open_map"],
  ["Hamroh, Xatirchining raqamli egizagini ko‘rsat", "open_map"],
  ["Xatirchining bugungi holati qanday?", "status"],
  ["Xatirchi tumanining bugungi holatini ko‘rsat", "status"],
  ["3D kartani och", "open_map"],
  ["Xaritani chiqar", "open_map"],
  ["Dehqonobodni ko‘rsat", "select_area", "Dehqonobod"],
  ["Eng muammoli mahallalar qaysilar?", "problems"],
  ["Ishsizlik qayerda yuqori?", "indicator"],
  ["Yangirabot ko‘chalarini ko‘rsat", "streets"],
  ["5 milliardni bandlikka ajratsak-chi?", "simulate"],
  ["O‘tgan yil bilan solishtir", "compare"],
  ["Xaritani yop", "close"],
  ["Oldingi mahallaga qayt", "back"],
  ["Endi shu mahalladagi maktablarni ko‘rsat", "objects"],
  ["xatirchini raqamli egizagini korsatvor", "open_map"],
  ["xaritani ochvor", "open_map"],
  ["Hatirchi holati qalay", "status"],
  ["Xatrchining bugungi holati qanaqa", "status"],
  ["xatirchi tumanini bugungi xolati qanaqa", "status"],
  ["ishsizlik qayerda baland", "indicator"],
  ["Хатирчининг рақамли эгизагини кўрсат", "open_map"],
  ["Деҳқонободни кўрсат", "select_area", "Dehqonobod"],
  ["покажи цифровой двойник Хатирчи", "open_map"],
  ["открой карту", "open_map"],
  ["закрой карту", "close"],
  ["где высокая безработица?", "indicator"],
  ["show me the digital twin of Khatirchi", "open_map"],
  ["open the map", "open_map"],
  ["close the map", "close"],
  ["where is unemployment highest?", "indicator"],
];

describe("Atlas commands", () => {
  it.each(EXPECTED)("%s → %s", (text, kind, area) => {
    const command = atlasCommand(text);
    expect(command?.kind).toBe(kind);
    if (area) expect(command?.selected_area).toBe(area);
  });

  it.each([
    "Konstitutsiyaning 5-moddasi",
    "Prezidentning 60-sonli qarori",
    "Bugungi ob-havo qanday?",
    "Samarqandda ob-havo",
    "Raqamli egizak nima?",
    "Xatirchida qanday tarixiy obidalar bor?",
    "Dehqonobod mahallasiga xabar yubor",
    "bank kartamni ko‘rsat",
    "yangi qarorlar",
    "Mehnat kodeksi bo'yicha xaritani ko'rsat",
    "Uyshun mahallasi nega ishlamayapti?",
    "Nima uchun Dehqonobodda xatlov sust?",
  ])("never opens the map for %s", (text) => expect(atlasCommand(text)).toBeUndefined());

  it("needs the word mahalla for names that are everyday words", () => {
    expect(findArea("Yangi qarorlar haqida gapir")).toBeUndefined();
    expect(findArea("Yangi mahallani ko'rsat")).toBe("Yangi");
    expect(findArea("Yangi qurilish mahallasi")).toBe("Yangi qurilish");
    expect(findArea("Mustaqillikni ko‘rsat")).toBe("Mustaqillik");
    expect(findArea("Mustaqillik kuni qachon nishonlanadi")).toBeUndefined();
  });

  it("answers UI commands on the device and leaves the figures to the API", () => {
    expect(atlasResponse("Xaritani yop")).toBe("Xaritani yopdim.");
    expect(atlasResponse("3D kartani och")).toContain("69 ta mahalla");
    for (const text of ["Xatirchining bugungi holati qanday?", "Eng muammoli mahallalar qaysilar?", "Dehqonobodni ko‘rsat"])
      expect(atlasResponse(text)).toBeUndefined();
  });

  it("keeps the mahalla context for 'shu mahalla' and 'oldingi mahalla'", () => {
    let history: string[] = [];
    for (const text of ["Dehqonobodni ko‘rsat", "Uyshun mahallasini ko‘rsat"]) {
      const command = atlasCommand(text)!;
      history = nextHistory(command, history, resolveArea(command, history));
    }
    expect(history).toEqual(["Dehqonobod", "Uyshun"]);
    const schools = atlasCommand("Endi shu mahalladagi maktablarni ko‘rsat")!;
    expect(resolveArea(schools, history)).toBe("Uyshun");
    const back = atlasCommand("Oldingi mahallaga qayt")!;
    expect(resolveArea(back, history)).toBe("Dehqonobod");
    history = nextHistory(back, history);
    expect(history).toEqual(["Dehqonobod"]);
    expect(resolveArea(back, history)).toBeUndefined(); // nothing before it: said, not guessed
  });
});
