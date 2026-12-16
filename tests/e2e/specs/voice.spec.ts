import { expect, test } from "@playwright/test";
import { heardLines, recordHeard } from "./heard";

/**
 * The browser's speech services are replaced with deterministic fakes:
 * the "microphone" hears one sentence, and spoken replies are recorded.
 */
test.beforeEach(async ({ page }) => {
  await recordHeard(page);
  // Hands-free calling has its own spec; here only taps start a turn.
  await page.addInitScript(() => localStorage.setItem("ezo-handsfree", "off"));
  await page.addInitScript(() => {
    // The greeting is tested on its own below; the other tests count Hamroh's replies.
    if (!sessionStorage.getItem("ezo-test-greeting")) localStorage.setItem("ezo-voice-greeting", "off");
    const w = window as unknown as Record<string, unknown>;
    w.__ezoUtterances = ["Salom Hamroh, qalaysan?"];
    w.__ezoSpoken = [];
    w.__ezoLangs = [];
    // Words said over Hamroh while it speaks ("to'xta"), heard by the background keyword watch.
    w.__ezoKeywords = [];
    w.__ezoSpeaking = false;
    w.__ezoCancelled = 0;

    class FakeRecognition {
      lang = "";
      continuous = false;
      interimResults = false;
      onresult: ((event: unknown) => void) | null = null;
      onerror: ((event: unknown) => void) | null = null;
      onend: (() => void) | null = null;
      private timer: number | undefined;
      start() {
        if (this.continuous) {
          // The background keyword watch: hears only words said while Hamroh speaks.
          this.timer = window.setInterval(() => {
            const word = w.__ezoSpeaking ? (w.__ezoKeywords as string[]).shift() : undefined;
            if (word) this.onresult?.({ resultIndex: 0, results: [Object.assign([{ transcript: word }], { isFinal: false })] });
          }, 50);
          return;
        }
        (w.__ezoLangs as string[]).push(this.lang);
        const said = (w.__ezoUtterances as string[]).shift();
        setTimeout(() => {
          if (said) {
            const result = Object.assign([{ transcript: said }], { isFinal: true });
            this.onresult?.({ resultIndex: 0, results: [result] });
          } else {
            this.onerror?.({ error: "no-speech" });
          }
          this.onend?.();
        }, 100);
      }
      stop() {
        this.abort();
      }
      abort() {
        if (this.timer === undefined) return;
        window.clearInterval(this.timer);
        this.timer = undefined;
        this.onend?.();
      }
    }
    w.SpeechRecognition = FakeRecognition;
    w.webkitSpeechRecognition = FakeRecognition;

    const synth = window.speechSynthesis;
    synth.getVoices = () => [];
    // A reply "plays" for __ezoSpeechMs (100 ms unless a test needs time to talk over it).
    let playing: SpeechSynthesisUtterance | null = null;
    synth.cancel = () => {
      const current = playing;
      playing = null;
      w.__ezoSpeaking = false;
      if (current) {
        w.__ezoCancelled = (w.__ezoCancelled as number) + 1;
        current.onend?.(new Event("end") as SpeechSynthesisEvent);
      }
    };
    synth.speak = (utterance: SpeechSynthesisUtterance) => {
      (w.__ezoSpoken as string[]).push(utterance.text);
      playing = utterance;
      w.__ezoSpeaking = true;
      setTimeout(() => {
        if (playing !== utterance) return;
        playing = null;
        w.__ezoSpeaking = false;
        utterance.onend?.(new Event("end") as SpeechSynthesisEvent);
      }, (w.__ezoSpeechMs as number | undefined) ?? 100);
    };
  });
});

test("voice: talk to Hamroh like to a person", async ({ page }) => {
  await page.goto("/");
  await page.getByTestId("mode-voice").click();
  await expect(page.getByTestId("voice-stage")).toBeVisible();
  await expect(page.getByTestId("voice-stage").getByTestId("ezo-humanoid")).toHaveAttribute("data-state", "idle");

  await page.getByTestId("voice-toggle").click();

  // Hamroh heard the sentence, answered, and spoke the answer aloud.
  await expect.poll(() => heardLines(page)).toContain("Salom Hamroh, qalaysan?");
  await expect(page.getByTestId("voice-caption")).toContainText("oflayn rejimda");
  await expect
    .poll(() => page.evaluate(() => (window as unknown as { __ezoSpoken: string[] }).__ezoSpoken.length))
    .toBeGreaterThan(0);
  const spoken = await page.evaluate(() => (window as unknown as { __ezoSpoken: string[] }).__ezoSpoken[0]);
  expect(spoken).toContain("oflayn rejimda");
  expect(spoken).not.toContain("**"); // Markdown is not read aloud

  // It listened again afterwards (hands-free), then stopped on silence.
  await expect(page.getByTestId("voice-status")).toHaveText("Gaplashish uchun robotga bosing");
  const langs = await page.evaluate(() => (window as unknown as { __ezoLangs: string[] }).__ezoLangs);
  expect(langs).toEqual(["uz-UZ", "uz-UZ"]);

  // The spoken exchange is part of the normal chat history.
  await page.getByTestId("mode-text").click();
  await expect(page.getByTestId("message-user")).toContainText("Salom Hamroh, qalaysan?");
  await expect(page.getByTestId("message-assistant")).toContainText("oflayn rejimda");
  await expect(page).toHaveURL(/\/chat\/[0-9a-f-]{36}$/);
});

test("voice: «to'xta» said over Hamroh stops its voice at once and it listens again", async ({ page }) => {
  await page.addInitScript(() => {
    const w = window as unknown as Record<string, unknown>;
    w.__ezoSpeechMs = 20_000; // a long answer
    w.__ezoKeywords = ["Хамрох, бу ҳақида гапириб", "to'xta"]; // chatter naming Hamroh first (not a keyword), then the keyword
  });
  await page.goto("/");
  await page.getByTestId("mode-voice").click();
  await page.getByTestId("voice-toggle").click();

  await expect(page.getByTestId("voice-caption")).toContainText("oflayn rejimda");
  // The keyword cut the 20-second answer short; Hamroh listened again, then went idle on silence.
  await expect.poll(() => page.evaluate(() => (window as unknown as { __ezoCancelled: number }).__ezoCancelled), { timeout: 5_000 }).toBeGreaterThan(0);
  await expect(page.getByTestId("voice-status")).toHaveText("Gaplashish uchun robotga bosing", { timeout: 5_000 });
  const state = await page.evaluate(() => {
    const w = window as unknown as { __ezoLangs: string[]; __ezoKeywords: string[] };
    return { langs: w.__ezoLangs, left: w.__ezoKeywords };
  });
  expect(state.left).toEqual([]); // both phrases were heard; only the keyword interrupted
  expect(state.langs).toEqual(["uz-UZ", "uz-UZ"]); // the question, then listening after "to'xta"
});

test("voice: «Hamroh, menga tarjimon bo'lib ber» interprets between two people, each in their own language", async ({ page }) => {
  await page.addInitScript(() => {
    (window as unknown as { __ezoUtterances: string[] }).__ezoUtterances = [
      "Hamroh, menga tarjimon bo‘lib ber",
      "Bugun havo juda yaxshi",
      "Yes, it is really sunny",
    ];
  });
  // The e2e API has no AI provider; the translation route is answered here (direction checked).
  const asked: { text: string; source: string; target: string }[] = [];
  await page.route("**/api/translation/translate", async (route) => {
    const body = route.request().postDataJSON() as { text: string; source: string; target: string };
    asked.push({ text: body.text, source: body.source, target: body.target });
    const text = body.target === "en" ? "The weather is very nice today" : "Ha, haqiqatan quyoshli";
    await route.fulfill({
      json: { text, source_language: body.source, target_language: body.target, method: "model", quality: { ok: true }, warnings: [], terms: [], provider: "test", model: "test" },
    });
  });
  await page.goto("/");
  await page.getByTestId("mode-voice").click();
  await page.getByTestId("voice-toggle").click();

  const spokenNow = () => page.evaluate(() => (window as unknown as { __ezoSpoken: string[] }).__ezoSpoken);
  await expect.poll(spokenNow).toHaveLength(3);
  // Silence after the last turn leaves the mode on and the last exchange on screen.
  await expect(page.getByTestId("voice-status")).toHaveText("Gaplashish uchun robotga bosing");
  await expect(page.getByTestId("voice-interpreter")).toContainText("UZ ⇄ EN");
  await expect(page.getByTestId("voice-interpretation")).toContainText("Yes, it is really sunny");
  await expect(page.getByTestId("voice-interpretation")).toContainText("Ha, haqiqatan quyoshli");
  expect(asked).toEqual([
    { text: "Bugun havo juda yaxshi", source: "uz", target: "en" },
    { text: "Yes, it is really sunny", source: "en", target: "uz" },
  ]);
  expect(await spokenNow()).toEqual([
    expect.stringContaining("Tarjimon rejimi yoqildi"),
    "The weather is very nice today",
    "Ha, haqiqatan quyoshli",
  ]);
  // The browser recogniser listened for the side whose turn it was.
  const langs = await page.evaluate(() => (window as unknown as { __ezoLangs: string[] }).__ezoLangs);
  expect(langs.slice(0, 4)).toEqual(["uz-UZ", "uz-UZ", "en-US", "uz-UZ"]);
  // Stop ends the mode (the spoken stop phrase is covered by the unit tests).
  await page.getByTestId("voice-interpreter-stop").click();
  await expect(page.getByTestId("voice-interpreter")).toHaveCount(0);
  await expect.poll(spokenNow).toContain("Tarjimon rejimi o‘chirildi.");
});

test("voice: Hamroh greets aloud once when the stage opens, and the greeting can be turned off", async ({ page }) => {
  await page.addInitScript(() => {
    sessionStorage.setItem("ezo-test-greeting", "1");
    if (!localStorage.getItem("ezo-greeting-test-started")) {
      localStorage.setItem("ezo-greeting-test-started", "1");
      localStorage.setItem("ezo-voice-greeting", "on");
    }
  });
  await page.goto("/");
  await page.getByTestId("mode-voice").click();
  const spokenNow = () => page.evaluate(() => (window as unknown as { __ezoSpoken: string[] }).__ezoSpoken);
  await expect.poll(spokenNow).toEqual(["Salom! Men Hamroh. Gaplashish uchun menga bosing — yoki chapak chaling."]);
  await expect(page.getByTestId("voice-greeting")).toContainText("Salom! Men Hamroh.");
  // It does not start listening by itself.
  await expect(page.getByTestId("voice-status")).toHaveText("Gaplashish uchun robotga bosing");

  // Once per page: leaving and reopening the stage stays quiet.
  await page.getByTestId("mode-text").click();
  await page.getByTestId("mode-voice").click();
  await page.waitForTimeout(500);
  expect(await spokenNow()).toHaveLength(1);

  // Turned off in the stage settings, a new visit is silent.
  await page.getByTestId("voice-settings").locator(":scope > summary").click();
  await page.getByTestId("voice-greeting-toggle").uncheck();
  await page.reload();
  await page.getByTestId("mode-voice").click();
  await page.waitForTimeout(800);
  expect(await spokenNow()).toEqual([]);
});

test("voice: the composer microphone opens voice mode", async ({ page }) => {
  await page.goto("/");
  await page.getByTestId("composer-voice").click();
  await expect(page.getByTestId("voice-stage")).toBeVisible();
});

test("voice: immersive neural stage fills the viewport, has no camera and keeps clap available", async ({ page }) => {
  await page.goto("/");
  await page.getByTestId("mode-voice").click();
  await expect(page.getByTestId("voice-stage").getByTestId("ezo-humanoid")).toHaveAttribute("data-style", "neural");
  await expect(page.getByTestId("voice-stage").getByTestId("ezo-humanoid")).toHaveAttribute("data-scene", "agents");
  await page.getByTestId("voice-settings").locator(":scope > summary").click();
  await expect(page.getByTestId("camera-toggle")).toHaveCount(0);
  await page.getByTestId("voice-handsfree-toggle").uncheck();
  await expect(page.getByTestId("clap-toggle")).toBeEnabled();
  await expect(page.getByTestId("voice-frame")).toHaveCount(0);
  await page.getByTestId("voice-settings").locator(":scope > summary").click();
  for (const viewport of [{ width: 1440, height: 900 }, { width: 390, height: 844 }]) {
    await page.setViewportSize(viewport);
    const scene = await page.getByTestId("voice-scene").boundingBox();
    const controls = await page.getByTestId("voice-controls").boundingBox();
    expect(scene).not.toBeNull(); expect(controls).not.toBeNull();
    expect(scene!.x).toBe(0); expect(scene!.y).toBe(0);
    expect(scene!.width).toBe(viewport.width);
    expect(scene!.height).toBe(viewport.height);
    expect(controls!.y).toBeGreaterThan(viewport.height * 0.6);
    await expect(page.getByTestId("camera-toggle")).not.toBeVisible();
    await expect(page.getByTestId("voice-sensor-status")).toBeVisible();
  }
  await page.keyboard.press("Escape");
  await expect(page.getByTestId("voice-stage")).toHaveCount(0);
  await expect(page.getByTestId("mode-voice")).toBeVisible();
});
