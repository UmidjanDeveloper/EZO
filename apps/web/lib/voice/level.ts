/**
 * Live voice level (0..1) for Optimus's humanoid: the microphone while listening,
 * Optimus's own voice while speaking. A tiny publish/subscribe channel so the voice
 * engine and the avatar stay independent.
 */
import type { MouthShape } from "./mouth";

type Listener = (level: number) => void;
type MouthListener = (shape: MouthShape | null) => void;

const listeners = new Set<Listener>();
const mouthListeners = new Set<MouthListener>();

export function publishVoiceLevel(level: number): void {
  for (const listener of listeners) listener(level);
}

export function subscribeVoiceLevel(listener: Listener): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

/** Optimus's mouth shape from its own voice (null when it is not speaking or cannot be measured). */
export function publishMouthShape(shape: MouthShape | null): void {
  for (const listener of mouthListeners) listener(shape);
}

export function subscribeMouthShape(listener: MouthListener): () => void {
  mouthListeners.add(listener);
  return () => mouthListeners.delete(listener);
}
