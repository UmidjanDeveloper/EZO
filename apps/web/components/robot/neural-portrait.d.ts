interface Pose {
  x: number; y: number; eyeX: number; eyeY: number; jaw: number; roundness: number;
  roll: number; blink: number; smile: number; sad: number; anger: number; attention: number;
  /** 0..1: laughing (open, bouncing smile) and crying (sad face with tears). */
  laugh: number; cry: number; time: number;
}
export function createPortrait(canvas: HTMLCanvasElement, signal: AbortSignal): Promise<{
  vertices: number;
  draw(pose: Pose): void;
  dispose(): void;
}>;
