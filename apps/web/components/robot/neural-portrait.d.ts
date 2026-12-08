interface Pose {
  x: number; y: number; eyeX: number; eyeY: number; jaw: number; roundness: number;
  roll: number; blink: number; smile: number; sad: number; anger: number; attention: number;
}
export function createPortrait(canvas: HTMLCanvasElement, signal: AbortSignal): Promise<{
  vertices: number;
  draw(pose: Pose): void;
  dispose(): void;
}>;
