/**
 * Hands-free start: Optimus waits, with one microphone, for a clap, a finger snap or its
 * name ("Optimus"), and then starts a conversation without anyone pressing a button.
 *
 * - Clap and snap: detected on this device (ClapDetector); nothing leaves the device.
 * - "Optimus": only a short phrase (a quarter second to four seconds of speech) is sent to
 *   the server recogniser to check whether it was Optimus's name. Longer talk is ignored,
 *   so a conversation in the room is not uploaded. At most one check runs at a time and
 *   at most WAKE_CHECKS_PER_MINUTE per minute.
 *
 * The listener holds the microphone only while it waits; the conversation itself uses
 * its own recording (phones give the microphone to one recording at a time).
 */

import { ClapDetector, clapProcessorSource } from "@ezo/perception-client";
import type { LanguageCode } from "@ezo/shared";
import { createStoredValue } from "@/lib/stored-value";
import { pickRecorderType } from "./engine";

export type HandsFreeTrigger = { kind: "clap" } | { kind: "wake"; rest: string };
export type HandsFreeStatus = "off" | "starting" | "waiting" | "denied" | "error";

/** On by default: the owner asked for Optimus to answer a clap, a snap or its name. */
export const storedHandsFree = createStoredValue<"on" | "off">("ezo-handsfree", "on", (v): v is "on" | "off" => v === "on" || v === "off");

/** What Optimus says when it is called, before it listens. */
export const CALLED_REPLY: Readonly<Record<LanguageCode, string>> = {
  uz: "Labbay, eshitaman.",
  en: "Yes, I'm listening.",
  ru: "Да, слушаю.",
};

// How "Optimus" is written back by a recogniser in Uzbek, Russian or English ("Optimus",
// "Aptimus", "Optimis", "Оптимус", "Аптимус", …). The assistant's earlier name, "Hamroh"
// ("Hamro", "Xamrox", "Хамрох", "Гамро", …), still wakes it, so old habits keep working.
const WAKE = /(?:^|[^\p{L}])([oa]pt[iy]m[uoi]u?s|[оа]пт[иы]м[уюои]с|[hx]a?mro[hx]?|hamrah|humroh|[хгx]амро[хx]?|хамра[хx]?)(?=$|[^\p{L}])/iu;

/** Whether a short transcript calls Optimus; returns what was said after the name (may be ""). */
export function matchWakeWord(transcript: string): string | null {
  const text = transcript.normalize("NFC").trim();
  const match = WAKE.exec(text);
  if (!match) return null;
  // The name must open the phrase (a few words at most before it: "Hey Optimus", "Salom Optimus").
  const before = text.slice(0, match.index).trim();
  if (before.split(/\s+/).filter(Boolean).length > 2) return null;
  return text
    .slice(match.index + match[0].length)
    .replace(/^[\s,.!?:;—–-]+/u, "")
    .trim();
}

const WAKE_MIN_MS = 250;
const WAKE_MAX_MS = 4000;
const END_SILENCE_MS = 650;
const RECORDER_ROTATE_MS = 9000;
export const WAKE_CHECKS_PER_MINUTE = 20;

export interface HandsFreeOptions {
  onTrigger: (trigger: HandsFreeTrigger) => void;
  onStatus?: (status: HandsFreeStatus) => void;
  /** Server recognition of a short phrase; "" when nothing was understood. */
  transcribe?: (audio: Blob, filename: string) => Promise<string>;
}

export class HandsFreeListener {
  private generation = 0;
  private stream: MediaStream | null = null;
  private context: AudioContext | null = null;
  private node: AudioWorkletNode | null = null;
  private recorder: MediaRecorder | null = null;
  private chunks: Blob[] = [];
  private recorderStartedAt = 0;
  private speechAt: number | null = null;
  private lastLoudAt = 0;
  private noise = 0.01;
  private checking = false;
  private checks: number[] = [];
  private readonly detector = new ClapDetector({ sensitivity: 1.6 }); // snaps are quieter than claps

  constructor(private readonly options: HandsFreeOptions) {}

  async start(): Promise<void> {
    this.stop();
    const token = ++this.generation;
    this.options.onStatus?.("starting");
    try {
      if (!globalThis.isSecureContext || !navigator.mediaDevices?.getUserMedia) throw new Error("no microphone API");
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: { channelCount: 1, echoCancellation: true, noiseSuppression: false, autoGainControl: false },
      });
      if (token !== this.generation) {
        stream.getTracks().forEach((track) => track.stop());
        return;
      }
      this.stream = stream;
      for (const track of stream.getAudioTracks()) {
        track.addEventListener("ended", () => token === this.generation && this.fail("error"), { once: true });
      }
      const context = new AudioContext({ latencyHint: "interactive" });
      this.context = context;
      const url = URL.createObjectURL(new Blob([clapProcessorSource], { type: "text/javascript" }));
      try {
        await context.audioWorklet.addModule(url);
      } finally {
        URL.revokeObjectURL(url);
      }
      if (token !== this.generation) return;
      void context.resume().catch(() => undefined); // phones allow it while the microphone is open
      const origin = performance.now() - context.currentTime * 1000;
      const node = new AudioWorkletNode(context, "ezo-clap-pcm", { numberOfInputs: 1, numberOfOutputs: 1, outputChannelCount: [1] });
      this.node = node;
      node.port.onmessage = (event: MessageEvent<{ samples: Float32Array; time: number }>) => {
        if (token !== this.generation) return;
        try {
          const { samples, time } = event.data;
          if (samples instanceof Float32Array && samples.length <= 2048) this.onWindow(samples, context.sampleRate, origin + time);
        } finally {
          if (token === this.generation) node.port.postMessage("ack");
        }
      };
      context.createMediaStreamSource(stream).connect(node);
      node.connect(context.destination);
      if (this.options.transcribe && typeof MediaRecorder !== "undefined") this.startRecorder();
      this.options.onStatus?.("waiting");
    } catch (error) {
      if (token !== this.generation) return;
      const denied = error instanceof DOMException && (error.name === "NotAllowedError" || error.name === "SecurityError");
      this.fail(denied ? "denied" : "error");
    }
  }

  stop(): void {
    ++this.generation;
    if (this.recorder && this.recorder.state !== "inactive") {
      this.recorder.ondataavailable = null;
      this.recorder.onstop = null;
      this.recorder.stop();
    }
    this.recorder = null;
    this.chunks = [];
    this.speechAt = null;
    if (this.node) {
      this.node.port.onmessage = null;
      this.node.disconnect();
      this.node = null;
    }
    this.stream?.getTracks().forEach((track) => track.stop());
    this.stream = null;
    const context = this.context;
    this.context = null;
    if (context) void context.close().catch(() => undefined);
    this.detector.reset();
  }

  private fail(status: HandsFreeStatus): void {
    this.stop();
    this.options.onStatus?.(status);
  }

  private trigger(trigger: HandsFreeTrigger): void {
    this.stop(); // the conversation takes the microphone from here
    this.options.onTrigger(trigger);
  }

  private onWindow(samples: Float32Array, sampleRate: number, at: number): void {
    if (this.detector.push(samples, sampleRate, at).length > 0) {
      this.trigger({ kind: "clap" });
      return;
    }
    let sum = 0;
    for (const sample of samples) sum += sample * sample;
    const rms = Math.sqrt(sum / samples.length);
    const now = performance.now();
    const loud = rms > Math.max(0.02, this.noise * 3);
    if (!loud) this.noise = 0.995 * this.noise + 0.005 * Math.min(rms, 0.05);
    if (loud) {
      this.speechAt ??= now;
      this.lastLoudAt = now;
    }
    if (!this.recorder) return;
    if (this.speechAt !== null && !loud && now - this.lastLoudAt >= END_SILENCE_MS) {
      const length = this.lastLoudAt - this.speechAt;
      this.speechAt = null;
      if (length >= WAKE_MIN_MS && length <= WAKE_MAX_MS && this.mayCheck(now)) this.rotateRecorder(true);
      else this.rotateRecorder(false);
    } else if (this.speechAt === null && now - this.recorderStartedAt > RECORDER_ROTATE_MS) {
      this.rotateRecorder(false); // keep the waiting recording short: drop silence
    }
  }

  private mayCheck(now: number): boolean {
    this.checks = this.checks.filter((at) => now - at < 60_000);
    if (this.checking || this.checks.length >= WAKE_CHECKS_PER_MINUTE) return false;
    this.checks.push(now);
    return true;
  }

  private startRecorder(): void {
    if (!this.stream) return;
    const type = pickRecorderType((candidate) => MediaRecorder.isTypeSupported(candidate));
    const recorder = new MediaRecorder(this.stream, type ? { mimeType: type } : undefined);
    this.chunks = [];
    recorder.ondataavailable = (event) => {
      if (event.data.size > 0) this.chunks.push(event.data);
    };
    recorder.start(250);
    this.recorder = recorder;
    this.recorderStartedAt = performance.now();
  }

  /** Ends the current recording (checking it for "Optimus" when asked) and starts the next. */
  private rotateRecorder(check: boolean): void {
    const recorder = this.recorder;
    if (!recorder) return;
    const token = this.generation;
    recorder.onstop = () => {
      const mime = recorder.mimeType || "audio/webm";
      const blob = new Blob(this.chunks.splice(0), { type: mime });
      if (token === this.generation) this.startRecorder();
      if (check && blob.size > 0) void this.check(blob, mime, token);
    };
    this.recorder = null;
    recorder.stop();
  }

  private async check(blob: Blob, mime: string, token: number): Promise<void> {
    const transcribe = this.options.transcribe;
    if (!transcribe) return;
    this.checking = true;
    try {
      const ext = mime.includes("ogg") ? "ogg" : mime.includes("mp4") ? "m4a" : "webm";
      const text = await transcribe(blob, `wake.${ext}`);
      if (token !== this.generation) return;
      const rest = matchWakeWord(text);
      if (rest !== null) this.trigger({ kind: "wake", rest });
    } catch {
      // A failed check is just a missed call; the listener keeps waiting.
    } finally {
      this.checking = false;
    }
  }
}
