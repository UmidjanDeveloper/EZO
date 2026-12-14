"""CPU inference for consented, short turns. No external service, model download or pickle."""

from __future__ import annotations

from functools import lru_cache
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from typing import Any

import numpy as np

Array = np.ndarray[Any, Any]
WEIGHTS = Path(__file__).with_name("encoder.npz")
DIGEST = "d26692a97692b29b610c4c359514ce58a6f26401b7b28f67b5d10b9aa9078cfc"


@lru_cache(maxsize=1)
def weights() -> dict[str, Array]:
    data = WEIGHTS.read_bytes()
    if sha256(data).hexdigest() != DIGEST:
        raise ValueError("Invalid speaker encoder checksum")
    with np.load(BytesIO(data), allow_pickle=False) as model:
        return {k: model[k].astype(np.float32) for k in model.files}


@lru_cache(maxsize=1)
def filters() -> Array:
    # Slaney scale, 40 area-normalized triangular filters between 0 and 8 kHz.
    mel = np.linspace(0, 15 + np.log(8) * 27 / np.log(6.4), 42)
    edges = np.where(mel < 15, mel * 200 / 3, 1000 * np.exp((mel - 15) * np.log(6.4) / 27))
    hz = np.arange(201) * 40
    slopes = (hz - edges[:-1, None]) / np.diff(edges)[:, None]
    return (
        np.maximum(0, np.minimum(slopes[:-1], 1 - slopes[1:]))
        * (2 / (edges[2:] - edges[:-2]))[:, None]
    )


def encode(samples: Array) -> Array:
    # Reject silence and keep a short margin around speech frames.
    frames = samples[: len(samples) // 480 * 480].reshape(-1, 480)
    voiced = np.mean(frames**2, axis=1) > 0.012**2
    if voiced.sum() < 66:
        raise ValueError("Insufficient voiced frames")
    signal = frames[np.convolve(voiced, np.ones(7), "same") > 0].ravel()
    signal = signal * max(1.0, 0.031623 / float(np.sqrt(np.mean(signal**2))))
    windows = np.lib.stride_tricks.sliding_window_view(np.pad(signal, 200), 400)[::160]
    power = np.abs(np.fft.rfft(windows * np.hanning(401)[:-1], axis=1)) ** 2
    mel = np.einsum("tf,mf->tm", power, filters()).astype(np.float32)
    # Up to six evenly spaced 1.6 second partials bound CPU cost.
    starts = np.linspace(0, len(mel) - 160, min(6, 1 + (len(mel) - 160) // 77), dtype=int)
    batch = np.stack([mel[i : i + 160] for i in starts])
    params = weights()
    for layer in range(3):
        w = params[f"lstm.weight_ih_l{layer}"]
        recurrent = params[f"lstm.weight_hh_l{layer}"]
        bias = params[f"lstm.bias_ih_l{layer}"] + params[f"lstm.bias_hh_l{layer}"]
        projected = np.einsum("bti,oi->tbo", batch, w) + bias
        hidden = np.zeros((len(batch), 256), dtype=np.float32)
        cell = np.zeros_like(hidden)
        states = []
        for step in projected:
            gates = step + np.einsum("bi,oi->bo", hidden, recurrent)
            update, forget, candidate, output = np.split(gates, 4, axis=1)
            cell = sigmoid(forget) * cell + sigmoid(update) * np.tanh(candidate)
            hidden = sigmoid(output) * np.tanh(cell)
            states.append(hidden)
        batch = np.stack(states, axis=1)
    result = np.maximum(
        0, np.einsum("bi,oi->bo", batch[:, -1], params["linear.weight"]) + params["linear.bias"]
    )
    return np.asarray(
        (result / np.maximum(np.linalg.norm(result, axis=1, keepdims=True), 1e-8)).mean(axis=0)
    )


def sigmoid(x: Array) -> Array:
    return np.asarray(1 / (1 + np.exp(-np.clip(x, -60, 60))))
