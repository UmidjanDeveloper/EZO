"""One local session. No networking, no audio files. JSON lines to the desktop."""
import os
import sys
import json
import time
import threading
import queue
from collections import deque
import numpy as np
import speaker

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"


output_lock = threading.Lock()


def emit(**event):
    with output_lock:
        print(json.dumps(event, allow_nan=False), flush=True)


def clips(stream, enroll=False):
    # 20 ms blocks, 240 ms pre-roll, adaptive noise floor and a shorter release for quick commands.
    lead = deque(maxlen=12)
    floor = .001
    active = []
    quiet = loud = voiced_frames = 0
    last = 0
    while True:
        samples, overflow = stream.read(320)
        if overflow:
            active.clear()
            lead.clear()
            quiet = loud = voiced_frames = 0
            continue
        x = samples[:, 0].copy()
        level = float(np.sqrt(np.mean(x*x)))
        if time.monotonic() - last > .12:
            emit(level=min(100, int(level * 1400)))
            last = time.monotonic()
        voiced = level > max(.005, 3 * floor)
        if not active:
            lead.append(x)
            loud = loud + 1 if voiced else 0
            if not voiced:
                floor = min(.02, floor * .97 + .03 * level)
            if loud >= 4:
                voiced_frames = loud
                active.extend(lead)
                lead.clear()
                loud = 0
        else:
            active.append(x)
            voiced_frames += int(voiced)
            quiet = 0 if voiced else quiet + 1
            release = 30 if enroll or len(active) - quiet > 125 else 14
            if quiet >= release or len(active) >= 500:
                if quiet >= release and voiced_frames >= 10:
                    yield np.concatenate(active[:len(active) - quiet + 6])
                active.clear()
                quiet = voiced_frames = 0


def captured(stream, enroll):
    # Keep draining PortAudio during CPU inference, without accumulating stale actions.
    pending = queue.Queue(maxsize=2)
    closing = threading.Event()

    def read():
        try:
            for audio in clips(stream, enroll):
                if closing.is_set():
                    return
                try:
                    pending.put_nowait((time.monotonic(), audio))
                except queue.Full:
                    continue
        except Exception as error:
            if not closing.is_set():
                pending.put(error)

    threading.Thread(target=read, daemon=True).start()
    try:
        while True:
            item = pending.get()
            if isinstance(item, Exception):
                raise item
            at, audio = item
            if time.monotonic() - at <= 2:
                yield audio
    finally:
        closing.set()


def recognize(model, audio):
    # The microphone gate already trimmed silence. Use a single greedy pass for
    # short commands, and preserve the wider search for longer speech.
    quick = len(audio) < 3 * 16000
    segments, _ = model.transcribe(
        audio, language="uz", beam_size=1 if quick else 3,
        temperature=0.0 if quick else (0.0, 0.2, 0.4),
        hotwords="Hamroh, Chrome, GitHub, YouTube, Yandex, Word, Telegram",
        condition_on_previous_text=False, vad_filter=False)
    return " ".join(s.text.strip() for s in segments
                    if s.no_speech_prob < .6 and s.avg_logprob >= -1.0)


def main():
    def guard():
        sys.stdin.read()
        os._exit(0)
    import sounddevice as sd
    from faster_whisper import WhisperModel
    profile = json.loads(sys.stdin.readline())
    threading.Thread(target=guard, daemon=True).start()
    enroll = sys.argv[1] == "enroll"
    if enroll or profile is not None:
        speaker.verify()
    model = None if enroll else WhisperModel("speech", device="cpu", compute_type="int8",
                                            local_files_only=True, cpu_threads=4)
    samples = []
    with sd.InputStream(channels=1, samplerate=16000, dtype="float32", blocksize=320) as stream:
        emit(ready=True)
        for audio in captured(stream, enroll):
            if enroll or profile is not None:
                if len(audio) < 19200:
                    emit(retry=True)
                    continue
                vector = speaker.embed(audio)
                if enroll:
                    if samples and not all(float(v @ vector) >= .35 for v in samples):
                        emit(retry=True)
                        continue
                    samples.append(vector)
                    if len(samples) == 3:
                        mean = np.mean(samples, axis=0)
                        emit(profile=(mean / np.linalg.norm(mean)).tolist())
                        return
                    emit(sample=len(samples))
                    continue
                if not float(vector @ np.asarray(profile)) >= .45:
                    emit(rejected=True)
                    continue
            text = recognize(model, audio)
            if text:
                emit(text=text[:200])


if __name__ == "__main__":
    main()
