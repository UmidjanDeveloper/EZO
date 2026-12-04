"use client";

import type { Conversation } from "@ezo/shared";
import { cn } from "@ezo/ui";
import { Archive, ArchiveRestore, MoreHorizontal, Pencil, Pin, PinOff, Trash2 } from "lucide-react";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { useI18n } from "@/lib/i18n/context";
import { format } from "@/lib/i18n/messages";

export type ConversationAction =
  | { kind: "rename"; title: string }
  | { kind: "pin"; on: boolean }
  | { kind: "archive"; on: boolean }
  | { kind: "delete" };

/**
 * One row of the history with its "⋯" menu: pin, rename, archive and delete. The menu
 * button is always visible on touch screens (there is no hover there) and on hover or
 * focus elsewhere.
 */
export function ConversationItem({
  conversation,
  active,
  onNavigate,
  onAction,
}: {
  conversation: Conversation;
  active: boolean;
  onNavigate?: () => void;
  onAction: (action: ConversationAction) => Promise<void>;
}) {
  const { m } = useI18n();
  const t = m.chatMenu;
  const [open, setOpen] = useState(false);
  const [renaming, setRenaming] = useState(false);
  const [title, setTitle] = useState(conversation.title);
  const [busy, setBusy] = useState(false);
  const box = useRef<HTMLLIElement>(null);
  const pinned = Boolean(conversation.pinned_at);
  const archived = Boolean(conversation.archived_at);

  useEffect(() => {
    if (!open) return;
    const close = (event: Event) => {
      if (!box.current?.contains(event.target as Node)) setOpen(false);
    };
    const escape = (event: KeyboardEvent) => event.key === "Escape" && setOpen(false);
    document.addEventListener("pointerdown", close);
    document.addEventListener("keydown", escape);
    return () => {
      document.removeEventListener("pointerdown", close);
      document.removeEventListener("keydown", escape);
    };
  }, [open]);

  async function run(action: ConversationAction) {
    setOpen(false);
    if (action.kind === "delete" && !window.confirm(format(t.confirmDelete, { title: conversation.title }))) return;
    setBusy(true);
    try {
      await onAction(action);
      if (action.kind === "rename") setRenaming(false);
    } catch {
      window.alert(t.failed);
    } finally {
      setBusy(false);
    }
  }

  if (renaming) {
    return (
      <li ref={box}>
        <form
          className="flex items-center gap-1 rounded-lg bg-surface-2 p-1"
          onSubmit={(event) => {
            event.preventDefault();
            const next = title.trim();
            if (next && next !== conversation.title) void run({ kind: "rename", title: next.slice(0, 200) });
            else setRenaming(false);
          }}
        >
          <input
            autoFocus
            value={title}
            maxLength={200}
            onChange={(event) => setTitle(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Escape") {
                setTitle(conversation.title);
                setRenaming(false);
              }
            }}
            aria-label={t.rename}
            data-testid="conversation-rename-input"
            className="min-w-0 flex-1 rounded-md border border-line bg-surface px-2 py-1.5 text-base sm:text-sm"
          />
          <button
            type="submit"
            disabled={busy}
            className="rounded-md bg-accent px-2 py-1.5 text-xs font-medium text-white disabled:opacity-60"
          >
            {t.save}
          </button>
        </form>
      </li>
    );
  }

  const items: { key: string; label: string; icon: typeof Pin; action: ConversationAction | "rename"; danger?: boolean }[] = [
    ...(archived
      ? []
      : [
          { key: "pin", label: pinned ? t.unpin : t.pin, icon: pinned ? PinOff : Pin, action: { kind: "pin", on: !pinned } as const },
          { key: "rename", label: t.rename, icon: Pencil, action: "rename" as const },
        ]),
    {
      key: "archive",
      label: archived ? t.unarchive : t.archive,
      icon: archived ? ArchiveRestore : Archive,
      action: { kind: "archive", on: !archived },
    },
    { key: "delete", label: t.delete, icon: Trash2, action: { kind: "delete" }, danger: true },
  ];

  return (
    <li ref={box} className="group relative" data-testid="conversation-item">
      <Link
        href={`/chat/${conversation.id}`}
        onClick={onNavigate}
        className={cn(
          "flex items-center gap-1.5 truncate rounded-lg py-2 pl-2.5 pr-9 text-sm transition-colors",
          active ? "bg-surface-2 text-ink" : "text-ink-muted hover:bg-surface-2/60 hover:text-ink",
          busy && "opacity-60",
        )}
        title={conversation.title}
      >
        {pinned ? <Pin size={12} className="shrink-0 text-accent" aria-hidden /> : null}
        <span className="truncate">{conversation.title}</span>
      </Link>
      <button
        type="button"
        onClick={() => setOpen((value) => !value)}
        aria-label={`${t.open}: ${conversation.title}`}
        aria-haspopup="menu"
        aria-expanded={open}
        data-testid="conversation-menu"
        className={cn(
          "absolute right-1 top-1/2 -translate-y-1/2 rounded-md p-1.5 text-ink-faint transition-opacity hover:bg-surface hover:text-ink",
          "focus:opacity-100 group-hover:opacity-100 [@media(hover:hover)]:opacity-0",
          open && "opacity-100 [@media(hover:hover)]:opacity-100",
        )}
      >
        <MoreHorizontal size={16} />
      </button>
      {open ? (
        <div
          role="menu"
          className="absolute right-1 top-full z-30 mt-1 w-52 overflow-hidden rounded-xl border border-line bg-surface p-1 shadow-xl"
        >
          {items.map(({ key, label, icon: Icon, action, danger }) => (
            <button
              key={key}
              type="button"
              role="menuitem"
              data-testid={`conversation-${key}`}
              onClick={() => {
                if (action === "rename") {
                  setOpen(false);
                  setTitle(conversation.title);
                  setRenaming(true);
                } else void run(action);
              }}
              className={cn(
                "flex w-full items-center gap-2.5 rounded-lg px-2.5 py-2.5 text-left text-sm transition-colors hover:bg-surface-2",
                danger ? "text-danger" : "text-ink",
              )}
            >
              <Icon size={16} />
              {label}
            </button>
          ))}
        </div>
      ) : null}
    </li>
  );
}
