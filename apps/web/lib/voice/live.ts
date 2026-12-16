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

import { atlasResponse } from "../../components/robot/atlas-model";
import { atlasCommand } from "../intent/command";
import { closesConversation, GOODBYE_GRACE_MS, isFarewell } from "./farewell";
import { voiceVolume } from "./engine";
import { startThinkingChime } from "./thinking-chime";
import { watchSpeakerAudio } from "./speaker-audio";
import { LiveQueue } from "./live-queue";
import { interruptOf, type Interrupt } from "./interrupt";
import { keywordWatchAllowed } from "./barge-in";
import { watchSpeech } from "../speech";
import {
  FOLLOW_UP_MS,
  LATE_RESULT_DELAY_MS,
  NOT_FOR_HAMROH,
  ORDER_CANCELLED,
  ORDER_PENDING,
  CORRECTION_HINT,
  ROOM_HINT,
  STOP_HINT,
  cancelsOrder,
  isAddressed,
  latePrompt,
} from "./room";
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
  /** Noisy-room mode (see room.ts): answer only words meant for Hamroh, keep orders safe. */
  focus?: boolean;
}): LiveHandle {
  const focus = options.focus === true;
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
  let question = 0;
  let resumedListening = false;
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
  // Other people in the room (room.ts): who the words are for, and orders that must not be lost.
  let followUntil = performance.now() + FOLLOW_UP_MS;
  let decided: boolean | null = null; // the current turn: for Hamroh (true) or the room (false)
  const orders = new Set<AbortController>();
  let pendingLate: string | null = null;
  let lateTimer: ReturnType<typeof setTimeout> | undefined;
  /**
   * Noisy-room mode: while Hamroh works on an order the room is not heard, so nobody's chatter
   * cancels it (a tap on the stage still ends the session).
   */
  let working = 0;
  const holdMicrophone = (delta: 1 | -1) => {
    if (!focus) return;
    working = Math.max(0, working + delta);
    stream?.getAudioTracks().forEach((track) => { track.enabled = working === 0; });
    watchKeywords(working > 0);
  };
  /** The owner called Hamroh while it works: they are heard again (the order still runs). */
  const releaseMicrophone = () => {
    working = 0;
    stream?.getAudioTracks().forEach((track) => { track.enabled = true; });
    watchKeywords(false);
  };
  /**
   * While the microphone is held, the browser still listens for Hamroh's keywords
   * ("Hamroh", "to'xta", "yo'q, unaqa demadim"), where the device allows two listeners.
   */
  let keywordWatch: (() => void) | null = null;
  const watchKeywords = (on: boolean) => {
    if (!on || ended) {
      keywordWatch?.();
      keywordWatch = null;
      return;
    }
    if (keywordWatch || !keywordWatchAllowed()) return;
    keywordWatch = watchSpeech(options.language ?? "uz", (text) => {
      const kind = interruptOf(text, turnSaid);
      if (kind) onKeyword(kind);
    });
  };
  /** This turn's keyword, acted on once ("to'xta" may still become "yo'q, unaqa demadim"). */
  let interrupted: Interrupt | null = null;
  /** "Hamroh" / "to'xta" / "yo'q, unaqa demadim" while Hamroh speaks or works: stop and listen. */
  const onKeyword = (kind: Interrupt) => {
    if (ended || interrupted === kind || interrupted === "correct") return;
    interrupted = kind;
    if (kind !== "call") {
      // A stop or a correction drops the order too; a call only wants Hamroh's ear.
      orders.forEach((order) => order.abort());
      orders.clear();
      pendingLate = null;
      clearTimeout(lateTimer);
    }
    releaseMicrophone();
    followUntil = Math.max(followUntil, performance.now() + FOLLOW_UP_MS);
    session?.interrupt?.();
    if (kind === "correct") session?.contextualUpdate?.(CORRECTION_HINT);
    else if (kind === "stop") session?.contextualUpdate?.(STOP_HINT);
  };
  const addressed = (): boolean => {
    if (decided !== null) return decided;
    const now = performance.now();
    const ok = isAddressed({ focus, heard: turnHeard, now, followUntil });
    if (!turnHeard.trim()) return ok; // judged again once the words are known
    decided = ok;
    if (ok) followUntil = Math.max(followUntil, now + FOLLOW_UP_MS);
    else {
      events.onIgnored?.();
      session?.contextualUpdate?.(ROOM_HINT);
    }
    return ok;
  };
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
    clearTimeout(lateTimer);
    pendingLate = null;
    orders.forEach((order) => order.abort());
    orders.clear();
    watchKeywords(false);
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

  // The presentation outlives interim transcript clears and the provider's answer.
  let shown = "";
  let initialCommand = options.firstText?.trim() ?? "";
  const showAtlas = (command: string) => {
    if (shown !== command && events.onAtlas && atlasCommand(command)) {
      shown = command;
      events.onAtlas(command);
    }
  };
  /** A question about the district's own figures: answered only by Hamroh's tool. */
  const dataCommand = (text: string) => Boolean(text && atlasCommand(text) && !atlasResponse(text));

  const presentationReply = () => {
    const command = turnHeard || initialCommand;
    if (!command || !events.onAtlas || !atlasCommand(command) || !addressed()) return;
    if (speakerAudio && shown !== command && !(verifiedEpoch === speakerEpoch && verifiedStatus === "recognized")) return;
    showAtlas(command);
    return atlasResponse(command);
  };
  // The model's words about the district's figures wait for Hamroh's answer: before it they
  // are a guess or a web search ("rasmiy manbalarda topilmadi"), so they are not spoken.
  const holdSpeech = () => !turnUsedTool && dataCommand(turnHeard || initialCommand) && addressed();
  const tracked: LiveEvents = {
    ...events,
    onPhase(next) {
      const before = phase;
      phase = next;
      speakerAudio?.listen(next === "listening");
      // Right after Hamroh's answer the owner may go on without naming it.
      if (before === "speaking" && next === "listening") {
        followUntil = performance.now() + FOLLOW_UP_MS;
        // Barge-in may arrive without a provider turn-complete event.
        resumedListening = true;
      }
      events.onPhase(next);
      if (closing && next === "listening") finish("goodbye", null);
      if (next === "listening") sayLateSoon();
    },
    onHeard(text) {
      // Talking again after "yo'q, rahmat" ("...aytgancha, yana bir narsa") keeps it open.
      // (A late piece of the farewell's own transcript does not count.)
      if (closing && text.trim() && !farewell.includes(text.trim()) && !isFarewell(text)) {
        closing = false;
        clearTimeout(goodbyeTimer);
      }
      if (text.trim() && resumedListening) {
        turnHeard = "";
        turnSaid = "";
        turnUsedTool = false;
        resumedListening = false;
      }
      if (text.trim() && !turnHeard) {
        question++;
        shown = "";
        initialCommand = "";
        decided = null;
        interrupted = null;
        events.onTurnStart?.();
      }
      if (text.trim() && !turnHeard && speakerAudio) { speakerEpoch++; speakerStatus = "uncertain"; }
      // Hamroh's keywords while it speaks or works: stop the voice (and the order) and listen.
      const busy = phase === "speaking" || phase === "thinking" || orders.size > 0 || Boolean(pendingLate);
      const keyword = busy && text.trim() ? interruptOf(text, turnSaid) : null;
      if (keyword && (keyword === "call" || isAddressed({ focus, heard: text, now: performance.now(), followUntil }))) onKeyword(keyword);
      // "To'xta" / "bekor qil": the owner drops the order that is still running (or waiting to be said).
      if ((orders.size || pendingLate) && cancelsOrder(text) && isAddressed({ focus, heard: text, now: performance.now(), followUntil })) {
        orders.forEach((order) => order.abort());
        orders.clear();
        pendingLate = null;
        clearTimeout(lateTimer);
      }
      if (text.trim()) void identify();
      if (text.trim()) turnHeard = text;
      events.onHeard(text);
    },
    onReply(text) {
      if (decided === false) {
        events.onReply(""); // an answer to the room is not shown
        return;
      }
      if (text && !shown) presentationReply();
      turnSaid = text;
      events.onReply(text);
    },
  };

  const turnDone = () => {
    if (decided === null && turnHeard.trim()) addressed(); // words that arrived after the answer
    if (decided === false) {
      // The room talking: nothing is saved to the chat or memory, nothing closes the session.
      turnHeard = "";
      turnSaid = "";
      turnUsedTool = false;
      decided = null;
      return;
    }
    if (!ended && !shown && turnHeard) presentationReply();
    decided = null;
    initialCommand = "";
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
    if (!ended && !usedTool && dataCommand(heard)) {
      // The model did not ask Hamroh: the figures come from Hamroh now (its tool keeps the turn).
      speakerAudio?.clear();
      passOn(sessionToken, heard);
      return;
    }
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

  /**
   * The model asks Hamroh. When the provider gives up on the call (someone in the room spoke,
   * so it cancelled), the order still runs to the end and its result is said afterwards.
   * Only the owner's own "to'xta / bekor qil" or the end of the session drops it.
   */
  const tool = (sessionToken: string, name: string, args: Record<string, unknown>, signal: AbortSignal): Promise<string> => {
    if (!addressed()) return Promise.resolve(NOT_FOR_HAMROH);
    const order = new AbortController();
    orders.add(order);
    holdMicrophone(1);
    const work = runTool(sessionToken, name, args, signal, true, order.signal)
      .catch(() => "Hamroh javob bera olmadi. Bajarildi dema; foydalanuvchiga qisqa ayt.")
      .finally(() => orders.delete(order));
    return new Promise<string>((resolve) => {
      let answered = false;
      const leave = () => {
        if (answered) return;
        answered = true;
        holdMicrophone(-1);
        resolve(order.signal.aborted ? ORDER_CANCELLED : ORDER_PENDING);
        void work.then((output) => {
          if (!order.signal.aborted) sayLate(sessionToken, output);
        });
      };
      if (signal.aborted) leave();
      else signal.addEventListener("abort", leave, { once: true });
      void work.then((output) => {
        signal.removeEventListener("abort", leave);
        if (answered) return;
        answered = true;
        holdMicrophone(-1);
        resolve(order.signal.aborted ? ORDER_CANCELLED : output);
      });
    });
  };

  /** A finished order whose call the provider had dropped: said once Hamroh is listening again. */
  const sayLate = (sessionToken: string, output: string) => {
    if (ended || sessionToken !== token) return;
    closing = false;
    clearTimeout(goodbyeTimer);
    pendingLate = latePrompt(output);
    followUntil = Math.max(followUntil, performance.now() + 2 * FOLLOW_UP_MS);
    sayLateSoon();
  };

  const sayLateSoon = () => {
    clearTimeout(lateTimer);
    if (!pendingLate || ended || phase !== "listening") return;
    lateTimer = setTimeout(() => {
      // Never over the owner: if they are talking, wait for the next quiet moment.
      if (!pendingLate || ended || phase !== "listening" || turnHeard.trim()) return;
      const text = pendingLate;
      pendingLate = null;
      sayText?.(text);
    }, LATE_RESULT_DELAY_MS);
  };

  /**
   * `mark`: the call belongs to the current turn (the model called the tool itself).
   * `signal` is the provider's (it stops the chime); `keep`, when given, is what can cancel
   * the request itself.
   */
  const runTool = (
    sessionToken: string,
    name: string,
    args: Record<string, unknown>,
    signal: AbortSignal,
    mark: boolean,
    keep?: AbortSignal,
  ) => {
    const ownerQuestion = question;
    const request = keep ?? signal;
    const heard = turnHeard || initialCommand;
    const argument = typeof args.request === "string" ? args.request.trim() : "";
    // Prefer the unmodified utterance. A tool call can arrive before the transcript,
    // or expand "open my map" into an unrelated internet search.
    const local = mark && name === PASS_ON_TOOL && events.onAtlas
      ? (atlasResponse(heard) ? heard : !heard ? argument : "")
      : "";
    const line = atlasResponse(local);
    // The district's figures: Hamroh gets the user's own words, not the model's rewrite
    // ("Search for a district digital twin"), and the map opens while it works.
    const figures = name === PASS_ON_TOOL && !line ? (dataCommand(heard) ? heard : !heard && dataCommand(argument) ? argument : "") : "";
    if (figures) {
      args = { ...args, request: figures };
      showAtlas(figures);
    }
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
      if (line) {
        if (ended || signal.aborted || request.aborted || ownerQuestion !== question) return ORDER_CANCELLED;
        showAtlas(local);
        if (!turnHeard) turnHeard = local;
        // No server chat request ran. Let realtimeTurn save this exchange once.
        return line;
      }
      try {
        const result = await api.realtimeTool(
          { token: sessionToken, name, arguments: args, conversation_id: conversationId, language: options.language },
          request,
        );
        if (result.ok && mark && !signal.aborted && ownerQuestion === question) turnUsedTool = true;
        if (result.ok && !request.aborted && !signal.aborted && ownerQuestion === question) {
          events.onAgent?.(result.agent ?? null, Boolean(result.dispatched), result.output, result.citations ?? []);
          if (result.presentation) events.onPresentation?.(result.presentation);
        }
        follow(result.conversation_id);
        return result.output;
      } catch (error) {
        const message = error instanceof Error ? error.message : "unknown error";
        if (!request.aborted) events.onPersistenceError?.(saveErrorKind(error));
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
      focus,
      addressed,
      presentationReply,
      holdSpeech,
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
