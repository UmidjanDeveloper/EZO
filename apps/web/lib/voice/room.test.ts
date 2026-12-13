import { describe, expect, it } from "vitest";
import { cancelsOrder, isAddressed, latePrompt, mentionsHamroh } from "./room";

describe("words meant for Hamroh", () => {
  it.each(["Hamroh, bugungi topshiriqlarni ayt", "Xamrox qani", "Хамрох, эшитяпсанми?", "hamrohjon yordam ber", "EZO, ob-havo"])(
    "hears its name in %s",
    (text) => expect(mentionsHamroh(text)).toBe(true),
  );

  it.each(["Hamrohlik qilib yuboring", "Choy olib keling", "Ertaga majlis bor", "hamrohimiz kelmadi"])(
    "does not read %s as a call",
    (text) => expect(mentionsHamroh(text)).toBe(false),
  );

  it("answers everything outside the noisy-room mode", () => {
    expect(isAddressed({ focus: false, heard: "Choy olib keling", now: 100_000, followUntil: 0 })).toBe(true);
  });

  it("in the noisy-room mode answers its name or a follow-up, not the room", () => {
    const base = { focus: true, now: 100_000 };
    expect(isAddressed({ ...base, heard: "Choy olib keling", followUntil: 90_000 })).toBe(false);
    expect(isAddressed({ ...base, heard: "Hamroh, choy olib kelsinlar", followUntil: 90_000 })).toBe(true);
    expect(isAddressed({ ...base, heard: "Yana bittasini ham ko'r", followUntil: 110_000 })).toBe(true);
    expect(isAddressed({ ...base, heard: "", followUntil: 0 })).toBe(true);
  });
});

describe("cancelling an order", () => {
  it.each(["To'xta", "bekor qil", "Kerak emas", "отмена", "stop", "Тўхта"])("%s cancels", (text) => expect(cancelsOrder(text)).toBe(true));

  it.each(["To'xtatmang, davom eting", "Bu ishni bekor qilib bo'lmaydi deb aytgan edingiz, nega shunday bo'ldi?", "Yaxshi"])(
    "%s does not cancel",
    (text) => expect(cancelsOrder(text)).toBe(false),
  );

  it("a late result is said as the earlier order's answer", () => {
    const text = latePrompt("Bugun 3 ta topshiriq bor.");
    expect(text).toContain("Avvalgi buyrug'ingiz bo'yicha");
    expect(text).toContain("Bugun 3 ta topshiriq bor.");
  });
});
