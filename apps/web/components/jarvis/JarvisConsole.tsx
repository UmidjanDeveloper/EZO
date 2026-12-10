"use client";

import { Button, Card, cn, Spinner } from "@ezo/ui";
import { Check, Copy, Link2, Monitor, Pencil, Play, RotateCcw, Send, Upload, Users, X } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";
import { useI18n } from "@/lib/i18n/context";
import {
  type ContactsImport,
  jarvisCall,
  JarvisCallError,
  type JarvisDevice,
  type JarvisRecipient,
  type JarvisStep,
  type JarvisTask,
} from "@/lib/jarvis-api";
import type { Section as JarvisConsoleTexts } from "@/lib/i18n/sections/jarvisConsole";

/**
 * JARVIS owner console: pair devices with the code shown on the device, link Telegram
 * recipients (they press Start in Hamroh's bot), start document tasks and approve the
 * EXACT external action shown. Every status comes from the API; nothing is assumed.
 */
const INPUT =
  "w-full rounded-lg border border-line bg-surface-raised px-3 py-2 text-sm text-ink outline-none focus:border-accent focus:ring-1 focus:ring-accent";

function stepLabels(t: JarvisConsoleTexts): Record<string, string> {
  return {
    "files.latest_documents": t.steps.filesLatestDocuments,
    "document.extract": t.steps.documentExtract,
    "compute.percentages": t.steps.computePercentages,
    "document.convert_pdf": t.steps.documentConvertPdf,
    "document.report_pdf": t.steps.documentReportPdf,
    "telegram.send": t.steps.telegramSend,
    "pc.open_app": t.steps.pcOpenApp,
    "pc.list_folder": t.steps.pcListFolder,
    "pc.open_file": t.steps.pcOpenFile,
    "pc.open_url": t.steps.pcOpenUrl,
  };
}

function stateLabels(t: JarvisConsoleTexts): Record<string, string> {
  return {
    queued: t.states.queued,
    pending: t.states.pending,
    running: t.states.running,
    awaiting_device: t.states.awaitingDevice,
    awaiting_authorization: t.states.awaitingAuthorization,
    completed: t.states.completed,
    failed: t.states.failed,
    cancelled: t.states.cancelled,
  };
}

function message(error: unknown, fallback: string): string {
  if (error instanceof JarvisCallError) return error.message;
  return fallback;
}

export function JarvisConsole() {
  const { m } = useI18n();
  const fallback = m.jarvisConsole.serverUnreachable;
  const [devices, setDevices] = useState<JarvisDevice[] | null>(null);
  const [recipients, setRecipients] = useState<JarvisRecipient[]>([]);
  const [tasks, setTasks] = useState<JarvisTask[]>([]);
  const [error, setError] = useState<string | null>(null);

  const [tick, setTick] = useState(0);
  const reload = useCallback(() => setTick((n) => n + 1), []);

  useEffect(() => {
    let alive = true;
    Promise.all([
      jarvisCall<JarvisDevice[]>("/api/jarvis/devices"),
      jarvisCall<JarvisRecipient[]>("/api/jarvis/telegram/recipients"),
      jarvisCall<JarvisTask[]>("/api/jarvis/tasks"),
    ])
      .then(([d, r, t]) => {
        if (!alive) return;
        setDevices(d);
        setRecipients(r);
        setTasks(t);
        setError(null);
      })
      .catch((err: unknown) => alive && setError(message(err, fallback)));
    return () => {
      alive = false;
    };
  }, [tick, fallback]);

  useEffect(() => {
    // Running tasks change on the server (device answers, worker steps): refresh gently.
    const timer = setInterval(reload, 5000);
    return () => clearInterval(timer);
  }, [reload]);

  const act = async (fn: () => Promise<unknown>) => {
    try {
      await fn();
      reload();
    } catch (err) {
      setError(message(err, fallback));
    }
  };

  return (
    <div className="space-y-6" data-testid="jarvis-console">
      {error && (
        <p role="alert" className="rounded-lg border border-danger/40 bg-danger/8 px-3 py-2 text-sm text-danger">
          {error}
        </p>
      )}
      <Devices devices={devices} act={act} />
      <Recipients recipients={recipients} act={act} />
      <NewTask act={act} />
      <Tasks tasks={tasks} act={act} />
    </div>
  );
}

type Act = (fn: () => Promise<unknown>) => Promise<void>;

function Devices({ devices, act }: { devices: JarvisDevice[] | null; act: Act }) {
  const { m } = useI18n();
  const t = m.jarvisConsole.devices;
  const [codes, setCodes] = useState<Record<string, string>>({});
  return (
    <Card className="p-5" data-testid="jarvis-devices">
      <h2 className="mb-1 flex items-center gap-2 text-sm font-semibold text-ink">
        <Monitor className="h-4 w-4" aria-hidden /> {t.title}
      </h2>
      <p className="mb-3 text-xs text-ink-muted">{t.hint}</p>
      {devices === null ? (
        <Spinner />
      ) : devices.length === 0 ? (
        <p className="text-sm text-ink-muted">{t.empty}</p>
      ) : (
        <ul className="space-y-2">
          {devices.map((d) => (
            <li key={d.id} className="flex flex-wrap items-center gap-2 text-sm">
              <span className="font-medium text-ink">{d.name}</span>
              <span className={cn("rounded px-1.5 text-xs", d.status === "paired" ? "bg-success/12 text-success" : "bg-warning/12 text-warning")}>
                {d.status === "paired" ? t.statusPaired : d.status === "pending" ? t.statusPending : t.statusRevoked}
              </span>
              {d.status === "pending" && (
                <>
                  <input
                    aria-label={t.codeLabel}
                    inputMode="numeric"
                    maxLength={6}
                    className={cn(INPUT, "w-28")}
                    value={codes[d.id] ?? ""}
                    onChange={(e) => setCodes({ ...codes, [d.id]: e.target.value.replace(/\D/g, "") })}
                  />
                  <Button size="sm" onClick={() => void act(() => jarvisCall(`/api/jarvis/devices/${d.id}/confirm`, { method: "POST", body: { code: codes[d.id] ?? "" } }))}>
                    {t.confirm}
                  </Button>
                </>
              )}
              {d.status !== "revoked" && (
                <Button size="sm" variant="secondary" onClick={() => void act(() => jarvisCall(`/api/jarvis/devices/${d.id}`, { method: "DELETE" }))}>
                  {t.revoke}
                </Button>
              )}
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

function Recipients({ recipients, act }: { recipients: JarvisRecipient[]; act: Act }) {
  const { m } = useI18n();
  const t = m.jarvisConsole.recipients;
  const [label, setLabel] = useState("");
  const [pending, setPending] = useState<Record<string, { code: string; link: string }>>({});
  return (
    <Card className="p-5" data-testid="jarvis-recipients">
      <h2 className="mb-1 flex items-center gap-2 text-sm font-semibold text-ink">
        <Link2 className="h-4 w-4" aria-hidden /> {t.title}
      </h2>
      <p className="mb-3 text-xs text-ink-muted">{t.hint}</p>
      <div className="mb-3 flex gap-2">
        <input aria-label={t.nameLabel} placeholder={t.namePlaceholder} className={INPUT} value={label} onChange={(e) => setLabel(e.target.value)} />
        <Button
          size="sm"
          disabled={label.trim().length < 2}
          onClick={() =>
            void act(async () => {
              const created = await jarvisCall<{ recipient: JarvisRecipient; code: string; link: string }>("/api/jarvis/telegram/recipients", {
                method: "POST",
                body: { label: label.trim() },
              });
              setPending({ ...pending, [created.recipient.id]: { code: created.code, link: created.link } });
              setLabel("");
            })
          }
        >
          {t.add}
        </Button>
      </div>
      <WebhookLine />
      <Contacts recipients={recipients} act={act} />
      <ul className="max-h-[28rem] space-y-2 overflow-y-auto pr-1" data-testid="jarvis-recipient-list">
        {recipients.map((r) => (
          <li key={r.id} className="text-sm">
            <span className="font-medium text-ink">{r.label}</span>
            {r.position ? <span className="text-xs text-ink-muted"> — {r.position}</span> : null}
            {r.groups.length ? <span className="ml-1 text-xs text-accent">[{r.groups.join(", ")}]</span> : null}{" "}
            {r.status === "verified" ? (
              <span className="inline-flex flex-wrap items-center gap-2">
                <span className="text-xs text-success">{t.linked}{r.telegram_name ? ` (${r.telegram_name})` : ""}</span>
                <label className="inline-flex items-center gap-1 text-xs text-ink-muted" title={t.reportsHint}>
                  <input
                    type="checkbox"
                    checked={r.receives_reports}
                    onChange={(e) =>
                      void act(() =>
                        jarvisCall(`/api/jarvis/telegram/recipients/${r.id}`, { method: "PATCH", body: { receives_reports: e.target.checked } }),
                      )
                    }
                  />
                  {t.reportsHere}
                </label>
              </span>
            ) : r.status === "requested" ? (
              <span className="inline-flex flex-wrap items-center gap-2">
                <span className="text-xs text-warning">{t.requested}</span>
                <Button
                  size="sm"
                  variant="secondary"
                  onClick={() => void act(() => jarvisCall(`/api/jarvis/telegram/recipients/${r.id}`, { method: "PATCH", body: { approve: true } }))}
                >
                  {t.approve}
                </Button>
              </span>
            ) : pending[r.id] ? (
              <span className="inline-flex flex-wrap items-center gap-2">
                <a className="text-xs text-accent underline" href={pending[r.id]!.link} target="_blank" rel="noreferrer">
                  {pending[r.id]!.link}
                </a>
                <Button
                  size="sm"
                  variant="secondary"
                  onClick={() => void act(() => jarvisCall(`/api/jarvis/telegram/recipients/${r.id}/verify`, { method: "POST", body: { code: pending[r.id]!.code } }))}
                >
                  {t.verify}
                </Button>
              </span>
            ) : (
              <span className="text-xs text-ink-faint">{r.phone ? t.waiting : t.notLinked}</span>
            )}
            <RoleEditor recipient={r} act={act} />
          </li>
        ))}
      </ul>
    </Card>
  );
}

/**
 * The staff list and the one invite link: people join by sharing their own phone number
 * (Telegram vouches for it) and Hamroh links them by the phone on the imported list.
 */
function Contacts({ recipients, act }: { recipients: JarvisRecipient[]; act: Act }) {
  const { m, f } = useI18n();
  const t = m.jarvisConsole.recipients;
  const [link, setLink] = useState<string | null>(null);
  const [note, setNote] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  useEffect(() => {
    jarvisCall<{ link: string | null }>("/api/jarvis/telegram/invite")
      .then((r) => setLink(r.link))
      .catch(() => setLink(null)); // no bot token yet: the button explains on press
  }, []);
  const people = recipients.filter((r) => r.status !== "revoked" && !r.receives_reports);
  const linked = people.filter((r) => r.status === "verified").length;
  const invite = (renew: boolean) =>
    act(async () => {
      const r = await jarvisCall<{ link: string }>("/api/jarvis/telegram/invite", { method: "POST", body: { renew } });
      setLink(r.link);
    });
  return (
    <div className="mb-4 rounded-lg border border-line p-3" data-testid="jarvis-contacts">
      <h3 className="mb-1 flex items-center gap-2 text-sm font-medium text-ink">
        <Users className="h-4 w-4" aria-hidden /> {t.contactsTitle}
        {people.length ? <span className="text-xs font-normal text-ink-muted">· {f(t.summary, { linked, total: people.length })}</span> : null}
      </h3>
      <p className="mb-2 text-xs text-ink-muted">{t.contactsHint}</p>
      <div className="flex flex-wrap items-center gap-2">
        <label className="inline-flex cursor-pointer items-center gap-1 rounded-lg border border-line px-3 py-1.5 text-xs text-ink hover:border-accent">
          <Upload className="h-3.5 w-3.5" aria-hidden /> {t.importFile}
          <input
            type="file"
            accept=".xlsx,.xls,.csv,.docx,.pdf"
            className="sr-only"
            data-testid="jarvis-contacts-file"
            onChange={(e) => {
              const file = e.target.files?.[0];
              e.target.value = "";
              if (!file) return;
              const body = new FormData();
              body.append("file", file);
              void act(async () => {
                const r = await jarvisCall<ContactsImport>("/api/jarvis/telegram/contacts/import", { method: "POST", body });
                const phones = r.with_phone === undefined ? "" : ` ${f(t.importedPhones, { withPhone: r.with_phone, withoutPhone: r.without_phone ?? 0 })}`;
                setNote(f(t.imported, { rows: r.rows, created: r.created, updated: r.updated }) + phones);
              });
            }}
          />
        </label>
        {link ? (
          <>
            <code className="max-w-full truncate rounded bg-surface px-2 py-1 text-xs text-ink-soft" data-testid="jarvis-invite-link">
              {link}
            </code>
            <Button
              size="sm"
              variant="secondary"
              onClick={() =>
                void navigator.clipboard?.writeText(link).then(() => {
                  setCopied(true);
                  setTimeout(() => setCopied(false), 1500);
                })
              }
            >
              <Copy className="h-3.5 w-3.5" aria-hidden /> {copied ? t.copied : t.copy}
            </Button>
            <Button size="sm" variant="ghost" onClick={() => window.confirm(t.inviteRenewConfirm) && void invite(true)}>
              {t.inviteRenew}
            </Button>
          </>
        ) : (
          <Button size="sm" variant="secondary" onClick={() => void invite(false)}>
            <Link2 className="h-3.5 w-3.5" aria-hidden /> {t.inviteMake}
          </Button>
        )}
      </div>
      {note ? <p className="mt-2 text-xs text-success">{note}</p> : null}
    </div>
  );
}

/** Position and groups decide who "bandlik bo'yicha o'rinbosar" or "hokim yordamchilari" are. */
function RoleEditor({ recipient, act }: { recipient: JarvisRecipient; act: Act }) {
  const { m } = useI18n();
  const t = m.jarvisConsole.recipients;
  const [open, setOpen] = useState(false);
  const [position, setPosition] = useState(recipient.position);
  const [groups, setGroups] = useState(recipient.groups.join(", "));
  if (!open) {
    return (
      <button type="button" className="ml-2 inline-flex items-center text-xs text-ink-faint hover:text-accent" onClick={() => setOpen(true)} aria-label={t.edit}>
        <Pencil className="h-3 w-3" aria-hidden />
      </button>
    );
  }
  return (
    <span className="mt-1 flex flex-wrap items-center gap-2">
      <input aria-label={t.positionLabel} placeholder={t.positionLabel} className={cn(INPUT, "max-w-xs py-1 text-xs")} value={position} onChange={(e) => setPosition(e.target.value)} />
      <input aria-label={t.groupsLabel} placeholder={t.groupsLabel} className={cn(INPUT, "max-w-xs py-1 text-xs")} value={groups} onChange={(e) => setGroups(e.target.value)} />
      <Button
        size="sm"
        onClick={() =>
          void act(async () => {
            await jarvisCall(`/api/jarvis/telegram/recipients/${recipient.id}`, {
              method: "PATCH",
              body: { position, groups: groups.split(",").map((g) => g.trim()).filter(Boolean) },
            });
            setOpen(false);
          })
        }
      >
        {t.save}
      </Button>
    </span>
  );
}

/** Whether Telegram pushes button presses to Hamroh at once, and the owner's one-click switch. */
function WebhookLine() {
  const { m } = useI18n();
  const t = m.jarvisConsole.recipients;
  type Status = Awaited<ReturnType<typeof api.telegramWebhookStatus>>;
  const [status, setStatus] = useState<Status | null>(null);
  const [error, setError] = useState<string | null>(null);
  const load = () =>
    api
      .telegramWebhookStatus()
      .then(setStatus)
      .catch(() => setStatus(null)); // not the owner, or no bot: show nothing
  useEffect(() => {
    void load();
  }, []);
  if (!status?.token_set) return null;
  const on = status.mode === "webhook" && status.telegram?.set;
  return (
    <p className="mb-3 flex flex-wrap items-center gap-2 text-xs text-ink-muted" data-testid="telegram-webhook">
      {on ? t.webhookOn : status.secret_set ? t.webhookOff : t.webhookNoSecret}
      {!on && status.secret_set ? (
        <Button
          size="sm"
          variant="secondary"
          onClick={() =>
            void api
              .registerTelegramWebhook()
              .then(load)
              .catch((e: unknown) => setError(e instanceof Error ? e.message : String(e)))
          }
        >
          {t.webhookEnable}
        </Button>
      ) : null}
      {error ? <span className="text-danger">{error}</span> : null}
    </p>
  );
}

function NewTask({ act }: { act: Act }) {
  const { m } = useI18n();
  const t = m.jarvisConsole.newTask;
  const [text, setText] = useState(m.jarvisConsole.sampleCommand);
  return (
    <Card className="p-5" data-testid="jarvis-new-task">
      <h2 className="mb-2 flex items-center gap-2 text-sm font-semibold text-ink">
        <Play className="h-4 w-4" aria-hidden /> {t.title}
      </h2>
      <textarea aria-label={t.textLabel} rows={3} className={INPUT} value={text} onChange={(e) => setText(e.target.value)} />
      <div className="mt-2 flex justify-end">
        <Button
          size="sm"
          disabled={text.trim().length < 5}
          onClick={() =>
            void act(() =>
              jarvisCall("/api/jarvis/tasks", { method: "POST", body: { text: text.trim(), idempotency_key: crypto.randomUUID() } }),
            )
          }
        >
          {t.start}
        </Button>
      </div>
    </Card>
  );
}

function Approval({ task, step, act }: { task: JarvisTask; step: JarvisStep; act: Act }) {
  const { m, f } = useI18n();
  const t = m.jarvisConsole.approval;
  const output = step.output as {
    recipient?: string;
    telegram_name?: string;
    documents?: { filename: string; sha256: string }[];
    pc?: { description: string; device?: string };
  };
  const recipient = `${output.recipient ?? ""}${output.telegram_name ? ` (${output.telegram_name})` : ""}`;
  const decide = (approve: boolean) =>
    act(() =>
      jarvisCall(`/api/jarvis/tasks/${task.id}/steps/${step.id}/decision`, {
        method: "POST",
        body: { scope_sha256: step.scope_sha256, approve },
      }),
    );
  return (
    <div className="mt-2 rounded-lg border border-warning/40 bg-warning/8 p-3 text-sm" data-testid="jarvis-approval">
      <p className="font-medium text-ink">
        <Send className="mr-1 inline h-3.5 w-3.5" aria-hidden />
        {output.pc ? t.pcQuestion : f(t.question, { recipient })}
      </p>
      {output.pc ? (
        <p className="my-1 text-sm text-ink-soft" data-testid="jarvis-pc-action">
          {output.pc.description}
          {output.pc.device ? <span className="text-xs text-ink-faint"> — {output.pc.device}</span> : null}
        </p>
      ) : null}
      <ul className="my-1 list-disc pl-5 text-xs text-ink-muted">
        {(output.documents ?? []).map((d) => (
          <li key={d.sha256}>
            {d.filename} <span className="font-mono">{d.sha256.slice(0, 12)}…</span>
          </li>
        ))}
      </ul>
      <div className="flex gap-2">
        <Button size="sm" onClick={() => void decide(true)}>
          <Check className="mr-1 h-3.5 w-3.5" /> {t.approve}
        </Button>
        <Button size="sm" variant="secondary" onClick={() => void decide(false)}>
          <X className="mr-1 h-3.5 w-3.5" /> {t.reject}
        </Button>
      </div>
    </div>
  );
}

function Tasks({ tasks, act }: { tasks: JarvisTask[]; act: Act }) {
  const { m } = useI18n();
  const t = m.jarvisConsole.tasks;
  const steps = stepLabels(m.jarvisConsole);
  const states = stateLabels(m.jarvisConsole);
  if (tasks.length === 0) return null;
  return (
    <Card className="p-5" data-testid="jarvis-tasks">
      <h2 className="mb-3 text-sm font-semibold text-ink">{t.title}</h2>
      <ul className="space-y-4">
        {tasks.map((task) => (
          <li key={task.id} className="border-b border-line pb-3 last:border-0">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="text-sm text-ink">{task.request_text}</p>
              <span className="text-xs font-medium text-ink-muted">{states[task.state] ?? task.state}</span>
            </div>
            <ol className="mt-2 space-y-1 text-xs">
              {task.steps.map((step) => (
                <li key={step.id}>
                  <span className={cn(step.state === "completed" ? "text-success" : step.state === "failed" ? "text-danger" : "text-ink-muted")}>
                    {step.position}. {steps[step.action] ?? step.action} — {states[step.state] ?? step.state}
                    {step.error_message ? `: ${step.error_message}` : ""}
                  </span>
                  {step.state === "awaiting_authorization" && step.scope_sha256 && <Approval task={task} step={step} act={act} />}
                </li>
              ))}
            </ol>
            {task.report && <pre className="mt-2 whitespace-pre-wrap text-xs text-ink">{task.report}</pre>}
            <div className="mt-2 flex gap-2">
              {["queued", "running", "awaiting_authorization"].includes(task.state) && (
                <Button size="sm" variant="secondary" onClick={() => void act(() => jarvisCall(`/api/jarvis/tasks/${task.id}/cancel`, { method: "POST" }))}>
                  {t.cancel}
                </Button>
              )}
              {task.state === "failed" && (
                <Button size="sm" variant="secondary" onClick={() => void act(() => jarvisCall(`/api/jarvis/tasks/${task.id}/retry`, { method: "POST" }))}>
                  <RotateCcw className="mr-1 h-3.5 w-3.5" /> {t.retry}
                </Button>
              )}
            </div>
          </li>
        ))}
      </ul>
    </Card>
  );
}
