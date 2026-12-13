import { expect, it } from "vitest";
import { meetingRoster } from "./meeting-roster";
const sample = (a: number, b: number) => [a, b, ...Array(254).fill(0)];
it("separates guests, abstains on uncertainty and forgets between meetings", () => {
  const { label } = meetingRoster("P");
  expect(label(sample(1, 0), 0.8)).toBe("P 1");
  expect(label(sample(0, 1), 0.8)).toBe("P 2");
  expect(label(sample(0.96, 0.28), 0.8)).toBe("P 1");
  expect(label(sample(Math.SQRT1_2, Math.SQRT1_2), 0.8)).toBeUndefined();
  expect(label(sample(0, 0), 0.8)).toBeUndefined();
  expect(meetingRoster("P").label(sample(0, 1), 0.8)).toBe("P 1");
});
