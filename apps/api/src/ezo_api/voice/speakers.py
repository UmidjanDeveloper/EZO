"""Opt-in local voice matching. A similarity hint, NEVER authentication or authorization.

Only an embedding is persisted; PCM samples and unrecognized voices are not stored.
The optional Resemblyzer model is loaded lazily on CPU, outside the async event loop.
"""

from __future__ import annotations

import importlib
import importlib.util
import io
import threading
import wave
from typing import Any

import numpy as np

MODEL = "resemblyzer-0.1.4-256"
PROFILE_KEY = "_voice_profile"
MAX_BYTES = 16_000 * 2 * 16 + 4096
_LOCK = threading.Lock()
_ENCODER: Any = None


class SpeakerError(Exception):
    pass


def available() -> bool:
    from .portable import WEIGHTS

    return WEIGHTS.is_file() or importlib.util.find_spec("resemblyzer") is not None


def decode_wav(data: bytes) -> np.ndarray[Any, Any]:
    if len(data) > MAX_BYTES:
        raise SpeakerError("Recording is too large (maximum 16 seconds).")
    try:
        with wave.open(io.BytesIO(data), "rb") as wav:
            if (wav.getnchannels(), wav.getsampwidth(), wav.getframerate()) != (1, 2, 16000):
                raise SpeakerError("Use mono 16 kHz PCM16 WAV.")
            samples = np.frombuffer(wav.readframes(16_000 * 17), dtype="<i2").astype(np.float32)
    except (wave.Error, EOFError) as exc:
        raise SpeakerError("Invalid WAV recording.") from exc
    samples /= 32768.0
    if not 3 * 16000 <= len(samples) <= 16 * 16000:
        raise SpeakerError("Speak for 3 to 16 seconds.")
    voiced = samples.reshape(-1)  # Silence is not a usable voice sample.
    frames = voiced[: len(voiced) // 320 * 320].reshape(-1, 320)
    if int(np.sum(np.sqrt(np.mean(frames**2, axis=1)) > 0.012)) < 100:
        raise SpeakerError("Not enough audible speech. Try again in a quiet room.")
    return samples


def unit_vector(values: Any) -> list[float]:
    try:
        vector = np.asarray(values, dtype=np.float32)
    except (ValueError, TypeError) as exc:
        raise SpeakerError("Invalid voice embedding.") from exc
    if vector.shape != (256,) or not np.isfinite(vector).all():
        raise SpeakerError("Invalid voice embedding.")
    norm = float(np.linalg.norm(vector))
    if norm < 1e-6:
        raise SpeakerError("Empty voice embedding.")
    return (vector / norm).tolist()  # type: ignore[no-any-return]


def embed(data: bytes) -> list[float]:
    global _ENCODER
    samples = decode_wav(data)
    if not _LOCK.acquire(blocking=False):
        raise SpeakerError("Voice encoder is busy. Try again shortly.")
    try:
        if importlib.util.find_spec("resemblyzer") is None:
            from .portable import encode

            try:
                return unit_vector(encode(samples))
            except ValueError as exc:
                raise SpeakerError("Cannot compare this sample.") from exc
        lib = importlib.import_module("resemblyzer")
        if _ENCODER is None:
            _ENCODER = lib.VoiceEncoder(device="cpu", verbose=False)
        clean = lib.preprocess_wav(samples, source_sr=16000)
        if len(clean) < 16000 * 2:
            raise SpeakerError("Not enough clean speech to compare.")
        return unit_vector(_ENCODER.embed_utterance(clean))
    finally:
        _LOCK.release()


def compare(reference: Any, probe: Any, threshold: float) -> str:
    score = float(np.dot(unit_vector(reference), unit_vector(probe)))
    if score >= threshold:
        return "recognized"
    if score < threshold - 0.15:
        return "unknown"
    return "uncertain"
