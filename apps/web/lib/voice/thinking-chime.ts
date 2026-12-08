/**
 * A soft "ting-ting" while Optimus works on a request in a live conversation (the Optimus tool can
 * take several seconds: drafting, sending to Telegram, searching), so the silence does not
 * sound like a dropped call. Quiet on purpose: the microphone's echo cancellation removes it
 * and it must never sound like the user speaking.
 */

/** Short tool calls stay silent: the chime starts only after this much waiting. */
export const CHIME_DELAY_MS = 700;
/** One "ting-ting" every this often. */
export const CHIME_EVERY_MS = 1_600;
const NOTES = [
  { hz: 1046.5, at: 0 }, // C6
  { hz: 1318.5, at: 0.16 }, // E6
];
const NOTE_SECONDS = 0.22;
const LOUDNESS = 0.06;

function ting(audio: AudioContext, volume: number): void {
  const start = audio.currentTime + 0.01;
  for (const note of NOTES) {
    const tone = audio.createOscillator();
    const gain = audio.createGain();
    tone.type = "sine";
    tone.frequency.value = note.hz;
    const t = start + note.at;
    // A bell: quick attack, soft exponential fade.
    gain.gain.setValueAtTime(0.0001, t);
    gain.gain.exponentialRampToValueAtTime(Math.max(0.0002, LOUDNESS * volume), t + 0.015);
    gain.gain.exponentialRampToValueAtTime(0.0001, t + NOTE_SECONDS);
    tone.connect(gain);
    gain.connect(audio.destination);
    tone.start(t);
    tone.stop(t + NOTE_SECONDS + 0.02);
  }
}

/** Starts the chime (after a short delay); the returned function stops it. */
export function startThinkingChime(audio: AudioContext | null, volume: () => number = () => 1): () => void {
  if (!audio) return () => undefined;
  let stopped = false;
  let loop: ReturnType<typeof setInterval> | undefined;
  const play = () => {
    if (stopped || audio.state === "closed") return;
    const level = volume();
    if (level <= 0) return;
    try {
      ting(audio, level);
    } catch {
      // a closed or suspended context: stay silent
    }
  };
  const first = setTimeout(() => {
    play();
    loop = setInterval(play, CHIME_EVERY_MS);
  }, CHIME_DELAY_MS);
  return () => {
    stopped = true;
    clearTimeout(first);
    clearInterval(loop);
  };
}
