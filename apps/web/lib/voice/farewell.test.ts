import { describe, expect, it } from "vitest";
import { closesConversation, isFarewell } from "./farewell";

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
    "Йўқ, рахмат", // Uzbek written in Cyrillic by speech recognition
    "Ҳеч нарса керак эмас",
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

describe("closesConversation", () => {
  it("closes on plain thanks answered with a goodbye", () => {
    expect(closesConversation("Рахмат.", "Arzimaydi. Kuningiz xayrli o'tsin!")).toBe(true);
    expect(closesConversation("Katta rahmat", "Arzimaydi, Umidjon. Yaxshi ishlang!")).toBe(true);
  });

  it("stays open when Optimus asks something back or the user says more", () => {
    expect(closesConversation("Rahmat", "Arzimaydi! Yana nima yordam beray?")).toBe(false);
    expect(closesConversation("Rahmat, endi ob-havoni ayt", "Ertaga quyoshli.")).toBe(false);
    expect(closesConversation("Yo'q", "Mayli, bekor qildim.")).toBe(false);
  });
});
