import { useRef, useState } from "react";
import { readGeo, type Shape } from "./atlas-geo";
import styles from "./atlas.module.css";

import center from "../../lib/geo/yangirabot.json";
const osm = readGeo(JSON.stringify(center));
export function AtlasBlocks({ area }: { area: string }) {
  const [items, set] = useState<Shape[]>(osm);
  const [file, source] = useState("");
  const [error, fail] = useState(false);
  const [id, select] = useState(0);
  const [zoom, scale] = useState(1);
  const [turn, rotate] = useState(26);
  const request = useRef(0);
  const chosen = items[id];
  const angle = (turn * Math.PI) / 180;
  const pts = items.flatMap((v) => v.path);
  const xs = pts.map((p) => p[0]),
    ys = pts.map((p) => p[1]);
  const cx = (Math.max(...xs) + Math.min(...xs)) / 2,
    cy = (Math.max(...ys) + Math.min(...ys)) / 2;
  const unit =
    360 /
    Math.max(
      10,
      (Math.max(...xs) - Math.min(...xs)) * 111320 * Math.cos((cy * Math.PI) / 180),
      (Math.max(...ys) - Math.min(...ys)) * 111320,
      ...items.map((v) => v.height),
    );
  const geometry = items.map(({ path, height, ...rest }, index) => {
    const base = path.map(([lon, lat]) => {
      const x = (lon - cx) * 111320 * Math.cos((cy * Math.PI) / 180) * unit,
        y = (cy - lat) * 111320 * unit;
      return [x * Math.cos(angle) - y * Math.sin(angle), 0.55 * (x * Math.sin(angle) + y * Math.cos(angle))];
    });
    const roof = base.map(([x, y]) => [x, y - height * unit * 0.835]);
    return { ...rest, index, base, roof, depth: Math.max(...base.map((p) => p[1])) };
  });
  const target = geometry[id]?.roof ?? [];
  const centroid = (k: number) => target.reduce((sum, p) => sum + p[k], 0) / Math.max(1, target.length);
  const shift = 1 - 1 / zoom;
  return (
    <div>
      <button
        onClick={() => {
          request.current++;
          set(osm);
          select(0);
          scale(1);
          rotate(26);
          source("");
          fail(false);
        }}
      >
        Yangirabot markazi
      </button>
      <details>
        <summary>{area} · O‘z GeoJSON faylingizni ochish</summary>
        <label>
          WGS84{" "}
          <input
            type="file"
            accept=".geojson,.json"
            onChange={async (e) => {
              const f = e.target.files?.[0];
              if (!f) return;
              const token = ++request.current;
              try {
                if (f.size > 2e6) throw Error();
                const data = readGeo(await f.text());
                if (request.current !== token) return;
                set(data);
                select(0);
                scale(1);
                source(f.name);
                fail(false);
              } catch {
                if (request.current === token) {
                  fail(true);
                  set([]);
                  source("");
                }
              }
            }}
          />
        </label>
        <p>
          Ko‘chalar uchun LineString, binolar uchun bir konturli Polygon. 2 MB gacha. Fayl qurilmada qoladi.
        </p>
      </details>
      {error && <p role="alert">Faylni o‘qib bo‘lmadi. Format va koordinatalarni tekshiring.</p>}
      {chosen && (
        <>
          <p>
            {file
              ? file + " · Hudud mosligini tekshiring"
              : "Yangirabot · 34 bino konturi · Balandliklar shartli · Qamrov qisman"}
          </p>
          {!file && (
            <small>
              <a href={center.license} target="_blank" rel="noreferrer">
                © OpenStreetMap contributors · ODbL
              </a>{" "}
              ·{" "}
              <a href="https://openfreemap.org/" target="_blank" rel="noreferrer">
                OpenFreeMap
              </a>{" "}
              ·{" "}
              <a href="https://openmaptiles.org/" target="_blank" rel="noreferrer">
                OpenMapTiles
              </a>{" "}
              ·{" "}
              <a
                download="yangirabot.geojson"
                href={"data:application/geo+json;charset=utf-8," + encodeURIComponent(JSON.stringify(center))}
              >
                GeoJSON ↓
              </a>
            </small>
          )}
          <div>
            <select
              aria-label="Obyekt"
              value={id}
              onChange={(e) => {
                select(+e.target.value);
                scale(items[+e.target.value].road ? 2 : 9);
              }}
            >
              {items.map((v, i) => (
                <option key={i} value={i}>
                  {v.name}
                </option>
              ))}
            </select>
          </div>
          <svg className={styles.blocks} viewBox="-260 -170 520 330" aria-label="Binolar va ko‘chalar">
            <g transform={`scale(${zoom}) translate(${-shift * centroid(0)} ${-shift * centroid(1)})`}>
              {geometry
                .sort((a, b) => Number(b.road) - Number(a.road) || a.depth - b.depth)
                .map(({ base, roof, road, index, name }) => (
                  <g
                    key={index}
                    data-aim={id === index ? "" : undefined}
                    data-aim-x=".5"
                    onClick={() => {
                      select(index);
                      scale(road ? 2.4 : 9);
                    }}
                  >
                    <title>{name}</title>
                    {road ? (
                      <polyline
                        points={base.join(" ")}
                        fill="none"
                        stroke={id === index ? "#ffd078" : "#60dfec"}
                        strokeWidth={id === index ? 2 : 1}
                      />
                    ) : (
                      <>
                        {base.slice(1).map((p, i) => (
                          <polygon
                            key={i}
                            points={[base[i], p, roof[i + 1], roof[i]].join(" ")}
                            fill={i % 2 ? "#276e93" : "#134163"}
                            stroke="#69d4f2"
                            strokeWidth=".14"
                          />
                        ))}
                        <polygon points={roof.join(" ")} fill={id === index ? "#ffd078" : "#91e0ef"} />
                      </>
                    )}
                  </g>
                ))}
            </g>
          </svg>
          <div className={styles.row}>
            <label>
              Burchak{" "}
              <input
                type="range"
                min="-180"
                max="180"
                value={turn}
                onChange={(e) => rotate(+e.target.value)}
              />
            </label>
            <label>
              Masshtab{" "}
              <input
                type="range"
                min="1"
                max="15"
                step=".2"
                value={zoom}
                onChange={(e) => scale(+e.target.value)}
              />
            </label>
          </div>
          <p>
            {chosen.name}{" "}
            {!chosen.road && " · " + chosen.height + " m" + (chosen.assumed ? " (shartli balandlik)" : "")}
          </p>
        </>
      )}
    </div>
  );
}
