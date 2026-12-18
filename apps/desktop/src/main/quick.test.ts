import { it, expect, vi } from "vitest";
import { quickCommand } from "./quick";
import { signIn, HAMROH_API } from "./account";

it.each([
  ["Hamroh, YouTube’da Xatirchi haqida video och", { kind: "youtube", query: "Xatirchi haqida video" }],
  ["Yandex ni och va musiqa qo‘y", { kind: "music", query: "" }],
  ["Hamroh, Yandex’da musiqa qo‘y", { kind: "music", query: "" }],
  ["Hamroh Yandeksdan Munojot qo'yib ber", { kind: "music", query: "Munojot" }],
  [
    "Telegramda @example ga yoz: Majlis soat 10 da.",
    { kind: "telegram", username: "example", text: "Majlis soat 10 da." },
  ],
  ["Telegramda @myomega yoz: Salom", { kind: "telegram", username: "myomega", text: "Salom" }],
  ["Word faylini tahlil qil", { kind: "word" }],
  ["Word file ni ochib tahlil qil", { kind: "word" }],
  ["YouTube da film ochma", null],
  ["Telegramda @bad&user yoz: matn", null],
  ["Yandexni och va musiqa qo'yma", null],
])("routes %s", (input, cmd) => expect(quickCommand(input as string)).toEqual(cmd));

it("restricts password submission to the configured Hamroh origin", async () => {
  const send = vi.fn(async () => Response.json({ token: "session" }));
  expect((await signIn("owner", "secret", "", send)).token).toBe("session");
  expect(send).toHaveBeenCalledWith(
    HAMROH_API + "/api/auth/login",
    expect.objectContaining({ method: "POST", redirect: "error" }),
  );
});
it("honours OTP and never treats an error as a token", async () => {
  const result = await signIn("owner", "secret", "", async () =>
    Response.json({ detail: { code: "otp_required" } }, { status: 401 }),
  );
  expect(result.otp).toBe(true);
  expect(result.token).toBeUndefined();
});

it.each([
  ["Hamroh, Telegramda @example ga javob ber", { kind: "telegram", username: "example", text: "" }],
  ["Telegramda @example ga nomimdan javob yoz", { kind: "telegram", username: "example", text: "" }],
  ["Telegram hisobotini ko‘rsat", { kind: "telegramReport" }],
  ["Telegramdan otchot ber", { kind: "telegramReport" }],
  ["Telegramda @example ga javob berma", null],
  ["Hamroh, PDF faylini tahlil qil", { kind: "document", format: "pdf" }],
  ["Excelni tahlil qil", { kind: "document", format: "excel" }],
  ["Hujjatni tahlil qil", { kind: "document", format: "hujjat" }],
])("routes document and Telegram commands: %s", (s, cmd) => expect(quickCommand(String(s))).toEqual(cmd));
