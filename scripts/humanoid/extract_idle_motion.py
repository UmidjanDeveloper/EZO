"""Extract Hamroh's idle "breathing" loop from real motion capture.

Source: the Cranberry "standing" capture shipped with AI4AnimationPy
(https://github.com/facebookresearch/ai4animationpy, Demos/_ASSETS_/Cranberry/Motions,
CC BY-NC 4.0, Meta Platforms). The clip stores world positions and world quaternions
(x, y, z, w) per joint at 120 fps.

What this writes is not the raw capture: for a calm 10.5 s stretch where the actor stands with
the hands down, each joint's world rotation relative to its average over the clip (a delta),
with the body's slow turning taken out so the actor always faces +Z, resampled to 30 fps and
looped with a cross-fade. The web humanoid multiplies these deltas onto its own pose, so any
body (here Geno) breathes and shifts its weight the way the actor did, centred on its rest pose.

Usage:
    python scripts/humanoid/extract_idle_motion.py <standing.npz> \
        apps/web/public/humanoid/idle-motion.json
"""

from __future__ import annotations

import base64
import json
import sys

import numpy as np

START_S, END_S = 3.0, 13.5
FPS = 30
BLEND_S = 1.5
# Hamroh's (Geno's) bone ← the capture's joint.
BONES = {
    "Hips": "b_root",
    "Spine": "b_spine0",
    "Spine1": "b_spine1",
    "Spine2": "b_spine2",
    "Spine3": "b_spine3",
    "Neck": "b_neck0",
    "Head": "b_head",
    "LeftShoulder": "b_l_shoulder",
    "LeftArm": "b_l_arm",
    "LeftForeArm": "b_l_forearm",
    "LeftHand": "b_l_wrist",
    "RightShoulder": "b_r_shoulder",
    "RightArm": "b_r_arm",
    "RightForeArm": "b_r_forearm",
    "RightHand": "b_r_wrist",
}


def qmul(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    ax, ay, az, aw = np.moveaxis(a, -1, 0)
    bx, by, bz, bw = np.moveaxis(b, -1, 0)
    return np.stack(
        (
            aw * bx + ax * bw + ay * bz - az * by,
            aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw,
            aw * bw - ax * bx - ay * by - az * bz,
        ),
        -1,
    )


def qinv(q: np.ndarray) -> np.ndarray:
    return q * np.array([-1, -1, -1, 1.0])


def qyaw(angle: float) -> np.ndarray:
    return np.array([0.0, np.sin(angle / 2), 0.0, np.cos(angle / 2)])


def nlerp(a: np.ndarray, b: np.ndarray, t: float) -> np.ndarray:
    b = np.where((np.sum(a * b, -1, keepdims=True) < 0), -b, b)
    q = a * (1 - t) + b * t
    return q / np.linalg.norm(q, axis=-1, keepdims=True)


def main(source: str, target: str) -> None:
    data = np.load(source, allow_pickle=False)
    names = [str(n) for n in data["bone_names"]]
    rate = float(data["framerate"])
    first, last = int(START_S * rate), int(END_S * rate)
    pos = data["positions"][first:last].astype(np.float64)
    rot = data["quaternions"][first:last].astype(np.float64)
    index = [names.index(joint) for joint in BONES.values()]

    # Face +Z at every frame: the body's yaw (from the hips, smoothed over 1 s) is taken out,
    # so the loop keeps the posture changes (breathing, weight shifts) but never turns around.
    right = pos[:, names.index("b_r_upleg")] - pos[:, names.index("b_l_upleg")]
    forward = np.cross(np.array([0.0, 1.0, 0.0]), right)
    yaw = np.unwrap(np.arctan2(forward[:, 0], forward[:, 2]))
    yaw = np.convolve(
        np.pad(yaw, int(rate) // 2, mode="edge"),
        np.ones(int(rate)) / int(rate),
        "valid",
    )[: len(pos)]
    turn = np.stack([qyaw(-a) for a in yaw])[:, None]

    q = qmul(turn, rot[:, index])
    delta = qmul(q, qinv(q[:1]))
    root = pos[:, names.index("b_root")] - pos[:1, names.index("b_root")]
    c, s = np.cos(-yaw), np.sin(-yaw)
    root = np.stack(
        (c * root[:, 0] + s * root[:, 2], root[:, 1], -s * root[:, 0] + c * root[:, 2]),
        -1,
    )

    # 120 → 30 fps with a small box filter, quaternions kept in one hemisphere.
    step = round(rate / FPS)
    for t in range(1, len(delta)):
        flip = np.sum(delta[t] * delta[t - 1], -1) < 0
        delta[t][flip] *= -1
    kernel = np.ones(step) / step
    smooth = np.stack(
        [
            np.apply_along_axis(lambda v: np.convolve(v, kernel, "same"), 0, delta[:, j])
            for j in range(len(index))
        ],
        1,
    )
    smooth /= np.linalg.norm(smooth, axis=-1, keepdims=True)
    delta, root = smooth[::step], root[::step]

    # Loop: the last BLEND_S fade into the first ones, so the clip repeats without a jump.
    blend = int(BLEND_S * FPS)
    frames = len(delta) - blend
    looped, looped_root = delta[:frames].copy(), root[:frames].copy()
    for k in range(blend):
        w = k / blend
        looped[k] = nlerp(delta[frames + k], delta[k], w)
        looped_root[k] = root[frames + k] * (1 - w) + root[k] * w
    looped_root -= looped_root.mean(0)
    # Centre the loop: deltas are taken against the clip's average posture rather than its first
    # frame, so the body sways evenly around its rest pose instead of leaning to one side.
    for j in range(looped.shape[1]):
        mean = looped[:, j].mean(0)
        mean /= np.linalg.norm(mean)
        looped[:, j] = qmul(looped[:, j], qinv(mean))

    quats = np.round(looped.reshape(-1) * 32767).astype("<i2")
    offsets = np.round(looped_root.reshape(-1) * 10000).astype("<i2")  # 0.1 mm
    out = {
        "source": "AI4AnimationPy (Meta), Cranberry standing_S01 motion capture, CC BY-NC 4.0",
        "fps": FPS,
        "frames": int(frames),
        "bones": list(BONES),
        "rotations": base64.b64encode(quats.tobytes()).decode(),
        "hips": base64.b64encode(offsets.tobytes()).decode(),
    }
    with open(target, "w", encoding="utf-8") as handle:
        json.dump(out, handle, separators=(",", ":"))
    angles = np.degrees(2 * np.arccos(np.clip(np.abs(looped[..., 3]), 0, 1)))
    print(
        f"{frames} frames at {FPS} fps; max delta per bone (deg):",
        dict(zip(BONES, np.round(angles.max(0), 1), strict=True)),
    )


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
