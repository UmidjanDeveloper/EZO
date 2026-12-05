import { describe, expect, it } from "vitest";
import { CALLED_REPLY, matchWakeWord } from "./handsfree";

describe("matchWakeWord", () => {
  it("hears EZO's name as recognisers write it", () => {
    for (const heard of ["EZO", "Ezo.", "ezo!", "E zo", "Ezoo", "Izo", "Эзо", "Изо?", "Hey EZO", "Salom, Ezo"]) {
      expect(matchWakeWord(heard), heard).toBe("");
    }
  });

  it("returns what was said after the name", () => {
    expect(matchWakeWord("EZO, bugungi rejam nima?")).toBe("bugungi rejam nima?");
    expect(matchWakeWord("Эзо какая погода")).toBe("какая погода");
  });

  it("ignores other words and the name deep inside a sentence", () => {
    for (const heard of ["", "Salom", "rezolyutsiya tayyor", "mezon", "biz bugun yig'ilishda EZO haqida gaplashdik"]) {
      expect(matchWakeWord(heard), heard).toBeNull();
    }
  });

  it("answers the call in each language", () => {
    expect(CALLED_REPLY.uz).toBe("Labbay, eshitaman.");
    expect(Object.keys(CALLED_REPLY).sort()).toEqual(["en", "ru", "uz"]);
  });
});
