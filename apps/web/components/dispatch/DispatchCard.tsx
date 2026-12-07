"use client";

import type { Dispatch } from "@ezo/shared";
import { Button } from "@ezo/ui";
import { CalendarClock, ClipboardList, FileText, MessageCircleQuestionMark, RefreshCw, Send, X } from "lucide-react";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { useI18n } from "@/lib/i18n/context";

type Texts = ReturnType<typeof useI18n>["m"]["dispatch"];

/** What one person answered, in the card's words. */
export function answerLabel(r: Dispatch["recipients"][number], t: Texts): string {
  if (r.status !== "sent") return t.notDelivered;
  if (r.response === "attending") return t.attending;
  if (r.response === "declined") return t.declined + (r.reason ? ` — ${r.reason}` : "");
  if (r.response === "accepted") return t.accepted;
  if (r.response === "answered") return t.answered + (r.reason ? ` — ${r.reason}` : "");
  return t.waiting;
}

const DRAFT_POLL_MS = 5_000;
const DRAFT_WATCH_MS = 15 * 60_000;

/** The first names, then "+N" (a group message can go to dozens of people). */
export function names(recipients: Dispatch["recipients"], shown = 6): string {
  const head = recipients.slice(0, shown).map((r) => r.label).join(", ");
  return recipients.length > shown ? `${head} +${recipients.length - shown}` : head;
}

/**
 * A Telegram task or meeting notice. A draft shows the exact text people will receive and is
 * sent only on "Send" (or the owner's "ha" in chat); afterwards the card shows the server's
 * delivery result and each person's answer, never an assumed one.
 */
export function DispatchCard({ dispatch: initial }: { dispatch: Dispatch }) {
  const { m, f } = useI18n();
  const t = m.dispatch;
  const [dispatch, setDispatch] = useState(initial);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [note, setNote] = useState<string | null>(null);
  const status = {
    draft: t.statuses.draft,
    sending: t.statuses.sending,
    sent: t.statuses.sent,
    partly_sent: t.statuses.partlySent,
    failed: t.statuses.failed,
    cancelled: t.statuses.cancelled,
  }[dispatch.status];
  const sent = dispatch.status === "sent" || dispatch.status === "partly_sent";
  const isDraft = dispatch.status === "draft";

  // A draft can be sent or replaced elsewhere (the owner's "ha" in Live Talk, a newer request):
  // follow the server so a stale "Send" button does not stay on screen.
  useEffect(() => {
    if (!isDraft) return;
    const until = Date.now() + DRAFT_WATCH_MS;
    const timer = window.setInterval(() => {
      if (Date.now() > until) return window.clearInterval(timer);
      if (document.visibilityState !== "visible") return;
      api
        .dispatch(dispatch.id)
        .then((next) => {
          if (next.status !== "draft") setDispatch(next);
        })
        .catch(() => undefined);
    }, DRAFT_POLL_MS);
    return () => window.clearInterval(timer);
  }, [dispatch.id, isDraft]);
  const Icon =
    dispatch.kind === "meeting" ? CalendarClock : dispatch.kind === "question" ? MessageCircleQuestionMark : ClipboardList;

  async function act(run: () => Promise<Dispatch | null>, done?: string) {
    setBusy(true);
    setError(null);
    setNote(null);
    try {
      const next = await run();
      if (next) setDispatch(next);
      if (done) setNote(done);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="mt-3 rounded-xl border border-line bg-surface-raised p-3 text-sm" data-testid="dispatch-card">
      <div className="flex flex-wrap items-center gap-2">
        <Icon size={16} className="text-accent" aria-hidden />
        <span className="font-medium">{t[dispatch.kind]}</span>
        <span
          className={`rounded-full px-2 py-0.5 text-xs ${dispatch.status === "sent" ? "bg-success/15 text-success" : dispatch.status === "draft" ? "bg-accent/10 text-accent" : "bg-danger/10 text-danger"}`}
          data-testid="dispatch-status"
        >
          {status}
        </span>
      </div>
      <p className="mt-1 text-xs text-ink-muted">{f(t.to, { names: names(dispatch.recipients) })}</p>
      <p className="mt-2 whitespace-pre-wrap rounded-lg bg-surface px-3 py-2 text-ink-soft" data-testid="dispatch-preview">
        {dispatch.preview}
      </p>
      <p className="mt-1 text-xs text-ink-faint">
        {dispatch.status === "draft"
          ? t.voiceNote
          : dispatch.voice === "sent"
            ? t.voiceSent
            : dispatch.voice === "failed"
              ? f(t.voiceFailed, { error: dispatch.voice_error })
              : null}
      </p>
      {sent ? (
        <>
          <p className="mt-2 text-xs font-medium" data-testid="dispatch-counts">
            {dispatch.kind === "meeting"
              ? f(t.meetingCounts, { attending: dispatch.counts.attending, declined: dispatch.counts.declined, waiting: dispatch.counts.waiting })
              : dispatch.kind === "question"
                ? f(t.questionCounts, { answered: dispatch.counts.answered, waiting: dispatch.counts.waiting })
                : f(t.taskCounts, { accepted: dispatch.counts.accepted, waiting: dispatch.counts.waiting })}
          </p>
          <ul className="mt-1 space-y-0.5 text-xs">
            {dispatch.recipients.map((r) => (
              <li key={r.label}>
                <span className="text-ink">{r.label}</span> <span className="text-ink-muted">— {answerLabel(r, t)}</span>
              </li>
            ))}
          </ul>
        </>
      ) : null}
      {error ? <p className="mt-1 text-xs text-danger">{error}</p> : null}
      {note ? <p className="mt-1 text-xs text-success">{note}</p> : null}
      <div className="mt-2 flex flex-wrap gap-2">
        {dispatch.status === "draft" ? (
          <>
            <Button
              size="sm"
              disabled={busy}
              onClick={() => {
                if (!window.confirm(f(t.confirmSend, { count: dispatch.recipients.length }))) return;
                void act(() => api.sendDispatch(dispatch.id));
              }}
              data-testid="dispatch-send"
            >
              <Send size={14} /> {busy ? t.sending : t.send}
            </Button>
            <Button size="sm" variant="ghost" disabled={busy} onClick={() => void act(() => api.cancelDispatch(dispatch.id))}>
              <X size={14} /> {t.cancel}
            </Button>
          </>
        ) : null}
        {sent ? (
          <>
            <Button size="sm" variant="ghost" disabled={busy} onClick={() => void act(() => api.dispatch(dispatch.id))}>
              <RefreshCw size={14} /> {t.refresh}
            </Button>
            <Button
              size="sm"
              variant="secondary"
              disabled={busy}
              onClick={() => void act(async () => (await api.sendDispatchReport(dispatch.id), null), t.reportSent)}
              data-testid="dispatch-report"
            >
              <FileText size={14} /> {t.report}
            </Button>
          </>
        ) : null}
      </div>
    </div>
  );
}
