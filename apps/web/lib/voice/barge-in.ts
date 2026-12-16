/**
 * Interrupting Hamroh in the turn-by-turn voice mode (used when live conversation is off or
 * unavailable): while Hamroh reads its answer aloud, the microphone is watched and a voice
 * that is clearly louder than the room — Hamroh's own echo included — for a quarter of a
 * second stops Hamroh and starts listening.
 *
 * The decision is a pure function so it is unit-tested; only `watchForBargeIn` touches
 * the browser.
 */

export interface BargeInState {
  startedAt: number;
  /** Running estimate of the room (and echo) loudness. */
  floor: number;
  loudSince: number | null;
}

export const BARGE_IN = {
  /** The first moments only learn the room loudness (Hamroh's voice starts here too). */
  calibrateMs: 400,
  minRms: 0.06,
  overFloor: 3,
  sustainMs: 300,
};

export function bargeInStart(now: number): BargeInState {
  return { startedAt: now, floor: 0.01, loudSince: null };
}

/** Feed one loudness reading; returns the new state and whether the user is talking over Hamroh. */
export function bargeInStep(state: BargeInState, rms: number, now: number): [BargeInState, boolean] {
  if (now - state.startedAt < BARGE_IN.calibrateMs) {
    return [{ ...state, floor: Math.max(state.floor, rms) }, false];
  }
  const threshold = Math.max(BARGE_IN.minRms, state.floor * BARGE_IN.overFloor);
  if (rms < threshold) {
    // Quiet moments slowly follow the room (and Hamroh's echo level).
    const floor = 0.97 * state.floor + 0.03 * Math.min(rms, 0.2);
    return [{ ...state, floor: Math.max(floor, 0.005), loudSince: null }, false];
  }
  const loudSince = state.loudSince ?? now;
  return [{ ...state, loudSince }, now - loudSince >= BARGE_IN.sustainMs];
}

/** iPhone/iPad move audio to the earpiece while a microphone is open; there barge-in stays off. */
export function bargeInAllowed(): boolean {
  if (typeof navigator === "undefined" || !navigator.mediaDevices?.getUserMedia) return false;
  const ios = /iP(hone|ad|od)/.test(navigator.userAgent) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
  return !ios;
}

/**
 * Listening for Hamroh's keywords in the background while the live microphone is open too.
 * Phones may give the microphone to one listener only, so there it stays off.
 */
export function keywordWatchAllowed(): boolean {
  return bargeInAllowed() && !/Android|Mobi/i.test(navigator.userAgent);
}

/** Watch the microphone; calls `onSpeech` once when the user talks over Hamroh. Returns a stop function. */
export function watchForBargeIn(onSpeech: () => void): () => void {
  let stopped = false;
  let cleanup = () => undefined as void;
  void (async () => {
    let stream: MediaStream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: false } });
    } catch {
      return; // no microphone: Hamroh can still be stopped with the button
    }
    if (stopped) {
      stream.getTracks().forEach((track) => track.stop());
      return;
    }
    const context = new AudioContext();
    void context.resume().catch(() => undefined);
    const analyser = context.createAnalyser();
    analyser.fftSize = 1024;
    context.createMediaStreamSource(stream).connect(analyser);
    const samples = new Float32Array(analyser.fftSize);
    let state = bargeInStart(performance.now());
    const timer = window.setInterval(() => {
      analyser.getFloatTimeDomainData(samples);
      let sum = 0;
      for (const s of samples) sum += s * s;
      const [next, talking] = bargeInStep(state, Math.sqrt(sum / samples.length), performance.now());
      state = next;
      if (talking && !stopped) {
        stop();
        onSpeech();
      }
    }, 50);
    cleanup = () => {
      window.clearInterval(timer);
      stream.getTracks().forEach((track) => track.stop());
      void context.close().catch(() => undefined);
    };
  })();
  const stop = () => {
    if (stopped) return;
    stopped = true;
    cleanup();
  };
  return stop;
}
