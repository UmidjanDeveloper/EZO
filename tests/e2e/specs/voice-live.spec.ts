import { expect, test, type Page } from "@playwright/test";

/**
 * Live conversation (Gemini Live, after the ElevenLabs agent declines) in a real browser: the API and Google's socket are
 * mocked (no key, no cost), the microphone is a tone whose loudness the test controls.
 * Proves: connect → greet → Hamroh speaks → the user talks over it → Hamroh stops at once and
 * the user's words stream to Gemini → a tool call runs Hamroh on the server → hang-up.
 */

test.beforeEach(async ({ page }) => {
  await page.addInitScript(() => {
    localStorage.setItem("ezo-voice-greeting", "off");
    localStorage.setItem("ezo-handsfree", "off");
  });
});

/** 24 kHz 16-bit PCM tone, base64 — what Gemini sends as its voice. */
function toneBase64(seconds: number): string {
  const rate = 24_000;
  const samples = Math.round(rate * seconds);
  const buffer = Buffer.alloc(samples * 2);
  for (let i = 0; i < samples; i++) buffer.writeInt16LE(Math.round(Math.sin((2 * Math.PI * 220 * i) / rate) * 8000), i * 2);
  return buffer.toString("base64");
}

async function fakeMicrophone(page: Page) {
  await page.addInitScript(() => {
    const w = window as unknown as Record<string, unknown>;
    navigator.mediaDevices.getUserMedia = async () => {
      const context = new AudioContext();
      await context.resume();
      const oscillator = context.createOscillator();
      const gain = context.createGain();
      gain.gain.value = 0; // a quiet room until the test "speaks"
      const destination = context.createMediaStreamDestination();
      oscillator.connect(gain).connect(destination);
      oscillator.start();
      w.__ezoMicGain = gain;
      return destination.stream;
    };
    w.__ezoSpeak = (on: boolean) => {
      const gain = w.__ezoMicGain as GainNode | undefined;
      if (gain) gain.gain.value = on ? 0.6 : 0;
    };
  });
}

test("live voice: Hamroh stops as soon as the user talks over it, tools run through Hamroh", async ({ page }) => {
  await fakeMicrophone(page);
  await page.route("**/api/voice/status", (route) =>
    route.fulfill({
      json: {
        speech_to_text: [],
        text_to_speech: [],
        realtime: true,
        realtime_providers: ["elevenlabs", "gemini"],
        realtime_max_minutes: 15,
        max_audio_mb: 10,
        stores_audio: false,
        browser_fallback: true,
      },
    }),
  );
  // The owner's ElevenLabs agent is tried first; here it is not set up, so Gemini takes over.
  let agentStarts = 0;
  await page.route("**/api/voice/realtime/elevenlabs", (route) => {
    agentStarts += 1;
    return route.fulfill({ status: 503, json: { error: { code: "not_configured", message: "The ElevenLabs agent is off." } } });
  });
  const setup = { model: "models/test-live", tools: [] };
  await page.route("**/api/voice/realtime/gemini", (route) =>
    route.fulfill({
      json: {
        ws_url:
          "wss://generativelanguage.googleapis.com/ws/google.ai.generativelanguage.v1alpha.GenerativeService.BidiGenerateContentConstrained?access_token=auth_tokens/test-token",
        setup,
        token: "signed.session",
        max_seconds: 900,
      },
    }),
  );
  const toolBodies: unknown[] = [];
  await page.route("**/api/voice/realtime/tool", async (route) => {
    toolBodies.push(route.request().postDataJSON());
    await route.fulfill({ json: { ok: true, output: "Ertaga Xatirchida quyoshli, +12 daraja.", conversation_id: "c0ffee00-0000-4000-8000-000000000001", agent: "research", dispatched: false } });
  });
  let hangups = 0;
  await page.route("**/api/voice/realtime/hangup", (route) => {
    hangups += 1;
    return route.fulfill({ status: 204 });
  });

  const received: Record<string, unknown>[] = [];
  let socket: { send: (message: string) => void } | null = null;
  await page.routeWebSocket(/generativelanguage\.googleapis\.com/, (ws) => {
    socket = ws;
    ws.onMessage((message) => {
      const data = JSON.parse(String(message)) as Record<string, unknown>;
      received.push(data);
      if (data.setup) ws.send(JSON.stringify({ setupComplete: {} }));
    });
  });
  const serverSays = (message: unknown) => socket?.send(JSON.stringify(message));
  const audioAfter = (index: number) => received.slice(index).filter((m) => (m.realtimeInput as { audio?: unknown } | undefined)?.audio).length;

  await page.goto("/");
  await page.getByTestId("mode-voice").click();
  await page.getByTestId("voice-toggle").click();

  // Connected: the locked setup is sent unchanged and Hamroh is asked to greet briefly.
  await expect(page.getByTestId("voice-live-badge")).toBeVisible();
  await expect(page.getByTestId("voice-status")).toHaveText("Tinglayapman — bemalol gapiring");
  expect(agentStarts).toBe(1);
  await expect.poll(() => received.some((m) => JSON.stringify(m.setup) === JSON.stringify(setup))).toBe(true);
  await expect.poll(() => received.some((m) => typeof (m.realtimeInput as { text?: string } | undefined)?.text === "string")).toBe(true);
  // The (quiet) microphone streams 16 kHz PCM while Hamroh listens.
  await expect.poll(() => audioAfter(0)).toBeGreaterThan(3);

  // Hamroh answers with its voice (6 s) and the words appear as it speaks.
  serverSays({ serverContent: { modelTurn: { parts: [{ inlineData: { mimeType: "audio/pcm;rate=24000", data: toneBase64(6) } }] } } });
  serverSays({ serverContent: { outputTranscription: { text: "Labbay, eshitaman. Bugun sizga nima kerak?" } } });
  await expect(page.getByTestId("voice-status")).toHaveText("Gapiryapman — istalgan payt gapimni bo‘lishingiz mumkin");
  // Subtitles: only the sentence being spoken stays on screen.
  await expect(page.getByTestId("voice-caption")).toHaveText("Bugun sizga nima kerak?");
  // While Hamroh speaks, its own voice is not streamed back as the user's.
  await page.waitForTimeout(400);
  const whileSpeaking = received.length;
  await page.waitForTimeout(600);
  expect(audioAfter(whileSpeaking)).toBe(0);

  // The user talks over Hamroh: it stops at once and listens; the user's words go to Gemini.
  const before = received.length;
  const cutAt = Date.now();
  await page.evaluate(() => (window as unknown as { __ezoSpeak: (on: boolean) => void }).__ezoSpeak(true));
  await expect(page.getByTestId("voice-status")).toHaveText("Tinglayapman — bemalol gapiring");
  expect(Date.now() - cutAt).toBeLessThan(2500); // well before the 6 s answer would have ended
  await expect.poll(() => audioAfter(before)).toBeGreaterThan(3);
  // Audio of the cut-off answer that still arrives is not played.
  serverSays({ serverContent: { modelTurn: { parts: [{ inlineData: { mimeType: "audio/pcm;rate=24000", data: toneBase64(1) } }] } } });
  await page.waitForTimeout(300);
  await expect(page.getByTestId("voice-status")).toHaveText("Tinglayapman — bemalol gapiring");
  serverSays({ serverContent: { interrupted: true } });
  serverSays({ serverContent: { inputTranscription: { text: "Ertaga ob-havo qanday?" } } });
  await expect(page.getByTestId("voice-heard")).toContainText("Ertaga ob-havo qanday?");
  await page.evaluate(() => (window as unknown as { __ezoSpeak: (on: boolean) => void }).__ezoSpeak(false));

  // Gemini asks Hamroh (the `ezo` tool): the server runs it and the answer goes back.
  serverSays({ toolCall: { functionCalls: [{ id: "call-1", name: "ezo", args: { request: "Ertaga Xatirchida ob-havo qanday?" } }] } });
  await expect.poll(() => toolBodies.length).toBe(1);
  expect(toolBodies[0]).toMatchObject({ token: "signed.session", name: "ezo", arguments: { request: "Ertaga Xatirchida ob-havo qanday?" } });
  await expect
    .poll(() => JSON.stringify(received.find((m) => m.toolResponse) ?? null))
    .toContain("quyoshli");

  // The agent that answered lights its brain on the stage while Hamroh says the answer,
  // and the face follows the reply's mood (a sad one here).
  const figure = page.getByTestId("voice-stage").getByTestId("ezo-humanoid");
  await expect(figure).toHaveAttribute("data-agent", "research");
  serverSays({ serverContent: { modelTurn: { parts: [{ inlineData: { mimeType: "audio/pcm;rate=24000", data: toneBase64(4) } }] } } });
  serverSays({ serverContent: { outputTranscription: { text: "Afsuski, ertaga yomg‘ir yog‘adi." } } });
  await expect(figure).toHaveAttribute("data-mood", "sad");
  // A new question: the last answer's brain goes dark and the face settles.
  await page.evaluate(() => (window as unknown as { __ezoSpeak: (on: boolean) => void }).__ezoSpeak(true));
  serverSays({ serverContent: { interrupted: true } });
  serverSays({ serverContent: { inputTranscription: { text: "Rahmat, boshqa savol." } } });
  await expect(figure).not.toHaveAttribute("data-agent", /.+/);
  await expect(figure).not.toHaveAttribute("data-mood", /.+/);
  await page.evaluate(() => (window as unknown as { __ezoSpeak: (on: boolean) => void }).__ezoSpeak(false));

  // Tapping ends the live conversation on both sides.
  await page.getByTestId("voice-toggle").click();
  await expect(page.getByTestId("voice-live-badge")).toHaveCount(0);
  await expect(page.getByTestId("voice-status")).toHaveText("Gaplashish uchun robotga bosing");
  await expect.poll(() => hangups).toBe(1);
});

test("live voice falls back to the turn-by-turn voice when it cannot connect", async ({ page }) => {
  await fakeMicrophone(page);
  // The turn-by-turn voice uses the browser's recognizer: here one that just keeps listening.
  await page.addInitScript(() => {
    const w = window as unknown as Record<string, unknown>;
    w.__ezoRecognizing = 0;
    class QuietRecognition {
      lang = "";
      continuous = false;
      interimResults = false;
      onresult: ((event: unknown) => void) | null = null;
      onerror: ((event: unknown) => void) | null = null;
      onend: (() => void) | null = null;
      start() {
        w.__ezoRecognizing = (w.__ezoRecognizing as number) + 1;
      }
      stop() {}
      abort() {}
    }
    w.SpeechRecognition = QuietRecognition;
    w.webkitSpeechRecognition = QuietRecognition;
  });
  await page.route("**/api/voice/status", (route) =>
    route.fulfill({
      json: {
        speech_to_text: [],
        text_to_speech: [],
        realtime: true,
        realtime_providers: ["gemini"],
        realtime_max_minutes: 15,
        max_audio_mb: 10,
        stores_audio: false,
        browser_fallback: true,
      },
    }),
  );
  await page.route("**/api/voice/realtime/gemini", (route) =>
    route.fulfill({ status: 502, json: { error: { code: "quota", message: "Gemini Live: too many requests or the quota is used up (429)." } } }),
  );
  await page.goto("/");
  await page.getByTestId("mode-voice").click();
  await page.getByTestId("voice-toggle").click();
  // A failed live session is one of the few lines that stays visible on the humanoid-only stage.
  await expect(page.getByRole("alert").filter({ hasText: "oddiy ovozli rejimda davom etaman" })).toBeVisible();
  await expect(page.getByTestId("voice-live-badge")).toHaveCount(0);
  // ...and it carries on turn by turn: the browser recognizer is listening.
  await expect.poll(() => page.evaluate(() => (window as unknown as { __ezoRecognizing: number }).__ezoRecognizing)).toBeGreaterThan(0);
});

test("Gemini Live: spoken Atlas commands open the district map without research", async ({ page }) => {
  await fakeMicrophone(page);
  await page.route("**/api/voice/status", route => route.fulfill({ json: {
    speech_to_text: [], text_to_speech: [], realtime: true, realtime_providers: ["gemini"],
    realtime_max_minutes: 15, max_audio_mb: 10, stores_audio: false, browser_fallback: true,
  }}));
  await page.route("**/api/voice/realtime/gemini", route => route.fulfill({ json: {
    ws_url: "wss://generativelanguage.googleapis.com/ws/google.ai.generativelanguage.v1alpha.GenerativeService.BidiGenerateContentConstrained?access_token=auth_tokens/test-token",
    token: "signed.session", setup: { model: "models/test-live", tools: [] }, max_seconds: 900,
  }}));
  await page.route("**/api/voice/realtime/turn", route => route.fulfill({ json: { saved: true, pass_to_tool: false } }));
  await page.route("**/api/twin", route => route.fulfill({ json: {
    areas: ["Mustaqillik"], indicators: [], features: [], problems: [],
    series: { unemployment: { Mustaqillik: [["2026-05-08", 5.2]] } },
  }}));
  // Only the district's figures go to Hamroh, with the user's own words (not the model's
  // "Search for a district digital twin"); opening the map is answered on the device.
  const asked: string[] = [];
  await page.route("**/api/voice/realtime/tool", route => {
    asked.push((route.request().postDataJSON() as { arguments: { request: string } }).arguments.request);
    return route.fulfill({ json: {
      ok: true, conversation_id: null, agent: "district",
      output: "2026-05-08 holatiga 1 ta mahalla bo'yicha hisobot bor. Eng yuqori — Mustaqillik (5,2%).",
      presentation: {
        intent: "atlas.status", agent: "district", visualization: "atlas_map", action: "show",
        selected_area: "Mustaqillik", indicator: null, layer: null, data: {}, sources: [], verified: true,
        missing: ["68 ta mahallada 2026-05-08 sanali hisobot yo'q"], speech: "", follow_up_actions: [],
      },
    }});
  });
  let say!: (payload: unknown) => void;
  const replies: string[] = [];
  await page.routeWebSocket(/generativelanguage\.googleapis\.com/, socket => {
    say = payload => socket.send(JSON.stringify(payload));
    socket.onMessage(message => {
      const data = JSON.parse(String(message));
      if (data.setup) say({setupComplete: {}});
      if (data.toolResponse) replies.push(String(message));
    });
  });
  await page.goto("/");
  await page.getByTestId("mode-voice").click();
  await page.getByTestId("voice-toggle").click();
  await expect(page.getByTestId("voice-live-badge")).toBeVisible();
  await expect(page.getByTestId("voice-status")).toHaveText("Tinglayapman — bemalol gapiring");
  for (const [i, text] of ["Xatirchining raqamli egizagini ko‘rsat", "Xatirchi tumanining bugungi holatini ko‘rsat"].entries()) {
    say({serverContent: {inputTranscription: {text}}});
    say({toolCall: {functionCalls: [{id: "atlas-"+i, name: "ezo", args: {request: "Search for a district digital twin"}}]}});
    await expect.poll(() => replies[i]).toContain(i === 0 ? "69 ta mahalla" : "Mustaqillik (5,2%)");
    expect(asked).toEqual(i === 0 ? [] : [text]);
    say({serverContent:{outputTranscription:{text:"Xaritani ochdim."},turnComplete:true}});
    await expect(page.getByLabel("Xatirchi 3D")).toBeVisible();
    await expect(page.getByRole("combobox", {name:"Mahalla"})).toHaveValue("Mustaqillik");
    await page.locator("aside[data-briefing=true]").getByRole("button",{name:"Yopish ×"}).click();
    await expect(page.getByLabel("Xatirchi 3D")).toHaveCount(0);
  }
  expect(asked).toEqual(["Xatirchi tumanining bugungi holatini ko‘rsat"]);
});
