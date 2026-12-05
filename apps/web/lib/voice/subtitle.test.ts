import { describe, expect, it } from "vitest";
import { currentSubtitle, SUBTITLE_MAX_CHARS } from "./subtitle";

describe("currentSubtitle", () => {
  it("shows only the sentence being spoken", () => {
    const first = currentSubtitle("Toshkentda hozir havo sovuq, minus bir daraja. Xatirchida esa ikki daraja iliq");
    expect(first.text).toBe("Xatirchida esa ikki daraja iliq");
  });

  it("keeps the same key while a sentence grows and changes it for the next one", () => {
    const a = currentSubtitle("Bugun havo bulutli bo'ladi");
    const b = currentSubtitle("Bugun havo bulutli bo'ladi, yomg'ir");
    const c = currentSubtitle("Bugun havo bulutli bo'ladi, yomg'ir kutilmaydi. Ertaga quyoshli");
    expect(a.key).toBe(b.key);
    expect(c.key).not.toBe(b.key);
    expect(c.text).toBe("Ertaga quyoshli");
  });

  it("does not split on a dot inside a number", () => {
    expect(currentSubtitle("Kurs 12084.47 so'm bo'ldi").text).toBe("Kurs 12084.47 so'm bo'ldi");
  });

  it("shows the end of a very long sentence, cut at a word", () => {
    const long = "Bu juda uzun jumla ".repeat(20).trim();
    const subtitle = currentSubtitle(long);
    expect(subtitle.text.startsWith("…")).toBe(true);
    expect(subtitle.text.length).toBeLessThanOrEqual(SUBTITLE_MAX_CHARS + 1);
    expect(long.endsWith(subtitle.text.slice(1))).toBe(true);
  });

  it("is empty for an empty reply", () => {
    expect(currentSubtitle("  ")).toEqual({ key: 0, text: "" });
  });
});
