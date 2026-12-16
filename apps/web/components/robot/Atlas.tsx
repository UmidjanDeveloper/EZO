import { useCallback, useEffect, useRef, useState } from "react";
import type { TwinOverview, TwinReason } from "@ezo/shared";
import villages from "../../lib/geo/xatirchi-villages.json";
import { MapModel } from "./CouncilOverlay";
import { budgetMillions, forecast, provenance, scenarios, type Row } from "./atlas-model";
import { AtlasBlocks } from "./AtlasBlocks";
import s from "./atlas.module.css";

const sample: Record<string, Row[]> = Object.fromEntries(
  ["Mustaqillik", "Dehqonobod", "Sangijuman"].map((a, i) => [
    a,
    [6.1, 6.5, 6.4, 6.9, 7.1].map((n, j) => ["2026-0" + (j + 1) + "-01", +(n + i * 0.8).toFixed(1)] as Row),
  ]),
);
const labels = { map: "Xarita", blocks: "Ko‘cha va bino", trend: "Prognoz", decision: "Ssenariy" };
export type Tab = keyof typeof labels;
const fmt = (n: number) => n.toLocaleString("fr-FR", { maximumFractionDigits: 2 });
const KINDS: Record<string, string> = {
  school: "maktab", kindergarten: "bog‘cha", hospital: "kasalxona", clinic: "poliklinika",
  gas: "gaz", power: "elektr", water: "suv", road: "yo‘l", construction: "qurilish",
};
const INDICATOR: Record<string, string> = {
  unemployment: "ishsizlik", poverty: "kambag‘allik", tax_arrears: "soliq qarzi", employment: "bandlik", population: "aholi",
};
/** Why a mahalla is flagged, from the rule that flagged it (figure, threshold, dates). */
export function reasonText(r: TwinReason) {
  if (r.code === "high") return `${INDICATOR[r.indicator] ?? r.indicator} ${fmt(r.value)} — eng yuqori chorakda (chegara ${fmt(r.threshold)}, ${r.on})`;
  if (r.code === "rising") return `${INDICATOR[r.indicator] ?? r.indicator} ${fmt(r.previous)} → ${fmt(r.value)} (${r.since} → ${r.on})`;
  return `${KINDS[r.kind] ?? r.kind}: ${r.name} — ${r.note || "muammo"} (${r.on})`;
}
function Decision({ query }: { query: string }) {
  const [budget, set] = useState(String(budgetMillions(query) ?? 5000));
  const [unit, cost] = useState("50"),
    [reserve, save] = useState("10");
  const rows = reserve.trim() ? scenarios(Number(budget), Number(unit), Number(reserve)) : [];
  return (
    <>
      <h2 data-aim="">Bandlikka investitsiya</h2>
      <div className={s.row}>
        {(
          [
            ["Budjet · mln so‘m", budget, set],
            ["1 ish o‘rni · mln", unit, cost],
            ["Zaxira · %", reserve, save],
          ] as const
        ).map(([title, value, update]) => (
          <label key={title}>
            {title}
            <input type="number" min="0" step="any" value={value} onChange={(e) => update(e.target.value)} />
          </label>
        ))}
      </div>
      <p>Xarajatlar shartli. Natija kafolatlangan ish o‘rinlari sonini bildirmaydi.</p>
      {!rows.length ? (
        <p role="alert">
          Musbat budjet va xarajat kiriting. Zaxira 0 dan 100% gacha, 100% dan kichik bo‘lsin.
        </p>
      ) : (
        rows.map((r) => (
          <div className={s.case} key={r.name}>
            <div>
              {r.name}
              <b>{fmt(r.jobs)} ta ish o‘rni</b>
            </div>
            <i style={{ width: (100 * r.jobs) / Math.max(1, rows[2].jobs) + "%" }} />
            <small>
              Har biri {fmt(r.cost)} mln · Sarf {fmt(r.spent)} mln · Qoldiq {fmt(r.balance)} mln
            </small>
          </div>
        ))
      )}
      {rows.length > 0 && (
        <p>
          Hisoblash uchun budjetdan {fmt((+budget * +reserve) / 100)} mln so‘m zaxira ayirilib, qolgan mablag‘
          bitta ish o‘rni narxiga bo‘linadi. Narx ±20% o‘zgartiriladi. Doimiy xarajatlar hisobga olinmagan.
        </p>
      )}
    </>
  );
}
function Trend({ rows }: { rows: Row[] }) {
  const f = forecast(rows);
  if (!f) return <p>30 kun yoki undan ko‘proq davr uchun kamida 4 ta turli sanadagi hisobot kerak.</p>;
  const values = [...f.data, [f.day, f.next] as Row],
    lo = Math.min(...values.map((r) => r[1])) - 0.3,
    hi = Math.max(...values.map((r) => r[1])) + 0.3;
  const start = Date.parse(values[0][0]);
  const points = values.map(([date, v]) => [
    10 + (480 * (Date.parse(date) - start)) / (Date.parse(f.day) - start),
    119 - (105 * (v - lo)) / (hi - lo),
  ]);
  return (
    <>
      <h2 data-aim="">
        {fmt(f.latest[1])}% → {fmt(f.next)}%
      </h2>
      <p>
        {f.latest[0]} dan {f.day} gacha · Ishsizlik
        {f.low !== null && f.high !== null && f.high > f.low && <> · 80% oraliq {fmt(f.low)}–{fmt(f.high)}%</>}
      </p>
      <p data-testid="atlas-forecast-check">
        <b>Ishonch: {{ low: "past", medium: "o‘rta", high: "yuqori" }[f.confidence]}.</b>{" "}
        {f.checks
          ? <>Orqaga sinov: {f.checks} ta o‘tgan hisobotda o‘rtacha xato {fmt(f.mae ?? 0)} punkt (“o‘zgarmaydi” taxminida {fmt(f.naiveMae ?? 0)}).</>
          : "Orqaga sinov uchun o‘tgan hisobotlar yetarli emas."}
        {f.checks < 3 && " Ishonch oralig‘i uchun kamida 3 ta sinov kerak."}{" "}
        Bu prognoz, rasmiy raqam emas.
      </p>
      <svg viewBox="0 0 500 130" className={s.chart} aria-label="Ishsizlik tarixi va 30 kunlik taxmin">
        <polyline points={points.slice(0, -1).join(" ")} stroke="#59e6ed" fill="none" strokeWidth="3" />
        <polyline
          points={points.slice(-2).join(" ")}
          stroke="#ffc774"
          fill="none"
          strokeWidth="3"
          strokeDasharray="6 6"
        />
        {values.map(([d, v], i) => (
          <circle
            key={d}
            cx={points[i][0]}
            cy={points[i][1]}
            r="5"
            fill={i === values.length - 1 ? "#ffc774" : "#bbffff"}
          >
            <title>
              {d} · {v}%
            </title>
          </circle>
        ))}
      </svg>
      <p>
        {f.data.length} kuzatuv bo‘yicha juft sanalar orasidagi kunlik o‘zgarishlar medianasi olindi. Sariq
        chiziq oxirgi hisobotdan keyingi 30 kunlik taxmin.{" "}
        {f.mixed && "Yo‘nalish o‘zgarib turgan, natijaga ehtiyotkorlik bilan qarang."}
      </p>
      <details>
        <summary>Hisoblash manbalari</summary>
        {f.data.map(([date, v]) => (
          <p key={date}>
            {date} · {v}%
          </p>
        ))}
      </details>
    </>
  );
}
export function Atlas({
  demo = false,
  initial = "map",
  query = "",
  area: asked,
  layer,
  focus,
  onArea,
  close,
}: {
  demo?: boolean;
  initial?: Tab;
  query?: string;
  /** The mahalla a command (or the conversation: "shu mahalla", "oldingi") asked for. */
  area?: string;
  /** Objects of one kind in that mahalla ("maktablarni ko‘rsat"). */
  layer?: string;
  /** "problems": the flagged mahallas with their reasons. */
  focus?: string;
  onArea?: (name: string) => void;
  close: () => void;
}) {
  const [tab, show] = useState<Tab>(initial);
  const [selected, setSelected] = useState(
    asked ?? villages.find((v) => query.toLowerCase().includes(v.name.toLowerCase()))?.name ?? (demo ? "Dehqonobod" : ""),
  );
  // A new spoken area (e.g. "oldingi mahallaga qayt" said twice) moves the selection.
  const [previousAsk, trackAsk] = useState(asked);
  if (previousAsk !== asked) {
    trackAsk(asked);
    if (asked) setSelected(asked);
  }
  const onAreaRef = useRef(onArea);
  useEffect(() => {
    onAreaRef.current = onArea;
  }, [onArea]);
  // A picked or toured mahalla is remembered for "shu mahalla" and "oldingi mahalla".
  const choose = useCallback((next: string | ((name: string) => string)) => {
    setSelected((name) => {
      const value = typeof next === "function" ? next(name) : next;
      if (value !== name) queueMicrotask(() => onAreaRef.current?.(value));
      return value;
    });
  }, []);
  const [twin, load] = useState<TwinOverview>();
  const [error, fail] = useState(false);
  const [tour, play] = useState(false);
  const [revision, retry] = useState(0);
  useEffect(() => {
    if (demo || tab === "decision" || twin) return;
    let alive = true;
    void import("@/lib/api")
      .then(({ api }) => api.twin())
      .then(
        (data) => {
          if (alive) load(data);
        },
        () => {
          if (alive) fail(true);
        },
      );
    return () => {
      alive = false;
    };
  }, [demo, tab, twin, revision]);
  const series = demo ? sample : (twin?.series.unemployment ?? {});
  const values = Object.entries(series).flatMap(([name, rows]) =>
    rows.length ? [{ name, percent: rows[rows.length - 1][1] }] : [],
  );
  const newest = values.map(({name})=>series[name].at(-1)![0]).sort().at(-1);
  const recent = values.filter(({name})=>series[name].at(-1)![0]===newest).sort((a,b)=>b.percent-a.percent);
  const area = selected || recent[0]?.name || villages[0].name;
  const last = series[area]?.at(-1);
  const order = values
    .sort((a, b) => b.percent - a.percent)
    .map((v) => v.name)
    .join("|");
  useEffect(() => {
    if (!tour || !order) return;
    const names = order.split("|");
    const timer = setInterval(() => choose((a) => names[(names.indexOf(a || area) + 1) % names.length]), 4500);
    return () => clearInterval(timer);
  }, [order, tour, area, choose]);
  return (
    <aside
      className={s.atlas}
      data-briefing="true"
      data-gesture={tab === "map" || tab === "blocks" ? "point" : "explain"}
      onPointerMove={(e) => e.stopPropagation()}
      onClick={(e) => e.stopPropagation()}
    >
      <svg className={s.ray} data-ray="" aria-hidden="true" fill="none" stroke="#95f5ff">
        <path />
        <g>
          <circle r="11" />
          <circle r="4" fill="white" />
        </g>
      </svg>
      <div
        className={s.panel}
        onScroll={(e) => {
          if (e.currentTarget.scrollTop > 5) play(false);
        }}
      >
        <div className={s.top}>
          <strong>HAMROH / ATLAS</strong>
          <small>{tab === "decision" ? "Shartli hisob" : demo ? "Namuna" : "Raqamli egizak"}</small>
          <button onClick={close}>Yopish ×</button>
        </div>
        <nav>
          {(Object.keys(labels) as Tab[]).map((t) => (
            <button
              key={t}
              aria-pressed={tab === t}
              onClick={() => {
                show(t);
                play(false);
              }}
            >
              {labels[t]}
            </button>
          ))}
        </nav>
        {tab === "decision" ? (
          <Decision query={query} />
        ) : (
          <>
            <div className={s.row}>
              <select
                aria-label="Mahalla"
                value={area}
                onChange={(e) => {
                  play(false);
                  choose(e.target.value);
                }}
              >
                {villages.map((v) => (
                  <option key={v.id}>{v.name}</option>
                ))}
              </select>
              {tab === "map" && values.length > 1 && (
                <button onClick={() => play(!tour)}>{tour ? "To‘xtatish" : "Sayohat ▷"}</button>
              )}
            </div>
            {!demo &&
              !twin &&
              (error ? (
                <button
                  onClick={() => {
                    fail(false);
                    retry((v) => v + 1);
                  }}
                >
                  Ma’lumot yuklanmadi · Qayta urinish
                </button>
              ) : (
                <p>Hisobotlar yuklanmoqda…</p>
              ))}
            {tab === "map" && (
              <>
                <div className={s.world}>
                  <MapModel focus={area} choose={choose} values={values} />
                </div>
                <div className={s.top}>
                  <strong>Xatirchi · 69 mahalla</strong>
                  <b>{last ? fmt(last[1]) + "%" : "Hisobot yo‘q"}</b>
                </div>
                <p>
                  {area} · Ishsizlik {last?.[0]} · {values.length} / {villages.length} mahallada hisobot bor.
                  {newest && <> Eng so‘nggi sana {newest}. Shu sanadagi {recent.length} ta hisobot ichida eng yuqori ko‘rsatkich {recent[0].name}da — {fmt(recent[0].percent)}%.</>}
                </p>
                <p data-testid="atlas-provenance">
                  <small>
                    {provenance({
                      demo,
                      sources: twin?.indicators.find((i) => i.key === "unemployment")?.sources ?? [],
                      newest,
                      reported: recent.length,
                      total: villages.length,
                      generatedAt: twin?.generated_at,
                    })}
                  </small>
                </p>
              </>
            )}
            {tab === "map" && twin && focus === "problems" && (
              <section aria-label="Muammoli mahallalar">
                {twin.problems.length ? (
                  twin.problems.slice(0, 5).map((p) => (
                    <p key={p.area}>
                      <button onClick={() => choose(p.area)}>{p.area}</button> · {p.reasons.map(reasonText).join("; ")}
                    </p>
                  ))
                ) : (
                  <p>Hisobotlar bo‘yicha muammoli mahalla aniqlanmadi yoki ma’lumot yetarli emas.</p>
                )}
              </section>
            )}
            {tab === "map" && twin && layer && (
              <section aria-label={`${area} · ${KINDS[layer] ?? layer}`}>
                {(() => {
                  const rows = twin.features.filter((f) => f.area === area && f.kind === layer);
                  return rows.length ? (
                    rows.map((f) => (
                      <p key={f.id}>
                        {f.name} · {f.status} · {f.observed_on} · {f.source}
                      </p>
                    ))
                  ) : (
                    <p>
                      {area} uchun {KINDS[layer] ?? layer} ro‘yxati Hamrohga yuklanmagan — xaritada mavjud bo‘lmagan obyekt
                      ko‘rsatilmaydi.
                    </p>
                  );
                })()}
              </section>
            )}
            {tab === "trend" && <Trend rows={series[area] ?? []} />}
            {tab === "blocks" && (
              <>
                <AtlasBlocks key={area} area={area} />
                {twin?.features
                  .filter((f) => f.area === area)
                  .map((f) => (
                    <p key={f.id}>
                      {f.name} · {f.observed_on} · {f.source}
                    </p>
                  ))}
              </>
            )}
          </>
        )}
      </div>
    </aside>
  );
}
