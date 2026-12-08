import { describe, expect, it } from "vitest";
import {
  audioMessage,
  base64Pcm16ToFloat,
  cleanProviderText,
  isGeminiSocketUrl,
  parseGeminiMessage,
  pcm16Base64,
  toolResponseMessage,
} from "./gemini-protocol";

describe("Gemini Live protocol", () => {
  it("accepts only Google's constrained Live socket", () => {
    const good =
      "wss://generativelanguage.googleapis.com/ws/google.ai.generativelanguage.v1alpha.GenerativeService.BidiGenerateContentConstrained?access_token=auth_tokens/x";
    expect(isGeminiSocketUrl(good)).toBe(true);
    expect(isGeminiSocketUrl(good.replace("wss:", "ws:"))).toBe(false);
    expect(isGeminiSocketUrl(good.replace("googleapis.com", "evil.example"))).toBe(false);
    expect(isGeminiSocketUrl("not a url")).toBe(false);
  });

  it("reads audio, transcripts, interruptions and turn ends", () => {
    const events = parseGeminiMessage(
      JSON.stringify({
        serverContent: {
          inputTranscription: { text: "Salom Optimus", finished: true },
          modelTurn: { parts: [{ inlineData: { mimeType: "audio/pcm;rate=24000", data: "AAAA" } }, { text: "x", thought: true }] },
          outputTranscription: { text: "Assalomu alaykum" },
          turnComplete: true,
        },
      }),
    );
    expect(events).toEqual([
      { kind: "heard", text: "Salom Optimus", finished: true },
      { kind: "audio", data: "AAAA", rate: 24000 },
      { kind: "said", text: "Assalomu alaykum" },
      { kind: "turn-complete" },
    ]);
    // Audio that arrives with an interruption is dropped.
    expect(
      parseGeminiMessage({ serverContent: { interrupted: true, modelTurn: { parts: [{ inlineData: { mimeType: "audio/pcm;rate=24000", data: "AAAA" } }] } } }),
    ).toEqual([{ kind: "interrupted" }]);
  });

  it("reads tool calls, cancellations, setup, go-away and errors", () => {
    expect(parseGeminiMessage({ setupComplete: {} })).toEqual([{ kind: "ready" }]);
    expect(
      parseGeminiMessage({ toolCall: { functionCalls: [{ id: "c1", name: "ezo", args: { request: "Ob-havo?" } }, { id: "", name: "x" }, { id: "c2", name: "bad name" }] } }),
    ).toEqual([{ kind: "tool", id: "c1", name: "ezo", args: { request: "Ob-havo?" } }]);
    expect(parseGeminiMessage({ toolCallCancellation: { ids: ["c1", 5] } })).toEqual([{ kind: "tool-cancel", ids: ["c1"] }]);
    expect(parseGeminiMessage({ goAway: { timeLeft: "5s" } })).toEqual([{ kind: "go-away" }]);
    expect(parseGeminiMessage({ error: { message: "Bad token auth_tokens/abc123 key AIzaSyAbcdefghijklmn or AQ.Ab8RN6abcdefghijk" } })).toEqual([
      { kind: "error", message: "Bad token auth_tokens/*** key *** or ***" },
    ]);
    expect(parseGeminiMessage("{broken")).toEqual([]);
    expect(parseGeminiMessage(42)).toEqual([]);
    expect(cleanProviderText("a\n\n b")).toBe("a b");
  });

  it("round-trips 16-bit PCM", () => {
    const samples = new Float32Array([0, 0.5, -0.5, 1, -1]);
    const back = base64Pcm16ToFloat(pcm16Base64(samples));
    expect(back.length).toBe(5);
    back.forEach((value, i) => expect(value).toBeCloseTo(samples[i] ?? 0, 3));
    expect(audioMessage("AA").realtimeInput.audio.mimeType).toBe("audio/pcm;rate=16000");
    expect(toolResponseMessage([{ id: "c1", name: "ezo", output: "ok" }])).toEqual({
      toolResponse: { functionResponses: [{ id: "c1", name: "ezo", response: { output: "ok" } }] },
    });
  });
});
