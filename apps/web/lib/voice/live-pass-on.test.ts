import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { LiveEvents, ProviderContext } from "./live-core";

const provider = vi.hoisted(() => ({ context: null as ProviderContext | null, say: vi.fn(), stop: vi.fn() }));
const server = vi.hoisted(() => ({
  realtimeTurn: vi.fn<(body: { heard: string; tool_used: boolean }) => Promise<Record<string, unknown>>>(async () => ({
    conversation_id: "chat-1",
    saved: false,
    memories_saved: 0,
    pass_to_tool: true,
  })),
  realtimeHangup: vi.fn(async () => undefined),
  speakerStatus: vi.fn(async () => ({ enrolled: false, available: false })),
  realtimeTool: vi.fn<(body: { name: string; arguments: Record<string, unknown> }) => Promise<Record<string, unknown>>>(async () => ({
    ok: true,
    output: "Umidjonga so'rovni yuboraymi?",
    conversation_id: "chat-1",
  })),
}));

vi.mock("../api", () => ({ api: server }));
vi.mock("./live-gemini", () => ({
  startGeminiLive: (context: ProviderContext) => {
    provider.context = context;
    return { stop: provider.stop, say: provider.say };
  },
}));
vi.mock("./live-openai", () => ({ startOpenAILive: vi.fn() }));
vi.mock("./live-elevenlabs", () => ({ startElevenLabsLive: vi.fn() }));

import { PASS_ON_TOOL, startLiveConversation } from "./live";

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
  for (let i = 0; i < 5; i++) await Promise.resolve();
  await vi.advanceTimersByTimeAsync(1600);
  const context = provider.context!;
  context.connected("token-1", null);
  return { ev, context };
}

beforeEach(() => {
  vi.useFakeTimers();
  provider.context = null;
  provider.say.mockClear();
  server.realtimeTool.mockClear();
  server.realtimeTurn.mockClear();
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

describe("a Telegram order the live model skipped", () => {
  it("goes to Optimus in the user's own words and Optimus's answer is read back", async () => {
    const { ev, context } = await connected();
    const order = "Umiddan so'ra, nimaga bandlik bo'yicha ishlar yaxshi ketmayapti?";
    context.events.onHeard(order);
    context.events.onPhase("speaking");
    context.events.onReply("Umidjon, nima deb o'ylaysiz, ishlar nega sust?");
    context.turnDone();
    await vi.advanceTimersByTimeAsync(10);

    expect(server.realtimeTurn).toHaveBeenCalledWith(expect.objectContaining({ heard: order, tool_used: false }));
    expect(server.realtimeTool).toHaveBeenCalledTimes(1);
    const call = server.realtimeTool.mock.calls[0]![0];
    expect(call.name).toBe(PASS_ON_TOOL);
    expect(call.arguments).toEqual({ request: order });
    expect(provider.say).toHaveBeenCalledTimes(1);
    expect(String(provider.say.mock.calls[0]![0])).toContain("Umidjonga so'rovni yuboraymi?");
    expect(ev.onEnd).not.toHaveBeenCalled();
  });

  it("does nothing more when the server sees no order", async () => {
    server.realtimeTurn.mockResolvedValueOnce({ conversation_id: "chat-1", saved: true, memories_saved: 0, pass_to_tool: false });
    const { context } = await connected();
    context.events.onHeard("Bugun ob-havo qanday?");
    context.events.onReply("Quyoshli.");
    context.turnDone();
    await vi.advanceTimersByTimeAsync(10);
    expect(server.realtimeTool).not.toHaveBeenCalled();
    expect(provider.say).not.toHaveBeenCalled();
  });
});
