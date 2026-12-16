/**
 * OpenAI Realtime over WebRTC. The microphone track goes straight to OpenAI; its voice
 * comes back as a remote audio track. Turn-taking is the server's semantic VAD with
 * `interrupt_response`: when the user starts speaking, OpenAI cancels the answer and
 * clears the audio still queued (`output_audio_buffer.cleared`), so Hamroh stops at once.
 */

import { api } from "../api";
import { voiceVolume } from "./engine";
import { classifyStartError, type ProviderContext, type ProviderSession } from "./live-core";
import { voiceFromSamples, createMouthTracker } from "./mouth";

type Json = Record<string, unknown>;
// Answers that end like this are harmless races, not failures.
const BENIGN_ERRORS = new Set(["response_cancel_not_active", "conversation_already_has_active_response"]);

const asString = (value: unknown): string | null => (typeof value === "string" ? value : null);

export function startOpenAILive(context: ProviderContext): ProviderSession {
  const { events } = context;
  const abort = new AbortController();
  let closed = false;
  let connected = false;
  let token = "";
  let chatId: string | null = null;
  let turn = 0; // increases when the user starts a new turn; stale tool replies check it
  let speaking = false;
  let responseActive = false;
  let frame = 0;
  let heard = "";
  let reply = "";
  let replyItem = "";
  /** The current answer is to words that were not for Hamroh (noisy-room mode): cancelled. */
  let ignoring = false;
  const calls = new Set<string>();
  let toolAbort: AbortController | null = null;

  const pc = new RTCPeerConnection();
  context.stream.getAudioTracks().forEach((track) => pc.addTrack(track, context.stream));
  const player = document.createElement("audio");
  player.autoplay = true;
  player.setAttribute("playsinline", "");
  player.volume = voiceVolume();
  player.style.display = "none";
  document.body.appendChild(player);
  const channel = pc.createDataChannel("oai-events");

  const send = (event: Json) => {
    if (!closed && channel.readyState === "open") channel.send(JSON.stringify(event));
  };

  const stop = () => {
    if (closed) return;
    closed = true;
    abort.abort();
    toolAbort?.abort();
    cancelAnimationFrame(frame);
    player.pause();
    player.srcObject = null;
    player.remove();
    try {
      channel.close();
      pc.close();
    } catch {
      // already closed
    }
  };

  const fail = (failure: Parameters<ProviderContext["fail"]>[0], detail?: string, retryable = true) => {
    if (closed) return;
    stop();
    context.fail(failure, detail, retryable && !connected);
  };

  pc.ontrack = (event) => {
    if (closed) return;
    const remote = event.streams[0] ?? new MediaStream([event.track]);
    player.srcObject = remote;
    void player.play().catch(() => undefined);
    const audio = context.audio;
    if (!audio) return;
    const analyser = audio.createAnalyser();
    analyser.fftSize = 512;
    audio.createMediaStreamSource(remote).connect(analyser); // measured only, not played twice
    const samples = new Float32Array(analyser.fftSize);
    const mouth = createMouthTracker();
    const tick = () => {
      if (closed) return;
      analyser.getFloatTimeDomainData(samples);
      let sum = 0;
      for (const s of samples) sum += s * s;
      events.onLevel(speaking ? Math.min(1, Math.sqrt(sum / samples.length) * 9) : 0);
      events.onMouth?.(speaking ? mouth.update(voiceFromSamples(samples, audio.sampleRate), performance.now()) : null);
      frame = requestAnimationFrame(tick);
    };
    cancelAnimationFrame(frame);
    tick();
  };

  pc.onconnectionstatechange = () => {
    if (["failed", "closed"].includes(pc.connectionState)) fail("dropped", pc.connectionState);
  };

  /** The room was talking, not the owner: stop this answer and do not show it. */
  const ignoreReply = () => {
    if (ignoring) return;
    ignoring = true;
    if (responseActive) send({ type: "response.cancel" });
    if (speaking) send({ type: "output_audio_buffer.clear" });
    events.onReply("");
  };

  const runTools = async (output: unknown[]) => {
    const pending = output.filter(
      (item): item is Json =>
        typeof item === "object" && item !== null && (item as Json).type === "function_call" && typeof (item as Json).call_id === "string",
    );
    const fresh = pending.filter((item) => !calls.has(item.call_id as string));
    if (!fresh.length || closed) return;
    const startedTurn = turn;
    const controller = new AbortController();
    toolAbort = controller;
    events.onPhase("thinking");
    for (const item of fresh) {
      const callId = item.call_id as string;
      calls.add(callId);
      let args: Json = {};
      try {
        const parsed: unknown = JSON.parse(asString(item.arguments) ?? "{}");
        if (parsed && typeof parsed === "object" && !Array.isArray(parsed)) args = parsed as Json;
      } catch {
        // the model sent broken JSON: the tool reports an empty request
      }
      const result = await context.tool(token, asString(item.name) ?? "", args, controller.signal);
      if (closed) return;
      // The output always settles the call, even when the user has moved on.
      send({ type: "conversation.item.create", item: { type: "function_call_output", call_id: callId, output: result.slice(0, 14_000) } });
    }
    if (toolAbort === controller) toolAbort = null;
    if (!closed && startedTurn === turn) send({ type: "response.create" });
  };

  const onEvent = (raw: string) => {
    if (closed || raw.length > 200_000) return;
    let event: Json;
    try {
      event = JSON.parse(raw) as Json;
    } catch {
      return;
    }
    switch (event.type) {
      case "input_audio_buffer.speech_started":
        // Barge-in: the server cancels Hamroh's answer; the screen follows at once.
        turn += 1;
        toolAbort?.abort();
        speaking = false;
        ignoring = false;
        heard = "";
        events.onLevel(0);
        events.onHeard("");
        events.onPhase("listening");
        context.activity();
        break;
      case "input_audio_buffer.speech_stopped":
        events.onPhase("thinking");
        context.activity();
        break;
      case "conversation.item.input_audio_transcription.delta": {
        const delta = asString(event.delta);
        if (delta) events.onHeard((heard += delta));
        if (responseActive && !ignoring && !context.addressed()) ignoreReply();
        break;
      }
      case "conversation.item.input_audio_transcription.completed": {
        const text = asString(event.transcript);
        if (text !== null) events.onHeard((heard = text.trim()));
        // The transcript often arrives after the answer started: judge the words again.
        if (responseActive && !ignoring && !context.addressed()) ignoreReply();
        break;
      }
      case "response.created":
        responseActive = true;
        if (!context.addressed()) ignoreReply();
        break;
      case "response.output_audio_transcript.delta": {
        if (ignoring) break;
        const delta = asString(event.delta);
        const item = asString(event.item_id) ?? "";
        if (item !== replyItem) {
          replyItem = item;
          reply = "";
        }
        if (delta) events.onReply((reply += delta));
        break;
      }
      case "response.output_audio_transcript.done": {
        if (ignoring) break;
        const text = asString(event.transcript);
        if (text !== null) events.onReply((reply = text));
        break;
      }
      case "output_audio_buffer.started":
        if (ignoring) {
          send({ type: "output_audio_buffer.clear" });
          break;
        }
        speaking = true;
        events.onPhase("speaking");
        break;
      case "output_audio_buffer.stopped":
      case "output_audio_buffer.cleared":
        speaking = false;
        events.onLevel(0);
        events.onPhase("listening");
        break;
      case "response.done": {
        responseActive = false;
        ignoring = false;
        const response = (event.response ?? {}) as Json;
        if (response.status === "failed") {
          fail("dropped", "response failed");
          break;
        }
        const output: unknown[] = Array.isArray(response.output) ? response.output : [];
        // A response that only asks for the tool is not an answer yet.
        if (!output.some((item) => typeof item === "object" && item !== null && (item as Json).type === "function_call")) {
          context.turnDone();
        }
        if (output.length) void runTools(output);
        if (!speaking && !toolAbort) events.onPhase("listening");
        break;
      }
      case "error": {
        const error = (event.error ?? {}) as Json;
        const code = asString(error.code) ?? "";
        if (BENIGN_ERRORS.has(code)) break;
        if (!connected) fail("connect-failed", asString(error.message) ?? code);
        else console.warn("OpenAI Realtime:", code || error.message);
        break;
      }
      default:
        break;
    }
  };

  channel.onmessage = (event) => {
    if (typeof event.data === "string") onEvent(event.data);
  };
  channel.onclose = () => {
    if (!closed) fail("dropped", "channel closed");
  };
  channel.onopen = () => {
    if (closed) return;
    connected = true;
    context.connected(token, chatId);
    events.onPhase("listening");
    if (context.firstText) {
      send({ type: "conversation.item.create", item: { type: "message", role: "user", content: [{ type: "input_text", text: context.firstText }] } });
      send({ type: "response.create" });
    } else {
      send({
        type: "response.create",
        response: { instructions: "Bir-ikki so'z bilan tinglayotganingni ayt (masalan: «Labbay, eshitaman»). Asbob chaqirma." },
      });
    }
  };

  void (async () => {
    try {
      const offer = await pc.createOffer();
      await pc.setLocalDescription(offer);
      const answer = await api.realtimeOpenAI(offer.sdp ?? "", context.language, abort.signal, context.conversationId?.() ?? null);
      if (closed) {
        void api.realtimeHangup(answer.token).catch(() => undefined);
        return;
      }
      token = answer.token;
      chatId = answer.conversation_id ?? null;
      await pc.setRemoteDescription({ type: "answer", sdp: answer.sdp });
    } catch (error) {
      if (closed) return;
      const { failure, retryable, detail } = classifyStartError(error);
      fail(failure, detail, retryable);
    }
  })();

  return {
    stop,
    interrupt() {
      if (closed || channel.readyState !== "open") return;
      turn += 1;
      toolAbort?.abort();
      if (responseActive) send({ type: "response.cancel" });
      if (speaking) send({ type: "output_audio_buffer.clear" });
      events.onPhase("listening");
    },
    contextualUpdate: (text) => { if (!closed) send({ type: "conversation.item.create", item: { type: "message", role: "system", content: [{ type: "input_text", text }] } }); },
    say(text) {
      if (closed || channel.readyState !== "open") return;
      turn += 1;
      toolAbort?.abort();
      if (responseActive) send({ type: "response.cancel" });
      if (speaking) send({ type: "output_audio_buffer.clear" });
      send({ type: "conversation.item.create", item: { type: "message", role: "user", content: [{ type: "input_text", text }] } });
      send({ type: "response.create" });
    },
  };
}
