export function mountDistrict(
  canvas: HTMLCanvasElement,
  choose: (name: string) => void,
): {
  focus(name: string, values: { name: string; percent: number }[]): void;
  dispose(): void;
};
