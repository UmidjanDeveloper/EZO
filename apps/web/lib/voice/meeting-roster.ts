// Session-scoped hints, never identity, permissions or memory keys.
export function meetingRoster(prefix: string) {
  const guests: number[][] = [];
  return {
    label(sample: number[], threshold: number) {
      if (
        sample.length !== 256 ||
        !sample.every(Number.isFinite) ||
        Math.abs(Math.hypot(...sample) - 1) > 0.001 ||
        !(threshold >= 0.65 && threshold <= 0.99)
      )
        return;
      const [best, runnerUp] = guests
        .map((ref, i) => ({
          i,
          score: ref.reduce((sum, v, k) => sum + v * sample[k], 0),
        }))
        .sort((a, b) => b.score - a.score);
      if (best && best.score >= threshold) {
        if (runnerUp && best.score - runnerUp.score < 0.08) return;
        return prefix + " " + (best.i + 1);
      }
      if ((best && best.score >= threshold - 0.15) || guests.length >= 24) return;
      return prefix + " " + guests.push(sample.slice());
    },
  };
}
