import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { LiveEvents, ProviderContext } from "./live-core";

const provider = vi.hoisted(() => ({ context: null as ProviderContext | null, stop: vi.fn() }));
const server = vi.hoisted(() => ({
  realtimeTurn: vi.fn(async () => ({ conversation_id: "chat-1", saved: true, memories_saved: 0 })),
  realtimeHangup: vi.fn(async () => undefined),
  speakerStatus: vi.fn(async () => ({ enrolled: false, available: false })),
  realtimeTool: vi.fn(async () => ({ ok: true, output: "Bekor qilindi.", conversation_id: "chat-1" })),
}));

vi.mock("../api", () => ({ api: server }));
vi.mock("./live-gemini", () => ({
  startGeminiLive: (context: ProviderContext) => {
    provider.context = context;
    return { stop: provider.stop };
  },
}));
vi.mock("./live-openai", () => ({ startOpenAILive: vi.fn() }));
vi.mock("./live-elevenlabs", () => ({ startElevenLabsLive: vi.fn() }));

import { startLiveConversation } from "./live";

const flush = async () => {
  for (let i = 0; i < 5; i++) await Promise.resolve();
};

function events() {
  return {
    onPhase: vi.fn(),
    onLevel: vi.fn(),
    onHeard: vi.fn(),
    onReply: vi.fn(),
    onEnd: vi.fn<LiveEvents["onEnd"]>(),
  } satisfies LiveEvents;
}

async function connected() {
  const ev = events();
  startLiveConversation({ providers: ["gemini"], language: "uz", maxSeconds: 900, events: ev });
  await flush();
  await vi.advanceTimersByTimeAsync(1600); // the speaker-status race
  const context = provider.context!;
  context.connected("token-1", null);
  return { ev, context };
}

/** One spoken exchange: the user's words, Hamroh speaking its answer, then listening again. */
function exchange(context: ProviderContext, heard: string, said: string) {
  context.events.onHeard(heard);
  context.events.onPhase("speaking");
  context.events.onReply(said);
  context.turnDone();
}

beforeEach(() => {
  vi.useFakeTimers();
  provider.context = null;
  provider.stop.mockClear();
  vi.stubGlobal("window", { WebSocket: class {}, AudioWorkletNode: class {}, RTCPeerConnection: class {} });
  vi.stubGlobal("WebSocket", class {});
  vi.stubGlobal("AudioWorkletNode", class {});
  vi.stubGlobal("navigator", {
    mediaDevices: { getUserMedia: vi.fn(async () => ({ getTracks: () => [{ stop: vi.fn() }] })) },
  });
});

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe("live conversation start", () => {
  it("connects the provider without waiting for the voice check", async () => {
    server.speakerStatus.mockImplementationOnce(() => new Promise(() => undefined)); // never answers
    startLiveConversation({ providers: ["gemini"], language: "uz", maxSeconds: 900, events: events() });
    await flush();
    expect(provider.context).not.toBeNull();
  });
});

describe("live conversation goodbye", () => {
  it("ends itself after Hamroh says goodbye to 'Yo'q, rahmat'", async () => {
    const { ev, context } = await connected();
    exchange(context, "Yo'q, rahmat, hech narsa kerak emas", "Mayli, kerak bo'lsa chaqiring.");
    expect(ev.onEnd).not.toHaveBeenCalled(); // still speaking the goodbye
    context.events.onPhase("listening");
    expect(ev.onEnd).toHaveBeenCalledWith("goodbye", null, undefined);
    expect(provider.stop).toHaveBeenCalled();
    expect(server.realtimeHangup).toHaveBeenCalledWith("token-1");
  });

  it("ends after a short grace even if the provider never says it stopped speaking", async () => {
    const { ev, context } = await connected();
    exchange(context, "Xayr", "Xayr, yaxshi kun!");
    await vi.advanceTimersByTimeAsync(8_100);
    expect(ev.onEnd).toHaveBeenCalledWith("goodbye", null, undefined);
  });

  it("closes on plain thanks that Hamroh answers with a goodbye (Cyrillic transcript too)", async () => {
    const { ev, context } = await connected();
    exchange(context, "Рахмат.", "Arzimaydi. Kuningiz xayrli o'tsin!");
    context.events.onPhase("listening");
    expect(ev.onEnd).toHaveBeenCalledWith("goodbye", null, undefined);
  });

  it("stays open on a plain 'yo'q', or thanks that Hamroh answers with a question", async () => {
    const { ev, context } = await connected();
    exchange(context, "Yo'q", "Xo'p.");
    context.events.onPhase("listening");
    exchange(context, "Katta rahmat", "Arzimaydi! Yana nima yordam beray?");
    context.events.onPhase("listening");
    await vi.advanceTimersByTimeAsync(9_000);
    expect(ev.onEnd).not.toHaveBeenCalled();
  });

  it("stays open when the user goes on talking after the goodbye", async () => {
    const { ev, context } = await connected();
    exchange(context, "Yo'q, rahmat", "Mayli.");
    context.events.onHeard("Aytgancha, ertangi ob-havo qanday?");
    context.events.onPhase("listening");
    await vi.advanceTimersByTimeAsync(9_000);
    expect(ev.onEnd).not.toHaveBeenCalled();
  });
});
