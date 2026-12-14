import io
import wave

import numpy as np
import pytest

from ezo_api.memory.extraction import extract_candidates
from ezo_api.voice.speakers import SpeakerError, compare, decode_wav, unit_vector


def test_name_is_recalled_without_a_model_or_semantic_embeddings() -> None:
    for text, name in [("Mening ismim Umidjon.", "Umidjon"), ("Меня зовут Умид.", "Умид")]:
        candidate = extract_candidates(text)[0]
        assert name in candidate.content and candidate.importance >= 0.85
    assert extract_candidates("Mening ismim nima?") == []


def test_speaker_decisions_have_an_uncertain_band() -> None:
    owner = [1.0] + [0.0] * 255
    assert compare(owner, owner, 0.8) == "recognized"
    assert compare(owner, [0.0, 1.0] + [0.0] * 254, 0.8) == "unknown"
    probe = [0.75, (1 - 0.75**2) ** 0.5] + [0.0] * 254
    assert compare(owner, probe, 0.8) == "uncertain"
    for bad in [[float("nan")] * 256, [0.0] * 256, [1.0] * 255]:
        with pytest.raises(SpeakerError):
            unit_vector(bad)


def test_silence_invalid_and_oversized_audio_are_rejected() -> None:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(16000)
        wav.writeframes(np.zeros(16000 * 4, dtype="<i2").tobytes())
    for data in [b"not audio", buffer.getvalue(), b"a" * 600_000]:
        with pytest.raises(SpeakerError):
            decode_wav(data)


def test_bundled_encoder_runs_without_torch_and_rejects_silence() -> None:
    from ezo_api.voice.portable import encode

    t = np.arange(16000 * 4) / 16000
    signal = 0.2 * np.sin(2 * np.pi * (165 * t + 3 * np.sin(4 * t)))
    reference = unit_vector(encode(signal))
    assert len(reference) == 256
    assert compare(reference, encode(signal), 0.8) == "recognized"
    with pytest.raises(ValueError):
        encode(np.zeros_like(t))
