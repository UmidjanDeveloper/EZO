"""Build-time offline smoke test, repeated from the installed application."""
import listen
import speaker
import sounddevice
import numpy as np
from faster_whisper import WhisperModel

speaker.verify()
audio = np.random.default_rng(42).normal(0, .03, 32000).astype(np.float32)
vector = speaker.embed(audio)
assert vector.shape == (256,) and np.isfinite(vector).all()
model = WhisperModel("speech", device="cpu", compute_type="int8", local_files_only=True)
segments, _ = model.transcribe(audio, language="uz", beam_size=1, vad_filter=True)
list(segments)
assert sounddevice.get_portaudio_version()
print("Offline runtime, Uzbek decoder, VAD and speaker embedding loaded")
