/**
 * Live speech-to-speech conversation with EZO — like talking to a person.
 *
 * The provider (the owner's ElevenLabs agent, Gemini Live or OpenAI Realtime) hears the
 * microphone continuously and answers with its own voice. When the user starts talking while EZO speaks, EZO stops
 * at once and listens (barge-in), then answers the new words.
 *
 * Providers are tried in the order the API lists them; if one cannot connect, the next is
 * used with the same microphone (asked for once). The API keys never reach the browser:
 * the server forwards the WebRTC offer (OpenAI) or hands out a short-lived token (ElevenLabs,
 * Gemini).
 * Questions that need EZO itself (facts, today's data, documents, memory, tasks) go
 * through the `ezo` tool, which runs an ordinary chat turn on the server.
 *
 * Cost guards: a session ends after the server's maximum length and after a few minutes
 * in which nobody spoke.
 */

import type { LanguageCode, RealtimeProvider } from "@ezo/shared";
import { api } from "../api";
import {
  CONNECT_TIMEOUT_MS,
  IDLE_LIMIT_MS,
  providerSupported,
  type LiveEndReason,
  type LiveEvents,
  type LiveFailure,
  type LiveHandle,
  type ProviderContext,
  type ProviderSession,
} from "./live-core";
import { startElevenLabsLive } from "./live-elevenlabs";
import { startGeminiLive } from "./live-gemini";
import { startOpenAILive } from "./live-openai";

export * from "./live-core";

type AudioSessionNavigator = Navigator & { audioSession?: { type: string } };

/** iOS: use the "play and record" audio session while the microphone is live (else silent mode mutes). */
function holdAudioSession(): () => void {
  const session = typeof navigator !== "undefined" ? (navigator as AudioSessionNavigator).audioSession : undefined;
  if (!session || typeof session.type !== "string") return () => undefined;
  const before = session.type;
  try {
    session.type = "play-and-record";
  } catch {
    return () => undefined;
  }
  return () => {
    try {
      session.type = before;
    } catch {
      // not supported
    }
  };
}

const STARTERS: Record<RealtimeProvider, (context: ProviderContext) => ProviderSession> = {
  elevenlabs: startElevenLabsLive,
  gemini: startGeminiLive,
  openai: startOpenAILive,
};

/**
 * Start a live conversation. Call from a tap (the click unlocks audio on phones).
 * `maxSeconds` comes from the server; the session ends itself at that limit.
 */
export function startLiveConversation(options: {
  providers: RealtimeProvider[];
  language: LanguageCode | null;
  maxSeconds: number;
  events: LiveEvents;
  firstText?: string | null;
  /** The chat that is open: voice turns continue it instead of starting a new one. */
  conversationId?: string | null;
  /** Called after each voice turn with the conversation it was saved in. */
  onConversation?: (id: string) => void;
}): LiveHandle {
  const { events } = options;
  const queue = options.providers.filter(providerSupported);
  let ended = false;
  let stream: MediaStream | null = null;
  let session: ProviderSession | null = null;
  let sayText: ((text: string) => void) | null = null;
  let token = "";
  let conversationId: string | null = options.conversationId ?? null;
  // The current exchange, reported when EZO finishes answering (small talk never reaches
  // EZO through the tool, so this is how it lands in the chat and in memory).
  let turnHeard = "";
  let turnSaid = "";
  let turnUsedTool = false;
  // Reports and tool calls run one after another: a new chat is created only once.
  let pending: Promise<unknown> = Promise.resolve();
  let lastActivity = performance.now();
  let maxTimer: ReturnType<typeof setTimeout> | undefined;
  let idleTimer: ReturnType<typeof setInterval> | undefined;
  let connectTimer: ReturnType<typeof setTimeout> | undefined;
  const audio = typeof AudioContext !== "undefined" ? new AudioContext({ latencyHint: "interactive" }) : null;
  void audio?.resume().catch(() => undefined); // inside the tap: allowed to start
  const releaseAudioSession = holdAudioSession();

  const finish = (reason: LiveEndReason | null, failure: LiveFailure | null, detail?: string) => {
    if (ended) return;
    turnDone(); // the last exchange counts even when the session ends right after it
    ended = true;
    clearTimeout(maxTimer);
    clearInterval(idleTimer);
    clearTimeout(connectTimer);
    session?.stop();
    session = null;
    stream?.getTracks().forEach((track) => track.stop());
    if (token) void api.realtimeHangup(token).catch(() => undefined);
    void audio?.close().catch(() => undefined);
    releaseAudioSession();
    events.onLevel(0);
    events.onEnd(reason, failure, detail);
  };

  const follow = (id: string | null) => {
    if (!id) return;
    conversationId = id;
    options.onConversation?.(id);
  };

  const tracked: LiveEvents = {
    ...events,
    onHeard(text) {
      if (text.trim()) turnHeard = text;
      events.onHeard(text);
    },
    onReply(text) {
      turnSaid = text;
      events.onReply(text);
    },
  };

  const turnDone = () => {
    const heard = turnHeard.trim();
    const said = turnSaid.trim();
    const usedTool = turnUsedTool;
    turnHeard = "";
    turnSaid = "";
    turnUsedTool = false;
    if (!heard || !token) return; // EZO spoke first (greeting) or nothing was heard
    const sessionToken = token;
    pending = pending
      .then(() =>
        api.realtimeTurn({
          token: sessionToken,
          heard,
          said,
          tool_used: usedTool,
          conversation_id: conversationId,
          language: options.language,
        }),
      )
      .then((result) => follow(result.conversation_id))
      .catch(() => undefined);
  };

  const tool = async (sessionToken: string, name: string, args: Record<string, unknown>, signal: AbortSignal) => {
    turnUsedTool = true;
    await pending;
    try {
      const result = await api.realtimeTool(
        { token: sessionToken, name, arguments: args, conversation_id: conversationId, language: options.language },
        signal,
      );
      follow(result.conversation_id);
      return result.output;
    } catch (error) {
      const message = error instanceof Error ? error.message : "unknown error";
      return `EZO javob bera olmadi: ${message}. Bajarildi dema; foydalanuvchiga qisqa ayt.`;
    }
  };

  const tryNext = (index: number) => {
    if (ended || !stream) return;
    const provider = queue[index];
    if (!provider) {
      finish(null, "connect-failed");
      return;
    }
    let connected = false;
    let current: ProviderContext | null = null;
    events.onPhase("connecting");
    events.onProvider?.(provider);
    clearTimeout(connectTimer);
    connectTimer = setTimeout(() => {
      if (!connected) context.fail("connect-failed", "timeout", true);
    }, CONNECT_TIMEOUT_MS);
    const context: ProviderContext = {
      language: options.language,
      stream,
      audio,
      events: tracked,
      firstText: options.firstText ?? null,
      tool,
      connected(sessionToken) {
        if (ended || connected) return;
        connected = true;
        token = sessionToken;
        clearTimeout(connectTimer);
        lastActivity = performance.now();
        maxTimer = setTimeout(() => finish("time-limit", null), Math.max(60, options.maxSeconds) * 1000);
        idleTimer = setInterval(() => {
          if (performance.now() - lastActivity > IDLE_LIMIT_MS) finish("idle", null);
        }, 10_000);
      },
      fail(failure, detail, retryable) {
        if (ended || context !== current) return;
        current = null;
        session?.stop();
        session = null;
        if (!connected && retryable && index + 1 < queue.length) {
          tryNext(index + 1);
          return;
        }
        finish(null, connected ? "dropped" : failure, detail);
      },
      activity() {
        lastActivity = performance.now();
      },
      turnDone() {
        if (context === current) turnDone();
      },
      ended() {
        if (context === current) finish("provider-ended", null);
      },
    };
    current = context;
    const started = STARTERS[provider](context);
    session = started;
    sayText = (text) => started.say?.(text);
  };

  if (queue.length === 0) {
    queueMicrotask(() => finish(null, "unsupported"));
  } else {
    events.onPhase("connecting");
    void navigator.mediaDevices
      .getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1 } })
      .then((media) => {
        if (ended) {
          media.getTracks().forEach((track) => track.stop());
          return;
        }
        stream = media;
        tryNext(0);
      })
      .catch((error: unknown) => {
        const name = error instanceof DOMException ? error.name : "";
        finish(null, name === "NotAllowedError" || name === "SecurityError" ? "mic-denied" : "no-mic");
      });
  }

  return {
    stop: () => finish("stopped", null),
    say: (text) => {
      if (!ended && text.trim()) sayText?.(text.trim());
    },
  };
}
