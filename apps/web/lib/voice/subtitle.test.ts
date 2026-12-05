import { describe, expect, it } from "vitest";
import { currentSubtitle, subtitleAt, subtitleCues, SUBTITLE_MAX_CHARS } from "./subtitle";

describe("subtitles", () => {
  it("show only the sentence being spoken", () => {
    const first = currentSubtitle("Toshkentda hozir havo sovuq, minus bir daraja. Xatirchida esa ikki daraja iliq");
    expect(first.text).toBe("Xatirchida esa ikki daraja iliq");
  });

  it("keep the same key while a sentence grows and change it for the next one", () => {
    const a = currentSubtitle("Bugun havo bulutli bo'ladi");
    const b = currentSubtitle("Bugun havo bulutli bo'ladi, yomg'ir");
    const c = currentSubtitle("Bugun havo bulutli bo'ladi, yomg'ir kutilmaydi. Ertaga quyoshli");
    expect(a.key).toBe(b.key);
    expect(c.key).not.toBe(b.key);
    expect(c.text).toBe("Ertaga quyoshli");
  });

  it("do not split on a dot inside a number", () => {
    expect(currentSubtitle("Kurs 12084.47 so'm bo'ldi").text).toBe("Kurs 12084.47 so'm bo'ldi");
  });

  it("cut a long sentence into short cues at whole words, the earlier cues stable", () => {
    const long = "Bu juda uzun jumla ".repeat(20).trim();
    const cues = subtitleCues(long);
    expect(cues.length).toBeGreaterThan(1);
    for (const cue of cues) expect(cue.text.length).toBeLessThanOrEqual(SUBTITLE_MAX_CHARS);
    expect(cues.map((cue) => cue.text).join(" ")).toBe(long);
    expect(subtitleCues(`${long} va yana`)[0]).toEqual(cues[0]);
  });

  it("follow a recorded reply by time", () => {
    const reply = "Birinchi gap. Ikkinchi gap. Uchinchi gap.";
    expect(subtitleAt(reply, 0).text).toBe("Birinchi gap.");
    expect(subtitleAt(reply, 1200).text).toBe("Ikkinchi gap.");
    expect(subtitleAt(reply, 60_000).text).toBe("Uchinchi gap.");
  });

  it("are empty for an empty reply", () => {
    expect(currentSubtitle("  ")).toEqual({ key: 0, text: "" });
    expect(subtitleAt("", 500)).toEqual({ key: 0, text: "" });
  });
});
