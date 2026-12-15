"use client";

import type { TwinFeature, TwinFeatureKind, TwinIndicatorKey, TwinOverview, TwinProblem } from "@ezo/shared";
import { Badge, Button, cn, SelectField, Spinner, TextAreaField, TextField } from "@ezo/ui";
import {
  AlertTriangle,
  Building2,
  Database,
  Download,
  Flame,
  GraduationCap,
  HeartPulse,
  Hospital,
  Layers3,
  MessageCircleQuestion,
  Milestone,
  Pause,
  Play,
  Plug,
  Baby,
  Droplets,
  Trash2,
  Upload,
  X,
} from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import villages from "@/lib/geo/xatirchi-villages.json";
import { api } from "@/lib/api";
import { useApp } from "@/lib/app-state";
import { useI18n } from "@/lib/i18n/context";
import { HistoryButton } from "../layout/shell-context";
import {
  ceiling,
  figuresTemplate,
  fill,
  fmt,
  frame,
  INDICATORS,
  KINDS,
  NO_REPORT,
  objectsTemplate,
  parseFigures,
  parseObjects,
  ramp,
  reasonText,
  shortDay,
  sparkline,
  WORSE_WHEN_HIGHER,
} from "./model";
import type { TwinSceneState } from "./twin-mesh";

type Texts = ReturnType<typeof useI18n>["m"]["twin"];

const KIND_ICON: Record<TwinFeatureKind, typeof Hospital> = {
  school: GraduationCap,
  kindergarten: Baby,
  hospital: Hospital,
  clinic: HeartPulse,
  construction: Building2,
  power: Plug,
  gas: Flame,
  water: Droplets,
  road: Milestone,
};

const STATUS_TONE = { ok: "success", problem: "danger", building: "warning" } as const;

function unitOf(t: Texts, indicator: TwinIndicatorKey) {
  return t.units[indicator] === "%" ? "%" : ` ${t.units[indicator]}`;
}

/** The scene's inputs for one indicator on one day (pure; shared by 3D and the 2D map). */
export function sceneState(
  twin: TwinOverview,
  indicator: TwinIndicatorKey,
  day: string | null,
  kinds: Set<TwinFeatureKind>,
  selected: string | null,
): TwinSceneState {
  const values = day ? frame(twin, indicator, day) : new Map<string, number>();
  const top = ceiling(twin, indicator);
  const worse = WORSE_WHEN_HIGHER.includes(indicator);
  const areas: TwinSceneState["areas"] = {};
  for (const v of villages) {
    const value = values.get(v.name);
    const share = value == null ? null : top > 0 ? value / top : 0;
    areas[v.name] = { share, color: share == null ? NO_REPORT : ramp(share, worse) };
  }
  return {
    areas,
    problems: twin.problems.map((p) => p.area),
    features: twin.features.filter((f) => kinds.has(f.kind)).map((f) => ({ area: f.area, status: f.status })),
    selected,
  };
}

/** The same map flat, for devices without WebGL, reduced motion, and server rendering. */
export function FlatMap({
  state,
  choose,
  label,
}: {
  state: TwinSceneState;
  choose: (name: string) => void;
  label: string;
}) {
  const flagged = new Set(state.problems.slice(0, 12));
  return (
    <svg viewBox="278 -12 1085 780" role="img" aria-label={label} className="h-full w-full" data-testid="twin-flat">
      {villages.map((v) => (
        <path
          key={v.id}
          d={v.d}
          fill={state.areas[v.name]?.color ?? NO_REPORT}
          stroke={state.selected === v.name ? "#ffffff" : flagged.has(v.name) ? "#f87171" : "#7dd3fc"}
          strokeWidth={state.selected === v.name ? 5 : flagged.has(v.name) ? 4 : 1.5}
          className={cn("cursor-pointer transition-[fill] duration-500", flagged.has(v.name) && "twin-pulse")}
          onClick={() => choose(v.name)}
        >
          <title>{v.name}</title>
        </path>
      ))}
    </svg>
  );
}

function SceneMap({
  state,
  choose,
  label,
  hint,
}: {
  state: TwinSceneState;
  choose: (name: string) => void;
  label: string;
  hint: string;
}) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const scene = useRef<ReturnType<typeof import("./twin-mesh").mountTwin> | null>(null);
  const latest = useRef(state);
  const [flat, setFlat] = useState(false);
  const [tip, setTip] = useState<{ name: string; x: number; y: number } | null>(null);
  const pick = useRef(choose);
  useEffect(() => {
    pick.current = choose;
  }, [choose]);
  useEffect(() => {
    latest.current = state;
    scene.current?.update(state);
  }, [state]);
  useEffect(() => {
    let cancelled = false;
    const probe = document.createElement("canvas");
    if (!probe.getContext("webgl2") && !probe.getContext("webgl")) {
      void Promise.resolve().then(() => setFlat(true));
      return;
    }
    void import("./twin-mesh")
      .then(({ mountTwin }) => {
        if (cancelled || !canvas.current) return;
        scene.current = mountTwin(canvas.current, {
          choose: (name) => pick.current(name),
          hover: (name, x, y) => {
            const box = canvas.current?.getBoundingClientRect();
            setTip(name && box ? { name, x: x - box.left, y: y - box.top } : null);
          },
        });
        scene.current.update(latest.current);
      })
      .catch(() => {
        if (!cancelled) setFlat(true);
      });
    return () => {
      cancelled = true;
      scene.current?.dispose();
      scene.current = null;
    };
  }, []);
  useEffect(() => {
    scene.current?.focus(state.selected);
  }, [state.selected]);
  if (flat) return <FlatMap state={state} choose={choose} label={label} />;
  const value = tip ? state.areas[tip.name] : null;
  return (
    <div className="relative h-full w-full">
      <canvas ref={canvas} aria-label={label} className="h-full w-full touch-none cursor-grab" data-testid="twin-3d" />
      {tip ? (
        <div
          className="pointer-events-none absolute z-10 -translate-x-1/2 -translate-y-[130%] rounded-lg border border-cyan-300/30 bg-slate-950/90 px-2.5 py-1 text-xs text-white shadow-lg"
          style={{ left: tip.x, top: tip.y }}
        >
          <span className="font-semibold">{tip.name}</span>
          {value?.share != null ? (
            <span className="ml-1.5 inline-block h-2 w-2 rounded-full align-middle" style={{ background: value.color }} />
          ) : null}
        </div>
      ) : null}
      <p className="pointer-events-none absolute bottom-2 left-3 text-[11px] text-cyan-100/60">{hint}</p>
    </div>
  );
}

export function ProblemList({
  problems,
  t,
  choose,
}: {
  problems: TwinProblem[];
  t: Texts;
  choose: (name: string) => void;
}) {
  const [all, setAll] = useState(false);
  const shown = all ? problems : problems.slice(0, 8);
  return (
    <section aria-labelledby="twin-problems" className="flex flex-col gap-2">
      <h2 id="twin-problems" className="flex items-center gap-2 text-sm font-semibold text-white">
        <AlertTriangle size={15} className="text-red-400" /> {t.problems}
        <Badge tone={problems.length ? "danger" : "success"}>{problems.length}</Badge>
      </h2>
      {problems.length === 0 ? <p className="text-sm text-slate-300">{t.problemsEmpty}</p> : null}
      <ol className="flex flex-col gap-2">
        {shown.map((p, i) => (
          <li key={p.area}>
            <button
              type="button"
              onClick={() => choose(p.area)}
              className="group w-full rounded-xl border border-red-400/20 bg-gradient-to-r from-red-500/10 to-transparent p-3 text-left transition hover:border-red-300/50"
              data-testid="twin-problem"
            >
              <span className="flex items-center gap-2 text-sm font-semibold text-white">
                <span className="grid h-5 w-5 place-items-center rounded-full bg-red-500/80 text-[11px]">{i + 1}</span>
                {p.area}
              </span>
              <ul className="mt-1.5 space-y-0.5 text-xs text-slate-300">
                {p.reasons.map((r, j) => (
                  <li key={j}>• {reasonText(r, t)}</li>
                ))}
              </ul>
            </button>
          </li>
        ))}
      </ol>
      {problems.length > shown.length ? (
        <button type="button" className="text-left text-xs text-cyan-300 hover:text-cyan-200" onClick={() => setAll(true)}>
          {fill(t.more, { n: String(problems.length - shown.length) })}
        </button>
      ) : null}
      <p className="text-[11px] leading-snug text-slate-400">{t.problemsHow}</p>
    </section>
  );
}

export function AreaPanel({
  twin,
  area,
  indicator,
  t,
  manager,
  close,
  removed,
}: {
  twin: TwinOverview;
  area: string;
  indicator: TwinIndicatorKey;
  t: Texts;
  manager: boolean;
  close: () => void;
  removed: (id: string) => void;
}) {
  const rows = twin.series[indicator]?.[area] ?? [];
  const latest = rows.at(-1);
  const unit = unitOf(t, indicator);
  const problem = twin.problems.find((p) => p.area === area);
  const objects = twin.features.filter((f) => f.area === area);
  const question = latest
    ? fill(t.ask, { area, indicator: t.indicators[indicator].toLowerCase(), value: fmt(latest[1]), unit })
    : null;
  return (
    <section aria-label={area} className="flex flex-col gap-3" data-testid="twin-area">
      <div className="flex items-start justify-between gap-2">
        <div>
          <h2 className="text-lg font-semibold text-white">{area}</h2>
          <p className="text-xs text-slate-400">{t.indicators[indicator]}</p>
        </div>
        <Button size="icon" variant="ghost" onClick={close} aria-label={t.area.close}>
          <X size={16} />
        </Button>
      </div>
      {latest ? (
        <div className="rounded-xl border border-cyan-300/20 bg-cyan-400/5 p-3">
          <p className="text-3xl font-semibold tabular-nums text-white">
            {fmt(latest[1])}
            <span className="ml-1 text-base text-slate-300">{unit.trim()}</span>
          </p>
          <p className="text-xs text-slate-400">{shortDay(latest[0])}</p>
          <p className="mt-2 text-[11px] uppercase tracking-wide text-slate-400">{t.area.history}</p>
          <svg viewBox="0 0 240 48" className="mt-1 h-12 w-full" aria-hidden>
            <polyline points={sparkline(rows, 240, 48)} fill="none" stroke="#22d3ee" strokeWidth="2.5" />
          </svg>
          <p className="mt-1 text-[11px] text-slate-400">
            {rows.map(([d, v]) => `${shortDay(d)}: ${fmt(v)}`).join(" · ")}
          </p>
        </div>
      ) : (
        <p className="text-sm text-slate-300">{t.area.noHistory}</p>
      )}
      {problem ? (
        <ul className="space-y-1 rounded-xl border border-red-400/30 bg-red-500/10 p-3 text-xs text-red-100">
          {problem.reasons.map((r, j) => (
            <li key={j}>• {reasonText(r, t)}</li>
          ))}
        </ul>
      ) : null}
      <div>
        <p className="mb-1.5 text-[11px] uppercase tracking-wide text-slate-400">{t.area.objects}</p>
        {objects.length === 0 ? <p className="text-sm text-slate-400">{t.area.noObjects}</p> : null}
        <ul className="flex flex-col gap-1.5">
          {objects.map((f: TwinFeature) => {
            const Icon = KIND_ICON[f.kind];
            return (
              <li key={f.id} className="flex items-start gap-2 rounded-lg bg-white/5 px-2.5 py-2 text-sm text-white">
                <Icon size={15} className="mt-0.5 shrink-0 text-cyan-300" />
                <span className="min-w-0 flex-1">
                  {f.name}
                  <span className="block text-[11px] text-slate-400">
                    {t.kinds[f.kind]} · {f.source} · {shortDay(f.observed_on)}
                    {f.note ? ` · ${f.note}` : ""}
                  </span>
                </span>
                <Badge tone={STATUS_TONE[f.status]}>{t.statuses[f.status]}</Badge>
                {manager ? (
                  <button
                    type="button"
                    aria-label={t.area.remove}
                    className="text-slate-400 hover:text-red-300"
                    onClick={() => removed(f.id)}
                  >
                    <Trash2 size={14} />
                  </button>
                ) : null}
              </li>
            );
          })}
        </ul>
      </div>
      {question ? (
        <Link
          href={`/?ask=${encodeURIComponent(question)}`}
          className="inline-flex items-center justify-center gap-2 rounded-xl bg-cyan-500/90 px-3 py-2 text-sm font-medium text-slate-950 hover:bg-cyan-400"
          data-testid="twin-ask"
        >
          <MessageCircleQuestion size={16} /> {t.area.why}
        </Link>
      ) : null}
    </section>
  );
}

function download(name: string, text: string) {
  const url = URL.createObjectURL(new Blob([text], { type: "text/csv;charset=utf-8" }));
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  URL.revokeObjectURL(url);
}

function ImportPanel({ t, done, close }: { t: Texts; done: (n: number) => void; close: () => void }) {
  const today = new Date().toLocaleDateString("en-CA");
  const [tab, setTab] = useState<"figures" | "objects">("figures");
  const [indicator, setIndicator] = useState<TwinIndicatorKey>("unemployment");
  const [day, setDay] = useState(today);
  const [source, setSource] = useState("");
  const [text, setText] = useState("");
  const [confirmed, setConfirmed] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const percent = t.units[indicator] === "%";
  const figures = useMemo(() => parseFigures(text, percent), [text, percent]);
  const objects = useMemo(() => parseObjects(text), [text]);
  const parsed = tab === "figures" ? figures : objects;
  const ready = parsed.rows.length > 0 && source.trim().length >= 2 && day && day <= today && confirmed;
  async function save() {
    setBusy(true);
    setError(null);
    try {
      const result =
        tab === "figures"
          ? await api.twinImportObservations({ indicator, source, observed_on: day, rows: figures.rows, confirmed })
          : await api.twinImportFeatures({ source, observed_on: day, rows: objects.rows, confirmed });
      setText("");
      setConfirmed(false);
      done(result.rows);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <section className="flex flex-col gap-3 rounded-2xl border border-cyan-300/20 bg-slate-950/80 p-4" data-testid="twin-import">
      <div className="flex items-center justify-between">
        <div className="flex gap-1 rounded-full border border-white/10 p-0.5" role="tablist">
          {(["figures", "objects"] as const).map((key) => (
            <button
              key={key}
              type="button"
              role="tab"
              aria-selected={tab === key}
              onClick={() => setTab(key)}
              className={cn(
                "rounded-full px-3 py-1 text-xs",
                tab === key ? "bg-cyan-500 text-slate-950" : "text-slate-300 hover:text-white",
              )}
            >
              {t.import[key]}
            </button>
          ))}
        </div>
        <Button size="icon" variant="ghost" onClick={close} aria-label={t.import.close}>
          <X size={16} />
        </Button>
      </div>
      {tab === "figures" ? (
        <SelectField label={t.import.indicator} value={indicator} onChange={(e) => setIndicator(e.target.value as TwinIndicatorKey)}>
          {INDICATORS.map((key) => (
            <option key={key} value={key}>
              {t.indicators[key]} ({t.units[key]})
            </option>
          ))}
        </SelectField>
      ) : (
        <p className="text-xs text-slate-400">{t.import.objectsHelp}</p>
      )}
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <TextField label={t.import.date} type="date" max={today} value={day} onChange={(e) => setDay(e.target.value)} />
        <TextField label={t.import.source} value={source} maxLength={120} onChange={(e) => setSource(e.target.value)} />
      </div>
      <TextAreaField
        label={tab === "figures" ? t.import.figuresPaste : t.import.objectsPaste}
        value={text}
        rows={6}
        onChange={(e) => setText(e.target.value)}
        className="font-mono text-xs"
        hint={
          <>
            {fill(t.import.recognised, { n: String(parsed.rows.length) })}
            {parsed.bad.length ? ` · ${fill(t.import.badLines, { lines: parsed.bad.slice(0, 12).join(", ") })}` : ""}
          </>
        }
      />
      <div className="flex flex-wrap items-center justify-between gap-2">
        <button
          type="button"
          className="inline-flex items-center gap-1.5 text-xs text-cyan-300 hover:text-cyan-200"
          onClick={() =>
            download(tab === "figures" ? "xatirchi-mahallalar.csv" : "xatirchi-obyektlar.csv", tab === "figures" ? figuresTemplate : objectsTemplate)
          }
        >
          <Download size={13} /> {t.import.template}
        </button>
        <label className="flex items-center gap-2 text-xs text-slate-200">
          <input type="checkbox" checked={confirmed} onChange={(e) => setConfirmed(e.target.checked)} />
          {t.import.confirm}
        </label>
      </div>
      {error ? <p className="text-sm text-red-300">{error}</p> : null}
      <Button variant="primary" disabled={!ready || busy} onClick={() => void save()} icon={busy ? <Spinner /> : <Upload size={15} />}>
        {t.import.save}
      </Button>
    </section>
  );
}

/** Xatirchi raqamli egizagi: the district in 3D, history, problem areas and imports. */
export function TwinPage() {
  const { m } = useI18n();
  const t = m.twin;
  const { role } = useApp();
  const manager = role !== "hokim";
  const [twin, setTwin] = useState<TwinOverview | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [indicator, setIndicator] = useState<TwinIndicatorKey>("unemployment");
  const [step, setStep] = useState<number | null>(null);
  const [playing, setPlaying] = useState(false);
  const [selected, setSelected] = useState<string | null>(null);
  const [kinds, setKinds] = useState<Set<TwinFeatureKind>>(() => new Set(KINDS));
  const [importing, setImporting] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);

  const reload = useCallback(async () => {
    try {
      const data = await api.twin();
      setTwin(data);
      setError(null);
      return data;
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
      return null;
    }
  }, []);

  useEffect(() => {
    void Promise.resolve()
      .then(reload)
      .then((data) => {
        if (!data) return;
        // Open on the indicator that has data (unemployment first).
        const first = data.indicators.find((i) => i.latest);
        if (first) setIndicator(first.key);
        if (!data.indicators.some((i) => i.latest) && manager) setImporting(true);
      });
  }, [reload, manager]);

  const info = twin?.indicators.find((i) => i.key === indicator) ?? null;
  const dates = useMemo(() => info?.dates ?? [], [info]);
  const index = step == null ? dates.length - 1 : Math.min(step, dates.length - 1);
  const day = index >= 0 ? dates[index] : null;

  useEffect(() => {
    if (!playing) return;
    const timer = window.setInterval(() => {
      setStep((s) => {
        const next = (s == null ? dates.length - 1 : s) + 1;
        if (next >= dates.length) {
          setPlaying(false);
          return dates.length - 1;
        }
        return next;
      });
    }, 1100);
    return () => window.clearInterval(timer);
  }, [playing, dates.length]);

  const state = useMemo(
    () => (twin ? sceneState(twin, indicator, day, kinds, selected) : null),
    [twin, indicator, day, kinds, selected],
  );
  const choose = useCallback((name: string) => setSelected((s) => (s === name ? null : name)), []);
  const counts = useMemo(() => {
    const c = new Map<TwinFeatureKind, number>();
    for (const f of twin?.features ?? []) c.set(f.kind, (c.get(f.kind) ?? 0) + 1);
    return c;
  }, [twin]);
  const worse = WORSE_WHEN_HIGHER.includes(indicator);
  const unit = unitOf(t, indicator);
  const empty = twin != null && !twin.indicators.some((i) => i.latest) && twin.features.length === 0;

  return (
    <div className="twin-root relative h-full overflow-y-auto bg-[radial-gradient(ellipse_at_top,#0c2a3a_0%,#020617_60%)] text-slate-100">
      <style>{`@keyframes twinPulse{0%,100%{opacity:1}50%{opacity:.55}}.twin-pulse{animation:twinPulse 1.6s ease-in-out infinite}@media (prefers-reduced-motion: reduce){.twin-pulse{animation:none}}`}</style>
      <header className="flex flex-col gap-3 px-4 pt-4 sm:flex-row sm:items-center sm:px-6">
        <div className="flex min-w-0 flex-1 items-start gap-2">
          <HistoryButton className="-ml-1.5 mt-0.5" />
          <div className="min-w-0">
            <h1 className="flex items-center gap-2 text-xl font-semibold tracking-tight text-white sm:text-2xl">
              <Layers3 size={22} className="shrink-0 text-cyan-300" /> {t.title}
            </h1>
            <p className="mt-0.5 hidden max-w-3xl text-sm text-slate-300 sm:block">{t.subtitle}</p>
          </div>
        </div>
        {manager ? (
          <Button variant="primary" size="sm" icon={<Database size={15} />} onClick={() => setImporting((v) => !v)} data-testid="twin-import-open">
            {t.import.open}
          </Button>
        ) : null}
      </header>

      {error ? <p className="mx-4 mt-3 rounded-lg bg-red-500/15 px-3 py-2 text-sm text-red-200 sm:mx-6">{error}</p> : null}
      {notice ? (
        <p role="status" data-testid="twin-notice" className="mx-4 mt-3 rounded-lg bg-emerald-500/15 px-3 py-2 text-sm text-emerald-200 sm:mx-6">
          {notice}
        </p>
      ) : null}

      {twin == null && !error ? (
        <div className="grid h-64 place-items-center">
          <Spinner />
        </div>
      ) : null}

      {twin && state ? (
        <>
          <div className="mt-4 grid grid-cols-2 gap-2 px-4 sm:grid-cols-4 sm:px-6" data-testid="twin-kpis">
            {[
              { label: t.latest, value: info?.latest ? shortDay(info.latest) : t.noData },
              { label: t.average, value: info?.average != null ? `${fmt(info.average)}${unit}` : "—" },
              { label: t.highest, value: info?.max ? `${info.max.area} · ${fmt(info.max.value)}${unit}` : "—" },
              { label: t.problemsCount, value: String(twin.problems.length), alarm: twin.problems.length > 0 },
            ].map((k) => (
              <div key={k.label} className="rounded-xl border border-white/10 bg-white/5 px-3 py-2 backdrop-blur">
                <p className="text-[11px] uppercase tracking-wide text-slate-400">{k.label}</p>
                <p className={cn("truncate text-base font-semibold tabular-nums", k.alarm ? "text-red-300" : "text-white")}>{k.value}</p>
              </div>
            ))}
          </div>

          <div className="mt-3 flex flex-wrap items-center gap-1.5 px-4 sm:px-6" role="tablist" aria-label={t.layers}>
            {INDICATORS.map((key) => {
              const item = twin.indicators.find((i) => i.key === key);
              return (
                <button
                  key={key}
                  type="button"
                  role="tab"
                  aria-selected={indicator === key}
                  onClick={() => {
                    setIndicator(key);
                    setStep(null);
                    setPlaying(false);
                  }}
                  className={cn(
                    "rounded-full border px-3 py-1 text-xs transition",
                    indicator === key
                      ? "border-cyan-300 bg-cyan-400/20 text-white"
                      : "border-white/10 text-slate-300 hover:border-white/30",
                    !item?.latest && "opacity-60",
                  )}
                >
                  {t.indicators[key]}
                  <span className="ml-1 text-[10px] text-slate-400">
                    {item?.latest ? fill(t.reported, { n: String(item.reported) }) : t.noData}
                  </span>
                </button>
              );
            })}
          </div>

          <div className="mt-3 grid gap-4 px-4 pb-6 sm:px-6 lg:grid-cols-[minmax(0,1fr)_22rem]">
            <div className="flex min-w-0 flex-col gap-2">
              <div className="relative h-[58vh] min-h-[340px] overflow-hidden rounded-2xl border border-cyan-300/15 bg-slate-950/40 shadow-[0_0_60px_-20px_rgba(34,211,238,0.35)]">
                <SceneMap state={state} choose={choose} label={t.title} hint={t.hint} />
                <div className="pointer-events-none absolute right-3 top-3 flex flex-col items-end gap-1 text-[10px] text-slate-300">
                  <div
                    className="h-2 w-32 rounded-full"
                    style={{ background: `linear-gradient(90deg, ${ramp(0, worse)}, ${ramp(0.5, worse)}, ${ramp(1, worse)})` }}
                  />
                  <div className="flex w-32 justify-between">
                    <span>{t.legend.low}</span>
                    <span>{t.legend.high}</span>
                  </div>
                  <span className="flex items-center gap-1">
                    <span className="inline-block h-2 w-2 rounded-sm" style={{ background: NO_REPORT }} /> {t.legend.none}
                  </span>
                </div>
                {empty ? (
                  <div className="absolute inset-x-4 bottom-10 rounded-xl border border-cyan-300/30 bg-slate-950/85 p-4 text-sm backdrop-blur" data-testid="twin-empty">
                    <p className="font-semibold text-white">{t.empty.title}</p>
                    <p className="mt-1 text-slate-300">{t.empty.text}</p>
                    {!manager ? <p className="mt-1 text-slate-400">{t.import.adminOnly}</p> : null}
                  </div>
                ) : null}
              </div>

              {dates.length > 0 ? (
                <div className="flex items-center gap-3 rounded-xl border border-white/10 bg-white/5 px-3 py-2" aria-label={t.timeline}>
                  <Button
                    size="icon"
                    variant="ghost"
                    aria-label={playing ? t.pause : t.play}
                    disabled={dates.length < 2}
                    onClick={() => {
                      if (!playing && index >= dates.length - 1) setStep(0);
                      setPlaying((p) => !p);
                    }}
                    data-testid="twin-play"
                  >
                    {playing ? <Pause size={16} /> : <Play size={16} />}
                  </Button>
                  <input
                    type="range"
                    min={0}
                    max={Math.max(0, dates.length - 1)}
                    value={Math.max(0, index)}
                    onChange={(e) => {
                      setPlaying(false);
                      setStep(Number(e.target.value));
                    }}
                    className="flex-1 accent-cyan-400"
                    aria-label={t.timeline}
                    aria-valuetext={day ?? ""}
                  />
                  <span className="w-24 text-right text-sm tabular-nums text-white" data-testid="twin-day">
                    {day ? shortDay(day) : ""}
                  </span>
                </div>
              ) : null}

              <div className="flex flex-wrap items-center gap-1.5" aria-label={t.objects}>
                <span className="mr-1 text-[11px] uppercase tracking-wide text-slate-400">{t.objects}</span>
                {KINDS.map((kind) => {
                  const Icon = KIND_ICON[kind];
                  const on = kinds.has(kind);
                  return (
                    <button
                      key={kind}
                      type="button"
                      aria-pressed={on}
                      onClick={() =>
                        setKinds((prev) => {
                          const next = new Set(prev);
                          if (next.has(kind)) next.delete(kind);
                          else next.add(kind);
                          return next;
                        })
                      }
                      className={cn(
                        "inline-flex items-center gap-1 rounded-full border px-2.5 py-1 text-xs transition",
                        on ? "border-cyan-300/50 bg-cyan-400/10 text-white" : "border-white/10 text-slate-400",
                      )}
                    >
                      <Icon size={13} /> {t.kinds[kind]}
                      <span className="text-[10px] text-slate-400">{counts.get(kind) ?? 0}</span>
                    </button>
                  );
                })}
              </div>
              <p className="text-[11px] text-slate-400">
                {info?.sources.length ? `${t.sources}: ${info.sources.join(", ")} · ` : ""}
                {t.honesty}
              </p>
            </div>

            <aside className="flex flex-col gap-4">
              {importing && manager ? (
                <ImportPanel
                  t={t}
                  close={() => setImporting(false)}
                  done={(n) => {
                    setNotice(fill(t.import.saved, { n: String(n) }));
                    setStep(null);
                    void reload();
                  }}
                />
              ) : null}
              {selected ? (
                <AreaPanel
                  twin={twin}
                  area={selected}
                  indicator={indicator}
                  t={t}
                  manager={manager}
                  close={() => setSelected(null)}
                  removed={(id) => {
                    void api.twinDeleteFeature(id).then(reload, (e: unknown) => setError(e instanceof Error ? e.message : String(e)));
                  }}
                />
              ) : null}
              <ProblemList problems={twin.problems} t={t} choose={choose} />
            </aside>
          </div>
        </>
      ) : null}
    </div>
  );
}
