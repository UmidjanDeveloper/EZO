import type { LanguageCode, MessageMetadata } from "@ezo/shared";
import { CalendarDays, CheckSquare, Gavel, History, MessageSquare, type LucideIcon } from "lucide-react";
import Link from "next/link";
import { formatDay } from "@/components/pages/RecallSearch";
import type { Messages } from "@/lib/i18n/messages";
import { format } from "@/lib/i18n/messages";

const ICONS: Record<string, LucideIcon> = {
  chat: MessageSquare,
  meeting: CalendarDays,
  task: CheckSquare,
  decision: Gavel,
};

/** Under an answer: which stale memories it replaced, and which of the user's own earlier
 * records (chats, meetings, tasks, decisions) it was given — each a link back to its place. */
export function MemoryNotes({
  metadata,
  texts,
  language,
}: {
  metadata: Pick<MessageMetadata, "memories_updated" | "recalled"> | undefined;
  texts: Messages["recall"];
  language: LanguageCode;
}) {
  const updated = metadata?.memories_updated ?? [];
  const recalled = metadata?.recalled ?? [];
  if (!updated.length && !recalled.length) return null;
  return (
    <div className="mt-2 flex flex-col gap-2" data-testid="memory-notes">
      {updated.map((item) => (
        <p
          key={item.id}
          className="flex items-start gap-1.5 rounded-lg border border-accent/25 bg-accent/5 px-2.5 py-1.5 text-xs text-ink-muted"
        >
          <History size={13} className="mt-0.5 shrink-0 text-accent" />
          <span>{format(texts.chat.updated, { before: item.previous, after: item.content })}</span>
        </p>
      ))}
      {recalled.length ? (
        <div>
          <p className="mb-1 text-[11px] font-medium uppercase tracking-wide text-ink-faint">{texts.chat.recalled}</p>
          <ul className="flex flex-wrap gap-1.5">
            {recalled.map((hit) => {
              const Icon = ICONS[hit.kind] ?? MessageSquare;
              return (
                <li key={`${hit.kind}-${hit.id}`}>
                  <Link
                    href={hit.link}
                    title={hit.snippet}
                    className="inline-flex max-w-[260px] items-center gap-1.5 rounded-full border border-line bg-surface-2 px-2.5 py-1 text-xs hover:border-accent hover:text-accent"
                  >
                    <Icon size={12} className="shrink-0" />
                    <span className="truncate">{hit.title}</span>
                    <span className="shrink-0 text-ink-faint">· {formatDay(hit.on, language)}</span>
                  </Link>
                </li>
              );
            })}
          </ul>
        </div>
      ) : null}
    </div>
  );
}
