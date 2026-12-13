import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { ProviderContext } from "./live-core";

type Options = Record<string, unknown> & {
  conversationToken: string;
  connectionType: string;
  clientTools: Record<string, (parameters: unknown) => Promise<string>>;
  onConnect(props: { conversationId: string }): void;
  onModeChange(props: { mode: "speaking" | "listening" }): void;
  onMessage(props: { message: string; role: "user" | "agent" }): void;
  onDisconnect(details: { reason: string; message?: string }): void;
};

const sdk = vi.hoisted(() => ({
  options: null as Options | null,
  session: {
    endSession: vi.fn(async () => undefined),
    sendUserMessage: vi.fn(),
    getOutputVolume: vi.fn(() => 0.2),
    setVolume: vi.fn(),
  },
  start: vi.fn(),
}));
const server = vi.hoisted(() => ({ realtimeElevenLabs: vi.fn() }));

vi.mock("@elevenlabs/client", () => ({ Conversation: { startSession: sdk.start } }));
vi.mock("../api", () => ({ api: server }));
vi.mock("./engine", () => ({ voiceVolume: () => 0.8 }));

import { startElevenLabsLive } from "./live-elevenlabs";

const flush = () => new Promise((resolve) => setTimeout(resolve, 0));

function makeContext(firstText: string | null = null) {
  const events = {
    onPhase: vi.fn(),
    onLevel: vi.fn(),
    onHeard: vi.fn(),
    onReply: vi.fn(),
    onEnd: vi.fn(),
  };
  const track = { getSettings: () => ({ deviceId: "mic-1" }) };
  const context = {
    language: null,
    stream: { getAudioTracks: () => [track] } as unknown as MediaStream,
    audio: null,
    events,
    firstText,
    tool: vi.fn(async () => "Ertaga quyoshli."),
    connected: vi.fn(),
    fail: vi.fn(),
    activity: vi.fn(),
    ended: vi.fn(),
    turnDone: vi.fn(),
    focus: false,
    addressed: () => true,
  } satisfies ProviderContext;
  return context;
}

beforeEach(() => {
  vi.stubGlobal("requestAnimationFrame", () => 1);
  vi.stubGlobal("cancelAnimationFrame", () => undefined);
  server.realtimeElevenLabs.mockResolvedValue({ conversation_token: "lk-token", token: "ezo-session", max_seconds: 900 });
  sdk.start.mockImplementation(async (options: Options) => {
    sdk.options = options;
    return sdk.session;
  });
});

afterEach(() => {
  vi.clearAllMocks();
  vi.unstubAllGlobals();
  sdk.options = null;
});

describe("ElevenLabs agent live voice", () => {
  it("joins the owner's agent with the server's token and the same microphone", async () => {
    const context = makeContext();
    startElevenLabsLive(context);
    await flush();
    expect(server.realtimeElevenLabs).toHaveBeenCalledWith(null, expect.any(AbortSignal), null);
    const options = sdk.options!;
    expect(options.conversationToken).toBe("lk-token");
    expect(options.connectionType).toBe("webrtc");
    expect(options.inputDeviceId).toBe("mic-1");
    expect(sdk.session.setVolume).toHaveBeenCalledWith({ volume: 0.8 });

    options.onConnect({ conversationId: "c1" });
    expect(context.connected).toHaveBeenCalledWith("ezo-session", null);
    options.onModeChange({ mode: "speaking" });
    expect(context.events.onPhase).toHaveBeenLastCalledWith("speaking");
    options.onMessage({ message: "What's the weather?", role: "user" });
    options.onMessage({ message: "Sunny tomorrow.", role: "agent" });
    expect(context.events.onHeard).toHaveBeenCalledWith("What's the weather?");
    expect(context.events.onReply).toHaveBeenCalledWith("Sunny tomorrow.");
    expect(context.turnDone).toHaveBeenCalledTimes(1); // the exchange is reported to Hamroh
    expect(context.activity).toHaveBeenCalled();
  });

  it("answers the agent's `ezo` client tool through Hamroh's signed session", async () => {
    const context = makeContext();
    startElevenLabsLive(context);
    await flush();
    const output = await sdk.options!.clientTools.ezo!({ request: "Ertaga ob-havo?" });
    expect(output).toBe("Ertaga quyoshli.");
    expect(context.tool).toHaveBeenCalledWith("ezo-session", "ezo", { request: "Ertaga ob-havo?" }, expect.any(AbortSignal));
    expect(context.events.onPhase).toHaveBeenCalledWith("thinking");
  });

  it("says the wake phrase's words once, whichever comes first", async () => {
    const context = makeContext("bugungi topshiriqlar");
    startElevenLabsLive(context);
    await flush();
    sdk.options!.onConnect({ conversationId: "c1" });
    sdk.options!.onConnect({ conversationId: "c1" });
    expect(sdk.session.sendUserMessage).toHaveBeenCalledTimes(1);
    expect(sdk.session.sendUserMessage).toHaveBeenCalledWith("bugungi topshiriqlar");
  });

  it("lets the next provider try when the agent is not configured", async () => {
    const { ApiError } = await import("@ezo/shared");
    server.realtimeElevenLabs.mockRejectedValue(new ApiError(503, "not_configured", "The ElevenLabs agent is off."));
    const context = makeContext();
    startElevenLabsLive(context);
    await flush();
    expect(context.fail).toHaveBeenCalledWith("not-configured", "The ElevenLabs agent is off.", true);
    expect(sdk.start).not.toHaveBeenCalled();
  });

  it("ends normally when the agent hangs up and reports a dropped call on errors", async () => {
    const context = makeContext();
    startElevenLabsLive(context);
    await flush();
    sdk.options!.onConnect({ conversationId: "c1" });
    sdk.options!.onDisconnect({ reason: "agent" });
    expect(context.ended).toHaveBeenCalled();
    expect(sdk.session.endSession).toHaveBeenCalled();

    const other = makeContext();
    startElevenLabsLive(other);
    await flush();
    sdk.options!.onConnect({ conversationId: "c2" });
    sdk.options!.onDisconnect({ reason: "error", message: "network" });
    expect(other.fail).toHaveBeenCalledWith("dropped", "network", false);
  });

  it("stops the SDK session when stopped before it finished starting", async () => {
    let release: (value: unknown) => void = () => undefined;
    sdk.start.mockImplementation((options: Options) => {
      sdk.options = options;
      return new Promise((resolve) => (release = resolve));
    });
    const session = startElevenLabsLive(makeContext());
    await flush();
    session.stop();
    release(sdk.session);
    await flush();
    expect(sdk.session.endSession).toHaveBeenCalled();
  });
});
