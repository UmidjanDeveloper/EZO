"use client";

import type { Conversation } from "@ezo/shared";
import { cn } from "@ezo/ui";
import {
  Archive,
  Bot,
  Brain,
  CalendarClock,
  ChevronDown,
  FileSpreadsheet,
  FileStack,
  FolderKanban,
  Inbox,
  Landmark,
  Layers,
  LogOut,
  Map as MapIcon,
  PanelLeftClose,
  Plus,
  Presentation,
  ScrollText,
  ShieldCheck,
  Stethoscope,
  Wrench,
} from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useState } from "react";
import { api, storedToken } from "@/lib/api";
import { useApp } from "@/lib/app-state";
import { announceNewChat } from "@/lib/new-chat";
import { initials, useAvatarUrl } from "@/lib/avatar";
import { canSee, showsToolBar } from "@/lib/roles";
import { useI18n } from "@/lib/i18n/context";
import { EzoLogo } from "../brand/EzoLogo";
import { ConversationItem, type ConversationAction } from "./ConversationItem";

/** Conversation history: the primary navigation for Hamroh OS. */
export function HistoryPanel({ onNavigate, onClose }: { onNavigate?: () => void; onClose?: () => void }) {
  const { m } = useI18n();
  const pathname = usePathname();
  const router = useRouter();
  const { conversations, refreshConversations, status, me, role } = useApp();
  const avatar = useAvatarUrl(me);

  async function signOut() {
    try {
      await api.logout();
    } catch {
      // The session may already be gone; forgetting the token is what matters.
    }
    storedToken.set("");
    window.location.replace(`${window.location.origin}/login`);
  }

  const [archiveOpen, setArchiveOpen] = useState(false);
  const [archived, setArchived] = useState<Conversation[] | null>(null);

  async function loadArchive() {
    setArchived(await api.listArchivedConversations());
  }

  async function toggleArchive() {
    const next = !archiveOpen;
    setArchiveOpen(next);
    if (next) {
      try {
        await loadArchive();
      } catch {
        setArchived([]);
      }
    }
  }

  async function act(id: string, action: ConversationAction) {
    if (action.kind === "delete") await api.deleteConversation(id);
    else if (action.kind === "rename") await api.updateConversation(id, { title: action.title });
    else if (action.kind === "pin") await api.updateConversation(id, { pinned: action.on });
    else await api.updateConversation(id, { archived: action.on });
    await Promise.all([refreshConversations(), archiveOpen || action.kind === "archive" ? loadArchive() : null]);
    if (action.kind === "delete" && pathname === `/chat/${id}`) router.push("/");
  }

  const footer = [
    { href: "/artifacts", label: m.nav.artifacts, icon: Layers },
    { href: "/student", label: "Student", icon: FileStack },
    { href: "/presentations", label: m.nav.presentations, icon: Presentation },
    { href: "/office", label: m.nav.office, icon: FileSpreadsheet },
    { href: "/knowledge", label: m.nav.knowledge, icon: FileStack },
    { href: "/memory", label: m.nav.memory, icon: Brain },
    { href: "/projects", label: m.nav.projects, icon: FolderKanban },
    { href: "/district", label: m.nav.district, icon: Landmark },
    { href: "/decisions", label: m.nav.decisions, icon: ScrollText },
    { href: "/twin", label: m.nav.twin, icon: MapIcon },
    { href: "/chancery", label: m.nav.chancery, icon: Inbox },
    { href: "/schedule", label: m.nav.schedule, icon: CalendarClock },
    { href: "/skills", label: m.nav.skills, icon: Wrench },
    { href: "/jarvis", label: m.nav.jarvis ?? "JARVIS", icon: Bot },
    { href: "/doctor", label: m.nav.doctor, icon: Stethoscope },
    { href: "/admin", label: m.nav.admin, icon: ShieldCheck },
  ].filter(
    (item) =>
      canSee(role, item.href) &&
      (status?.deployment_profile !== "free-beta" ||
      !["/student", "/presentations", "/knowledge", "/jarvis", "/admin", "/district", "/twin", "/decisions", "/chancery", "/schedule", "/skills", "/doctor"].includes(item.href)),
  );

  return (
    <nav className="flex h-full flex-col gap-3 p-3" aria-label={m.nav.history}>
      <div className="flex items-center justify-between px-1">
        <Link
          href="/"
          onClick={() => {
            announceNewChat();
            onNavigate?.();
          }}
          className="flex items-center gap-2"
        >
          <EzoLogo size={30} />
          <span className="text-base font-semibold tracking-[0.25em]">HAMROH</span>
        </Link>
        {onClose ? (
          <button
            type="button"
            onClick={onClose}
            aria-label={m.nav.closeHistory}
            title={m.nav.closeHistory}
            className="rounded-lg p-1.5 text-ink-faint transition-colors hover:bg-surface-2 hover:text-ink"
          >
            <PanelLeftClose size={18} />
          </button>
        ) : null}
      </div>

      <Link
        href="/"
        onClick={() => {
          announceNewChat();
          onNavigate?.();
        }}
        className="flex h-10 items-center gap-2 rounded-xl border border-line bg-surface px-3 text-sm font-medium transition-colors hover:border-accent/50"
        data-testid="new-chat"
      >
        <Plus size={16} className="text-accent" />
        {m.common.newChat}
      </Link>

      {!showsToolBar(role) && canSee(role, "/district") ? (
        // The hokim has no tool row: the hokimiyat's projects stay one click away.
        <Link
          href="/district"
          onClick={onNavigate}
          aria-current={pathname.startsWith("/district") ? "page" : undefined}
          className={cn(
            "flex h-10 items-center gap-2 rounded-xl border border-line bg-surface px-3 text-sm font-medium transition-colors hover:border-accent/50",
            pathname.startsWith("/district") && "border-accent/50",
          )}
          data-testid="hokim-projects"
        >
          <Landmark size={16} className="text-accent" />
          {m.nav.district}
        </Link>
      ) : null}

      <div className="min-h-0 flex-1 overflow-y-auto">
        {conversations.length === 0 ? (
          <>
            <p className="px-2 pb-1.5 text-xs font-medium uppercase tracking-wider text-ink-faint">{m.nav.history}</p>
            <p className="px-2 text-sm text-ink-faint">{m.common.noConversations}</p>
          </>
        ) : (
          <div data-testid="conversation-list">
            {[
              { key: "pinned", label: m.chatMenu.pinned, rows: conversations.filter((c) => c.pinned_at) },
              { key: "recent", label: m.nav.history, rows: conversations.filter((c) => !c.pinned_at) },
            ]
              .filter((group) => group.rows.length > 0)
              .map((group) => (
                <section key={group.key} className="pb-2" data-testid={`conversations-${group.key}`}>
                  <p className="px-2 pb-1.5 text-xs font-medium uppercase tracking-wider text-ink-faint">{group.label}</p>
                  <ul className="flex flex-col gap-0.5">
                    {group.rows.map((conversation) => (
                      <ConversationItem
                        key={conversation.id}
                        conversation={conversation}
                        active={pathname === `/chat/${conversation.id}`}
                        onNavigate={onNavigate}
                        onAction={(action) => act(conversation.id, action)}
                      />
                    ))}
                  </ul>
                </section>
              ))}
          </div>
        )}

        <section className="pt-1">
          <button
            type="button"
            onClick={() => void toggleArchive()}
            aria-expanded={archiveOpen}
            data-testid="archive-toggle"
            className="flex w-full items-center gap-2 rounded-lg px-2 py-2 text-xs font-medium uppercase tracking-wider text-ink-faint transition-colors hover:bg-surface-2/60 hover:text-ink"
          >
            <Archive size={14} />
            <span className="flex-1 text-left">{m.chatMenu.archived}</span>
            <ChevronDown size={14} className={cn("transition-transform", archiveOpen && "rotate-180")} />
          </button>
          {archiveOpen ? (
            archived === null ? null : archived.length === 0 ? (
              <p className="px-2 py-1 text-sm text-ink-faint">{m.chatMenu.noArchived}</p>
            ) : (
              <ul className="flex flex-col gap-0.5" data-testid="archived-list">
                {archived.map((conversation) => (
                  <ConversationItem
                    key={conversation.id}
                    conversation={conversation}
                    active={pathname === `/chat/${conversation.id}`}
                    onNavigate={onNavigate}
                    onAction={(action) => act(conversation.id, action)}
                  />
                ))}
              </ul>
            )
          ) : null}
        </section>
      </div>

      {showsToolBar(role) ? (
      <div className="flex flex-wrap items-center justify-around gap-0.5 border-t border-line pt-2" data-testid="tool-bar">
        {footer.map(({ href, label, icon: Icon }) => (
          <Link
            key={href}
            href={href}
            onClick={onNavigate}
            aria-label={label}
            title={label}
            aria-current={pathname.startsWith(href) ? "page" : undefined}
            className={cn(
              "rounded-lg p-2 transition-colors hover:bg-surface-2 hover:text-ink",
              pathname.startsWith(href) ? "text-accent" : "text-ink-faint",
            )}
          >
            <Icon size={18} />
          </Link>
        ))}
      </div>
      ) : null}

      {status?.auth_mode === "token" && me ? (
        <div className="flex items-center gap-2 border-t border-line px-1 pt-2" data-testid="signed-in-user">
          <Link
            href="/profile"
            onClick={onNavigate}
            title={m.auth.myProfile}
            className="flex min-w-0 flex-1 items-center gap-2 rounded-lg p-1 transition-colors hover:bg-surface-2"
            data-testid="to-profile"
          >
            {avatar ? (
              // eslint-disable-next-line @next/next/no-img-element -- a local object URL, not a remote image
              <img src={avatar} alt="" className="h-8 w-8 shrink-0 rounded-full object-cover" />
            ) : (
              <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-surface-2 text-xs font-semibold text-ink-muted">
                {initials(me)}
              </span>
            )}
            <span className="min-w-0 flex-1">
              <span className="block truncate text-sm font-medium">{me.display_name}</span>
              <span className="block truncate text-xs text-ink-faint">{m.auth.roles[role]}</span>
            </span>
          </Link>
          <button
            type="button"
            onClick={() => void signOut()}
            aria-label={m.auth.logout}
            title={m.auth.logout}
            className="rounded-lg p-2 text-ink-faint transition-colors hover:bg-surface-2 hover:text-ink"
          >
            <LogOut size={16} />
          </button>
        </div>
      ) : null}
    </nav>
  );
}

