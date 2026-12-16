type Point = [number, number];
export type Shape = { name: string; road: boolean; path: Point[]; height: number; assumed: boolean };
export function readGeo(raw: string): Shape[] {
  const obj = JSON.parse(raw);
  if (obj?.type !== "FeatureCollection" || !Array.isArray(obj.features) || obj.features.length > 1500)
    throw Error();
  const shapes: Shape[] = [];
  let count = 0;
  for (const item of obj.features) {
    const g = item.geometry,
      p = item.properties ?? {};
    if (!g || !["Polygon", "LineString"].includes(g.type)) continue;
    const road = g.type === "LineString";
    if (!road && g.coordinates.length !== 1) throw Error();
    const path = road ? g.coordinates : g.coordinates[0];
    if (
      !Array.isArray(path) ||
      path.length < (road ? 2 : 4) ||
      path.length > 500 ||
      (count += path.length) > 18000
    )
      throw Error();
    for (const point of path)
      if (
        !Array.isArray(point) ||
        !Number.isFinite(point[0]) ||
        !Number.isFinite(point[1]) ||
        Math.abs(point[0]) > 180 ||
        Math.abs(point[1]) > 85
      )
        throw Error();
    if (!road && (path[0][0] !== path.at(-1)[0] || path[0][1] !== path.at(-1)[1])) throw Error();
    const h = Number(p.height);
    const valid = h > 0 && h <= 500;
    shapes.push({
      path,
      road,
      name: String(p.name || (road ? "Ko‘cha " : "Bino ") + (shapes.length + 1)).slice(0, 100),
      height: road ? 0 : valid ? h : 6,
      assumed: !road && !valid,
    });
  }
  if (!shapes.length) throw Error();
  return shapes;
}
