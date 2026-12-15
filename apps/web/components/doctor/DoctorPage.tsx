"use client";

import {
  ApiError,
  type DoctorAgentScore,
  type DoctorChange,
  type DoctorErrorGroup,
  type DoctorKnowledgeHealth,
  type DoctorOverview,
  type DoctorSelfTest,
  type DoctorSuggestion,
  type DoctorTurnHealth,
} from "@ezo/shared";
import { Badge, Button, Card, cn, Spinner } from "@ezo/ui";
import {
  Activity,
  AlertTriangle,
  BookOpenCheck,
  CheckCircle2,
  FlaskConical,
  Gauge,
  History,
  PauseCircle,
  RefreshCw,
  RotateCcw,
  Route,
  ShieldCheck,
  Sparkles,
  Stethoscope,
  XCircle,
} from "lucide-react";
import { type ReactNode, useCallback, useEffect, useState } from "react";
import { useStepUp } from "@/components/security/StepUp";
import { api } from "@/lib/api";
import { useI18n } from "@/lib/i18n/context";
import { HistoryButton } from "../layout/shell-context";

type Texts = ReturnType<typeof useI18n>["m"]["doctor"];
type Format = ReturnType<typeof useI18n>["f"];
type Tone = "success" | "warning" | "danger" | "neutral" | "accent";

export const PERIODS = [1, 7, 30] as const;

/**
 * One number for the whole assistant: answered turns 50%, the self-test 20%,
 * readable documents 15%, healthy judged agents 15%. Pure arithmetic over the
 * diagnosis the API already returned — it calls nothing.
 */
export function healthIndex(overview: DoctorOverview): { score: number | null; level: "good" | "watch" | "bad" } {
  if (overview.turns.turns === 0 && !overview.self_test) return { score: null, level: "watch" };
  const answered = 1 - overview.turns.failure_rate;
  const selfTest = overview.self_test ? (overview.self_test.passed ? 1 : 0) : 0.5;
  const readable = overview.knowledge.readable_share;
  const judged = overview.agents.filter((agent) => agent.judged);
  const agents = judged.length ? judged.filter((agent) => agent.status === "ok").length / judged.length : 1;
  const score = Math.round(100 * (0.5 * answered + 0.2 * selfTest + 0.15 * readable + 0.15 * agents));
  return { score, level: score >= 90 ? "good" : score >= 70 ? "watch" : "bad" };
}

export function seconds(ms: number): string {
  return (ms / 1000).toFixed(ms >= 10_000 ? 0 : 1);
}

export function percent(share: number): number {
  return Math.round(share * 1000) / 10;
}

/** The suggestion that would treat this error group, if Hamroh has one. */
export function suggestionFor(group: DoctorErrorGroup, suggestions: DoctorSuggestion[]): DoctorSuggestion | undefined {
  return suggestions.find((s) => s.evidence?.group === group.signature);
}

const levelTone: Record<"good" | "watch" | "bad", Tone> = { good: "success", watch: "warning", bad: "danger" };
const agentTone: Record<string, Tone> = { ok: "success", slow: "warning", failing: "danger" };
const statusTone: Record<string, Tone> = { proposed: "accent", applied: "success", rolled_back: "warning", rejected: "neutral" };
const verdictTone: Record<string, Tone> = { worse: "danger", holding: "success", watching: "accent" };

export function DoctorPage() {
  const { m, f, language } = useI18n();
  const t = m.doctor;
  const stepUp = useStepUp();
  const [days, setDays] = useState<number>(7);
  const [overview, setOverview] = useState<DoctorOverview | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState<string | null>(null);
  const [notice, setNotice] = useState<{ tone: Tone; text: string } | null>(null);

  const load = useCallback(async () => {
    try {
      const next = await api.doctor(days);
      setOverview(next);
      setProblem(null);
    } catch (error) {
      setProblem(error instanceof ApiError && error.status === 403 ? t.forbidden : t.failed);
    } finally {
      setLoading(false);
    }
  }, [days, t.failed, t.forbidden]);

  useEffect(() => {
    void Promise.resolve().then(load);
  }, [load]);

  function refresh() {
    setLoading(true);
    void load();
  }

  const when = useCallback(
    (iso: string) =>
      new Date(iso).toLocaleString(language === "en" ? "en-GB" : language === "ru" ? "ru-RU" : "uz-UZ", {
        day: "2-digit",
        month: "2-digit",
        hour: "2-digit",
        minute: "2-digit",
      }),
    [language],
  );

  async function act<T>(key: string, run: () => Promise<T>, done: string | ((result: T) => { tone: Tone; text: string })) {
    setBusy(key);
    setNotice(null);
    stepUp.clearNotice();
    try {
      const result = await stepUp.guard(run);
      if (result !== undefined) setNotice(typeof done === "string" ? { tone: "success", text: done } : done(result));
      await load();
    } catch (error) {
      const blocked = error instanceof ApiError && error.code === "self_test_failed";
      setNotice({ tone: "danger", text: blocked ? t.changes.blocked : error instanceof Error ? error.message : t.failed });
      if (blocked) await load();
    } finally {
      setBusy(null);
    }
  }

  const propose = (suggestion: DoctorSuggestion) =>
    act(
      `propose:${suggestion.kind}:${suggestion.target}`,
      () => api.doctorPropose({ ...suggestion, from_diagnosis: true }),
      t.changes.proposed,
    );

  return (
    <div className="h-full overflow-y-auto" data-testid="doctor-page">
      <div className="mx-auto flex w-full max-w-6xl flex-col gap-6 px-4 py-8 sm:px-6">
        <header className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <div className="flex items-center gap-2">
              <HistoryButton className="-ml-1.5" />
              <Stethoscope className="text-accent" size={22} aria-hidden />
              <h1 className="text-2xl font-semibold tracking-tight">{t.title}</h1>
            </div>
            <p className="mt-1 max-w-3xl text-sm text-ink-muted">{t.subtitle}</p>
          </div>
          <div className="flex items-center gap-2">
            <div role="group" aria-label={t.period} className="flex rounded-full border border-line bg-surface-2 p-0.5">
              {PERIODS.map((n) => (
                <button
                  key={n}
                  type="button"
                  aria-pressed={days === n}
                  onClick={() => {
                    if (n === days) return;
                    setLoading(true);
                    setDays(n);
                  }}
                  className={cn(
                    "rounded-full px-3 py-1 text-xs font-medium transition-colors",
                    days === n ? "bg-accent text-white shadow-sm" : "text-ink-muted hover:text-ink",
                  )}
                >
                  {f(t.days, { n })}
                </button>
              ))}
            </div>
            <Button variant="secondary" onClick={refresh} disabled={loading} aria-busy={loading}>
              <RefreshCw size={14} className={cn(loading && "animate-spin")} aria-hidden />
              {t.refresh}
            </Button>
          </div>
        </header>

        <div aria-live="polite">
          {notice ? (
            <p
              role="status"
              data-testid="doctor-notice"
              className={cn(
                "rounded-xl border px-4 py-2 text-sm",
                notice.tone === "success" ? "border-success/30 bg-success/10 text-success" : "border-danger/30 bg-danger/10 text-danger",
              )}
            >
              {notice.text}
            </p>
          ) : null}
          {stepUp.notice ? <p className="rounded-xl border border-warning/30 bg-warning/10 px-4 py-2 text-sm text-warning">{stepUp.notice}</p> : null}
        </div>

        {problem ? (
          <Card className="flex items-center gap-3 p-5 text-sm text-danger" role="alert">
            <AlertTriangle size={18} aria-hidden /> {problem}
          </Card>
        ) : !overview ? (
          <div className="flex items-center gap-2 p-8 text-sm text-ink-muted">
            <Spinner /> {t.loading}
          </div>
        ) : (
          <>
            <Hero overview={overview} t={t} f={f} />
            <div className="grid gap-6 lg:grid-cols-5">
              <div className="flex flex-col gap-6 lg:col-span-3">
                <Errors overview={overview} t={t} f={f} when={when} busy={busy} propose={propose} />
                <Agents agents={overview.agents} t={t} f={f} />
              </div>
              <div className="flex flex-col gap-6 lg:col-span-2">
                <SelfTest
                  run={overview.self_test}
                  t={t}
                  f={f}
                  when={when}
                  busy={busy === "self-test"}
                  start={() =>
                    act("self-test", () => api.doctorSelfTest(), (run) =>
                      run.passed
                        ? { tone: "success", text: `${t.selfTest.title}: ${t.selfTest.passed}` }
                        : { tone: "danger", text: `${t.selfTest.title}: ${t.selfTest.failed}` },
                    )
                  }
                />
                <Knowledge health={overview.knowledge} t={t} f={f} />
              </div>
            </div>
            <Changes
              overview={overview}
              t={t}
              f={f}
              when={when}
              busy={busy}
              propose={propose}
              apply={(id) => act(`apply:${id}`, () => api.doctorApply(id), t.changes.applied)}
              rollback={(id) => act(`rollback:${id}`, () => api.doctorRollback(id), t.changes.rolledBack)}
              reject={(id) => act(`reject:${id}`, () => api.doctorReject(id), t.changes.rejected)}
            />
          </>
        )}
      </div>
      {stepUp.dialog}
    </div>
  );
}

export function Hero({ overview, t, f }: { overview: DoctorOverview; t: Texts; f: Format }) {
  const { score, level } = healthIndex(overview);
  const radius = 52;
  const circumference = 2 * Math.PI * radius;
  const filled = score === null ? 0 : (score / 100) * circumference;
  const stroke = { good: "var(--color-success)", watch: "var(--color-warning)", bad: "var(--color-danger)" }[level];
  return (
    <Card className="relative overflow-hidden p-6" data-testid="doctor-health">
      <div
        aria-hidden
        className="pointer-events-none absolute -right-24 -top-24 h-72 w-72 rounded-full opacity-20 blur-3xl"
        style={{ background: stroke }}
      />
      <div className="relative flex flex-col gap-6 md:flex-row md:items-center">
        <div className="flex items-center gap-5">
          <svg viewBox="0 0 120 120" className="h-32 w-32 shrink-0 -rotate-90" role="img" aria-label={`${t.health.title}: ${score ?? "—"}`}>
            <circle cx="60" cy="60" r={radius} fill="none" stroke="currentColor" strokeWidth="10" className="text-line" />
            <circle
              cx="60"
              cy="60"
              r={radius}
              fill="none"
              stroke={stroke}
              strokeWidth="10"
              strokeLinecap="round"
              strokeDasharray={`${filled} ${circumference}`}
              className="transition-[stroke-dasharray] duration-1000 ease-out"
            />
            <text x="60" y="60" transform="rotate(90 60 60)" textAnchor="middle" dominantBaseline="central" className="fill-current text-[28px] font-semibold">
              {score ?? "—"}
            </text>
          </svg>
          <div>
            <p className="text-xs uppercase tracking-wider text-ink-faint">{t.health.title}</p>
            <Badge tone={score === null ? "neutral" : levelTone[level]} className="mt-1 text-sm" data-testid="doctor-level">
              {score === null ? t.health.noData : t.health[level]}
            </Badge>
            <p className="mt-2 max-w-xs text-xs text-ink-muted">{t.health.explain}</p>
          </div>
        </div>
        <div className="grid flex-1 grid-cols-2 gap-3 sm:grid-cols-4">
          <Vital icon={<Activity size={16} />} label={t.vitals.turns} value={String(overview.turns.turns)} />
          <Vital
            icon={<XCircle size={16} />}
            label={t.vitals.failed}
            value={`${percent(overview.turns.failure_rate)}%`}
            tone={overview.turns.failure_rate > 0.05 ? "danger" : "success"}
          />
          <Vital icon={<Gauge size={16} />} label={t.vitals.p50} value={f(t.vitals.seconds, { n: seconds(overview.turns.p50_ms) })} />
          <Vital
            icon={<Gauge size={16} />}
            label={t.vitals.p95}
            value={f(t.vitals.seconds, { n: seconds(overview.turns.p95_ms) })}
            tone={overview.turns.p95_ms > 20_000 ? "warning" : undefined}
          />
        </div>
      </div>
    </Card>
  );
}

function Vital({ icon, label, value, tone }: { icon: ReactNode; label: string; value: string; tone?: Tone }) {
  return (
    <div className="rounded-2xl border border-line bg-surface-2/60 p-3">
      <p className="flex items-center gap-1.5 text-xs text-ink-muted">
        <span aria-hidden>{icon}</span>
        {label}
      </p>
      <p
        className={cn(
          "mt-1 text-xl font-semibold tabular-nums",
          tone === "danger" && "text-danger",
          tone === "warning" && "text-warning",
          tone === "success" && "text-success",
        )}
      >
        {value}
      </p>
    </div>
  );
}

function Section({ icon, title, children, aside, testId }: { icon: ReactNode; title: string; children: ReactNode; aside?: ReactNode; testId?: string }) {
  return (
    <Card className="flex flex-col gap-4 p-5" data-testid={testId}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="flex items-center gap-2 font-semibold">
          <span className="text-accent" aria-hidden>
            {icon}
          </span>
          {title}
        </h2>
        {aside}
      </div>
      {children}
    </Card>
  );
}

export function Errors({
  overview,
  t,
  f,
  when,
  busy,
  propose,
}: {
  overview: DoctorOverview;
  t: Texts;
  f: Format;
  when: (iso: string) => string;
  busy: string | null;
  propose: (s: DoctorSuggestion) => void;
}) {
  return (
    <Section icon={<AlertTriangle size={18} />} title={t.errors.title} testId="doctor-errors">
      {overview.errors.length === 0 ? (
        <p className="flex items-center gap-2 text-sm text-success">
          <CheckCircle2 size={16} aria-hidden /> {t.errors.empty}
        </p>
      ) : (
        <ul className="flex flex-col gap-3">
          {overview.errors.map((group) => {
            const texts = t.kinds[group.kind] ?? { cause: group.cause, fix: group.fix };
            const suggestion = suggestionFor(group, overview.suggestions);
            const key = suggestion ? `propose:${suggestion.kind}:${suggestion.target}` : "";
            return (
              <li key={group.signature} className="rounded-2xl border border-line bg-surface-2/40 p-4" data-testid="doctor-error">
                <div className="flex flex-wrap items-center gap-2">
                  <Badge tone={group.recovered === group.count ? "warning" : "danger"}>{group.kind}</Badge>
                  <span className="font-mono text-xs text-ink-muted">{group.source}</span>
                  <span className="ml-auto text-sm font-semibold tabular-nums">{f(t.errors.count, { n: group.count })}</span>
                </div>
                {group.recovered > 0 ? <p className="mt-1 text-xs text-ink-muted">{f(t.errors.recovered, { n: group.recovered })}</p> : null}
                <p className="mt-2 line-clamp-2 break-all font-mono text-xs text-ink-faint">{group.signature}</p>
                <dl className="mt-3 grid gap-2 text-sm sm:grid-cols-2">
                  <div>
                    <dt className="text-xs font-medium uppercase tracking-wide text-ink-faint">{t.errors.cause}</dt>
                    <dd>{texts.cause}</dd>
                  </div>
                  <div>
                    <dt className="text-xs font-medium uppercase tracking-wide text-ink-faint">{t.errors.fix}</dt>
                    <dd>{texts.fix}</dd>
                  </div>
                </dl>
                <div className="mt-3 flex flex-wrap items-center gap-3 text-xs text-ink-muted">
                  {group.last_seen ? <span>{f(t.errors.last, { when: when(group.last_seen) })}</span> : null}
                  {group.sample_runs.length ? <span>{f(t.errors.samples, { n: group.sample_runs.length })}</span> : null}
                  {suggestion ? (
                    <Button
                      variant="primary"
                      className="ml-auto"
                      onClick={() => propose(suggestion)}
                      disabled={busy !== null}
                      aria-busy={busy === key}
                    >
                      <Sparkles size={14} aria-hidden /> {t.errors.propose}
                    </Button>
                  ) : group.remedy === null ? (
                    <span className="ml-auto italic">{t.errors.codeFix}</span>
                  ) : null}
                </div>
              </li>
            );
          })}
        </ul>
      )}
    </Section>
  );
}

export function Agents({ agents, t, f }: { agents: DoctorAgentScore[]; t: Texts; f: Format }) {
  const sorted = [...agents].sort((a, b) => a.score - b.score || b.runs - a.runs);
  return (
    <Section icon={<Gauge size={18} />} title={t.agents.title} testId="doctor-agents">
      {sorted.length === 0 ? (
        <p className="text-sm text-ink-muted">{t.agents.empty}</p>
      ) : (
        <ul className="flex flex-col gap-3">
          {sorted.map((agent) => (
            <li key={agent.agent} className="flex flex-col gap-1.5" data-testid="doctor-agent">
              <div className="flex flex-wrap items-center gap-2 text-sm">
                <span className="font-medium">{agent.agent}</span>
                <Badge tone={agent.judged ? agentTone[agent.status] : "neutral"}>
                  {agent.judged ? t.agents.status[agent.status] : t.agents.unjudged}
                </Badge>
                <span className="ml-auto text-xs text-ink-muted">{f(t.agents.runs, { n: agent.runs })}</span>
                <span className="w-10 text-right font-semibold tabular-nums" aria-label={t.agents.score}>
                  {agent.score}
                </span>
              </div>
              <div className="h-2 overflow-hidden rounded-full bg-surface-2" aria-hidden>
                <div
                  className={cn(
                    "h-full rounded-full transition-[width] duration-700",
                    agent.score >= 85 ? "bg-success" : agent.score >= 65 ? "bg-warning" : "bg-danger",
                  )}
                  style={{ width: `${agent.score}%` }}
                />
              </div>
              <p className="text-xs text-ink-muted">
                {f(t.agents.success, { n: percent(agent.success_rate) })} · {f(t.agents.fallback, { n: percent(agent.fallback_rate) })} ·{" "}
                {f(t.agents.latency, { p50: seconds(agent.p50_ms), p95: seconds(agent.p95_ms) })}
                {/* The p95 reason repeats the latency already shown; keep only the error share. */}
                {agent.reasons.filter((reason) => !reason.startsWith("p95")).map((reason) => ` · ${reason}`)}
              </p>
            </li>
          ))}
        </ul>
      )}
    </Section>
  );
}

export function SelfTest({
  run,
  t,
  f,
  when,
  busy,
  start,
}: {
  run: DoctorSelfTest | null;
  t: Texts;
  f: Format;
  when: (iso: string) => string;
  busy: boolean;
  start: () => void;
}) {
  return (
    <Section
      icon={<FlaskConical size={18} />}
      title={t.selfTest.title}
      testId="doctor-self-test"
      aside={
        <Button variant="secondary" onClick={start} disabled={busy} aria-busy={busy} data-testid="doctor-run-self-test">
          {busy ? <Spinner /> : <FlaskConical size={14} aria-hidden />} {busy ? t.selfTest.running : t.selfTest.run}
        </Button>
      }
    >
      <p className="text-xs text-ink-muted">{t.selfTest.explain}</p>
      {!run ? (
        <p className="text-sm text-ink-muted">{t.selfTest.never}</p>
      ) : (
        <>
          <div className="flex items-center gap-2">
            <Badge tone={run.passed ? "success" : "danger"} data-testid="doctor-self-test-result">
              {run.passed ? <CheckCircle2 size={12} aria-hidden /> : <XCircle size={12} aria-hidden />}
              {run.passed ? t.selfTest.passed : t.selfTest.failed}
            </Badge>
            <span className="text-xs text-ink-muted">{f(t.selfTest.when, { when: when(run.created_at), ms: run.duration_ms })}</span>
          </div>
          <ul className="flex flex-col gap-3">
            {run.suites.map((suite) => (
              <li key={suite.key} data-testid="doctor-suite">
                <div className="flex items-center gap-2 text-sm">
                  {suite.passed ? <CheckCircle2 size={14} className="text-success" aria-hidden /> : <XCircle size={14} className="text-danger" aria-hidden />}
                  <span>{t.selfTest.suites[suite.key] ?? suite.key}</span>
                  <span className="ml-auto font-semibold tabular-nums">
                    {suite.skipped ? t.selfTest.skipped : `${suite.correct}/${suite.total}`}
                  </span>
                </div>
                {!suite.skipped ? (
                  <div className="relative mt-1 h-1.5 rounded-full bg-surface-2" aria-hidden>
                    <div
                      className={cn("h-full rounded-full", suite.passed ? "bg-success" : "bg-danger")}
                      style={{ width: `${suite.accuracy * 100}%` }}
                    />
                    <div className="absolute -top-0.5 h-2.5 w-0.5 bg-ink" style={{ left: `${suite.threshold * 100}%` }} title={f(t.selfTest.threshold, { n: Math.round(suite.threshold * 100) })} />
                  </div>
                ) : null}
                {suite.failures.length ? (
                  <details className="mt-1 text-xs text-ink-muted">
                    <summary className="cursor-pointer">{t.selfTest.failures} ({suite.failures.length})</summary>
                    <ul className="mt-1 flex flex-col gap-1">
                      {suite.failures.slice(0, 5).map((failure) => (
                        <li key={failure.text}>
                          «{failure.text}» — {f(t.selfTest.expected, { expected: failure.expected, got: failure.got })}
                        </li>
                      ))}
                    </ul>
                  </details>
                ) : null}
              </li>
            ))}
          </ul>
        </>
      )}
    </Section>
  );
}

function Knowledge({ health, t, f }: { health: DoctorKnowledgeHealth; t: Texts; f: Format }) {
  const share = percent(health.readable_share);
  return (
    <Section icon={<BookOpenCheck size={18} />} title={t.knowledge.title} testId="doctor-knowledge">
      <div>
        <div className="flex items-baseline justify-between text-sm">
          <span>{t.knowledge.readable}</span>
          <span className="text-xl font-semibold tabular-nums">{share}%</span>
        </div>
        <div className="mt-1 h-2 overflow-hidden rounded-full bg-surface-2" aria-hidden>
          <div className={cn("h-full rounded-full", share >= 95 ? "bg-success" : share >= 80 ? "bg-warning" : "bg-danger")} style={{ width: `${share}%` }} />
        </div>
        <p className="mt-1 text-xs text-ink-muted">
          {f(t.knowledge.documents, { indexed: health.indexed, total: health.documents })} · {f(t.knowledge.partial, { n: health.partial })} ·{" "}
          {f(t.knowledge.failedDocs, { n: health.failed })} · {f(t.knowledge.pending, { n: health.pending })}
        </p>
      </div>
      <div className="flex flex-col gap-1 text-sm">
        <p>{f(t.knowledge.sources, { n: health.sources })}</p>
        {health.stale_count === 0 && health.failed_sources.length === 0 ? (
          <p className="flex items-center gap-2 text-success">
            <CheckCircle2 size={14} aria-hidden /> {t.knowledge.allFresh}
          </p>
        ) : (
          <>
            {health.stale_count ? (
              <p className="text-warning">{f(t.knowledge.stale, { days: health.stale_days, n: health.stale_count })}</p>
            ) : null}
            {health.stale_sources.slice(0, 5).map((source) => (
              <p key={source.id} className="truncate text-xs text-ink-muted">
                · {source.title}
              </p>
            ))}
            {health.failed_sources.length ? (
              <p className="text-danger">{f(t.knowledge.failedSources, { n: health.failed_sources.length })}</p>
            ) : null}
          </>
        )}
      </div>
    </Section>
  );
}

function rate(health: DoctorTurnHealth | null | undefined, template: string, f: Format): string | null {
  if (!health) return null;
  return f(template, { rate: percent(health.failure_rate), p95: seconds(health.p95_ms) });
}

export function Changes({
  overview,
  t,
  f,
  when,
  busy,
  propose,
  apply,
  rollback,
  reject,
}: {
  overview: DoctorOverview;
  t: Texts;
  f: Format;
  when: (iso: string) => string;
  busy: string | null;
  propose: (s: DoctorSuggestion) => void;
  apply: (id: string) => void;
  rollback: (id: string) => void;
  reject: (id: string) => void;
}) {
  const label = (kind: string, target: string) => f(t.changes.kind[kind] ?? kind, { target });
  return (
    <Section icon={<ShieldCheck size={18} />} title={t.changes.title} testId="doctor-changes">
      <p className="text-xs text-ink-muted">{t.changes.explain}</p>
      <div className="flex flex-wrap items-center gap-2 text-sm" data-testid="doctor-routing">
        <Route size={14} className="text-accent" aria-hidden />
        <span className="font-medium">{t.changes.routing}:</span>
        <Badge tone="accent">{f(t.changes.preferred, { name: overview.routing.preferred ?? t.changes.none })}</Badge>
        <Badge tone={overview.routing.paused.length ? "warning" : "neutral"}>
          {f(t.changes.paused, { names: overview.routing.paused.join(", ") || t.changes.none })}
        </Badge>
      </div>

      <div className="grid gap-6 md:grid-cols-2">
        <div>
          <h3 className="mb-2 flex items-center gap-2 text-sm font-semibold">
            <Sparkles size={14} className="text-accent" aria-hidden /> {t.changes.suggestions}
          </h3>
          {overview.suggestions.length === 0 ? (
            <p className="text-sm text-ink-muted">{t.changes.noSuggestions}</p>
          ) : (
            <ul className="flex flex-col gap-2">
              {overview.suggestions.map((suggestion) => {
                const key = `propose:${suggestion.kind}:${suggestion.target}`;
                return (
                  <li key={key} className="rounded-2xl border border-accent/30 bg-accent/5 p-3" data-testid="doctor-suggestion">
                    <p className="flex items-center gap-2 text-sm font-medium">
                      {suggestion.kind === "pause_provider" ? <PauseCircle size={14} aria-hidden /> : <Route size={14} aria-hidden />}
                      {label(suggestion.kind, suggestion.target)}
                    </p>
                    <p className="mt-1 text-xs text-ink-muted">{suggestion.reason}</p>
                    <Button className="mt-2" variant="primary" onClick={() => propose(suggestion)} disabled={busy !== null} aria-busy={busy === key}>
                      {t.changes.propose}
                    </Button>
                  </li>
                );
              })}
            </ul>
          )}
        </div>

        <div>
          <h3 className="mb-2 flex items-center gap-2 text-sm font-semibold">
            <History size={14} className="text-accent" aria-hidden /> {t.changes.history}
          </h3>
          {overview.changes.length === 0 ? (
            <p className="text-sm text-ink-muted">{t.changes.noHistory}</p>
          ) : (
            <ol className="relative flex flex-col gap-3 border-l border-line pl-4">
              {overview.changes.map((change) => (
                <ChangeRow
                  key={change.id}
                  change={change}
                  label={label(change.kind, change.target)}
                  t={t}
                  f={f}
                  when={when}
                  busy={busy}
                  apply={apply}
                  rollback={rollback}
                  reject={reject}
                />
              ))}
            </ol>
          )}
        </div>
      </div>
    </Section>
  );
}

function ChangeRow({
  change,
  label,
  t,
  f,
  when,
  busy,
  apply,
  rollback,
  reject,
}: {
  change: DoctorChange;
  label: string;
  t: Texts;
  f: Format;
  when: (iso: string) => string;
  busy: string | null;
  apply: (id: string) => void;
  rollback: (id: string) => void;
  reject: (id: string) => void;
}) {
  const verdict = change.outcome?.verdict;
  const dot = { proposed: "bg-accent", applied: "bg-success", rolled_back: "bg-warning", rejected: "bg-ink-faint" }[change.status];
  return (
    <li className="relative" data-testid="doctor-change" data-status={change.status}>
      <span aria-hidden className={cn("absolute -left-[21px] top-1.5 h-2.5 w-2.5 rounded-full ring-4 ring-surface", dot)} />
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <span className="font-medium">{label}</span>
        <Badge tone={statusTone[change.status]}>{t.changes.status[change.status]}</Badge>
        {verdict && change.status === "applied" ? <Badge tone={verdictTone[verdict]}>{t.changes.verdict[verdict]}</Badge> : null}
        {verdict === "worse" && change.status === "rolled_back" ? <Badge tone="danger">{t.changes.verdict.worse}</Badge> : null}
      </div>
      <p className="mt-0.5 text-xs text-ink-muted">
        {t.changes.origin[change.origin] ?? change.origin} · {when(change.created_at)}
      </p>
      <p className="mt-1 text-xs">{change.reason}</p>
      {change.baseline ? (
        <p className="mt-1 text-xs text-ink-muted">
          {rate(change.baseline, t.changes.before, f)}
          {change.outcome?.after ? ` → ${rate(change.outcome.after, t.changes.after, f)}` : ""}
        </p>
      ) : null}
      <div className="mt-2 flex flex-wrap gap-2">
        {change.status === "proposed" ? (
          <>
            <Button variant="primary" onClick={() => apply(change.id)} disabled={busy !== null} aria-busy={busy === `apply:${change.id}`} data-testid="doctor-apply">
              <ShieldCheck size={14} aria-hidden /> {t.changes.apply}
            </Button>
            <Button variant="ghost" onClick={() => reject(change.id)} disabled={busy !== null}>
              {t.changes.reject}
            </Button>
          </>
        ) : null}
        {change.status === "applied" ? (
          <Button variant="secondary" onClick={() => rollback(change.id)} disabled={busy !== null} aria-busy={busy === `rollback:${change.id}`} data-testid="doctor-rollback">
            <RotateCcw size={14} aria-hidden /> {t.changes.rollback}
          </Button>
        ) : null}
      </div>
    </li>
  );
}
