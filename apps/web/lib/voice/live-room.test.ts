import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { LiveEvents, ProviderContext } from "./live-core";
import { CORRECTION_HINT, NOT_FOR_HAMROH, ORDER_PENDING, STOP_HINT } from "./room";

const provider = vi.hoisted(() => ({ context: null as ProviderContext | null, say: vi.fn(), stop: vi.fn(), hint: vi.fn(), interrupt: vi.fn() }));
const server = vi.hoisted(() => ({
  realtimeTurn: vi.fn(async () => ({ conversation_id: "chat-1", saved: true, memories_saved: 0, pass_to_tool: false })),
  realtimeHangup: vi.fn(async () => undefined),
  speakerStatus: vi.fn(async () => ({ enrolled: false, available: false })),
  realtimeTool: vi.fn<(body: unknown, signal?: AbortSignal) => Promise<Record<string, unknown>>>(),
}));

vi.mock("../api", () => ({ api: server }));
vi.mock("./live-gemini", () => ({
  startGeminiLive: (context: ProviderContext) => {
    provider.context = context;
    return { stop: provider.stop, say: provider.say, contextualUpdate: provider.hint, interrupt: provider.interrupt };
  },
}));
vi.mock("./live-openai", () => ({ startOpenAILive: vi.fn() }));
vi.mock("./live-elevenlabs", () => ({ startElevenLabsLive: vi.fn() }));

import { startLiveConversation } from "./live";

let clock = 0;
const track = { enabled: true, stop: vi.fn() };

function events() {
  return {
    onPhase: vi.fn(),
    onLevel: vi.fn(),
    onHeard: vi.fn(),
    onTurnStart: vi.fn(),
    onAgent: vi.fn(),
    onReply: vi.fn(),
    onIgnored: vi.fn(),
    onEnd: vi.fn<LiveEvents["onEnd"]>(),
  } satisfies LiveEvents;
}

async function connected(focus = false) {
  const ev = events();
  startLiveConversation({ providers: ["gemini"], language: "uz", maxSeconds: 900, events: ev, focus });
  for (let i = 0; i < 5; i++) await Promise.resolve();
  await vi.advanceTimersByTimeAsync(1600);
  const context = provider.context!;
  context.connected("token-1", null);
  context.events.onPhase("listening");
  return { ev, context };
}

/** A Hamroh answer that arrives when the test says so. */
function slowAnswer(output: string) {
  let release = () => undefined as void;
  server.realtimeTool.mockImplementationOnce(
    (_body, signal) =>
      new Promise((resolve, reject) => {
        release = () => resolve({ ok: true, output, conversation_id: "chat-1" });
        signal?.addEventListener("abort", () => reject(new DOMException("Cancelled", "AbortError")));
      }),
  );
  return () => release();
}

beforeEach(() => {
  vi.useFakeTimers();
  clock = 0;
  vi.spyOn(performance, "now").mockImplementation(() => clock);
  provider.context = null;
  provider.say.mockClear();
  provider.hint.mockClear();
  provider.interrupt.mockClear();
  server.realtimeTool.mockReset();
  server.realtimeTurn.mockClear();
  track.enabled = true;
  vi.stubGlobal("window", { WebSocket: class {}, AudioWorkletNode: class {}, RTCPeerConnection: class {} });
  vi.stubGlobal("WebSocket", class {});
  vi.stubGlobal("AudioWorkletNode", class {});
  vi.stubGlobal("navigator", {
    mediaDevices: { getUserMedia: vi.fn(async () => ({ getTracks: () => [track], getAudioTracks: () => [track] })) },
  });
});

afterEach(() => {
  vi.restoreAllMocks();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe("an order interrupted by people in the room", () => {
  it("starts fresh after barge-in even without a turn-complete event", async () => {
    const { context, ev } = await connected();
    context.events.onHeard("Xatirchi xaritasi");
    context.events.onPhase("speaking");
    context.events.onReply("Xatirchi");
    context.events.onPhase("listening");
    context.events.onHeard("4-modda");
    expect(ev.onTurnStart).toHaveBeenCalledTimes(2);
    context.turnDone();
    await vi.advanceTimersByTimeAsync(5);
    expect(server.realtimeTurn).toHaveBeenCalledWith(expect.objectContaining({ heard: "4-modda", said: "" }));
  });

  it("keeps evidence across transcript fragments but ignores a superseded tool panel", async () => {
    const { context, ev } = await connected();
    const release = slowAnswer("Xatirchi");
    context.events.onHeard("Xatirchi");
    context.events.onHeard("Xatirchi xaritasi");
    expect(ev.onTurnStart).toHaveBeenCalledTimes(1);
    const abort = new AbortController();
    const work = context.tool("token-1", "ezo", { request: "Xatirchi xaritasi" }, abort.signal);
    await vi.advanceTimersByTimeAsync(10);
    abort.abort();
    context.turnDone();
    context.events.onHeard("Mehnat kodeksi");
    expect(ev.onTurnStart).toHaveBeenCalledTimes(2);
    release();
    await work;
    await vi.advanceTimersByTimeAsync(10);
    expect(ev.onAgent).not.toHaveBeenCalled();
  });

  it("still runs to the end and its result is said afterwards", async () => {
    const { context } = await connected();
    const release = slowAnswer("Bugun 3 ta topshiriq muddati tugaydi.");
    context.events.onHeard("Bugungi topshiriqlarni ko'r");
    const cancel = new AbortController();
    const asked = context.tool("token-1", "ezo", { request: "Bugungi topshiriqlarni ko'r" }, cancel.signal);
    await vi.advanceTimersByTimeAsync(10);

    cancel.abort(); // someone in the room spoke: the provider gave up on the call
    await expect(asked).resolves.toBe(ORDER_PENDING);
    context.events.onHeard("Choy olib keling"); // the room
    context.events.onPhase("speaking");
    context.turnDone();
    context.events.onPhase("listening");

    release();
    await vi.advanceTimersByTimeAsync(800);
    expect(provider.say).toHaveBeenCalledTimes(1);
    const said = String(provider.say.mock.calls[0]![0]);
    expect(said).toContain("Avvalgi buyrug'ingiz bo'yicha");
    expect(said).toContain("Bugun 3 ta topshiriq muddati tugaydi.");
  });

  it("is dropped when the owner says to stop", async () => {
    const { context } = await connected();
    slowAnswer("Natija");
    context.events.onHeard("Hisobotni tayyorla");
    const cancel = new AbortController();
    const asked = context.tool("token-1", "ezo", { request: "Hisobotni tayyorla" }, cancel.signal);
    await vi.advanceTimersByTimeAsync(10);
    cancel.abort();
    await asked;
    context.turnDone();
    context.events.onHeard("Bekor qil");
    await vi.advanceTimersByTimeAsync(800);
    expect(provider.say).not.toHaveBeenCalled();
  });
});

describe("the noisy-room mode", () => {
  it("does not answer, act on or save words that were not for Hamroh", async () => {
    const { ev, context } = await connected(true);
    clock = 60_000; // well after Hamroh last spoke
    context.events.onHeard("Ertaga majlisga kim boradi?");
    expect(context.addressed()).toBe(false);
    expect(ev.onIgnored).toHaveBeenCalledTimes(1);
    expect(provider.hint).toHaveBeenCalledTimes(1);
    await expect(context.tool("token-1", "ezo", { request: "majlis" }, new AbortController().signal)).resolves.toBe(NOT_FOR_HAMROH);
    context.events.onReply("Ertaga majlisga...");
    context.turnDone();
    await vi.advanceTimersByTimeAsync(10);
    expect(server.realtimeTool).not.toHaveBeenCalled();
    expect(server.realtimeTurn).not.toHaveBeenCalled();
    expect(ev.onReply).not.toHaveBeenCalledWith("Ertaga majlisga...");
  });

  it("answers its name, and a follow-up right after its answer", async () => {
    server.realtimeTool.mockResolvedValue({ ok: true, output: "Ha", conversation_id: "chat-1" });
    const { context } = await connected(true);
    clock = 60_000;
    context.events.onHeard("Hamroh, ertangi majlis nechada?");
    expect(context.addressed()).toBe(true);
    context.events.onPhase("speaking");
    context.turnDone();
    context.events.onPhase("listening");
    clock = 65_000;
    context.events.onHeard("Kim qatnashadi?");
    expect(context.addressed()).toBe(true);
  });

  it("keeps the room from cancelling an order while Hamroh works on it", async () => {
    const { context } = await connected(true);
    const release = slowAnswer("Tayyor");
    context.events.onHeard("Hamroh, hisobotni tayyorla");
    const asked = context.tool("token-1", "ezo", { request: "hisobot" }, new AbortController().signal);
    await vi.advanceTimersByTimeAsync(10);
    expect(track.enabled).toBe(false);
    release();
    await expect(asked).resolves.toBe("Tayyor");
    expect(track.enabled).toBe(true);
  });
});

it.each(["Xatirchining raqamli egizagini ko‘rsat","Xaritani chiqar","3D kartani och"])("handles %s without internet research", async (text) => {
  const { context, ev } = await connected();
  const open = vi.fn();
  (ev as LiveEvents).onAtlas = open;
  context.events.onHeard(text);
  const output = await context.tool("token-1","ezo",{request:"Internetdan egizak haqida ma’lumot top"},new AbortController().signal);
  expect(output).toContain("69 ta mahalla");
  expect(open).toHaveBeenCalledWith(text);
  expect(server.realtimeTool).not.toHaveBeenCalled();
  context.events.onReply(output);
  context.turnDone();
  await vi.advanceTimersByTimeAsync(10);
  expect(open).toHaveBeenCalledTimes(1);
  expect(server.realtimeTurn).toHaveBeenCalledWith(expect.objectContaining({heard:text,said:output,tool_used:false}));
});
it("handles the map command in a tool call before the transcript",async()=>{
 const {context,ev}=await connected();
 const open=vi.fn();
 (ev as LiveEvents).onAtlas=open;
 await context.tool("token-1","ezo",{request:"Xatirchi xaritasini och"},new AbortController().signal);
 expect(open).toHaveBeenCalledWith("Xatirchi xaritasini och");
 expect(server.realtimeTool).not.toHaveBeenCalled();
});

const brief = {
  intent: "atlas.status", agent: "district", visualization: "atlas_map", action: "show",
  selected_area: "Mustaqillik", indicator: null, layer: null, data: {}, sources: ["Tuman statistika bo'limi"],
  verified: true, missing: [], speech: "2026-12-15 holatiga 5 ta mahalla bo'yicha hisobot bor.", follow_up_actions: [],
};
it.each(["Xatirchi tumanining bugungi holatini ko‘rsat","Eng muammoli mahallalar qaysilar?","Endi shu mahalladagi maktablarni ko‘rsat"])(
  "asks Hamroh with the user's own words for the district's figures: %s", async (text) => {
  const { context, ev } = await connected();
  const open = vi.fn();
  const shown = vi.fn();
  (ev as LiveEvents).onAtlas = open;
  (ev as LiveEvents).onPresentation = shown;
  server.realtimeTool.mockResolvedValueOnce({ ok: true, output: brief.speech, conversation_id: "chat-1", agent: "district", presentation: brief });
  context.events.onHeard(text);
  // Before Hamroh answered, the model's own words are held back (they would be a guess).
  expect(context.holdSpeech?.()).toBe(true);
  const output = await context.tool("token-1","ezo",{request:"Search the internet for Khatirchi monuments"},new AbortController().signal);
  expect(output).toBe(brief.speech);
  expect(open).toHaveBeenCalledWith(text);
  expect(server.realtimeTool).toHaveBeenCalledWith(expect.objectContaining({ arguments: { request: text } }), expect.anything());
  expect(shown).toHaveBeenCalledWith(brief);
  expect(context.holdSpeech?.()).toBe(false);
});
it("passes a figures question the model answered itself on to Hamroh", async () => {
  const { context } = await connected();
  server.realtimeTool.mockResolvedValueOnce({ ok: true, output: brief.speech, conversation_id: "chat-1", agent: "district" });
  context.events.onHeard("Xatirchining bugungi holati qanday?");
  context.events.onReply("Rasmiy manbalarda topilmadi.");
  context.turnDone();
  await vi.advanceTimersByTimeAsync(10);
  expect(server.realtimeTool).toHaveBeenCalledWith(
    expect.objectContaining({ arguments: { request: "Xatirchining bugungi holati qanday?" } }), expect.anything(),
  );
  // The wrong free answer is not saved as the exchange; the tool kept the real one.
  expect(server.realtimeTurn).not.toHaveBeenCalled();
  expect(provider.say).toHaveBeenCalledWith(expect.stringContaining(brief.speech));
});
it("never opens the map for a legal question", async () => {
  const { context, ev } = await connected();
  const open = vi.fn();
  (ev as LiveEvents).onAtlas = open;
  server.realtimeTool.mockResolvedValueOnce({ ok: true, output: "5-modda: ...", conversation_id: "chat-1", agent: "legal_research" });
  context.events.onHeard("Konstitutsiyaning 5-moddasi");
  expect(context.holdSpeech?.()).toBe(false);
  await context.tool("token-1","ezo",{request:"Konstitutsiyaning 5-moddasi"},new AbortController().signal);
  expect(open).not.toHaveBeenCalled();
});

describe("Hamroh's keywords while it speaks or works", () => {
  it("'to'xta' over its voice stops it and tells the model to wait", async () => {
    const { context } = await connected();
    context.events.onHeard("Xatirchi haqida gapir");
    context.events.onPhase("speaking");
    context.events.onReply("Xatirchi tumani Jizzax viloyatida joylashgan bo'lib");
    context.events.onHeard("to'xta");
    expect(provider.interrupt).toHaveBeenCalledTimes(1);
    expect(provider.hint).toHaveBeenCalledWith(STOP_HINT);
  });

  it("'yo'q, unaqa demadim' drops the running order and asks again", async () => {
    const { context } = await connected();
    const release = slowAnswer("Uyshun mahallasi: 12 ta muammo");
    context.events.onHeard("Uyshun mahallasini ko'rsat");
    const asked = context.tool("token-1", "ezo", { request: "Uyshun mahallasini ko'rsat" }, new AbortController().signal);
    context.events.onPhase("thinking");
    await vi.advanceTimersByTimeAsync(10);
    context.events.onPhase("listening");
    context.events.onHeard("yo'q");
    context.events.onHeard("yo'q unaqa demadim");
    expect(provider.interrupt).toHaveBeenCalledTimes(1);
    expect(provider.hint).toHaveBeenCalledWith(CORRECTION_HINT);
    await expect(asked).resolves.toMatch(/bekor/);
    release();
    await vi.advanceTimersByTimeAsync(1000);
    expect(provider.say).not.toHaveBeenCalled(); // the misunderstood answer is never said
  });

  it("its name while it works keeps the order and opens the microphone again", async () => {
    const { context } = await connected(true);
    const release = slowAnswer("Hisobot tayyor.");
    context.events.onHeard("Hamroh, hisobot tayyorla");
    const asked = context.tool("token-1", "ezo", { request: "Hamroh, hisobot tayyorla" }, new AbortController().signal);
    await vi.advanceTimersByTimeAsync(10);
    context.events.onPhase("thinking");
    expect(track.enabled).toBe(false); // noisy room: the room is not heard while Hamroh works
    context.events.onHeard("Hamroh");
    expect(track.enabled).toBe(true);
    expect(provider.interrupt).toHaveBeenCalledTimes(1);
    expect(provider.hint).not.toHaveBeenCalledWith(STOP_HINT);
    release();
    await vi.advanceTimersByTimeAsync(10);
    await expect(asked).resolves.toBe("Hisobot tayyor."); // the order was not dropped
  });

  it("hears the keyword through the browser while the noisy-room microphone is held", async () => {
    const recognitions: Array<{ onresult: ((event: unknown) => void) | null; abort: () => void }> = [];
    class FakeRecognition {
      lang = ""; continuous = false; interimResults = false;
      onresult: ((event: unknown) => void) | null = null;
      onerror = null; onend = null;
      start() { recognitions.push(this); }
      stop() {}
      abort = vi.fn();
    }
    vi.stubGlobal("window", { WebSocket: class {}, AudioWorkletNode: class {}, RTCPeerConnection: class {}, SpeechRecognition: FakeRecognition });
    const { context } = await connected(true);
    slowAnswer("Hisobot tayyor.");
    context.events.onHeard("Hamroh, hisobot tayyorla");
    const asked = context.tool("token-1", "ezo", { request: "Hamroh, hisobot tayyorla" }, new AbortController().signal);
    await vi.advanceTimersByTimeAsync(10);
    expect(track.enabled).toBe(false);
    expect(recognitions).toHaveLength(1);
    // Hamroh's own words in the microphone are not the owner.
    context.events.onReply("Kutib turing, hisobot tayyorlanmoqda.");
    recognitions[0]!.onresult?.({ resultIndex: 0, results: { length: 1, 0: { isFinal: false, length: 1, 0: { transcript: "kutib turing" } } } });
    expect(provider.interrupt).not.toHaveBeenCalled();
    recognitions[0]!.onresult?.({ resultIndex: 0, results: { length: 1, 0: { isFinal: false, length: 1, 0: { transcript: "to'xta" } } } });
    expect(provider.interrupt).toHaveBeenCalledTimes(1);
    expect(track.enabled).toBe(true);
    expect(recognitions[0]!.abort).toHaveBeenCalled();
    await vi.advanceTimersByTimeAsync(10);
    await expect(asked).resolves.toMatch(/bekor/);
  });

  it("does not treat a question or chatter as a keyword", async () => {
    const { context } = await connected();
    context.events.onHeard("Xatirchi haqida gapir");
    context.events.onPhase("speaking");
    context.events.onHeard("Hamroh, Xatirchida ishsizlik qancha?");
    expect(provider.interrupt).not.toHaveBeenCalled();
  });
});
