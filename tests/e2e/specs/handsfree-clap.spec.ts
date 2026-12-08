import { expect, test } from "@playwright/test";

// Hands-free calling, driven by Chromium's FAKE microphone file with clap-like bursts
// (playwright.config.ts, project "clap"). A SIMULATION: it proves that a clap on the chat
// page opens the voice stage, Optimus answers "Labbay" through the TTS route and then listens,
// without any button press. Only the owner can prove a real clap or snap in a real room.

const SILENT_WAV = (() => {
  const rate = 8000;
  const samples = rate / 2;
  const buffer = Buffer.alloc(44 + samples * 2);
  buffer.write("RIFF", 0);
  buffer.writeUInt32LE(36 + samples * 2, 4);
  buffer.write("WAVEfmt ", 8);
  buffer.writeUInt32LE(16, 16);
  buffer.writeUInt16LE(1, 20);
  buffer.writeUInt16LE(1, 22);
  buffer.writeUInt32LE(rate, 24);
  buffer.writeUInt32LE(rate * 2, 28);
  buffer.writeUInt16LE(2, 32);
  buffer.writeUInt16LE(16, 34);
  buffer.write("data", 36);
  buffer.writeUInt32LE(samples * 2, 40);
  return buffer;
})();

test.setTimeout(120_000);

test("hands-free (simulated microphone file): a clap on the chat page opens the stage, Optimus says «Labbay» and listens", async ({ page }) => {
  const spoken: string[] = [];
  await page.addInitScript(() => localStorage.setItem("ezo-voice-greeting", "off"));
  await page.route("**/api/voice/status", (route) =>
    route.fulfill({ json: { speech_to_text: [], text_to_speech: ["fixture-tts"], realtime: false, max_audio_mb: 10, stores_audio: false, browser_fallback: true } }),
  );
  await page.route("**/api/voice/speak", async (route) => {
    spoken.push((route.request().postDataJSON() as { text: string }).text);
    await route.fulfill({ body: SILENT_WAV, contentType: "audio/wav", headers: { "X-EZO-Voice-Provider": "fixture-tts" } });
  });
  await page.goto("/");
  // No press: the fake microphone's claps are heard on the chat page.
  await expect(page.getByTestId("voice-stage")).toBeVisible({ timeout: 45_000 });
  await expect.poll(() => spoken, { timeout: 15_000 }).toContain("Labbay, eshitaman.");
  // After the answer Optimus listens (browser recognition here: no server recogniser).
  await expect(page.getByTestId("voice-status")).not.toHaveText("Gaplashish uchun robotga bosing", { timeout: 15_000 });
});

test("hands-free can be switched off: then a clap does nothing", async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem("ezo-handsfree", "off"));
  await page.goto("/");
  await page.waitForTimeout(8_000);
  await expect(page.getByTestId("voice-stage")).toHaveCount(0);
});
