export interface Pose {
  x: number; y: number; eyeX: number; eyeY: number; jaw: number; roundness: number;
  roll: number; blink: number; smile: number; sad: number; anger: number; attention: number;
  /** 0..1: laughing (open, bouncing smile) and crying (sad face with tears). */
  laugh: number; cry: number; time: number;
  /** Index of the answering agent's brain (-1: none). */
  agent?: number;
  /** 0..1: Optimus is gathering (thinking or working): every stream flows faster. */
  flow?: number;
  /** The lips' shape from Optimus's voice while it speaks (each 0..1). */
  mouth?: { open: number; round: number; wide: number; fricative: number; closed: number };
}
export interface Portrait {
  vertices: number;
  /** Where each agent's label goes, as fractions of the canvas (updated by draw). */
  anchors: { x: number; y: number }[];
  draw(pose: Pose): void;
  dispose(): void;
}
export function createPortrait(
  canvas: HTMLCanvasElement,
  signal: AbortSignal,
  options?: { quality?: "high" | "low"; agents?: readonly { id: string; color: string }[]; bloom?: "auto" | "on" | "off" },
): Promise<Portrait>;
