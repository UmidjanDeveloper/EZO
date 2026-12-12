/**
 * Live speech-to-speech conversation with Hamroh — like talking to a person.
 *
 * The provider (the owner's ElevenLabs agent, Gemini Live or OpenAI Realtime) hears the
 * microphone continuously and answers with its own voice. When the user starts talking while Hamroh speaks, Hamroh stops
 * at once and listens (barge-in), then answers the new words.
 *
 * Providers are tried in the order the API lists them; if one cannot connect, the next is
 * used with the same microphone (asked for once). The API keys never reach the browser:
 * the server forwards the WebRTC offer (OpenAI) or hands out a short-lived token (ElevenLabs,
 * Gemini).
 * Questions that need Hamroh itself (facts, today's data, documents, memory, tasks) go
 * through the `ezo` tool, which runs an ordinary chat turn on the server.
 *
 * Cost guards: a session ends after the server's maximum length and after a few minutes
 * in which nobody spoke. It also ends itself when the user closes it ("yo'q, rahmat, hech
 * narsa kerak emas", "xayr"): Hamroh says goodbye, then the microphone goes off.
 */

import { closesConversation, GOODBYE_GRACE_MS, isFarewell } from "./farewell";
import { voiceVolume } from "./engine";
import { startThinkingChime } from "./thinking-chime";
import { watchSpeakerAudio } from "./speaker-audio";
import { LiveQueue } from "./live-queue";
import type { LanguageCode, RealtimeProvider } from "@ezo/shared";
import { api } from "../api";
import {
  CONNECT_TIMEOUT_MS,
  IDLE_LIMIT_MS,
  providerSupported,
  saveErrorKind,
  saveWithRetry,
  type LiveEndReason,
  type LiveEvents,
  type LiveFailure,
  type LiveHandle,
  type LivePhase,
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

/** The server's tool for Hamroh itself (apps/api voice/realtime.py TOOL_NAME). */
export const PASS_ON_TOOL = "ezo";

/** What the live model hears after Hamroh handled an order it had skipped: read it, add nothing. */
export function passOnPrompt(output: string): string {
  return (
    "[Hamroh tizimi javobi — foydalanuvchining oxirgi buyrug'i Hamrohga uzatildi. Asbobni qayta " +
    "chaqirma. Quyidagini foydalanuvchiga o'z tilida qisqa ayt, o'zingdan hech narsa qo'shma; " +
    `oldingi gapingni takrorlama.] ${output.slice(0, 4_000)}`
  );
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
  let speakerAudio: Awaited<ReturnType<typeof watchSpeakerAudio>> | null = null;
  let speakerStatus: "recognized" | "unknown" | "uncertain" | null = null;
  type SpeakerStatus = "recognized" | "unknown" | "uncertain" | null;
  let checkingSpeaker: Promise<SpeakerStatus> | null = null;
  let speakerEpoch = 0;
  let checkingEpoch = -1;
  let announcedSpeaker = "";
  let verifiedEpoch = -1;
  let verifiedStatus: SpeakerStatus = null;
  // The voice check is set up while the provider connects; a check waits for it to settle.
  let speakerReady: Promise<void> = Promise.resolve();
  const identify = async (): Promise<SpeakerStatus> => {
    await speakerReady;
    const epoch = speakerEpoch;
    if (checkingSpeaker && checkingEpoch === epoch) return checkingSpeaker;
    const sample = speakerAudio?.sample();
    if (!sample) return verifiedEpoch === epoch ? verifiedStatus : speakerStatus === null ? null : "uncertain";
    checkingEpoch = epoch;
    checkingSpeaker = api.verifySpeaker(sample).then((result) => {
      if (ended || result.status === "not_enrolled") return "uncertain" as const;
      if (epoch !== speakerEpoch) return result.status;
      verifiedEpoch = epoch; verifiedStatus = result.status;
      const announcement = `${result.status}:${result.name ?? ""}`;
      const changed = announcedSpeaker !== announcement;
      announcedSpeaker = announcement;
      speakerStatus = result.status;
      events.onSpeaker?.(result.status, result.name);
      if (changed) session?.contextualUpdate?.(result.status === "recognized"
        ? `Local voice similarity suggests ${result.name}. This is NOT authentication. If appropriate, greet them naturally by name (Uzbek: «${result.name}, labbay, eshitaman»).`
        : "Voice does not confidently match the enrolled person. Do not assume their identity or discuss their saved personal memories. Ask who is speaking; do not claim certainty.");
      return result.status;
    }).catch(() => {
      if (epoch === speakerEpoch) {
        speakerStatus = "uncertain";
        events.onSpeaker?.("uncertain", null);
      }
      return "uncertain" as const;
    }).finally(() => { if (checkingEpoch === epoch) checkingSpeaker = null; });
    return checkingSpeaker;
  };
  let stream: MediaStream | null = null;
  let session: ProviderSession | null = null;
  let sayText: ((text: string) => void) | null = null;
  let token = "";
  let conversationId: string | null = options.conversationId ?? null;
  // The current exchange, reported when Hamroh finishes answering (small talk never reaches
  // Hamroh through the tool, so this is how it lands in the chat and in memory).
  let turnHeard = "";
  let turnSaid = "";
  let turnUsedTool = false;
  // Reports and tool calls run one after another: a new chat is created only once.
  const queueWork = new LiveQueue();
  let lastActivity = performance.now();
  let maxTimer: ReturnType<typeof setTimeout> | undefined;
  let idleTimer: ReturnType<typeof setInterval> | undefined;
  let connectTimer: ReturnType<typeof setTimeout> | undefined;
  // "Yo'q, rahmat": end once Hamroh's goodbye has been spoken (or after a short grace).
  let phase: LivePhase = "connecting";
  let closing = false;
  let farewell = "";
  let goodbyeTimer: ReturnType<typeof setTimeout> | undefined;
  const chimes = new Set<() => void>();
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
    clearTimeout(goodbyeTimer);
    chimes.forEach((stop) => stop());
    chimes.clear();
    speakerAudio?.stop(); speakerAudio = null;
    session?.stop();
    session = null;
    stream?.getTracks().forEach((track) => track.stop());
    if (token) void api.realtimeHangup(token).catch(() => undefined);
    void audio?.close().catch(() => undefined);
    releaseAudioSession();
    events.onLevel(0);
    events.onMouth?.(null);
    events.onEnd(reason, failure, detail);
  };

  const follow = (id: string | null) => {
    if (!id) return;
    conversationId = id;
    options.onConversation?.(id);
  };

  const tracked: LiveEvents = {
    ...events,
    onPhase(next) {
      phase = next;
      speakerAudio?.listen(next === "listening");
      events.onPhase(next);
      if (closing && next === "listening") finish("goodbye", null);
    },
    onHeard(text) {
      // Talking again after "yo'q, rahmat" ("...aytgancha, yana bir narsa") keeps it open.
      // (A late piece of the farewell's own transcript does not count.)
      if (closing && text.trim() && !farewell.includes(text.trim()) && !isFarewell(text)) {
        closing = false;
        clearTimeout(goodbyeTimer);
      }
      if (text.trim() && !turnHeard && speakerAudio) { speakerEpoch++; speakerStatus = "uncertain"; }
      if (text.trim()) void identify();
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
    // A closing that did not ask Hamroh to do anything ("yo'q" to "Yuboraymi?" goes through the
    // tool and keeps the session open).
    if (!ended && heard && !usedTool && closesConversation(heard, said)) {
      closing = true;
      farewell = heard;
      clearTimeout(goodbyeTimer);
      goodbyeTimer = setTimeout(() => finish("goodbye", null), phase === "listening" ? 1_200 : GOODBYE_GRACE_MS);
    }
    if (!heard || !token) return; // Hamroh spoke first (greeting) or nothing was heard
    const sessionToken = token;
    const verification = identify();
    speakerAudio?.clear();
    void queueWork.run(async () => {
        const identity = await verification;
        return saveWithRetry(
          () =>
            api.realtimeTurn({
              token: sessionToken,
              heard,
              said,
              tool_used: usedTool,
              conversation_id: conversationId,
              language: options.language,
              speaker_status: identity,
            }),
          () => !ended,
        );
      })
      .then((result) => {
        follow(result.conversation_id);
        if (result.pass_to_tool) passOn(sessionToken, heard);
      })
      .catch((error) => events.onPersistenceError?.(saveErrorKind(error)));
  };

  // "Umiddan so'ra, nega ishlar sust?" is a Telegram order. When the live model answered it
  // itself (or asked the user instead), Hamroh gets the user's own words now and the model
  // reads Hamroh's answer (usually "Umidjonga so'rovni yuboraymi?") back to the user.
  const passOn = (sessionToken: string, heard: string) => {
    if (ended || sessionToken !== token) return;
    closing = false;
    clearTimeout(goodbyeTimer);
    const controller = new AbortController();
    void runTool(sessionToken, PASS_ON_TOOL, { request: heard }, controller.signal, false).then((output) => {
      if (ended || sessionToken !== token) return;
      sayText?.(passOnPrompt(output));
    });
  };

  const tool = (sessionToken: string, name: string, args: Record<string, unknown>, signal: AbortSignal) =>
    runTool(sessionToken, name, args, signal, true);

  /** `mark`: the call belongs to the current turn (the model called the tool itself). */
  const runTool = (
    sessionToken: string,
    name: string,
    args: Record<string, unknown>,
    signal: AbortSignal,
    mark: boolean,
  ) => {
    // "Ting-ting" while Hamroh works, so the wait does not sound like a dropped call.
    const stopChime = startThinkingChime(audio, voiceVolume);
    chimes.add(stopChime);
    const quiet = () => {
      stopChime();
      chimes.delete(stopChime);
    };
    signal.addEventListener("abort", quiet, { once: true });
    return queueWork.run(async () => {
      const identity = await identify();
      if (identity !== null && identity !== "recognized") return "Ovoz hali tanilmadi. Shaxsiy xotira va amallarni ishlatma. Yana bir necha soniya tabiiy gapirishini so‘ra.";
      try {
        const result = await api.realtimeTool(
          { token: sessionToken, name, arguments: args, conversation_id: conversationId, language: options.language },
          signal,
        );
        if (result.ok && mark) turnUsedTool = true;
        if (result.ok && !signal.aborted) {
          events.onAgent?.(result.agent ?? null, Boolean(result.dispatched), result.output, result.citations ?? []);
        }
        follow(result.conversation_id);
        return result.output;
      } catch (error) {
        const message = error instanceof Error ? error.message : "unknown error";
        if (!signal.aborted) events.onPersistenceError?.(saveErrorKind(error));
        return `Hamroh javob bera olmadi: ${message}. Bajarildi dema; foydalanuvchiga qisqa ayt.`;
      }
    }).finally(quiet);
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
      conversationId: () => conversationId,
      connected(sessionToken, id) {
        if (ended || connected || context !== current) return;
        follow(id ?? null);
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
        // Only explicitly enrolled accounts send short samples to the local encoder. This runs
        // next to the provider connection, so the greeting does not wait for it; tool calls
        // and turn reports wait in identify() until it has settled.
        const timeout = new Promise<null>((resolve) => setTimeout(() => resolve(null), 1500));
        speakerReady = Promise.race([api.speakerStatus().catch(() => null), timeout]).then(async (status) => {
          if (ended) return;
          if (status?.enrolled) {
            // Fail closed for personal tool recall when the enrolled encoder is offline.
            speakerStatus = "uncertain";
            if (status.available) {
              try {
                const capture = await watchSpeakerAudio(media);
                if (ended) { capture.stop(); return; }
                speakerAudio = capture;
              } catch { events.onSpeaker?.("uncertain", null); }
            }
          }
        });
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
