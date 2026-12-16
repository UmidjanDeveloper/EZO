import { afterEach, beforeEach, expect, it, vi } from "vitest";
import type { ProviderContext } from "./live-core";

const server = vi.hoisted(() => ({ realtimeGemini: vi.fn(), realtimeSpeak: vi.fn() }));
vi.mock("../api", () => ({ api: server }));
vi.mock("./engine", () => ({ voiceVolume: () => 0.8 }));
import { startGeminiLive } from "./live-gemini";

const sockets: FakeSocket[] = [];
class FakeSocket {
  static OPEN = 1;
  readyState = 1;
  bufferedAmount = 0;
  binaryType = "";
  onmessage: ((message: { data: string }) => void) | null = null;
  onopen: (() => void) | null = null;
  onclose: (() => void) | null = null;
  onerror: (() => void) | null = null;
  send = vi.fn(); close = vi.fn();
  constructor(url: string) { void url; sockets.push(this); }
}
const flush = () => new Promise((resolve) => setTimeout(resolve, 0));
const emit = (data: unknown) => sockets.at(-1)?.onmessage?.({ data: JSON.stringify(data) });
const node = () => ({ connect: vi.fn(), disconnect: vi.fn(), gain: { value: 1 } });

function context() {
  const audioNode = { ...node(), start: vi.fn(), stop: vi.fn(), buffer: null, onended: null };
  const audio = {
    currentTime: 0, audioWorklet: { addModule: vi.fn(async () => undefined) },
    createMediaStreamSource: vi.fn(node), createGain: vi.fn(node),
    createAnalyser: vi.fn(() => ({ ...node(), fftSize: 512, getFloatTimeDomainData: vi.fn() })),
    createBuffer: vi.fn(() => ({ copyToChannel: vi.fn(), duration: 0.2 })),
    createBufferSource: vi.fn(() => audioNode), decodeAudioData: vi.fn(async () => ({ duration: 0.2 })), destination: {},
  };
  const ctx: ProviderContext = {
    language: "uz", stream: {} as MediaStream, audio: audio as unknown as AudioContext, firstText: null,
    events: { onPhase: vi.fn(), onLevel: vi.fn(), onHeard: vi.fn(), onReply: vi.fn(), onEnd: vi.fn() },
    tool: vi.fn(async () => "Javob"), connected: vi.fn(), fail: vi.fn(), activity: vi.fn(), turnDone: vi.fn(), ended: vi.fn(), focus: false, addressed: () => true,
  };
  return { ctx, audio, audioNode };
}

beforeEach(() => {
  vi.stubGlobal("WebSocket", FakeSocket);
  vi.stubGlobal("AudioWorkletNode", class { port = { onmessage: null, close: vi.fn() }; connect = vi.fn(); disconnect = vi.fn(); });
  vi.stubGlobal("requestAnimationFrame", () => 1); vi.stubGlobal("cancelAnimationFrame", () => undefined);
  vi.spyOn(URL, "createObjectURL").mockReturnValue("blob:worklet"); vi.spyOn(URL, "revokeObjectURL").mockImplementation(() => undefined);
  server.realtimeGemini.mockResolvedValue({ token: "signed-session", conversation_id: "chat-1", output_voice: "elevenlabs", setup: {}, ws_url: "wss://generativelanguage.googleapis.com/ws/google.ai.generativelanguage.v1alpha.GenerativeService.BidiGenerateContentConstrained?access_token=test" });
  server.realtimeSpeak.mockResolvedValue(new Blob(["ID3audio"]));
});
afterEach(() => { vi.restoreAllMocks(); vi.unstubAllGlobals(); vi.clearAllMocks(); sockets.length = 0; });

it("never plays Gemini PCM: only the ElevenLabs response reaches audio playback", async () => {
  const { ctx, audio, audioNode } = context();
  const session = startGeminiLive(ctx);
  await flush(); emit({ setupComplete: {} });
  emit({ serverContent: { modelTurn: { parts: [{ inlineData: { mimeType: "audio/pcm;rate=24000", data: "AAAAAA==" } }] } } });
  expect(audio.createBuffer).not.toHaveBeenCalled(); expect(audioNode.start).not.toHaveBeenCalled();
  emit({ serverContent: { outputTranscription: { text: "Umidjon, labbay, eshitaman." }, turnComplete: true } });
  await flush(); await flush();
  expect(server.realtimeSpeak).toHaveBeenCalledWith("signed-session", "Umidjon, labbay, eshitaman.", "uz", expect.any(AbortSignal));
  expect(audio.decodeAudioData).toHaveBeenCalledOnce(); expect(audioNode.start).toHaveBeenCalledOnce();
  session.stop();
});

it("an interrupted ElevenLabs request cannot play late audio", async () => {
  const { ctx, audioNode } = context();
  let resolve!: (blob: Blob) => void;
  server.realtimeSpeak.mockImplementationOnce(() => new Promise<Blob>((done) => { resolve = done; }));
  const session = startGeminiLive(ctx);
  await flush(); emit({ setupComplete: {} });
  emit({ serverContent: { outputTranscription: { text: "Bu javob hali tugamagan edi." } } });
  await flush();
  const signal = server.realtimeSpeak.mock.calls[0][3] as AbortSignal;
  emit({ serverContent: { interrupted: true } });
  resolve(new Blob(["ID3late"])); await flush();
  expect(signal.aborted).toBe(true); expect(audioNode.start).not.toHaveBeenCalled();
  session.stop();
});

it("reports a missing Gemini output transcript instead of playing its native voice", async () => {
  const { ctx, audioNode } = context();
  const session = startGeminiLive(ctx);
  await flush(); emit({ setupComplete: {} });
  emit({ serverContent: { modelTurn: { parts: [{ inlineData: { mimeType: "audio/pcm;rate=24000", data: "AAAAAA==" } }] }, turnComplete: true } });
  expect(ctx.fail).toHaveBeenCalledWith("dropped", expect.stringContaining("transcript"), false);
  expect(audioNode.start).not.toHaveBeenCalled();
  expect(server.realtimeSpeak).not.toHaveBeenCalled();
  session.stop();
});

it("noisy-room mode: an answer to words that were not for Hamroh is never spoken or shown", async () => {
  const { ctx, audioNode } = context();
  ctx.focus = true;
  ctx.addressed = () => false;
  const session = startGeminiLive(ctx);
  await flush(); emit({ setupComplete: {} });
  expect(server.realtimeGemini).toHaveBeenCalledWith("uz", expect.any(AbortSignal), null, true);
  emit({ serverContent: { inputTranscription: { text: "Ertaga majlisga kim boradi?" } } });
  emit({ serverContent: { outputTranscription: { text: "Ertaga majlisga hokim boradi." }, turnComplete: true } });
  await flush(); await flush();
  expect(server.realtimeSpeak).not.toHaveBeenCalled();
  expect(audioNode.start).not.toHaveBeenCalled();
  expect(ctx.events.onReply).not.toHaveBeenCalledWith(expect.stringContaining("hokim"));
  expect(ctx.fail).not.toHaveBeenCalled();
  expect(ctx.turnDone).toHaveBeenCalledOnce();
  session.stop();
});

it("reads the Atlas action just once instead of a conflicting model answer",async()=>{
 const {ctx}=context();
 ctx.presentationReply=()=>"Xatirchi xaritasini ochdim.";
 const session=startGeminiLive(ctx);
 await flush(); emit({setupComplete:{}});
 emit({serverContent:{outputTranscription:{text:"Rasmiy manbalarda"}}});
 emit({serverContent:{outputTranscription:{text:" topilmadi."},turnComplete:true}});
 await flush();await flush();
 expect(server.realtimeSpeak).toHaveBeenCalledOnce();
 expect(server.realtimeSpeak).toHaveBeenCalledWith("signed-session","Xatirchi xaritasini ochdim.","uz",expect.any(AbortSignal));
 session.stop();
});
it("drops the model's own words about the district's figures until Hamroh answers",async()=>{
 const {ctx}=context();
 let hold=true;
 ctx.holdSpeech=()=>hold;
 const session=startGeminiLive(ctx);
 await flush(); emit({setupComplete:{}});
 emit({serverContent:{outputTranscription:{text:"Rasmiy manbalarda topilmadi."}}});
 await flush();
 hold=false;
 emit({serverContent:{outputTranscription:{text:"5 ta mahallada hisobot bor."},turnComplete:true}});
 await flush();await flush();
 expect(server.realtimeSpeak).toHaveBeenCalledOnce();
 expect(server.realtimeSpeak).toHaveBeenCalledWith("signed-session","5 ta mahallada hisobot bor.","uz",expect.any(AbortSignal));
 session.stop();
});
