import { MIC_WORKLET_SOURCE } from "./gemini-protocol";

/** A short, in-memory microphone sample. No audio is kept after the request. */
export function wav16k(samples: Float32Array, sourceRate: number): Blob {
  const count = Math.floor(samples.length * 16000 / sourceRate);
  const buffer = new ArrayBuffer(44 + count * 2);
  const view = new DataView(buffer);
  const text = (at: number, value: string) => [...value].forEach((c, i) => view.setUint8(at + i, c.charCodeAt(0)));
  text(0, "RIFF"); view.setUint32(4, 36 + count * 2, true); text(8, "WAVEfmt ");
  view.setUint32(16, 16, true); view.setUint16(20, 1, true); view.setUint16(22, 1, true);
  view.setUint32(24, 16000, true); view.setUint32(28, 32000, true); view.setUint16(32, 2, true);
  view.setUint16(34, 16, true); text(36, "data"); view.setUint32(40, count * 2, true);
  for (let i = 0; i < count; i++) {
    const pos = i * sourceRate / 16000;
    const lo = Math.floor(pos);
    const sample = samples[lo] * (1 - (pos - lo)) + (samples[Math.min(lo + 1, samples.length - 1)] ?? 0) * (pos - lo);
    view.setInt16(44 + i * 2, Math.round(Math.max(-1, Math.min(1, sample)) * 32767), true);
  }
  return new Blob([buffer], { type: "audio/wav" });
}

export async function watchSpeakerAudio(stream: MediaStream) {
  const audio = new AudioContext();
  const source = audio.createMediaStreamSource(stream);
  const url = URL.createObjectURL(new Blob([MIC_WORKLET_SOURCE], { type: "text/javascript" }));
  try { await audio.audioWorklet.addModule(url); }
  catch (error) { await audio.close(); throw error; }
  finally { URL.revokeObjectURL(url); }
  const processor = new AudioWorkletNode(audio, "ezo-live-pcm", { numberOfInputs: 1, numberOfOutputs: 1, channelCount: 1 });
  const silent = audio.createGain(); silent.gain.value = 0;
  let chunks: Float32Array[] = [];
  let size = 0;
  let enabled = true;
  processor.port.onmessage = (event: MessageEvent<{ samples: Float32Array }>) => {
    if (!enabled) return;
    const chunk = event.data.samples.slice();
    chunks.push(chunk); size += chunk.length;
    while (size > 16000 * 12 && chunks.length > 1) size -= chunks.shift()!.length;
  };
  source.connect(processor); processor.connect(silent); silent.connect(audio.destination);
  void audio.resume();
  return {
    listen(value: boolean) { enabled = value; },
    sample(): Blob | null {
      if (size < 16000 * 3) return null;
      const samples = new Float32Array(size); let offset = 0;
      for (const chunk of chunks) { samples.set(chunk, offset); offset += chunk.length; }
      chunks = []; size = 0;
      return wav16k(samples, 16000);
    },
    clear() { chunks = []; size = 0; },
    stop() { processor.port.onmessage = null; processor.port.close(); source.disconnect(); processor.disconnect(); silent.disconnect(); chunks = []; void audio.close(); },
  };
}

export async function recordSpeakerSample(seconds = 8, signal?: AbortSignal): Promise<Blob> {
  const stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } });
  let capture: Awaited<ReturnType<typeof watchSpeakerAudio>> | null = null;
  try {
    capture = await watchSpeakerAudio(stream);
    await new Promise<void>((resolve, reject) => {
      const cancelled = () => { clearTimeout(timer); reject(new DOMException("Recording cancelled", "AbortError")); };
      const timer = setTimeout(() => { signal?.removeEventListener("abort", cancelled); resolve(); }, seconds * 1000);
      if (signal?.aborted) cancelled();
      else signal?.addEventListener("abort", cancelled, { once: true });
    });
    const sample = capture.sample();
    if (!sample) throw new Error("Not enough audio");
    return sample;
  } finally {
    capture?.stop(); stream.getTracks().forEach((track) => track.stop());
  }
}

/** MediaRecorder usually returns WebM or MP4. Reject long turns rather than
 * attributing a long conversation to the first person in the recording. */
export async function meetingWav(blob: Blob) {
  const decoder = new OfflineAudioContext(1, 1, 16000);
  const audio = await decoder.decodeAudioData(await blob.arrayBuffer());
  if (audio.duration < 3 || audio.duration > 16) throw new Error("Invalid meeting turn length");
  const mono = new Float32Array(audio.length);
  for (let c = 0; c < audio.numberOfChannels; c++) {
    const samples = audio.getChannelData(c);
    for (let i = 0; i < mono.length; i++) mono[i] += samples[i] / audio.numberOfChannels;
  }
  return wav16k(mono, audio.sampleRate);
}
