/**
 * The owner's ElevenLabs Conversational AI agent over WebRTC.
 *
 * The agent's voice, languages, prompt and turn-taking are set in the ElevenLabs
 * dashboard, so Hamroh speaks with exactly the voice the owner chose. The server hands out a
 * short-lived conversation token (the ElevenLabs key never reaches the browser) together
 * with Hamroh's signed session token. Questions that need Hamroh itself go through the agent's
 * `ezo` client tool, which runs an ordinary chat turn on the server.
 *
 * The SDK (and LiveKit under it) is loaded only for live calls: the voice stage starts the
 * download when it opens, so the first tap does not wait for it.
 */

import { api } from "../api";
import { voiceVolume } from "./engine";
import { classifyStartError, type ProviderContext, type ProviderSession } from "./live-core";
import { voiceFromBytes, createMouthTracker } from "./mouth";

type VoiceSession = {
  endSession(): Promise<void>;
  sendUserMessage(text: string): void;
  sendContextualUpdate?(text: string): void;
  getOutputVolume(): number;
  getOutputByteFrequencyData?(): Uint8Array;
  setVolume(options: { volume: number }): void;
};

let elevenLabsSdk: Promise<typeof import("@elevenlabs/client")> | null = null;

/** Starts the SDK download once (a failed download is tried again on the next call). */
export function loadElevenLabs(): Promise<typeof import("@elevenlabs/client")> {
  if (!elevenLabsSdk) {
    const loading = import("@elevenlabs/client");
    elevenLabsSdk = loading;
    loading.catch(() => {
      if (elevenLabsSdk === loading) elevenLabsSdk = null;
    });
  }
  return elevenLabsSdk;
}

export function startElevenLabsLive(context: ProviderContext): ProviderSession {
  const { events } = context;
  const abort = new AbortController();
  let closed = false;
  let connected = false;
  let token = "";
  let chatId: string | null = null;
  let speaking = false;
  let frame = 0;
  let conversation: VoiceSession | null = null;
  let toolAbort: AbortController | null = null;
  let greeted = false;

  // Said once both the session object exists and the agent is connected (either may come first).
  const sayFirst = () => {
    if (greeted || !connected || !conversation || !context.firstText) return;
    greeted = true;
    conversation.sendUserMessage(context.firstText);
  };

  const stop = () => {
    if (closed) return;
    closed = true;
    abort.abort();
    toolAbort?.abort();
    cancelAnimationFrame(frame);
    void conversation?.endSession().catch(() => undefined);
    conversation = null;
  };

  const fail = (failure: Parameters<ProviderContext["fail"]>[0], detail?: string, retryable = true) => {
    if (closed) return;
    stop();
    context.fail(failure, detail, retryable && !connected);
  };

  const mouth = createMouthTracker();
  const meter = () => {
    if (closed) return;
    const level = speaking && conversation ? conversation.getOutputVolume() : 0;
    events.onLevel(Math.min(1, Math.max(0, level) * 2.5));
    // The SDK resamples its output spectrum to 100–8000 Hz (the voice range).
    const spectrum = speaking && conversation?.getOutputByteFrequencyData ? conversation.getOutputByteFrequencyData() : null;
    events.onMouth?.(spectrum ? mouth.update(voiceFromBytes(spectrum, 100, 8000), performance.now()) : null);
    frame = requestAnimationFrame(meter);
  };

  const ezoTool = async (parameters: unknown): Promise<string> => {
    const args = parameters && typeof parameters === "object" && !Array.isArray(parameters) ? (parameters as Record<string, unknown>) : {};
    toolAbort?.abort();
    const controller = new AbortController();
    toolAbort = controller;
    events.onPhase("thinking");
    const output = await context.tool(token, "ezo", args, controller.signal);
    return closed ? "" : output;
  };

  void (async () => {
    let session: { conversation_token: string; token: string; conversation_id?: string | null; context?: string };
    // The SDK downloads while the server fetches the session token, not after it.
    const sdk = loadElevenLabs();
    try {
      session = await api.realtimeElevenLabs(context.language, abort.signal, context.conversationId?.() ?? null);
    } catch (error) {
      const { failure, retryable, detail } = classifyStartError(error);
      fail(failure, detail, retryable);
      return;
    }
    if (closed) return;
    token = session.token;
      chatId = session.conversation_id ?? null;
    try {
      const { Conversation } = await sdk;
      const deviceId = context.stream.getAudioTracks()[0]?.getSettings().deviceId;
      const started = (await Conversation.startSession({
        conversationToken: session.conversation_token,
        connectionType: "webrtc",
        textOnly: false,
        ...(deviceId ? { inputDeviceId: deviceId } : {}),
        clientTools: { ezo: ezoTool },
        onConnect: () => {
          if (closed || connected) return;
          connected = true;
          context.connected(token, chatId);
          events.onPhase("listening");
          sayFirst();
        },
        onModeChange: ({ mode }) => {
          if (closed) return;
          speaking = mode === "speaking";
          events.onPhase(speaking ? "speaking" : "listening");
        },
        onMessage: ({ message, role }) => {
          if (closed || !message) return;
          if (role === "user") {
            context.activity();
            events.onHeard(message);
          } else {
            events.onReply(message);
            context.turnDone(); // the agent's message arrives whole
          }
        },
        onVadScore: ({ vadScore }) => {
          if (vadScore > 0.6) context.activity();
        },
        onError: (message) => {
          fail(connected ? "dropped" : "connect-failed", message);
        },
        onDisconnect: (details) => {
          if (closed) return;
          if (details.reason === "user") return;
          if (details.reason === "agent" && connected) {
            stop();
            context.ended();
            return;
          }
          fail(connected ? "dropped" : "connect-failed", details.reason === "error" ? details.message : details.reason);
        },
      })) as unknown as VoiceSession;
      if (closed) {
        void started.endSession().catch(() => undefined);
        return;
      }
      conversation = started;
      if (session.context) conversation.sendContextualUpdate?.(session.context);
      conversation.setVolume({ volume: voiceVolume() });
      meter();
      sayFirst();
    } catch (error) {
      fail("connect-failed", error instanceof Error ? error.message : undefined);
    }
  })();

  return {
    stop,
    contextualUpdate: (text) => { if (!closed) conversation?.sendContextualUpdate?.(text); },
    say(text) {
      if (closed || !conversation) return;
      context.activity();
      conversation.sendUserMessage(text);
    },
  };
}
