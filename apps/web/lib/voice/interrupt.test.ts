import { describe, expect, it } from "vitest";

import { interruptOf } from "./interrupt";

describe("interruptOf", () => {
  it.each([
    ["Hamroh", "call"],
    ["Hamroh!", "call"],
    ["Hamroh, eshit", "call"],
    ["Hey Hamroh", "call"],
    ["Ҳамроҳ", "call"],
    ["Хамрох", "call"],
    ["Hamrohjon, menga qara", "call"],
    ["to'xta", "stop"],
    ["To‘xta!", "stop"],
    ["Тўхта", "stop"],
    ["Hamroh, to'xta", "stop"],
    ["to'xtang", "stop"],
    ["bas qil", "stop"],
    ["jim bo'l", "stop"],
    ["yetadi", "stop"],
    ["kutib turing", "stop"],
    ["bir daqiqa", "stop"],
    ["bekor qil", "stop"],
    ["Стоп", "stop"],
    ["Хватит", "stop"],
    ["Подожди", "stop"],
    ["Stop", "stop"],
    ["wait", "stop"],
    ["hold on", "stop"],
    ["yo'q unaqa demadim", "correct"],
    ["Yo‘q, unaqa emas", "correct"],
    ["Йўқ, унақа эмас", "correct"],
    ["yo'q, unday emas", "correct"],
    ["men unday demadim", "correct"],
    ["Hamroh, yo'q, unaqa demadim", "correct"],
    ["noto'g'ri tushunding", "correct"],
    ["yo'q, boshqa narsani dedim", "correct"],
    ["Нет, не так", "correct"],
    ["Я не это сказал", "correct"],
    ["That's not what I said", "correct"],
    ["no, I didn't say that", "correct"],
  ])("%s → %s", (heard, kind) => {
    expect(interruptOf(heard)).toBe(kind);
  });

  it.each([
    "",
    "yo'q", // an answer to Hamroh's question, not an interruption
    "ha",
    "rahmat",
    "Hamroh, Xatirchida ishsizlik qancha?", // the next question: the provider answers it
    "Hamroh qayerdasan",
    "Uyshun mahallasini ko'rsat",
    "kutmoqdamiz",
    "bu loyiha juda katta va biz uni to'xtatmasdan davom ettirishimiz kerak deb o'ylayman", // long speech
    "Basharti mablag' yetsa",
  ])("not an interruption: %s", (heard) => {
    expect(interruptOf(heard)).toBeNull();
  });

  it("ignores Hamroh's own voice coming back through the microphone", () => {
    const spoken = "Kutib turing, hisobot tayyorlanmoqda. Hamroh sizga yordam beradi.";
    expect(interruptOf("kutib turing", spoken)).toBeNull();
    expect(interruptOf("Hamroh", spoken)).toBeNull();
    // The owner's own words still count while Hamroh says something else.
    expect(interruptOf("to'xta", spoken)).toBe("stop");
    expect(interruptOf("yo'q unaqa demadim", spoken)).toBe("correct");
  });
});
