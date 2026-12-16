"""One local session. No networking, no audio files. JSON lines to the desktop."""
import os
import sys
import json
import time
from collections import deque
import numpy as np
import speaker

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"


def emit(**event):
    print(json.dumps(event, allow_nan=False), flush=True)


def clips(stream):
    # 20 ms blocks, 240 ms pre-roll, adaptive noise floor and 600 ms release.
    lead = deque(maxlen=12)
    floor = .001
    active = []
    quiet = loud = 0
    last = 0
    while True:
        samples, overflow = stream.read(320)
        if overflow:
            active.clear()
            lead.clear()
            quiet = loud = 0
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
                active.extend(lead)
                lead.clear()
                loud = 0
        else:
            active.append(x)
            quiet = 0 if voiced else quiet + 1
            if quiet >= 30 or len(active) >= 500:
                if quiet >= 30 and len(active) >= 68:
                    yield np.concatenate(active[:-22])
                active.clear()
                quiet = 0


def main():
    import threading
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
        for audio in clips(stream):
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
            segments, _ = model.transcribe(audio, language="uz", beam_size=3,
                                           condition_on_previous_text=False, vad_filter=True)
            text = " ".join(s.text.strip() for s in segments if s.no_speech_prob < .6)
            if text:
                emit(text=text[:200])


if __name__ == "__main__":
    main()
