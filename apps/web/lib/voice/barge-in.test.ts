import { describe, expect, it } from "vitest";
import { BARGE_IN, bargeInStart, bargeInStep } from "./barge-in";

function run(levels: number[], stepMs = 50): number | null {
  let state = bargeInStart(0);
  for (let i = 0; i < levels.length; i++) {
    const [next, talking] = bargeInStep(state, levels[i] ?? 0, i * stepMs);
    state = next;
    if (talking) return i * stepMs;
  }
  return null;
}

describe("barge-in detector", () => {
  it("fires on a sustained voice over a quiet room", () => {
    const quiet = Array(20).fill(0.01);
    const voice = Array(10).fill(0.2);
    const at = run([...quiet, ...voice]);
    expect(at).not.toBeNull();
    expect(at! - 20 * 50).toBeGreaterThanOrEqual(BARGE_IN.sustainMs);
  });

  it("ignores short clicks and Optimus's own steady echo", () => {
    expect(run([...Array(20).fill(0.01), 0.3, 0.01, 0.3, ...Array(10).fill(0.01)])).toBeNull();
    // Optimus's echo is loud from the start: it sets the floor during calibration.
    expect(run(Array(60).fill(0.05))).toBeNull();
  });

  it("still hears the user over the echo when they are clearly louder", () => {
    expect(run([...Array(20).fill(0.05), ...Array(10).fill(0.3)])).not.toBeNull();
  });
});
