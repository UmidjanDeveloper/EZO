"use client";

import type { LanguageCode, RecallHit, RecallKind } from "@ezo/shared";
import { Button, Card, Spinner } from "@ezo/ui";
import { CalendarDays, CheckSquare, Gavel, MessageSquare, Search, type LucideIcon } from "lucide-react";
import Link from "next/link";
import { useState, type FormEvent } from "react";
import { api } from "@/lib/api";
import { useI18n } from "@/lib/i18n/context";
import type { Messages } from "@/lib/i18n/messages";

const ICONS: Record<RecallKind, LucideIcon> = {
  chat: MessageSquare,
  meeting: CalendarDays,
  task: CheckSquare,
  decision: Gavel,
};

const TONES: Record<RecallKind, string> = {
  chat: "bg-sky-500/12 text-sky-600 dark:text-sky-300",
  meeting: "bg-violet-500/12 text-violet-600 dark:text-violet-300",
  task: "bg-amber-500/12 text-amber-700 dark:text-amber-300",
  decision: "bg-emerald-500/12 text-emerald-700 dark:text-emerald-300",
};

/** "What did we agree about X?" across the user's own chats, meetings, tasks and decisions. */
export function RecallSearch() {
  const { m, language } = useI18n();
  const texts = m.recall.search;
  const [query, setQuery] = useState("");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<{ enabled: boolean; hits: RecallHit[] } | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function search(event: FormEvent) {
    event.preventDefault();
    const q = query.trim();
    if (q.length < 2 || busy) return;
    setBusy(true);
    setError(null);
    try {
      setResult(await api.recall(q));
    } catch (reason) {
      setError((reason as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card className="mb-6" data-testid="recall-search">
      <div className="mb-3">
        <h2 className="flex items-center gap-2 text-base font-semibold">
          <Search size={16} className="text-accent" /> {texts.title}
        </h2>
        <p className="mt-0.5 text-sm text-ink-muted">{texts.subtitle}</p>
      </div>
      <form onSubmit={(event) => void search(event)} className="flex gap-2">
        <input
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          placeholder={texts.placeholder}
          aria-label={texts.title}
          maxLength={300}
          className="h-10 min-w-0 flex-1 rounded-xl border border-line bg-surface-2 px-3 text-sm outline-none focus:border-accent"
        />
        <Button type="submit" variant="primary" disabled={busy || query.trim().length < 2}>
          {texts.go}
        </Button>
      </form>
      {busy ? <Spinner className="mt-3" label={m.common.loading} /> : null}
      {error ? <p className="mt-3 text-sm text-danger">{error}</p> : null}
      {result && !busy ? <RecallHits result={result} texts={texts} language={language} /> : null}
    </Card>
  );
}

export function RecallHits({
  result,
  texts,
  language,
}: {
  result: { enabled: boolean; hits: RecallHit[] };
  texts: Messages["recall"]["search"];
  language: LanguageCode;
}) {
  if (!result.enabled) return <p className="mt-3 text-sm text-ink-muted">{texts.off}</p>;
  if (result.hits.length === 0) return <p className="mt-3 text-sm text-ink-muted">{texts.empty}</p>;
  return (
    <ol className="mt-4 flex flex-col gap-2" data-testid="recall-hits">
      {result.hits.map((hit) => {
        const Icon = ICONS[hit.kind] ?? MessageSquare;
        return (
          <li key={`${hit.kind}-${hit.id}`} className="flex gap-3 rounded-xl border border-line bg-surface px-3 py-2.5">
            <span className={`mt-0.5 grid size-8 shrink-0 place-items-center rounded-lg ${TONES[hit.kind] ?? ""}`}>
              <Icon size={15} />
            </span>
            <div className="min-w-0 flex-1">
              <div className="flex flex-wrap items-center gap-x-2 text-xs text-ink-faint">
                <span className="font-medium text-ink-muted">{texts.kinds[hit.kind] ?? hit.kind}</span>
                <span>· {formatDay(hit.on, language)}</span>
              </div>
              <p className="truncate text-sm font-medium">{hit.title}</p>
              <p className="line-clamp-2 text-sm text-ink-muted">{hit.snippet}</p>
            </div>
            <Link href={hit.link} className="self-center text-xs font-medium text-accent hover:underline">
              {texts.open}
            </Link>
          </li>
        );
      })}
    </ol>
  );
}

export function formatDay(on: string, language: LanguageCode): string {
  const date = new Date(on.length === 10 ? `${on}T12:00:00` : on);
  if (Number.isNaN(date.getTime())) return on;
  return date.toLocaleDateString(language === "uz" ? "uz-Latn-UZ" : language, {
    day: "numeric",
    month: "long",
    year: "numeric",
  });
}
