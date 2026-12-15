"use client";

import type { DecisionInfo, DecisionWatchInfo } from "@ezo/shared";
import { Badge, Button, Card, cn, SelectField, Spinner, TextAreaField, TextField } from "@ezo/ui";
import { BookOpenCheck, ChevronDown, ChevronUp, ExternalLink, EyeOff, FilePlus2, ListChecks, RefreshCw, Settings2 } from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";
import { useI18n } from "@/lib/i18n/context";
import { jarvisCall, type JarvisRecipient } from "@/lib/jarvis-api";
import { PageFrame } from "../pages/PageFrame";

const stamp = (iso: string | null) => (iso ? new Date(iso).toLocaleString(undefined, { dateStyle: "short", timeStyle: "short" }) : null);
const day = (iso: string | null) => (iso ? new Date(`${iso}T00:00:00`).toLocaleDateString(undefined, { dateStyle: "medium" }) : "");

/** Yangi qarorlar: new acts on LEX.UZ scored for the owner's district, their assignments
 * for hokimiyats, and turning chosen assignments into Devonxona tasks. */
export function DecisionsPage() {
  const { m } = useI18n();
  const t = m.decisions;
  const [items, setItems] = useState<DecisionInfo[] | null>(null);
  const [watch, setWatch] = useState<DecisionWatchInfo | null>(null);
  const [importantOnly, setImportantOnly] = useState(true);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [open, setOpen] = useState<string | null>(null);
  const [showSettings, setShowSettings] = useState(false);
  const [showPaste, setShowPaste] = useState(false);
  const [recipients, setRecipients] = useState<JarvisRecipient[]>([]);
  const [form, setForm] = useState({ region: "", keywords: "", min_score: "4", recipient: "" });
  const [paste, setPaste] = useState({ title: "", text: "" });

  const reload = useCallback(async (important: boolean) => {
    try {
      const data = await api.decisions({ important });
      setItems(data.items);
      setWatch(data.watch);
      setForm((f) =>
        f.region || f.keywords
          ? f
          : {
              region: data.watch.region,
              keywords: data.watch.keywords,
              min_score: String(data.watch.min_score),
              recipient: data.watch.notify_recipient_id ?? "",
            },
      );
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  }, []);

  useEffect(() => {
    void Promise.resolve().then(() => reload(importantOnly));
  }, [reload, importantOnly]);

  useEffect(() => {
    // "/decisions?open=<id>": a draft list Hamroh prepared in chat opens right away.
    const wanted = new URLSearchParams(window.location.search).get("open");
    if (wanted) void Promise.resolve().then(() => setOpen(wanted));
  }, []);

  useEffect(() => {
    void jarvisCall<JarvisRecipient[]>("/api/jarvis/telegram/recipients")
      .then((rows) => setRecipients(rows.filter((r) => r.status === "verified")))
      .catch(() => undefined);
  }, []);

  const run = (key: string, work: () => Promise<unknown>) => {
    setBusy(key);
    setError(null);
    setNotice(null);
    void work()
      .catch((e: unknown) => setError(e instanceof Error ? e.message : String(e)))
      .finally(() => setBusy(null));
  };

  const replace = (decision: DecisionInfo) => setItems((rows) => rows?.map((d) => (d.id === decision.id ? decision : d)) ?? null);

  const important = watch?.min_score ?? 4;

  return (
    <PageFrame title={t.title} subtitle={t.subtitle}>
      <div className="mb-4 flex flex-wrap items-center gap-2">
        <Button
          variant="primary"
          disabled={busy !== null}
          data-testid="decisions-check"
          onClick={() =>
            run("check", async () => {
              const result = await api.checkDecisions();
              setNotice(t.checked(result.new, result.important));
              await reload(importantOnly);
            })
          }
        >
          <RefreshCw size={16} className={cn(busy === "check" && "animate-spin")} /> {busy === "check" ? t.checking : t.check}
        </Button>
        <div className="flex rounded-xl border border-line p-0.5 text-sm">
          {[true, false].map((only) => (
            <button
              key={String(only)}
              type="button"
              onClick={() => setImportantOnly(only)}
              className={cn("rounded-lg px-3 py-1.5", importantOnly === only ? "bg-surface-2 text-ink" : "text-ink-muted")}
            >
              {only ? t.importantOnly : t.all}
            </button>
          ))}
        </div>
        <Button variant="ghost" onClick={() => setShowSettings((v) => !v)}>
          <Settings2 size={16} /> {t.settings}
        </Button>
        <Button variant="ghost" onClick={() => setShowPaste((v) => !v)} data-testid="decisions-paste-toggle">
          <FilePlus2 size={16} /> {t.paste}
        </Button>
        <span className="ml-auto text-xs text-ink-faint">
          {t.lastChecked}: {stamp(watch?.last_checked_at ?? null) ?? t.never}
        </span>
      </div>
      {watch?.last_error ? <p className="mb-3 text-sm text-warning">LEX.UZ: {watch.last_error}</p> : null}
      {error ? <p className="mb-3 text-sm text-danger">{error}</p> : null}
      {notice ? <p className="mb-3 text-sm text-success" role="status">{notice}</p> : null}

      {showSettings ? (
        <Card className="mb-4 p-4">
          <form
            className="grid gap-3 sm:grid-cols-2"
            onSubmit={(e) => {
              e.preventDefault();
              run("settings", async () => {
                const saved = await api.updateDecisionWatch({
                  region: form.region,
                  keywords: form.keywords,
                  min_score: Math.min(10, Math.max(1, Number(form.min_score) || 4)),
                  ...(form.recipient ? { notify_recipient_id: form.recipient } : { clear_recipient: true }),
                });
                setWatch(saved);
                setNotice(t.saved);
                await reload(importantOnly);
              });
            }}
          >
            <TextField label={t.region} placeholder={t.regionHint} value={form.region} onChange={(e) => setForm({ ...form, region: e.target.value })} data-testid="decisions-region" />
            <TextField label={t.keywords} placeholder={t.keywordsHint} value={form.keywords} onChange={(e) => setForm({ ...form, keywords: e.target.value })} />
            <TextField label={t.minScore} type="number" min={1} max={10} value={form.min_score} onChange={(e) => setForm({ ...form, min_score: e.target.value })} />
            <SelectField label={t.telegram} value={form.recipient} onChange={(e) => setForm({ ...form, recipient: e.target.value })}>
              <option value="">{t.noTelegram}</option>
              {recipients.map((r) => (
                <option key={r.id} value={r.id}>
                  {r.label}
                  {r.telegram_name ? ` (${r.telegram_name})` : ""}
                </option>
              ))}
            </SelectField>
            <div className="sm:col-span-2">
              <Button type="submit" variant="primary" disabled={busy !== null} data-testid="decisions-save">
                {t.save}
              </Button>
            </div>
          </form>
        </Card>
      ) : null}

      {showPaste ? (
        <Card className="mb-4 p-4">
          <p className="mb-3 text-sm text-ink-muted">{t.pasteHint}</p>
          <form
            className="flex flex-col gap-3"
            onSubmit={(e) => {
              e.preventDefault();
              run("paste", async () => {
                const added = await api.addMeetingText({ title: paste.title, text: paste.text });
                setItems((rows) => [added, ...(rows ?? [])]);
                setOpen(added.id);
                setPaste({ title: "", text: "" });
                setShowPaste(false);
                if (added.analysis_error) setError(added.analysis_error.message);
              });
            }}
          >
            <TextField label={t.pasteTitle} value={paste.title} onChange={(e) => setPaste({ ...paste, title: e.target.value })} required minLength={3} data-testid="decisions-paste-title" />
            <TextAreaField label={t.pasteText} value={paste.text} onChange={(e) => setPaste({ ...paste, text: e.target.value })} required minLength={40} className="min-h-40" data-testid="decisions-paste-text" />
            <div>
              <Button type="submit" variant="primary" disabled={busy !== null} data-testid="decisions-paste-add">
                {busy === "paste" ? <Spinner /> : <BookOpenCheck size={16} />} {t.pasteAdd}
              </Button>
            </div>
          </form>
        </Card>
      ) : null}

      {items === null ? <Spinner label={m.common.loading} /> : null}
      {items?.length === 0 ? <p className="text-sm text-ink-muted">{t.empty}</p> : null}
      <div className="flex flex-col gap-3">
        {items?.map((d) => (
          <DecisionCard
            key={d.id}
            decision={d}
            important={d.score >= important}
            expanded={open === d.id}
            busy={busy}
            onToggle={() => setOpen(open === d.id ? null : d.id)}
            onAnalyse={() =>
              run(`analyse-${d.id}`, async () => {
                replace(await api.analyseDecision(d.id));
                setOpen(d.id);
              })
            }
            onDismiss={() =>
              run(`dismiss-${d.id}`, async () => {
                await api.setDecisionStatus(d.id, "dismissed");
                setItems((rows) => rows?.filter((x) => x.id !== d.id) ?? null);
              })
            }
            onTasks={(picks) =>
              run(`tasks-${d.id}`, async () => {
                const result = await api.decisionTasks(d.id, picks);
                replace(result.decision);
                setNotice(t.tasksMade(result.created.length));
              })
            }
          />
        ))}
      </div>
    </PageFrame>
  );
}

function DecisionCard({
  decision: d,
  important,
  expanded,
  busy,
  onToggle,
  onAnalyse,
  onDismiss,
  onTasks,
}: {
  decision: DecisionInfo;
  important: boolean;
  expanded: boolean;
  busy: string | null;
  onToggle: () => void;
  onAnalyse: () => void;
  onDismiss: () => void;
  onTasks: (picks: { index: number; assignee?: string }[]) => void;
}) {
  const { m } = useI18n();
  const t = m.decisions;
  const [picked, setPicked] = useState<Record<number, string>>({});
  const head = [d.doc_type, d.number].filter(Boolean).join(" ");
  const analysing = busy === `analyse-${d.id}`;
  const hasTasks = d.assignments.some((a) => a.task_id);
  const ours = d.assignments.map((a, i) => ({ a, i })).filter(({ a }) => a.for_us);
  const others = d.assignments.map((a, i) => ({ a, i })).filter(({ a }) => !a.for_us);
  const count = Object.keys(picked).length;

  const row = ({ a, i }: { a: DecisionInfo["assignments"][number]; i: number }) => (
    <li key={i} className="flex flex-col gap-2 rounded-lg bg-surface-2 p-3 sm:flex-row sm:items-start" data-testid="decision-assignment">
      <label className="flex flex-1 gap-2">
        <input
          type="checkbox"
          className="mt-1"
          disabled={Boolean(a.task_id)}
          checked={a.task_id ? true : i in picked}
          onChange={(e) =>
            setPicked((p) => {
              const next = { ...p };
              if (e.target.checked) next[i] = "";
              else delete next[i];
              return next;
            })
          }
        />
        <span>
          <span className="text-ink">{a.title}</span>
          <span className="mt-1 block text-xs text-ink-muted">
            {a.responsible ? `${a.responsible} · ` : ""}
            {a.due_on ? day(a.due_on) : a.deadline_text || t.noDeadline}
          </span>
        </span>
      </label>
      {a.task_id ? (
        <Link href="/chancery" className="shrink-0 text-xs text-accent underline">
          {t.madeTask} {a.task_number ?? ""}
        </Link>
      ) : i in picked ? (
        <input
          className="h-8 shrink-0 rounded-lg border border-line bg-surface px-2 text-xs sm:w-44"
          placeholder={t.assignee}
          value={picked[i]}
          onChange={(e) => setPicked((p) => ({ ...p, [i]: e.target.value }))}
        />
      ) : null}
    </li>
  );

  return (
    <Card className="p-4 text-sm" data-testid="decision-row">
      <div className="flex flex-wrap items-start gap-2">
        <div className="min-w-0 flex-1">
          <div className="mb-1 flex flex-wrap items-center gap-2">
            {head ? <span className="font-semibold">{head}</span> : null}
            {d.adopted_on ? <span className="text-xs text-ink-faint">{day(d.adopted_on)}</span> : null}
            <Badge tone={important ? "accent" : "neutral"} title={t.score}>
              {d.score}/10
            </Badge>
            {d.source === "manual" ? <Badge>{t.manual}</Badge> : null}
            {d.status === "new" ? <span className="h-2 w-2 rounded-full bg-accent" aria-hidden /> : null}
          </div>
          <button type="button" onClick={onToggle} className="text-left text-ink hover:underline">
            {d.title}
          </button>
          {d.issuer ? <p className="mt-0.5 text-xs text-ink-muted">{d.issuer}</p> : null}
          {d.reasons.length ? <p className="mt-1 text-xs text-ink-faint">{d.reasons.join(" · ")}</p> : null}
        </div>
        <div className="flex shrink-0 gap-1">
          {d.url ? (
            <a href={d.url} target="_blank" rel="noreferrer noopener" className="inline-flex h-9 items-center gap-1 rounded-lg px-2 text-xs text-ink-muted hover:bg-surface-2 hover:text-ink">
              <ExternalLink size={14} /> {t.open}
            </a>
          ) : null}
          <Button variant="ghost" size="icon" title={t.dismiss} aria-label={t.dismiss} disabled={busy !== null} onClick={onDismiss}>
            <EyeOff size={15} />
          </Button>
          <Button variant="ghost" size="icon" aria-label={expanded ? "−" : "+"} onClick={onToggle}>
            {expanded ? <ChevronUp size={16} /> : <ChevronDown size={16} />}
          </Button>
        </div>
      </div>

      <div className="mt-3 flex flex-wrap gap-2">
        {d.status !== "analysed" || !hasTasks ? (
          <Button size="sm" variant={d.status === "analysed" ? "ghost" : "secondary"} disabled={busy !== null} onClick={onAnalyse} data-testid="decision-analyse">
            {analysing ? <Spinner /> : <ListChecks size={15} />} {analysing ? t.analysing : d.status === "analysed" ? t.reanalyse : t.analyse}
          </Button>
        ) : null}
      </div>

      {expanded && d.status === "analysed" ? (
        <div className="mt-3 flex flex-col gap-3">
          {d.summary ? (
            <div>
              <p className="mb-1 text-xs font-medium uppercase tracking-wide text-ink-faint">{t.summary}</p>
              <p className="whitespace-pre-wrap text-ink-soft">{d.summary}</p>
            </div>
          ) : null}
          {d.assignments.length === 0 ? <p className="text-ink-muted">{t.noAssignments}</p> : null}
          {ours.length ? (
            <div>
              <p className="mb-1 text-xs font-medium uppercase tracking-wide text-accent">{t.forUs}</p>
              <ul className="flex flex-col gap-2">{ours.map(row)}</ul>
            </div>
          ) : null}
          {others.length ? (
            <div>
              <p className="mb-1 text-xs font-medium uppercase tracking-wide text-ink-faint">{t.others}</p>
              <ul className="flex flex-col gap-2">{others.map(row)}</ul>
            </div>
          ) : null}
          {count ? (
            <div className="flex items-center gap-3">
              <Button
                size="sm"
                variant="primary"
                disabled={busy !== null}
                data-testid="decision-make-tasks"
                onClick={() => {
                  onTasks(Object.entries(picked).map(([index, assignee]) => ({ index: Number(index), assignee })));
                  setPicked({});
                }}
              >
                {t.makeTasks}
              </Button>
              <span className="text-xs text-ink-muted">{t.selected(count)}</span>
            </div>
          ) : null}
        </div>
      ) : null}
    </Card>
  );
}
