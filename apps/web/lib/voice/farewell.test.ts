import { describe, expect, it } from "vitest";
import { isFarewell } from "./farewell";

describe("isFarewell", () => {
  it.each([
    "Yo'q, rahmat",
    "Yo‘q rahmat, hech narsa kerak emas",
    "Hozir hech narsa kerakmas",
    "Boshqa narsa kerak emas",
    "Rahmat, bo'ldi",
    "Bo'ldi rahmat",
    "Hozircha shu",
    "Xayr",
    "Suhbatni tugat",
    "No thanks, that's all",
    "Нет, спасибо",
  ])("ends on %s", (text) => {
    expect(isFarewell(text)).toBe(true);
  });

  it.each([
    "Yo'q", // the answer to "Yuboraymi?"
    "Ha, yubor",
    "Rahmat", // just thanks
    "Katta rahmat",
    "Hech narsa kerak emasmi?", // a question
    "Umidga ayt, ertaga soat 9 da yig'ilish, boshqa narsa kerak emas, lekin hammasi kelsin va hisobot ham olib kelishsin",
  ])("keeps listening on %s", (text) => {
    expect(isFarewell(text)).toBe(false);
  });
});
