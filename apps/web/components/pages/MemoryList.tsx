"use client";

import type { Memory } from "@ezo/shared";
import { Badge } from "@ezo/ui";
import { EyeOff, History, ShieldAlert, Trash2, Undo2 } from "lucide-react";
import { useI18n } from "@/lib/i18n/context";

export function MemoryList({
  memories,
  onDelete,
  onRevert,
  onReveal,
}: {
  memories: Memory[];
  onDelete: (memory: Memory) => void;
  onRevert?: (memory: Memory) => void;
  onReveal?: (memory: Memory) => void;
}) {
  const { m, language } = useI18n();
  const categories = m.memory.categories as Record<string, string>;
  const versions = m.recall.versions;
  const reasonText = (reason: string) =>
    versions.reasons[reason.startsWith("favourite") ? "favourite" : reason] ?? versions.reasons.correction;
  return (
    <ul className="flex flex-col gap-2" data-testid="memory-list">
      {memories.map((memory) => (
        <li key={memory.id} className="flex items-start gap-3 rounded-xl border border-line bg-surface px-4 py-3">
          <div className="min-w-0 flex-1">
            {memory.masked ? (
              <p className="flex flex-wrap items-center gap-2 text-[15px] text-ink-muted" data-testid="memory-masked">
                <EyeOff size={14} /> {m.recall.stepUp.hidden}
                {onReveal ? (
                  <button
                    type="button"
                    onClick={() => onReveal(memory)}
                    className="rounded-lg border border-line px-2 py-0.5 text-xs text-accent hover:bg-accent/10"
                  >
                    {m.recall.stepUp.reveal}
                  </button>
                ) : null}
              </p>
            ) : (
              <p className="break-words text-[15px]">{memory.content}</p>
            )}
            {!memory.masked && memory.history && memory.history.length > 0 ? (
              <MemoryHistoryLine
                memory={memory}
                label={versions.before}
                reason={reasonText(memory.history[memory.history.length - 1].reason)}
                revertLabel={versions.revert}
                onRevert={onRevert}
              />
            ) : null}
            <div className="mt-1.5 flex flex-wrap items-center gap-1.5 text-xs text-ink-faint">
              <Badge tone={memory.memory_type === "project" ? "accent" : "neutral"}>
                {memory.memory_type === "project" ? m.memory.project : m.memory.profile}
              </Badge>
              <Badge>{categories[memory.category] ?? memory.category}</Badge>
              {memory.sensitive ? (
                <Badge tone="warning">
                  <ShieldAlert size={12} /> {m.memory.sensitive}
                </Badge>
              ) : null}
              <span>
                {m.memory.importance}: {Math.round(memory.importance * 100)}%
              </span>
              <span>· {memory.source === "auto" ? m.memory.sourceAuto : m.memory.sourceUser}</span>
              <span>· {new Date(memory.updated_at).toLocaleDateString(language)}</span>
              {memory.history && memory.history.length > 0 ? (
                <Badge tone="accent">
                  <History size={12} /> {versions.updated}
                </Badge>
              ) : null}
            </div>
          </div>
          <button
            type="button"
            onClick={() => onDelete(memory)}
            className="rounded-lg p-1.5 text-ink-faint hover:bg-danger/10 hover:text-danger"
            aria-label={`${m.common.delete}: ${memory.content}`}
          >
            <Trash2 size={16} />
          </button>
        </li>
      ))}
    </ul>
  );
}

/** The text a newer statement replaced, why, and a one-click undo. */
export function MemoryHistoryLine({
  memory,
  label,
  reason,
  revertLabel,
  onRevert,
}: {
  memory: Memory;
  label: string;
  reason: string;
  revertLabel: string;
  onRevert?: (memory: Memory) => void;
}) {
  const last = memory.history?.[memory.history.length - 1];
  if (!last) return null;
  return (
    <div
      className="mt-1.5 flex flex-wrap items-center gap-2 rounded-lg border border-dashed border-line px-2.5 py-1.5 text-xs text-ink-muted"
      data-testid="memory-history"
    >
      <span>
        {label} <s className="text-ink-faint">«{last.content}»</s> <span className="text-ink-faint">({reason})</span>
      </span>
      {onRevert ? (
        <button
          type="button"
          onClick={() => onRevert(memory)}
          className="inline-flex items-center gap-1 rounded-md px-1.5 py-0.5 text-accent hover:bg-accent/10"
        >
          <Undo2 size={12} /> {revertLabel}
        </button>
      ) : null}
    </div>
  );
}
