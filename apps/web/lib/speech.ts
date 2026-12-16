/**
 * Browser speech: recognition (microphone → text) and synthesis (text → voice).
 *
 * Uses the Web Speech API built into Chrome, Edge and Safari. Firefox has no
 * speech recognition; callers must check `speechRecognitionSupported()`.
 * Server-side realtime voice providers replace this in ROADMAP Phase 8 (realtime voice).
 */

import type { LanguageCode } from "@ezo/shared";

/* Minimal typings: the Web Speech API is not in every TypeScript DOM lib. */
interface RecognitionAlternative {
  transcript: string;
}
interface RecognitionResult {
  readonly isFinal: boolean;
  readonly length: number;
  [index: number]: RecognitionAlternative;
}
interface RecognitionEvent {
  readonly resultIndex: number;
  readonly results: { readonly length: number; [index: number]: RecognitionResult };
}
interface RecognitionErrorEvent {
  readonly error: string;
}
export interface SpeechRecognitionLike {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  onresult: ((event: RecognitionEvent) => void) | null;
  onerror: ((event: RecognitionErrorEvent) => void) | null;
  onend: (() => void) | null;
  start(): void;
  stop(): void;
  abort(): void;
}
type RecognitionConstructor = new () => SpeechRecognitionLike;

declare global {
  interface Window {
    SpeechRecognition?: RecognitionConstructor;
    webkitSpeechRecognition?: RecognitionConstructor;
  }
}

export const SPEECH_LOCALES: Record<LanguageCode, string> = {
  uz: "uz-UZ",
  en: "en-US",
  ru: "ru-RU",
};

function recognitionConstructor(): RecognitionConstructor | null {
  if (typeof window === "undefined") return null;
  return window.SpeechRecognition ?? window.webkitSpeechRecognition ?? null;
}

export function speechRecognitionSupported(): boolean {
  return recognitionConstructor() !== null;
}

export function speechSynthesisSupported(): boolean {
  return typeof window !== "undefined" && "speechSynthesis" in window;
}

export interface ListenHandlers {
  onInterim: (text: string) => void;
  /** The recording ended and the words are being recognised (server listener only). */
  onRecognizing?: () => void;
  /** `speechSeconds` is the measured speaking time when the listener can measure it. */
  meetingSpeaker?: (sample: number[], threshold: number) => string | undefined;
  onFinal: (text: string, info?: { speaker?: string; speechSeconds?: number | null; language?: LanguageCode | null }) => void;
  /** Called once when listening stops for any reason (after onFinal, if any). */
  onEnd: (error: string | null) => void;
}

/** Listen for one utterance. Returns a function that stops listening. */
export function listenOnce(language: LanguageCode, handlers: ListenHandlers): () => void {
  const Recognition = recognitionConstructor();
  if (!Recognition) {
    handlers.onEnd("not-supported");
    return () => undefined;
  }
  const recognition = new Recognition();
  recognition.lang = SPEECH_LOCALES[language];
  recognition.continuous = false;
  recognition.interimResults = true;

  let finalText = "";
  let error: string | null = null;
  let ended = false;

  recognition.onresult = (event) => {
    let interim = "";
    for (let i = event.resultIndex; i < event.results.length; i += 1) {
      const result = event.results[i];
      if (!result || result.length === 0) continue;
      const transcript = result[0]?.transcript ?? "";
      if (result.isFinal) finalText += transcript;
      else interim += transcript;
    }
    handlers.onInterim((finalText + interim).trim());
  };
  recognition.onerror = (event) => {
    // "no-speech" and "aborted" are normal (silence / user stopped).
    error = event.error;
  };
  recognition.onend = () => {
    if (ended) return;
    ended = true;
    const text = finalText.trim();
    if (text) handlers.onFinal(text);
    handlers.onEnd(text ? null : error);
  };

  try {
    recognition.start();
  } catch {
    handlers.onEnd("start-failed");
  }
  return () => recognition.stop();
}

/**
 * Keep listening in the background (while Hamroh speaks or works) and pass every partial
 * transcript to `onWords` until stopped. Recognition sessions end on their own after silence,
 * so they are restarted; a lost microphone or a refused permission just ends the watch
 * (the stop button still works). Returns a stop function.
 */
export function watchSpeech(language: LanguageCode, onWords: (text: string) => void): () => void {
  const Recognition = recognitionConstructor();
  if (!Recognition) return () => undefined;
  let stopped = false;
  let current: SpeechRecognitionLike | null = null;
  let restarts = 0;
  const begin = () => {
    if (stopped || restarts++ > 60) return;
    const recognition = new Recognition();
    current = recognition;
    recognition.lang = SPEECH_LOCALES[language];
    recognition.continuous = true;
    recognition.interimResults = true;
    let fatal = false;
    recognition.onresult = (event) => {
      let text = "";
      for (let i = event.resultIndex; i < event.results.length; i += 1) {
        text += event.results[i]?.[0]?.transcript ?? "";
      }
      if (!stopped && text.trim()) onWords(text.trim());
    };
    recognition.onerror = (event) => {
      fatal = ["not-allowed", "service-not-allowed", "audio-capture", "language-not-supported"].includes(event.error);
    };
    recognition.onend = () => {
      if (current === recognition) current = null;
      if (!stopped && !fatal) begin();
    };
    try {
      recognition.start();
    } catch {
      current = null;
    }
  };
  begin();
  return () => {
    stopped = true;
    current?.abort();
    current = null;
  };
}

/** Turn Markdown into plain sentences that sound natural when read aloud. */
export function toSpeakableText(markdown: string): string {
  return markdown
    // An act's official text (```lexuz) is read out; other code blocks are skipped.
    .replace(/(`{3,})lexuz\n([\s\S]*?)\n?\1/g, "\n$2\n")
    .replace(/```[\s\S]*?```/g, " ")
    .replace(/`([^`]*)`/g, "$1")
    .replace(/!\[[^\]]*\]\([^)]*\)/g, " ")
    .replace(/\[([^\]]+)\]\([^)]*\)/g, "$1")
    .replace(/https?:\/\/\S+/g, " ")
    .replace(/^\s{0,3}#{1,6}\s+/gm, "")
    .replace(/^\s*[-*+]\s+/gm, "")
    .replace(/^\s*\d+[.)]\s+/gm, "")
    .replace(/^\s*>\s?/gm, "")
    .replace(/\|/g, " ")
    .replace(/[*~]+/g, "")
    // Underscore emphasis (_word_, __word__) but not names like ANTHROPIC_API_KEY.
    .replace(/(^|[\s(])_{1,2}(?=\S)/g, "$1")
    .replace(/(\S)_{1,2}(?=[\s).,!?:;]|$)/g, "$1")
    .replace(/[\u{1F300}-\u{1FAFF}\u{2600}-\u{27BF}]/gu, "")
    .replace(/\s+/g, " ")
    .trim();
}

function pickVoice(locale: string): SpeechSynthesisVoice | null {
  const voices = window.speechSynthesis.getVoices();
  const prefix = locale.slice(0, 2).toLowerCase();
  return (
    voices.find((voice) => voice.lang.toLowerCase() === locale.toLowerCase()) ??
    voices.find((voice) => voice.lang.toLowerCase().startsWith(prefix)) ??
    null
  );
}

/** True when the device has a voice for the language (otherwise a default voice is used). */
export function hasVoiceFor(language: LanguageCode): boolean {
  if (!speechSynthesisSupported()) return false;
  return pickVoice(SPEECH_LOCALES[language]) !== null;
}

/** Speak text aloud. Resolves when finished or cancelled. */
export function speak(text: string, language: LanguageCode): Promise<void> {
  return new Promise((resolve) => {
    if (!speechSynthesisSupported() || !text.trim()) {
      resolve();
      return;
    }
    const synthesis = window.speechSynthesis;
    synthesis.cancel();
    const utterance = new SpeechSynthesisUtterance(text);
    const locale = SPEECH_LOCALES[language];
    utterance.lang = locale;
    const voice = pickVoice(locale);
    if (voice) utterance.voice = voice;
    utterance.rate = 1;
    utterance.onend = () => resolve();
    utterance.onerror = () => resolve();
    synthesis.speak(utterance);
  });
}

export function stopSpeaking(): void {
  if (speechSynthesisSupported()) window.speechSynthesis.cancel();
}
