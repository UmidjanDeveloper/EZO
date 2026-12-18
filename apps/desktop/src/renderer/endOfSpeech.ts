// Levels use the same 0..1 dB scale as the avatar. A tap or a gap in animation
// frames alone cannot submit a recording. Longer dictation gets more pause time.
export function endOfSpeech(onSpeech?: () => void) {
  let previous = 0,
    voiced = 0,
    quiet = 0,
    started = false,
    duration = 0;
  return (level: number, now: number) => {
    const dt = Math.max(0, Math.min(80, now - previous));
    previous = now;
    if (level >= 0.36) {
      voiced += dt;
      quiet = 0;
      if (!started && voiced >= 160) {
        started = true;
        onSpeech?.();
      }
    } else if (level < 0.23) {
      quiet += dt;
      if (!started && quiet > 100) voiced = 0;
    } else quiet = 0;
    if (started) duration += dt;
    return started && quiet >= (duration > 3000 ? 1200 : 520);
  };
}
