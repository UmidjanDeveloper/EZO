import { expect, test, type Page } from "@playwright/test";
import { heardLines, recordHeard } from "./heard";

// The spoken greeting on opening the stage has its own test (voice.spec.ts); here it would
// add an extra utterance to every count.
test.beforeEach(async ({ page }) => {
  await recordHeard(page);
  await page.addInitScript(() => localStorage.setItem("ezo-voice-greeting", "off"));
  // The fake microphone here speaks; hands-free calling (its own spec) would hear it too.
  await page.addInitScript(() => localStorage.setItem("ezo-handsfree", "off"));
});


/**
 * Server voice (e.g. VoiceStudio or OpenAI behind Hamroh's /api/voice): the microphone is a
 * synthetic tone that "speaks" briefly and then goes quiet; the voice API is mocked.
 */

function silentWav(seconds: number): Buffer {
  const rate = 8000;
  const samples = Math.round(rate * seconds);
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
}

/** Every state the figure, its frame and the status line went through, in order. */
const sequence = (page: Page) => page.evaluate(() => (window as unknown as { __ezoSequence: string[] }).__ezoSequence);

async function fakeMicrophoneAndBrowserSpeech(page: Page) {
  await page.addInitScript(() => {
    const w = window as unknown as Record<string, unknown>;
    w.__ezoSpoken = [];
    // Short states (recognizing lasts as long as the transcription) are easy to miss on a
    // slow machine, so the page records every state change and the test checks the order.
    const sequence: string[] = [];
    w.__ezoSequence = sequence;
    const push = (entry: string) => sequence[sequence.length - 1] !== entry && sequence.push(entry);
    const name = (node: Node) =>
      node instanceof Element ? node.closest("[data-testid]")?.getAttribute("data-testid") ?? node.tagName.toLowerCase() : "";
    new MutationObserver((records) => {
      for (const record of records) {
        if (record.type === "attributes" && record.target instanceof Element) {
          const value = record.target.getAttribute("data-state");
          if (value) push(`${name(record.target)}${record.target.tagName === "svg" ? ":frame" : ""}=${value}`);
        } else if (record.target.parentElement?.closest('[data-testid="voice-status"]') || (record.target as Element).getAttribute?.("data-testid") === "voice-status") {
          const text = record.target.textContent?.trim();
          if (text) push(`status=${text}`);
        }
      }
    }).observe(document, { subtree: true, attributes: true, attributeFilter: ["data-state"], childList: true, characterData: true });
    w.__ezoBrowserHeard = ["Salom, brauzer orqali gapiryapman"];
    navigator.mediaDevices.getUserMedia = async () => {
      const context = new AudioContext();
      await context.resume();
      const oscillator = context.createOscillator();
      const gain = context.createGain();
      gain.gain.setValueAtTime(0.6, context.currentTime);
      gain.gain.setValueAtTime(0, context.currentTime + 0.7); // "speech" for 0.7 s, then silence
      const destination = context.createMediaStreamDestination();
      oscillator.connect(gain).connect(destination);
      oscillator.start();
      return destination.stream;
    };
    class FakeRecognition {
      lang = "";
      onresult: ((event: unknown) => void) | null = null;
      onerror: ((event: unknown) => void) | null = null;
      onend: (() => void) | null = null;
      continuous = false;
      interimResults = false;
      start() {
        const said = (w.__ezoBrowserHeard as string[]).shift();
        setTimeout(() => {
          if (said) this.onresult?.({ resultIndex: 0, results: [Object.assign([{ transcript: said }], { isFinal: true })] });
          else this.onerror?.({ error: "no-speech" });
          this.onend?.();
        }, (w.__ezoRecognitionDelay as number | undefined) ?? 100);
      }
      stop() {}
      abort() {}
    }
    w.SpeechRecognition = FakeRecognition;
    w.webkitSpeechRecognition = FakeRecognition;
    const synth = window.speechSynthesis;
    synth.getVoices = () => [];
    synth.cancel = () => undefined;
    synth.speak = (utterance: SpeechSynthesisUtterance) => {
      (w.__ezoSpoken as string[]).push(utterance.text);
      setTimeout(() => utterance.onend?.(new Event("end") as SpeechSynthesisEvent), 100);
    };
  });
  await page.route("**/api/voice/status", (route) =>
    route.fulfill({
      json: {
        speech_to_text: ["voicestudio"],
        text_to_speech: ["voicestudio"],
        realtime: false,
        max_audio_mb: 10,
        stores_audio: false,
        browser_fallback: true,
      },
    }),
  );
}

test("server voice: record, transcribe, answer, speak; tap to interrupt", async ({ page }) => {
  await fakeMicrophoneAndBrowserSpeech(page);
  const transcripts = ["Salom Hamroh, qalaysan?", ""];
  let uploads = 0;
  let speakRequests = 0;
  await page.route("**/api/voice/transcribe", async (route) => {
    uploads += 1;
    const body = route.request().postDataBuffer() ?? Buffer.alloc(0);
    expect(body.includes(Buffer.from('name="audio"'))).toBe(true);
    await new Promise((resolve) => setTimeout(resolve, 700)); // a real recogniser takes a moment
    await route.fulfill({ json: { text: transcripts.shift() ?? "", language: "uz", provider: "voicestudio", attempts: [] } });
  });
  await page.route("**/api/voice/speak", async (route) => {
    speakRequests += 1;
    await route.fulfill({ body: silentWav(4), contentType: "audio/wav", headers: { "X-EZO-Voice-Provider": "voicestudio" } });
  });

  await page.goto("/");
  await page.getByTestId("mode-voice").click();
  const stage = page.getByTestId("voice-stage");
  await expect(stage).toHaveAttribute("data-engine", "server");
  const chatRequest = page.waitForRequest((request) => request.url().includes("/api/chat/stream"));
  await page.getByTestId("voice-toggle").click();
  await expect(page.getByTestId("voice-status")).toHaveText("Tinglayapman…");
  await expect.poll(() => heardLines(page), { timeout: 15_000 }).toContain("Salom Hamroh, qalaysan?");
  // Listening → recognizing (the recording ended; the server is turning it into words: an
  // honest in-between state) → thinking, in that order, on the figure and the words.
  const seen = await sequence(page);
  const order = (entries: string[]) => entries.map((entry) => seen.indexOf(entry));
  expect(seen).toEqual(expect.arrayContaining(["ezo-humanoid=listening", "ezo-humanoid=recognizing", "ezo-humanoid=thinking"]));
  expect(order(["ezo-humanoid=listening", "ezo-humanoid=recognizing", "ezo-humanoid=thinking"])).toEqual(
    order(["ezo-humanoid=listening", "ezo-humanoid=recognizing", "ezo-humanoid=thinking"]).sort((a, b) => a - b),
  );
  await expect(stage.getByTestId("voice-frame")).toHaveCount(0); // reference profile intentionally has no ring
  await expect(stage.getByTestId("ezo-humanoid")).toHaveAttribute("data-style", "neural");
  expect(seen.indexOf("status=Tinglayapman…")).toBeLessThan(seen.indexOf("status=Eshitganimni matnga aylantiryapman…"));
  // The measured speaking time travels with the voice message (the fake microphone speaks 0.7 s).
  const sent = (await chatRequest).postDataJSON() as { channel: string; speech_seconds: number; language_hint?: string };
  expect(sent.channel).toBe("voice");
  expect(sent.language_hint).toBe("uz"); // the language the recogniser heard
  expect(sent.speech_seconds).toBeGreaterThan(0.3);
  expect(sent.speech_seconds).toBeLessThan(1.2);
  await expect(page.getByTestId("voice-caption")).toContainText("oflayn rejimda");
  await expect(stage.getByTestId("ezo-humanoid")).toHaveAttribute("data-state", "speaking");
  expect(speakRequests).toBe(1);
  // The volume slider is applied to the real playback element.
  await page.getByTestId("voice-settings").locator(":scope > summary").click();
  await page.getByTestId("voice-volume").fill("0.4");
  await page.getByTestId("voice-settings").locator(":scope > summary").click();
  expect(await page.evaluate(() => localStorage.getItem("ezo-voice-volume"))).toBe("0.4");

  // Barge-in: tap the robot while Hamroh speaks → it stops and listens. Listening lasts only
  // as long as the fake microphone "speaks", so the recorded states are checked, not a poll.
  const beforeTap = (await sequence(page)).length;
  await stage.getByRole("button", { name: "Gapiryapman… (bo‘lish uchun bosing)" }).click();
  await expect.poll(async () => (await sequence(page)).slice(beforeTap)).toContain("status=Tinglayapman…");
  await expect(page.getByTestId("voice-status")).toHaveText("Gaplashish uchun robotga bosing", { timeout: 10_000 });
  expect(uploads).toBe(2);
  const browserSpoken = await page.evaluate(() => (window as unknown as { __ezoSpoken: string[] }).__ezoSpoken);
  expect(browserSpoken).toEqual([]); // the server voice spoke, not the browser
});

test("server voice failure falls back to the browser for listening and speaking", async ({ page }) => {
  await fakeMicrophoneAndBrowserSpeech(page);
  await page.addInitScript(() => {
    (window as unknown as Record<string, unknown>).__ezoRecognitionDelay = 1500;
  });
  await page.route("**/api/voice/transcribe", (route) =>
    route.fulfill({ status: 502, json: { error: { code: "voice_failed", message: "No voice provider could handle the request." } } }),
  );
  await page.route("**/api/voice/speak", (route) =>
    route.fulfill({ status: 502, json: { error: { code: "voice_failed", message: "down" } } }),
  );

  await page.goto("/");
  await page.getByTestId("mode-voice").click();
  await page.getByTestId("voice-toggle").click();

  // The stage shows only the humanoid; the fallback notice is announced to screen readers.
  await expect(page.getByRole("status").filter({ hasText: "Server ovozi hozir ishlamayapti" })).toBeAttached({ timeout: 10_000 });
  await expect(page.getByTestId("voice-stage")).toHaveAttribute("data-engine", "browser");
  // After answering, Hamroh listens again (hands-free) and clears the heard line, so check the
  // lasting record: the browser-heard sentence became the conversation, and the reply caption
  // returns once that second listen ends in silence.
  await expect(page.getByRole("link", { name: "Salom, brauzer orqali gapiryapman" })).toBeVisible();
  await expect(page.getByTestId("voice-caption")).toContainText("oflayn rejimda", { timeout: 10_000 });
  await expect
    .poll(() => page.evaluate(() => (window as unknown as { __ezoSpoken: string[] }).__ezoSpoken.length))
    .toBeGreaterThan(0); // the reply was read by the browser voice after the server voice failed
});

test("auto language: Hamroh hears Russian and answers with a Russian voice", async ({ page }) => {
  await fakeMicrophoneAndBrowserSpeech(page);
  const transcribeFields: string[] = [];
  const spokenLanguages: (string | null)[] = [];
  await page.route("**/api/voice/transcribe", async (route) => {
    const body = (route.request().postDataBuffer() ?? Buffer.alloc(0)).toString("latin1");
    transcribeFields.push(body.includes('name="language"') ? "language" : "auto");
    const first = transcribeFields.length === 1;
    await route.fulfill({
      json: { text: first ? "Привет, как дела?" : "", language: first ? "ru" : null, provider: "openai", attempts: [] },
    });
  });
  await page.route("**/api/voice/speak", async (route) => {
    spokenLanguages.push((route.request().postDataJSON() as { language: string | null }).language);
    await route.fulfill({ body: silentWav(1), contentType: "audio/wav", headers: { "X-EZO-Voice-Provider": "openai" } });
  });

  await page.goto("/");
  await page.getByTestId("mode-voice").click();
  await page.getByTestId("voice-settings").locator(":scope > summary").click();
  await expect(page.getByRole("button", { name: "Auto" })).toHaveAttribute("aria-pressed", "true"); // the default
  const chatRequest = page.waitForRequest((request) => request.url().includes("/api/chat/stream"));
  await page.getByTestId("voice-toggle").click();

  await expect.poll(() => heardLines(page), { timeout: 10_000 }).toContain("Привет, как дела?");
  const sent = (await chatRequest).postDataJSON() as { language_hint?: string };
  expect(sent.language_hint).toBe("ru");
  await expect.poll(() => spokenLanguages).toEqual(["ru"]);
  expect(transcribeFields[0]).toBe("auto"); // no language forced on the recogniser
});
