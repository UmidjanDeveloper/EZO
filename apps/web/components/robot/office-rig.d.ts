import type { Portrait } from "./office-portrait";
export function createOfficeRig(
  canvas: HTMLCanvasElement,
  signal: AbortSignal,
  options?: { brains?: { layer: HTMLCanvasElement; agents: readonly { id: string; color: string }[]; low?: boolean } },
): Promise<Portrait | undefined>;
