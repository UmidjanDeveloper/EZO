import { describe, expect, it } from "vitest";
import { CALLED_REPLY, matchWakeWord } from "./handsfree";

describe("matchWakeWord", () => {
  it("hears Optimus's name as recognisers write it", () => {
    for (const heard of ["Optimus", "optimus.", "Aptimus!", "Optimis", "Оптимус", "Аптимус?", "Hey Optimus", "Salom, Optimus"]) {
      expect(matchWakeWord(heard), heard).toBe("");
    }
  });

  it("still wakes to the earlier name, Hamroh", () => {
    for (const heard of ["Hamroh", "hamroh.", "Hamro!", "Xamroh", "xamrox", "Hamrox", "Хамрох", "Хамро?", "Гамрох", "Salom, Hamroh"]) {
      expect(matchWakeWord(heard), heard).toBe("");
    }
  });

  it("returns what was said after the name", () => {
    expect(matchWakeWord("Optimus, bugungi rejam nima?")).toBe("bugungi rejam nima?");
    expect(matchWakeWord("Оптимус какая погода")).toBe("какая погода");
    expect(matchWakeWord("Хамрох какая погода")).toBe("какая погода");
  });

  it("ignores other words and the name deep inside a sentence", () => {
    for (const heard of ["", "Salom", "EZO", "hamrohlik qildi", "optimistik reja", "rezolyutsiya tayyor", "biz bugun yig'ilishda Optimus haqida gaplashdik"]) {
      expect(matchWakeWord(heard), heard).toBeNull();
    }
  });

  it("answers the call in each language", () => {
    expect(CALLED_REPLY.uz).toBe("Labbay, eshitaman.");
    expect(Object.keys(CALLED_REPLY).sort()).toEqual(["en", "ru", "uz"]);
  });
});
