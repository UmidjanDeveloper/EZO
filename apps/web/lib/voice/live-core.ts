/**
 * Shared pieces of the live conversation (types, limits, error mapping). Kept apart from
 * `live.ts` so the provider modules do not import it back (no import cycle).
 */

import type { HamrohPresentation, LanguageCode, RealtimeProvider, SourceCitation } from "@ezo/shared";
import { ApiError } from "@ezo/shared";
import type { MouthShape } from "./mouth";

export type LivePhase = "connecting" | "listening" | "thinking" | "speaking";
export type LiveEndReason = "stopped" | "time-limit" | "idle" | "provider-ended" | "goodbye";
export type LiveFailure = "mic-denied" | "no-mic" | "unsupported" | "quota" | "not-configured" | "connect-failed" | "dropped";

export interface LiveEvents {
  onPhase(phase: LivePhase): void;
  /** Hamroh's voice loudness 0..1 (for the humanoid's mouth). */
  onLevel(level: number): void;
  /** Hamroh's mouth shape from its voice (null when silent or unmeasurable). */
  onMouth?(shape: MouthShape | null): void;
  /** What the user said in the current turn (grows while they speak). */
  onHeard(text: string): void;
  onTurnStart?(): void;
  onAtlas?(command: string): void;
  /** Hamroh's structured result for an Atlas command (the mahalla and figures it chose). */
  onPresentation?(presentation: HamrohPresentation): void;
  /** What Hamroh is saying in the current reply (grows while it speaks). */
  onReply(text: string): void;
  /** The agent that answered through Hamroh's tool (and whether a Telegram message was prepared). */
  onAgent?(agent: string | null, dispatched: boolean, output: string, citations: SourceCitation[]): void;
  onProvider?(provider: RealtimeProvider): void;
  onSpeaker?(status: "recognized" | "unknown" | "uncertain", name: string | null): void;
  onPersistenceError?(detail: string): void;
  /** Noisy-room mode: words that were not meant for Hamroh were heard and not answered. */
  onIgnored?(): void;
  /** The session is over: a normal end (reason) or a failure (failure, detail). */
  onEnd(reason: LiveEndReason | null, failure: LiveFailure | null, detail?: string): void;
}

/** What a provider session gets from the conversation. */
export interface ProviderContext {
  language: LanguageCode | null;
  stream: MediaStream;
  audio: AudioContext | null;
  events: LiveEvents;
  /** Noisy-room mode: Hamroh answers only words meant for it and is not cut off by the room. */
  focus: boolean;
  /**
   * Whether the words of the current turn are for Hamroh. Providers ask when an answer starts
   * (and again when the transcript arrives); `false` means drop that answer.
   */
  addressed(): boolean;
  presentationReply?(): string | undefined;
  /**
   * True while the model's own words must not be spoken: a question about the district's
   * figures before Hamroh's tool has answered it (the model would guess or search).
   */
  holdSpeech?(): boolean;
  /** Said first instead of a greeting (e.g. what followed "Hamroh" in a wake phrase). */
  firstText: string | null;
  /** Runs the `ezo` tool on the server; resolves with the text for the model. */
  tool(token: string, name: string, args: Record<string, unknown>, signal: AbortSignal): Promise<string>;
  /** The provider is connected and listening. */
  conversationId?(): string | null;
  connected(token: string, conversationId?: string | null): void;
  /** The provider failed. `retryable` (before connecting): the next provider may try. */
  fail(failure: LiveFailure, detail: string | undefined, retryable: boolean): void;
  /** The user spoke (keeps the session from ending as idle). */
  activity(): void;
  /** Hamroh finished answering: the exchange (what was heard and said) is reported to Hamroh. */
  turnDone(): void;
  /** The provider ended the conversation normally (e.g. the agent said goodbye). */
  ended(): void;
}

export interface ProviderSession {
  stop(): void;
  contextualUpdate?(text: string): void;
  /** Stop Hamroh's current answer at once (the owner called it, said "to'xta" or corrected it) and listen. */
  interrupt?(): void;
  /** Typed words from the user (interrupts Hamroh). */
  say?(text: string): void;
}

export interface LiveHandle {
  stop(): void;
  /** Send typed words into the conversation (interrupting Hamroh). */
  say(text: string): void;
}

/** Ends a quiet session: nobody spoke for this long. */
export const IDLE_LIMIT_MS = 3 * 60_000;
/** A provider must be connected within this time after the microphone is open. */
export const CONNECT_TIMEOUT_MS = 20_000;

export function liveVoiceSupported(): boolean {
  return (
    typeof window !== "undefined" &&
    Boolean(navigator.mediaDevices?.getUserMedia) &&
    typeof window.AudioContext !== "undefined" &&
    (typeof window.RTCPeerConnection !== "undefined" || typeof window.AudioWorkletNode !== "undefined")
  );
}

export function providerSupported(provider: RealtimeProvider): boolean {
  if (typeof window === "undefined") return false;
  if (provider === "openai" || provider === "elevenlabs") return typeof window.RTCPeerConnection !== "undefined";
  return typeof window.WebSocket !== "undefined" && typeof window.AudioWorkletNode !== "undefined";
}

/** Maps an API error from a session start to a failure kind (and whether to try the next provider). */
export function classifyStartError(error: unknown): { failure: LiveFailure; retryable: boolean; detail?: string } {
  if (error instanceof ApiError) {
    if (error.status === 429) return { failure: "quota", retryable: false, detail: error.message };
    if (error.status === 503) return { failure: "not-configured", retryable: true, detail: error.message };
    if (error.code === "quota") return { failure: "quota", retryable: true, detail: error.message };
    return { failure: "connect-failed", retryable: true, detail: error.message };
  }
  if (error instanceof DOMException && error.name === "AbortError") return { failure: "connect-failed", retryable: false };
  return { failure: "connect-failed", retryable: true, detail: error instanceof Error ? error.message : undefined };
}

/** A save that failed before the server could have written it (busy database, network blip). */
export function transientSaveError(error: unknown): boolean {
  if (error instanceof ApiError) return error.status === 429 || error.status === 500 || error.status === 502 || error.status === 503;
  return error instanceof TypeError; // fetch could not reach the server
}

/** The kind of a failed save, for the stage notice: never the server's text or any value. */
export function saveErrorKind(error: unknown): string {
  if (error instanceof ApiError) return `HTTP ${error.status}`;
  return error instanceof TypeError ? "network" : "error";
}

/** Runs a background save, retrying once after a short pause when the failure was transient. */
export async function saveWithRetry<T>(work: () => Promise<T>, stillWanted: () => boolean, pauseMs = 1_500): Promise<T> {
  try {
    return await work();
  } catch (error) {
    if (!transientSaveError(error) || !stillWanted()) throw error;
    await new Promise((resolve) => setTimeout(resolve, pauseMs));
    return work();
  }
}
