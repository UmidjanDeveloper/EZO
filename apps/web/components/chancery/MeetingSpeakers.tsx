"use client";

import type { MeetingSegment, MeetingSpeaker, MeetingTranscript } from "@ezo/shared";
import { Button, Card, cn, Spinner } from "@ezo/ui";
import { AlertTriangle, AudioLines, ClipboardPaste, ExternalLink, FileAudio, Users } from "lucide-react";
import Link from "next/link";
import { useState, type FormEvent } from "react";
import { api } from "@/lib/api";
import { useI18n } from "@/lib/i18n/context";
import type { Messages } from "@/lib/i18n/messages";
import { format } from "@/lib/i18n/messages";

type Texts = Messages["recall"]["meeting"];
type Mode = "audio" | "paste";

/** Distinct, readable on light and dark surfaces; a speaker keeps its colour everywhere. */
export const SPEAKER_COLOURS = [
  "#0ea5e9",
  "#f59e0b",
  "#10b981",
  "#a855f7",
  "#ef4444",
  "#14b8a6",
  "#ec4899",
  "#84cc16",
  "#6366f1",
  "#f97316",
  "#06b6d4",
  "#eab308",
];

const MAX_NOTES = 30000;

export function defaultName(id: string, texts: Pick<Texts, "speaker">): string {
  const numbered = /^speaker[\s_-]?(\d+)$/i.exec(id.trim());
  // Diarizers number speakers from zero (speaker_0, SPEAKER_00); people count from one.
  return numbered ? format(texts.speaker, { n: Number(numbered[1]) + 1 }) : id;
}

/** "Name: text" lines with the names the user gave, a participants line first. */
export function meetingNotes(
  segments: MeetingSegment[],
  speakers: MeetingSpeaker[],
  names: Record<string, string>,
  texts: Pick<Texts, "speaker">,
): string {
  const nameOf = (id: string) => (names[id]?.trim() || defaultName(id, texts)).replace(/\s+/g, " ").slice(0, 60);
  const lines: string[] = [];
  if (speakers.length > 1) {
    lines.push(
      speakers.map((speaker) => `${nameOf(speaker.id)} (${Math.round(speaker.share * 100)}%)`).join(", "),
      "",
    );
  }
  let previous = "";
  for (const segment of segments) {
    const name = nameOf(segment.speaker);
    if (name === previous && lines.length) lines[lines.length - 1] += ` ${segment.text}`;
    else lines.push(`${name}: ${segment.text}`);
    previous = name;
  }
  return lines.join("\n").slice(0, MAX_NOTES);
}

function clock(seconds: number): string {
  const s = Math.max(0, Math.round(seconds));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

/** Who spoke when: blocks on one strip, by time when the recording has it, else by words. */
export function timeline(segments: MeetingSegment[]): { speaker: string; left: number; width: number }[] {
  const timed = segments.some((segment) => segment.end > 0);
  const spans = segments.map((segment) =>
    timed
      ? { speaker: segment.speaker, from: segment.start, to: Math.max(segment.end, segment.start) }
      : { speaker: segment.speaker, from: 0, to: Math.max(1, segment.text.split(/\s+/).filter(Boolean).length) },
  );
  if (!timed) {
    let at = 0;
    for (const span of spans) {
      const length = span.to;
      span.from = at;
      at += length;
      span.to = at;
    }
  }
  const start = Math.min(...spans.map((span) => span.from), 0);
  const end = Math.max(...spans.map((span) => span.to), 1);
  const total = end - start || 1;
  return spans.map((span) => ({
    speaker: span.speaker,
    left: ((span.from - start) / total) * 100,
    width: Math.max(0.6, ((span.to - span.from) / total) * 100),
  }));
}

/** Devonxona → meetings: a recording (or a pasted transcript) split by speaker, named by the
 * user, then saved as minutes. Every participant must have agreed to the recording. */
export function MeetingSpeakers({ onSaved }: { onSaved: () => void }) {
  const { m } = useI18n();
  const texts = m.recall.meeting;
  const [mode, setMode] = useState<Mode>("audio");
  const [file, setFile] = useState<File | null>(null);
  const [count, setCount] = useState("");
  const [consent, setConsent] = useState(false);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<MeetingTranscript | null>(null);
  const [names, setNames] = useState<Record<string, string>>({});
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState<string | null>(null);

  const ready = mode === "audio" ? Boolean(file) && consent : text.trim().length > 0;

  async function analyse(event: FormEvent) {
    event.preventDefault();
    if (!ready || busy) return;
    setBusy(true);
    setError(null);
    setSaved(null);
    try {
      const transcript =
        mode === "audio" && file
          ? await api.meetingTranscript(file, file.name, { consent, speakers: count ? Number(count) : null })
          : await api.meetingParse(text);
      setResult(transcript);
      setNames({});
    } catch (reason) {
      setError((reason as Error).message || texts.failed);
    } finally {
      setBusy(false);
    }
  }

  async function save() {
    if (!result || saving) return;
    setSaving(true);
    setError(null);
    try {
      const done = await api.localMinutes(meetingNotes(result.segments, result.speakers, names, texts), []);
      setSaved(done.minutes_artifact_id);
      onSaved();
    } catch (reason) {
      setError((reason as Error).message || texts.failed);
    } finally {
      setSaving(false);
    }
  }

  return (
    <Card className="mb-4 overflow-hidden p-0" data-testid="meeting-speakers">
      <div className="border-b border-line bg-gradient-to-r from-accent/10 via-transparent to-violet-500/10 px-5 py-4">
        <h2 className="flex items-center gap-2 text-base font-semibold">
          <AudioLines size={18} className="text-accent" /> {texts.title}
        </h2>
        <p className="mt-1 text-sm text-ink-muted">{texts.subtitle}</p>
      </div>
      <form onSubmit={(event) => void analyse(event)} className="flex flex-col gap-3 px-5 py-4">
        <div className="flex gap-1 rounded-xl border border-line bg-surface-2 p-1 text-sm" role="tablist">
          {(
            [
              ["audio", texts.audio, FileAudio],
              ["paste", texts.paste, ClipboardPaste],
            ] as const
          ).map(([key, label, Icon]) => (
            <button
              key={key}
              type="button"
              role="tab"
              aria-selected={mode === key}
              onClick={() => setMode(key)}
              className={cn(
                "flex flex-1 items-center justify-center gap-1.5 rounded-lg px-3 py-1.5 transition-colors",
                mode === key ? "bg-surface text-ink shadow-sm" : "text-ink-muted hover:text-ink",
              )}
            >
              <Icon size={14} /> {label}
            </button>
          ))}
        </div>
        {mode === "audio" ? (
          <>
            <label className="flex cursor-pointer flex-col items-center gap-1 rounded-xl border-2 border-dashed border-line px-4 py-5 text-center text-sm text-ink-muted hover:border-accent">
              <FileAudio size={22} className="text-accent" />
              <span>{file ? file.name : texts.file}</span>
              <input
                type="file"
                accept="audio/*,.mp3,.m4a,.wav,.webm,.ogg"
                className="sr-only"
                data-testid="meeting-file"
                onChange={(event) => setFile(event.target.files?.[0] ?? null)}
              />
            </label>
            <div className="flex flex-wrap items-center gap-4 text-sm">
              <label className="flex items-center gap-2">
                <Users size={14} className="text-ink-faint" />
                <span>{texts.speakers}</span>
                <select
                  value={count}
                  onChange={(event) => setCount(event.target.value)}
                  className="h-8 rounded-lg border border-line bg-surface-2 px-2"
                >
                  <option value="">—</option>
                  {Array.from({ length: 12 }, (_, i) => i + 1).map((n) => (
                    <option key={n} value={n}>
                      {n}
                    </option>
                  ))}
                </select>
              </label>
              <label className="flex items-center gap-2">
                <input type="checkbox" checked={consent} onChange={(event) => setConsent(event.target.checked)} data-testid="meeting-consent" />
                <span>{texts.consent}</span>
              </label>
            </div>
          </>
        ) : (
          <label className="flex flex-col gap-1.5 text-sm">
            <span className="text-ink-muted">{texts.pasteHint}</span>
            <textarea
              value={text}
              onChange={(event) => setText(event.target.value)}
              rows={6}
              maxLength={60000}
              className="rounded-xl border border-line bg-surface-2 p-3 font-mono text-[13px] outline-none focus:border-accent"
              data-testid="meeting-text"
            />
          </label>
        )}
        <div className="flex items-center gap-3">
          <Button type="submit" variant="primary" disabled={!ready || busy} data-testid="meeting-analyse">
            {busy ? texts.working : texts.analyse}
          </Button>
          {busy ? <Spinner /> : null}
        </div>
        {error ? (
          <p role="alert" className="text-sm text-danger">
            {error}
          </p>
        ) : null}
      </form>
      {result ? (
        <div className="border-t border-line px-5 py-4">
          <SpeakerBoard
            transcript={result}
            names={names}
            texts={texts}
            rename={(id, name) => setNames((current) => ({ ...current, [id]: name }))}
          />
          <div className="mt-4 flex flex-wrap items-center gap-3">
            <Button variant="primary" onClick={() => void save()} disabled={saving || result.segments.length === 0} data-testid="meeting-save">
              {texts.toMinutes}
            </Button>
            {saved ? (
              <span className="inline-flex items-center gap-2 text-sm text-success" role="status">
                {texts.saved}
                <Link href={`/artifacts?open=${saved}`} className="inline-flex items-center gap-1 text-accent hover:underline">
                  <ExternalLink size={12} />
                </Link>
              </span>
            ) : null}
          </div>
        </div>
      ) : null}
    </Card>
  );
}

export function SpeakerBoard({
  transcript,
  names,
  texts,
  rename,
}: {
  transcript: MeetingTranscript;
  names: Record<string, string>;
  texts: Texts;
  rename: (id: string, name: string) => void;
}) {
  const colour = new Map(transcript.speakers.map((speaker, index) => [speaker.id, SPEAKER_COLOURS[index % SPEAKER_COLOURS.length]]));
  const nameOf = (id: string) => names[id]?.trim() || defaultName(id, texts);
  const timed = transcript.segments.some((segment) => segment.end > 0);
  return (
    <div className="flex flex-col gap-4" data-testid="speaker-board">
      {!transcript.diarized ? (
        <p className="flex items-start gap-2 rounded-xl border border-warning/30 bg-warning/10 px-3 py-2 text-sm text-warning">
          <AlertTriangle size={15} className="mt-0.5 shrink-0" /> {texts.notDiarized}
        </p>
      ) : null}
      <ul className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
        {transcript.speakers.map((speaker) => {
          const tint = colour.get(speaker.id);
          const share = Math.round(speaker.share * 100);
          return (
            <li
              key={speaker.id}
              className="rounded-xl border border-line bg-surface-2 p-3"
              style={{ borderLeft: `4px solid ${tint}` }}
              data-testid="speaker-card"
            >
              <div className="flex items-center gap-2">
                <span
                  className="grid size-8 shrink-0 place-items-center rounded-full text-sm font-semibold text-white"
                  style={{ background: tint }}
                  aria-hidden
                >
                  {nameOf(speaker.id).slice(0, 1).toUpperCase()}
                </span>
                <input
                  value={names[speaker.id] ?? ""}
                  placeholder={defaultName(speaker.id, texts)}
                  onChange={(event) => rename(speaker.id, event.target.value)}
                  aria-label={format(texts.nameFor, { id: defaultName(speaker.id, texts) })}
                  maxLength={60}
                  className="h-8 min-w-0 flex-1 rounded-lg border border-transparent bg-transparent px-1.5 text-sm font-medium outline-none hover:border-line focus:border-accent"
                />
              </div>
              <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-line">
                <div className="h-full rounded-full transition-[width] duration-700" style={{ width: `${share}%`, background: tint }} />
              </div>
              <p className="mt-1 text-xs text-ink-faint">{format(texts.talk, { share, words: speaker.words })}</p>
            </li>
          );
        })}
      </ul>
      <div>
        <p className="mb-1.5 text-xs font-medium uppercase tracking-wide text-ink-faint">{texts.timeline}</p>
        <div className="relative h-5 overflow-hidden rounded-full bg-surface-2" data-testid="speaker-timeline">
          {timeline(transcript.segments).map((block, index) => (
            <span
              key={index}
              title={nameOf(block.speaker)}
              className="absolute top-0 h-full"
              style={{ left: `${block.left}%`, width: `${block.width}%`, background: colour.get(block.speaker) }}
            />
          ))}
        </div>
      </div>
      <ol className="flex max-h-96 flex-col gap-1.5 overflow-y-auto pr-1" data-testid="speaker-transcript">
        {transcript.segments.map((segment, index) => (
          <li key={index} className="rounded-lg bg-surface-2 px-3 py-1.5 text-sm" style={{ borderLeft: `3px solid ${colour.get(segment.speaker)}` }}>
            <span className="mr-2 font-semibold" style={{ color: colour.get(segment.speaker) }}>
              {nameOf(segment.speaker)}
            </span>
            {timed ? <span className="mr-2 text-xs tabular-nums text-ink-faint">{clock(segment.start)}</span> : null}
            <span>{segment.text}</span>
          </li>
        ))}
      </ol>
    </div>
  );
}
