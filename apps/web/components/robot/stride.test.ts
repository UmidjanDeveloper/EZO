import { expect, it } from "vitest";
import { handCurl, stepPose, transitionPose } from "./stride";

it("plants each foot during support and keeps a flat ground plane", () => {
  for (const side of [-1, 1]) {
    for (let frame = 0; frame <= 100; frame++) {
      const t = frame / 100,
        yaw = 0.16 - 0.38 * (1 - t),
        y = -625 - 18 * Math.sin(Math.PI * t) ** 2;
      const { hip, knee, roll, lift } = stepPose(t, side, yaw, y);
      const d = 385 * Math.cos(hip) + 389 * Math.cos(hip + knee);
      const x = side * 105 + d * Math.sin(roll);
      const z = -385 * Math.sin(hip) - 389 * Math.sin(hip + knee);
      expect(y - 331 - d * Math.cos(roll) - 120).toBeCloseTo(-1839 + lift, 4);
      if (side > 0 ? t <= 0.5 : t >= 0.5) {
        expect(lift).toBeCloseTo(0);
        expect(112 * (1 - t) + x * Math.cos(yaw) + z * Math.sin(yaw)).toBeCloseTo(
          side * 105 + (side > 0 ? 112 : 0),
          4,
        );
        expect(-225 * (1 - t) - x * Math.sin(yaw) + z * Math.cos(yaw)).toBeCloseTo(side > 0 ? -225 : 0, 4);
      }
    }
  }
});

import { armPose } from "./stride";

it("locks both hands at the desk and lands in a symmetrical stance", () => {
  for (const swing of [-1, 0, 1]) {
    for (const side of [-1, 1]) {
      for (const angle of Object.values(armPose(side, 0, swing))) expect(Math.abs(angle)).toBe(0);
    }
  }
  const left = armPose(-1, 1, 0), right = armPose(1, 1, 0);
  expect(left.pitch).toBe(right.pitch);
  expect(left.shoulder).toBe(-right.shoulder);
  expect(left.elbow).toBe(-right.elbow);
  expect(left.wrist).toBe(right.wrist);
});

it("keeps the soles on the floor and the same toe line through chair rise", () => {
  for (let i = 24; i <= 54; i++) {
    const body = transitionPose(i / 100);
    for (const side of [-1, 1]) {
      const pose = stepPose(body.walk, side, body.yaw, body.y, body.forward);
      const angle = pose.hip + pose.knee;
      expect(body.y - 331 - 385 * Math.cos(pose.hip) - 389 * Math.cos(angle) - 120).toBeCloseTo(-1839, 4);
      expect(body.z - 385 * Math.sin(pose.hip) - 389 * Math.sin(angle)).toBeCloseTo(-225, 4);
    }
  }
});

it("opens the hand for summaries, leaving the pointing index straight", () => {
  expect(handCurl("point", 0, 2)).toBe(0);
  expect(handCurl("explain", 2, 1)).toBeLessThan(handCurl("point", 2, 1));
  expect(transitionPose(0).reach).toBe(0);
  expect(transitionPose(1).lean).toBe(0);
});
