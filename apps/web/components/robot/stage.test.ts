import { describe, expect, it } from "vitest";
import { moodOf, stageAgentFor } from "./stage";

describe("stageAgentFor", () => {
  it("maps server agents to the six brains", () => {
    expect(stageAgentFor("research")).toBe("research");
    expect(stageAgentFor("presentation")).toBe("document");
    expect(stageAgentFor("schedule")).toBe("chancery");
    expect(stageAgentFor("data_analyst")).toBe("district");
    expect(stageAgentFor("decisions")).toBe("legal_research");
  });
  it("lights Telegram when a message was prepared, and nothing for general answers", () => {
    expect(stageAgentFor("general", true)).toBe("telegram");
    expect(stageAgentFor("general")).toBeUndefined();
    expect(stageAgentFor(null)).toBeUndefined();
  });
});

describe("moodOf", () => {
  it.each(["Bu hazil emas", "Zo‘ravonlikka qarshi choralar", "Vafot etganlik haqidagi guvohnoma"])("keeps %s neutral", text => {
    expect(moodOf(text)).toBeUndefined();
  });
  it("reads laughing, crying, sad and glad replies in Uzbek, Russian and English", () => {
    expect(moodOf("Ha-ha, bu juda kulgili bo‘ldi!")).toBe("laugh");
    expect(moodOf("Xa-xa, yaxshi hazil.")).toBe("laugh");
    expect(moodOf("Marhumga Alloh rahmat qilsin, ta’ziya bildiraman.")).toBe("cry");
    expect(moodOf("Afsuski, bu ma’lumotni topa olmadim.")).toBe("sad");
    expect(moodOf("К сожалению, файл не найден.")).toBe("sad");
    expect(moodOf("Tabriklayman, ajoyib natija!")).toBe("happy");
    expect(moodOf("Great news, the report is ready.")).toBe("happy");
  });
  it("stays neutral for ordinary answers and does not read laughter inside words", () => {
    expect(moodOf("Ertaga Xatirchida havo +12 daraja bo‘ladi.")).toBeUndefined();
    expect(moodOf("Shahar markazida yangi bino quriladi.")).toBeUndefined();
    expect(moodOf("")).toBeUndefined();
  });
});
