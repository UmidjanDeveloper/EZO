/**
 * Gemini Live wire format (pure code: no browser APIs, so it is fully testable).
 *
 * Client → server: `setup`, `realtimeInput` (audio / text), `toolResponse`.
 * Server → client: `setupComplete`, `serverContent` (modelTurn audio, interrupted,
 * turnComplete, inputTranscription, outputTranscription), `toolCall`,
 * `toolCallCancellation`, `goAway`, `error`.
 */

/** The browser only ever opens a socket to this host (the token must go nowhere else). */
export const GEMINI_WS_HOST = "generativelanguage.googleapis.com";
export const GEMINI_INPUT_RATE = 16_000;
const MAX_MESSAGE = 1_000_000;
const MAX_TEXT = 8_000;

export function isGeminiSocketUrl(address: string): boolean {
  try {
    const url = new URL(address);
    return (
      url.protocol === "wss:" &&
      url.hostname === GEMINI_WS_HOST &&
      !url.port &&
      !url.username &&
      /^\/ws\/google\.ai\.generativelanguage\.v1(alpha|beta)\.GenerativeService\.BidiGenerateContentConstrained$/.test(url.pathname)
    );
  } catch {
    return false;
  }
}

export type GeminiEvent =
  | { kind: "ready" }
  | { kind: "audio"; data: string; rate: number }
  | { kind: "heard"; text: string; finished: boolean }
  | { kind: "said"; text: string }
  | { kind: "interrupted" }
  | { kind: "turn-complete" }
  | { kind: "tool"; id: string; name: string; args: Record<string, unknown> }
  | { kind: "tool-cancel"; ids: string[] }
  | { kind: "go-away" }
  | { kind: "error"; message: string };

const isObject = (value: unknown): value is Record<string, unknown> =>
  typeof value === "object" && value !== null && !Array.isArray(value);

/** Hide anything that looks like a key or token before showing a provider message. */
export function cleanProviderText(text: string): string {
  return text
    .replace(/auth_tokens\/\S+/g, "auth_tokens/***")
    .replace(/AIza[\w-]{10,}/g, "***")
    .replace(/AQ\.[\w.-]{10,}/g, "***")
    .replace(/\s+/g, " ")
    .trim()
    .slice(0, 300);
}

/** One server message → events. Malformed or oversized input yields no events (never throws). */
export function parseGeminiMessage(raw: unknown): GeminiEvent[] {
  let data: unknown = raw;
  if (typeof raw === "string") {
    if (raw.length > MAX_MESSAGE) return [];
    try {
      data = JSON.parse(raw);
    } catch {
      return [];
    }
  }
  if (!isObject(data)) return [];
  if (isObject(data.error)) {
    const message = typeof data.error.message === "string" ? cleanProviderText(data.error.message) : "";
    return [{ kind: "error", message }];
  }
  const events: GeminiEvent[] = [];
  if (data.setupComplete !== undefined) events.push({ kind: "ready" });

  const content = data.serverContent;
  if (isObject(content)) {
    const heard = content.inputTranscription;
    if (isObject(heard) && (typeof heard.text === "string" || heard.finished === true)) {
      events.push({
        kind: "heard",
        text: typeof heard.text === "string" ? heard.text.slice(0, MAX_TEXT) : "",
        finished: heard.finished === true,
      });
    }
    if (content.interrupted === true) events.push({ kind: "interrupted" });
    const turn = content.modelTurn;
    if (content.interrupted !== true && isObject(turn) && Array.isArray(turn.parts)) {
      for (const part of turn.parts.slice(0, 32)) {
        if (!isObject(part) || part.thought === true || !isObject(part.inlineData)) continue;
        const { mimeType, data: audio } = part.inlineData;
        const rate = typeof mimeType === "string" ? /^audio\/pcm;rate=(\d{4,5})$/.exec(mimeType)?.[1] : undefined;
        if (rate && typeof audio === "string" && audio.length <= 640_000 && /^[A-Za-z0-9+/]*={0,2}$/.test(audio)) {
          events.push({ kind: "audio", data: audio, rate: Number(rate) });
        }
      }
    }
    const said = content.outputTranscription;
    if (isObject(said) && typeof said.text === "string" && said.text) {
      events.push({ kind: "said", text: said.text.slice(0, MAX_TEXT) });
    }
    if (content.turnComplete === true) events.push({ kind: "turn-complete" });
  }

  const call = data.toolCall;
  if (isObject(call) && Array.isArray(call.functionCalls)) {
    for (const fn of call.functionCalls.slice(0, 8)) {
      if (!isObject(fn) || typeof fn.name !== "string" || typeof fn.id !== "string" || !fn.id) continue;
      if (!/^[A-Za-z_][A-Za-z0-9_]{0,79}$/.test(fn.name)) continue;
      events.push({ kind: "tool", id: fn.id.slice(0, 150), name: fn.name, args: isObject(fn.args) ? fn.args : {} });
    }
  }
  const cancel = data.toolCallCancellation;
  if (isObject(cancel) && Array.isArray(cancel.ids)) {
    const ids = cancel.ids.filter((id): id is string => typeof id === "string").slice(0, 20);
    if (ids.length) events.push({ kind: "tool-cancel", ids });
  }
  if (isObject(data.goAway)) events.push({ kind: "go-away" });
  return events;
}

export const setupMessage = (setup: unknown) => ({ setup });
export const textMessage = (text: string) => ({ realtimeInput: { text } });
export const audioMessage = (base64: string) => ({
  realtimeInput: { audio: { data: base64, mimeType: `audio/pcm;rate=${GEMINI_INPUT_RATE}` } },
});
export const toolResponseMessage = (responses: { id: string; name: string; output: unknown }[]) => ({
  toolResponse: {
    functionResponses: responses.map((r) => ({ id: r.id, name: r.name, response: { output: r.output } })),
  },
});

/** Float32 samples in [-1, 1] → 16-bit little-endian PCM → base64. */
export function pcm16Base64(samples: Float32Array): string {
  const bytes = new Uint8Array(samples.length * 2);
  const view = new DataView(bytes.buffer);
  for (let i = 0; i < samples.length; i++) {
    const s = Math.max(-1, Math.min(1, samples[i] ?? 0));
    view.setInt16(i * 2, s < 0 ? Math.round(s * 0x8000) : Math.round(s * 0x7fff), true);
  }
  let binary = "";
  for (let i = 0; i < bytes.length; i += 0x2000) binary += String.fromCharCode(...bytes.subarray(i, i + 0x2000));
  return btoa(binary);
}

/** base64 16-bit little-endian PCM → Float32 samples. */
export function base64Pcm16ToFloat(base64: string): Float32Array<ArrayBuffer> {
  const binary = atob(base64);
  const count = Math.floor(binary.length / 2);
  const out = new Float32Array(count);
  for (let i = 0; i < count; i++) {
    const lo = binary.charCodeAt(i * 2);
    const hi = binary.charCodeAt(i * 2 + 1);
    let value = (hi << 8) | lo;
    if (value >= 0x8000) value -= 0x10000;
    out[i] = value / (value < 0 ? 0x8000 : 0x7fff);
  }
  return out;
}

/**
 * AudioWorklet that turns the microphone into 16 kHz mono frames of 50 ms (with their
 * loudness) for Gemini. Loaded from a blob: URL made by the page itself.
 */
export const MIC_WORKLET_SOURCE = `
class EzoLivePcm extends AudioWorkletProcessor {
  constructor() {
    super();
    this.ratio = sampleRate / ${GEMINI_INPUT_RATE};
    this.position = 0;
    this.frame = new Float32Array(${GEMINI_INPUT_RATE / 20});
    this.filled = 0;
  }
  process(inputs) {
    const input = inputs[0] && inputs[0][0];
    if (!input) return true;
    while (this.position < input.length) {
      const i = Math.floor(this.position);
      const t = this.position - i;
      const next = i + 1 < input.length ? input[i + 1] : input[i];
      this.frame[this.filled++] = input[i] + (next - input[i]) * t;
      if (this.filled === this.frame.length) {
        let sum = 0;
        for (let k = 0; k < this.frame.length; k++) sum += this.frame[k] * this.frame[k];
        this.port.postMessage({ samples: this.frame, rms: Math.sqrt(sum / this.frame.length) });
        this.frame = new Float32Array(${GEMINI_INPUT_RATE / 20});
        this.filled = 0;
      }
      this.position += this.ratio;
    }
    this.position -= input.length;
    return true;
  }
}
registerProcessor("ezo-live-pcm", EzoLivePcm);
`;
