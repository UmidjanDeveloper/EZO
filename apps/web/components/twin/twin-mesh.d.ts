import type { TwinFeatureStatus } from "@ezo/shared";

export interface TwinSceneState {
  /** Per mahalla: its height share (0…1, null = no report) and colour (#rrggbb). */
  areas: Record<string, { share: number | null; color: string }>;
  /** Names flagged by the rules, strongest first. */
  problems: string[];
  features: { area: string; status: TwinFeatureStatus }[];
  selected: string | null;
}

export function mountTwin(
  canvas: HTMLCanvasElement,
  handlers: {
    choose: (name: string) => void;
    hover: (name: string | null, x: number, y: number) => void;
  },
): {
  update(state: TwinSceneState): void;
  focus(name: string | null): void;
  dispose(): void;
};
