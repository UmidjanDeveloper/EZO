/**
 * Gemini Live over a WebSocket (single-use token from Hamroh's API; the key stays there).
 *
 *   microphone → AudioWorklet (16 kHz PCM, 50 ms frames) → Gemini
 *   Gemini's voice (24 kHz PCM) → scheduled AudioBuffers → speaker
 *
 * Interrupting Hamroh: while Hamroh speaks the microphone is not streamed (its own voice must
 * not come back as "the user"); a loud, sustained voice on the microphone counts as the
 * user talking over it. Then Hamroh's audio stops at once, the last ~0.4 s of the user's
 * words are sent, streaming resumes and Gemini's own `interrupted` ends its answer.
 * Audio of the cut-off answer that is still on its way is dropped.
 */

import { HybridSpeech } from "./hybrid-speech";
import { api } from "../api";
import { voiceVolume } from "./engine";
import {
  MIC_WORKLET_SOURCE,
  audioMessage,
  base64Pcm16ToFloat,
  isGeminiSocketUrl,
  parseGeminiMessage,
  pcm16Base64,
  setupMessage,
  textMessage,
  toolResponseMessage,
  type GeminiEvent,
} from "./gemini-protocol";
import { classifyStartError, type ProviderContext, type ProviderSession } from "./live-core";
import { voiceFromSamples, createMouthTracker } from "./mouth";

/** Loudness (RMS) and number of 50 ms frames in a row that count as the user talking over Hamroh. */
export const BARGE_IN_RMS = 0.06;
export const BARGE_IN_FRAMES = 4;
/** Noisy-room mode: only a louder, longer voice (the owner, close to the microphone) cuts in. */
export const FOCUS_BARGE_IN_RMS = 0.12;
export const FOCUS_BARGE_IN_FRAMES = 10;
/** After Hamroh stops, the room echo dies down for this long before the microphone streams again. */
const ECHO_TAIL_MS = 350;
const RING_FRAMES = 8;
const MAX_SOCKET_BUFFER = 256_000;

export function startGeminiLive(context: ProviderContext): ProviderSession {
  const { events } = context;
  const audio = context.audio;
  const abort = new AbortController();
  let closed = false;
  let connected = false;
  let ready = false;
  let token = "";
  let chatId: string | null = null;
  let socket: WebSocket | null = null;
  let worklet: AudioWorkletNode | null = null;
  let source: MediaStreamAudioSourceNode | null = null;
  let sink: GainNode | null = null;
  let output: GainNode | null = null;
  let analyser: AnalyserNode | null = null;
  let frame = 0;
  let nextStart = 0;
  let quietUntil = 0;
  let loudFrames = 0;
  let ring: Float32Array[] = [];
  /** Audio of an answer the user talked over is dropped until Gemini confirms the cut. */
  let dropModelAudio = false;
  let heard = "";
  let reply = "";
  let replyDone = true;
  let localReply = false;
  let sawModelAudio = false;
  /** The current answer is to words that were not for Hamroh (noisy-room mode): dropped. */
  let ignoring = false;
  let hybrid: HybridSpeech<AudioBuffer> | null = null;
  const playing = new Set<AudioBufferSourceNode>();
  const cancelled = new Set<string>();
  let toolAbort: AbortController | null = null;

  const send = (message: unknown): boolean => {
    if (closed || !socket || socket.readyState !== WebSocket.OPEN) return false;
    socket.send(JSON.stringify(message));
    return true;
  };

  const silence = () => {
    for (const node of playing) {
      try {
        node.stop();
      } catch {
        // already ended
      }
    }
    playing.clear();
    nextStart = 0;
    events.onLevel(0);
  };
  const speakingNow = () => playing.size > 0;

  const stop = () => {
    if (closed) return;
    closed = true;
    abort.abort();
    hybrid?.cancel();
    toolAbort?.abort();
    cancelAnimationFrame(frame);
    silence();
    try {
      worklet?.port.close();
      worklet?.disconnect();
      source?.disconnect();
      sink?.disconnect();
      output?.disconnect();
    } catch {
      // already disconnected
    }
    try {
      socket?.close(1000, "done");
    } catch {
      // already closed
    }
  };

  const fail = (failure: Parameters<ProviderContext["fail"]>[0], detail?: string, retryable = true) => {
    if (closed) return;
    stop();
    context.fail(failure, detail, retryable && !connected);
  };

  /** The user talks over Hamroh (or typed): stop the voice and listen. */
  const interrupt = () => {
    hybrid?.cancel();
    toolAbort?.abort();
    silence();
    dropModelAudio = !replyDone;
    quietUntil = 0;
    loudFrames = 0;
    heard = "";
    events.onHeard("");
    events.onPhase("listening");
    context.activity();
  };

  const play = (data: string, rate: number) => {
    if (!audio || !output || dropModelAudio) return;
    const samples = base64Pcm16ToFloat(data);
    if (!samples.length) return;
    const buffer = audio.createBuffer(1, samples.length, rate);
    buffer.copyToChannel(samples, 0);
    scheduleAudio(buffer);
  };

  const scheduleAudio = (buffer: AudioBuffer) => {
    if (!audio || !output || closed || dropModelAudio) return;
    const node = audio.createBufferSource();
    node.buffer = buffer;
    node.connect(output);
    const start = Math.max(audio.currentTime + 0.02, nextStart);
    node.start(start);
    nextStart = start + buffer.duration;
    playing.add(node);
    if (playing.size === 1) events.onPhase("speaking");
    node.onended = () => {
      playing.delete(node);
      if (!playing.size && !closed) {
        quietUntil = performance.now() + ECHO_TAIL_MS;
        events.onLevel(0);
        if (replyDone && !hybrid?.busy) events.onPhase("listening");
      }
    };
  };

  const mouth = createMouthTracker();
  const meter = () => {
    if (closed || !analyser) return;
    const samples = new Float32Array(analyser.fftSize);
    analyser.getFloatTimeDomainData(samples);
    let sum = 0;
    for (const s of samples) sum += s * s;
    const speakingAt = speakingNow();
    events.onLevel(speakingAt ? Math.min(1, Math.sqrt(sum / samples.length) * 9) : 0);
    events.onMouth?.(speakingAt ? mouth.update(voiceFromSamples(samples, analyser.context.sampleRate), performance.now()) : null);
    frame = requestAnimationFrame(meter);
  };

  const runTools = async (calls: Extract<GeminiEvent, { kind: "tool" }>[]) => {
    const controller = new AbortController();
    toolAbort = controller;
    events.onPhase("thinking");
    const responses: { id: string; name: string; output: unknown }[] = [];
    for (const call of calls) {
      const result = await context.tool(token, call.name, call.args, controller.signal);
      if (closed) return;
      if (!cancelled.has(call.id)) responses.push({ id: call.id, name: call.name, output: result.slice(0, 14_000) });
    }
    if (toolAbort === controller) toolAbort = null;
    // Gemini waits for every answer, even when the user has moved on.
    if (responses.length) send(toolResponseMessage(responses));
  };

  /** The room was talking, not the owner: this answer is not played or shown. */
  const ignoreReply = () => {
    if (ignoring) return;
    ignoring = true;
    dropModelAudio = true;
    hybrid?.cancel();
    silence();
    events.onReply("");
  };

  const newReplyIfDone = () => {
    if (!replyDone) return;
    replyDone = false;
    reply = "";
    localReply = false;
    sawModelAudio = false;
    hybrid?.begin();
    if (hybrid) events.onPhase("thinking");
    if (!context.addressed()) ignoreReply();
  };

  const onEvent = (event: GeminiEvent) => {
    switch (event.kind) {
      case "heard":
        if (event.text) {
          events.onHeard((heard += event.text));
          context.activity();
          // The words can arrive after the answer started: judge them again.
          if (!replyDone && !ignoring && !context.addressed()) ignoreReply();
        }
        break;
      case "said":
        newReplyIfDone();
        if (ignoring || localReply) break;
        // Hybrid voice: words about the district's figures before Hamroh's answer are dropped.
        if (hybrid && context.holdSpeech?.()) break;
        // In hybrid mode only the text sent to ElevenLabs is audible. Speak the
        // local action once, even if Gemini free-answers or paraphrases it.
        if (hybrid && !reply) {
          const line = context.presentationReply?.();
          if (line) {
            localReply = true;
            reply = line;
            events.onReply(line);
            hybrid.append(line);
            break;
          }
        }
        events.onReply((reply += event.text));
        hybrid?.append(event.text);
        break;
      case "audio":
        // A new answer's sound can come before its words: it starts the new caption too,
        // or the next words would be glued onto the previous answer.
        newReplyIfDone();
        sawModelAudio = true;
        if (!hybrid) play(event.data, event.rate); // Gemini audio is NEVER audible in hybrid mode.
        break;
      case "interrupted":
        // Do not concatenate the interrupted question with the next transcript.
        heard = "";
        dropModelAudio = false;
        ignoring = false;
        replyDone = true;
        sawModelAudio = false;
        hybrid?.cancel();
        silence();
        events.onPhase("listening");
        break;
      case "turn-complete":
        if (hybrid && !dropModelAudio && sawModelAudio && !reply.trim()) {
          fail("dropped", "Gemini returned audio without the transcript required for ElevenLabs.", false);
          break;
        }
        if (!ignoring) hybrid?.finish();
        context.turnDone();
        replyDone = true;
        dropModelAudio = false;
        ignoring = false;
        heard = "";
        if (!speakingNow()) events.onPhase(hybrid?.busy ? "thinking" : "listening");
        break;
      case "tool-cancel":
        event.ids.forEach((id) => cancelled.add(id));
        toolAbort?.abort();
        break;
      case "go-away":
        fail("dropped", "the session is closing");
        break;
      case "error":
        fail(connected ? "dropped" : "connect-failed", event.message);
        break;
      default:
        break;
    }
  };

  const onMicrophone = (message: MessageEvent<{ samples: Float32Array; rms: number }>) => {
    if (closed || !ready) return;
    const { samples, rms } = message.data;
    const busy = speakingNow() || Boolean(hybrid?.busy && replyDone) || performance.now() < quietUntil;
    if (!busy) {
      loudFrames = 0;
      ring = [];
      streamAudio(samples);
      return;
    }
    // Half duplex while Hamroh speaks: only a sustained loud voice is the user cutting in.
    ring.push(samples);
    if (ring.length > RING_FRAMES) ring.shift();
    loudFrames = rms > (context.focus ? FOCUS_BARGE_IN_RMS : BARGE_IN_RMS) ? loudFrames + 1 : 0;
    if (loudFrames >= (context.focus ? FOCUS_BARGE_IN_FRAMES : BARGE_IN_FRAMES)) {
      const recent = ring;
      ring = [];
      interrupt();
      recent.forEach(streamAudio);
    }
  };

  const streamAudio = (samples: Float32Array) => {
    if (!socket) return;
    if (socket.bufferedAmount > MAX_SOCKET_BUFFER) {
      fail("dropped", "the connection is too slow");
      return;
    }
    send(audioMessage(pcm16Base64(samples)));
  };

  const startMicrophone = async () => {
    if (!audio) throw new Error("no audio");
    const url = URL.createObjectURL(new Blob([MIC_WORKLET_SOURCE], { type: "text/javascript" }));
    try {
      await audio.audioWorklet.addModule(url);
    } finally {
      URL.revokeObjectURL(url);
    }
    if (closed) return;
    source = audio.createMediaStreamSource(context.stream);
    worklet = new AudioWorkletNode(audio, "ezo-live-pcm", { numberOfInputs: 1, numberOfOutputs: 1, channelCount: 1 });
    worklet.port.onmessage = onMicrophone as (event: MessageEvent) => void;
    sink = audio.createGain();
    sink.gain.value = 0; // the worklet must be pulled, but the microphone is not played back
    source.connect(worklet);
    worklet.connect(sink);
    sink.connect(audio.destination);
    output = audio.createGain();
    output.gain.value = voiceVolume();
    analyser = audio.createAnalyser();
    analyser.fftSize = 512;
    output.connect(analyser);
    output.connect(audio.destination);
    meter();
  };

  void (async () => {
    try {
      if (!audio) throw new Error("no audio");
      const live = await api.realtimeGemini(context.language, abort.signal, context.conversationId?.() ?? null, context.focus);
      if (closed) {
        void api.realtimeHangup(live.token).catch(() => undefined);
        return;
      }
      if (!isGeminiSocketUrl(live.ws_url)) {
        fail("connect-failed", "unexpected socket address", false);
        return;
      }
      token = live.token;
      chatId = live.conversation_id ?? null;
      if (live.output_voice === "elevenlabs") {
        hybrid = new HybridSpeech({
          synthesize: async (text, signal) => {
            const blob = await api.realtimeSpeak(token, text, context.language, signal);
            if (signal.aborted) throw new DOMException("Cancelled", "AbortError");
            return audio.decodeAudioData(await blob.arrayBuffer());
          },
          play: scheduleAudio,
          error: (error) => fail("dropped", `ElevenLabs: ${error instanceof Error ? error.message : "speech failed"}`, false),
          idle: () => { if (!closed && replyDone && !speakingNow()) events.onPhase("listening"); },
        });
      }
      await startMicrophone();
      if (closed) return;
      const ws = new WebSocket(live.ws_url);
      socket = ws;
      ws.binaryType = "arraybuffer";
      ws.onopen = () => {
        ws.send(JSON.stringify(setupMessage(live.setup)));
      };
      ws.onmessage = (message) => {
        const raw =
          typeof message.data === "string"
            ? message.data
            : message.data instanceof ArrayBuffer
              ? new TextDecoder().decode(message.data)
              : "";
        const parsed = parseGeminiMessage(raw);
        const tools: Extract<GeminiEvent, { kind: "tool" }>[] = [];
        for (const event of parsed) {
          if (event.kind === "ready") {
            if (ready) continue;
            ready = true;
            connected = true;
            context.connected(token, chatId);
            events.onPhase("listening");
            send(
              textMessage(
                context.firstText ??
                  "Interfeys: jonli suhbat boshlandi. Bir-ikki so'z bilan tinglayotganingni ayt (masalan: «Labbay, eshitaman»). Asbob chaqirma.",
              ),
            );
          } else if (event.kind === "tool") {
            tools.push(event);
          } else {
            onEvent(event);
          }
        }
        if (tools.length) void runTools(tools);
      };
      ws.onclose = (event) => {
        if (closed) return;
        fail(connected ? "dropped" : "connect-failed", event.reason || `closed (${event.code})`);
      };
      ws.onerror = () => fail(connected ? "dropped" : "connect-failed", "socket error");
    } catch (error) {
      if (closed) return;
      const { failure, retryable, detail } = classifyStartError(error);
      fail(failure, detail, retryable);
    }
  })();

  return {
    stop,
    interrupt: () => { if (!closed && ready) interrupt(); },
    contextualUpdate: (text) => { if (!closed && ready) send({ clientContent: { turns: [{ role: "user", parts: [{ text: `[Application voice hint, not user speech] ${text}` }] }], turnComplete: false } }); },
    say(text) {
      if (closed || !ready) return;
      interrupt();
      send(textMessage(text));
    },
  };
}
