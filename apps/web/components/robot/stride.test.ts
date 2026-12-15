import { expect, it } from "vitest";
import { stepPose } from "./stride";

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
