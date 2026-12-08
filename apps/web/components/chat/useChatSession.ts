"use client";

import type { ChatChannel, LanguageCode, Message, Project } from "@ezo/shared";
import { ApiError } from "@ezo/shared";
import { usePathname, useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import { useApp } from "@/lib/app-state";
import { nextEzoState, SETTLE_AFTER_MS, type EzoEvent, type EzoState } from "@/lib/ezo-state";
import { NEW_CHAT_EVENT } from "@/lib/new-chat";
import { STREAM_INTERRUPTED, type UiMessage } from "./types";

export function fromApi(message: Message): UiMessage {
  return {
    id: message.id,
    role: message.role,
    content: message.content,
    agent: message.agent,
    runId: message.agent_run_id,
    metadata: message.metadata,
    language: (message.language as LanguageCode | null) ?? undefined,
  };
}

/** Longer than the API may run (300 s on Vercel): silence past this means the reply is lost. */
const STREAM_SILENCE_MS = 330_000;

export function errorOf(error: unknown): NonNullable<UiMessage["error"]> {
  if (error instanceof ApiError) return { code: error.code, message: error.message, hint: error.hint };
  return { code: "unknown", message: String(error) };
}

interface Options {
  conversationId?: string;
  projectId?: string;
}

/**
 * State of one conversation: loading history, sending messages and
 * receiving the streamed reply. Shared by typed chat and voice conversation.
 */
export function useChatSession({ conversationId: initialId, projectId }: Options) {
  const { refreshConversations, refreshStatus } = useApp();
  const pathname = usePathname();
  const router = useRouter();

  const [conversationId, setConversationId] = useState<string | undefined>(initialId);
  const [title, setTitle] = useState("");
  const [project, setProject] = useState<Project | null>(null);
  const [libraryId, setLibraryId] = useState<string | null>(null);
  const [libraryName, setLibraryName] = useState<string | null>(null);
  const [messages, setMessages] = useState<UiMessage[]>([]);
  const [loading, setLoading] = useState(Boolean(initialId));
  const [loadError, setLoadError] = useState<UiMessage["error"] | null>(null);
  const [streaming, setStreaming] = useState(false);
  const [presence, setPresence] = useState<EzoState>("idle");
  const abortRef = useRef<AbortController | null>(null);
  // Which screen a reply belongs to. Bumped when the user leaves this conversation
  // ("New chat", another page): a reply still streaming for the old screen keeps going on
  // the server (it is saved there) but never touches this screen, its URL or its state.
  const viewRef = useRef(0);
  useEffect(
    () => () => {
      viewRef.current += 1;
    },
    [],
  );

  const signal = useCallback((event: EzoEvent) => setPresence((current) => nextEzoState(current, event)), []);

  // "Done" and "error" stay visible for a moment, then Optimus returns to idle.
  useEffect(() => {
    const delay = SETTLE_AFTER_MS[presence];
    if (delay === undefined) return;
    const timer = window.setTimeout(() => signal({ type: "settle" }), delay);
    return () => window.clearTimeout(timer);
  }, [presence, signal]);

  // Load an existing conversation.
  useEffect(() => {
    if (!initialId) return;
    let cancelled = false;
    Promise.all([api.getConversation(initialId), api.listMessages(initialId)])
      .then(([conversation, rows]) => {
        if (cancelled) return;
        setTitle(conversation.title);
        setMessages(rows.map(fromApi));
        if (conversation.project_id) {
          api.getProject(conversation.project_id).then(setProject).catch(() => setProject(null));
        }
        if (conversation.library_id) {
          setLibraryId(conversation.library_id);
          api
            .knowledgeLibrary(conversation.library_id)
            .then((lib) => setLibraryName(lib.name))
            .catch(() => setLibraryName(null));
        } else {
          setLibraryId(null);
          setLibraryName(null);
        }
      })
      .catch((error: unknown) => {
        if (cancelled) return;
        if (error instanceof ApiError && error.status === 404) {
          // Deleted (maybe on another device) or not this account's: open a new chat
          // instead of a dead page whose text and voice both fail.
          void refreshConversations();
          router.replace("/");
          return;
        }
        setLoadError(errorOf(error));
      })
      .finally(() => !cancelled && setLoading(false));
    return () => {
      cancelled = true;
    };
  }, [initialId, refreshConversations, router]);

  // A chat started inside a project.
  useEffect(() => {
    if (!projectId || initialId) return;
    api.getProject(projectId).then(setProject).catch(() => setProject(null));
  }, [projectId, initialId]);

  // "New chat": a reply still streaming for the old conversation is let go (the server
  // finishes and saves it there) and this screen starts empty.
  const startFresh = useCallback(() => {
    viewRef.current += 1;
    abortRef.current = null;
    setStreaming(false);
    setPresence("idle");
    setConversationId(undefined);
    setMessages([]);
    setTitle("");
    setLibraryId(null);
    setLibraryName(null);
  }, []);

  // The button may be pressed while this view is already at "/" (no path change).
  useEffect(() => {
    if (initialId) return;
    window.addEventListener(NEW_CHAT_EVENT, startFresh);
    return () => window.removeEventListener(NEW_CHAT_EVENT, startFresh);
  }, [initialId, startFresh]);

  // "New chat" navigates back to "/" while this view may still be mounted (the URL
  // was switched to /chat/<id> with history.replaceState). Reset when the path
  // changes back to "/" — tracked during render, per React's guidance.
  const [lastPathname, setLastPathname] = useState(pathname);
  if (pathname !== lastPathname) {
    setLastPathname(pathname);
    if (pathname === "/" && !initialId) {
      viewRef.current += 1;
      abortRef.current = null;
      setStreaming(false);
      setConversationId(undefined);
      setMessages([]);
      setTitle("");
      setLibraryId(null);
      setLibraryName(null);
    }
  }

  const selectLibrary = useCallback(
    async (id: string, name: string) => {
      setLibraryId(id);
      setLibraryName(name);
      if (conversationId) {
        await api.updateConversation(conversationId, { library_id: id });
        void refreshConversations();
      }
    },
    [conversationId, refreshConversations],
  );

  const clearLibrary = useCallback(
    async () => {
      setLibraryId(null);
      setLibraryName(null);
      if (conversationId) {
        await api.updateConversation(conversationId, { library_id: null });
        void refreshConversations();
      }
    },
    [conversationId, refreshConversations],
  );

  const updateLast = useCallback((patch: (message: UiMessage) => UiMessage) => {
    setMessages((current) => {
      if (current.length === 0) return current;
      const next = current.slice();
      next[next.length - 1] = patch(next[next.length - 1]!);
      return next;
    });
  }, []);

  /** Send a message; resolves with the final assistant message (or null if stopped). */
  const send = useCallback(
    async (
      text: string,
      channel: ChatChannel = "text",
      options: {
        speechSeconds?: number | null;
        /** Language the recogniser heard; the server uses it when the words are ambiguous. */
        languageHint?: LanguageCode | null;
        attachments?: { id: string; name: string }[];
      } = {},
    ): Promise<UiMessage | null> => {
      if (streaming) return null;
      const controller = new AbortController();
      abortRef.current = controller;
      const view = viewRef.current;
      const live = () => view === viewRef.current;
      const startedAt = window.location.pathname;
      setStreaming(true);
      signal({ type: "send" });
      setMessages((current) => [
        ...current,
        {
          id: `local-user-${Date.now()}`,
          role: "user",
          content: text,
          metadata: {
            channel,
            ...(options.attachments?.length
              ? {
                  attachments: options.attachments.map((a) => a.id),
                  attachment_names: options.attachments.map((a) => a.name),
                }
              : {}),
          },
        },
        { id: `local-assistant-${Date.now()}`, role: "assistant", content: "", streaming: true },
      ]);

      let final: UiMessage | null = null;
      // A reply always ends with "done" or "error". A stream that closes without either, or
      // goes silent longer than the server may run, is shown as interrupted (never "thinking"
      // forever).
      let ended = false;
      let silent = false;
      let watchdog = setTimeout(() => {
        silent = true;
        controller.abort();
      }, STREAM_SILENCE_MS);
      const interrupted = () =>
        updateLast((message) => ({ ...message, streaming: false, error: { code: STREAM_INTERRUPTED, message: "" } }));
      try {
        const stream = api.streamChat(
          {
            message: text,
            conversation_id: conversationId ?? null,
            project_id: conversationId ? null : projectId,
            library_id: libraryId,
            channel,
            speech_seconds: channel === "voice" ? (options.speechSeconds ?? null) : null,
            ...(channel === "voice" && options.languageHint ? { language_hint: options.languageHint } : {}),
            ...(options.attachments?.length ? { attachments: options.attachments.map((a) => a.id) } : {}),
          },
          controller.signal,
        );
        for await (const event of stream) {
          clearTimeout(watchdog);
          watchdog = setTimeout(() => {
            silent = true;
            controller.abort();
          }, STREAM_SILENCE_MS);
          if (event.type === "done" || event.type === "error") ended = true;
          if (!live()) continue; // the user left: let the server finish, show nothing here
          if (event.type === "meta") {
            const meta = event.data;
            if (!conversationId) {
              setConversationId(meta.conversation_id);
              setTitle(meta.conversation_title);
              // Only the screen that sent the message may name it in the address bar.
              if (window.location.pathname === startedAt) {
                window.history.replaceState(null, "", `/chat/${meta.conversation_id}`);
              }
            }
            if (meta.library_id !== undefined) {
              setLibraryId(meta.library_id);
              if (meta.library_name) setLibraryName(meta.library_name);
            }
            updateLast((message) => ({ ...message, agent: meta.agent, runId: meta.run_id, language: meta.language }));
          } else if (event.type === "activity") {
            signal({ type: "activity", stage: event.data.stage });
          } else if (event.type === "delta") {
            signal({ type: "delta" });
            const chunk = event.data.text;
            updateLast((message) => ({ ...message, content: message.content + chunk }));
          } else if (event.type === "done") {
            signal({ type: "done" });
            final = { ...fromApi(event.data.message), streaming: false };
            const done = final;
            updateLast(() => done);
          } else {
            const error = event.data;
            signal({ type: "error" });
            final = null;
            updateLast((message) => ({ ...message, streaming: false, error, runId: error.run_id }));
            // A provider failure updates what the status screen knows (e.g. a rejected key).
            if (error.code === "all_providers_failed") void refreshStatus();
          }
        }
        if (!ended && live()) {
          signal({ type: "error" });
          interrupted();
        }
      } catch (error) {
        if (live() && silent) {
          signal({ type: "error" });
          interrupted();
        } else if (live() && !controller.signal.aborted) {
          signal({ type: "error" });
          updateLast((message) => ({ ...message, streaming: false, error: errorOf(error) }));
        }
      } finally {
        clearTimeout(watchdog);
        if (live()) {
          signal({ type: "stopped" });
          updateLast((message) => ({ ...message, streaming: false }));
          setStreaming(false);
          abortRef.current = null;
        }
        void refreshConversations();
      }
      return live() ? final : null;
    },
    [conversationId, libraryId, projectId, refreshConversations, refreshStatus, signal, streaming, updateLast],
  );

  const stop = useCallback(() => abortRef.current?.abort(), []);

  // Live voice answers through the server in this same conversation. The first voice turn
  // of a new chat names it; every turn reloads the saved messages so the chat shows them.
  const followVoice = useCallback(
    (id: string) => {
      if (conversationId && conversationId !== id) return;
      const view = viewRef.current;
      if (!conversationId) {
        setConversationId(id);
        if (window.location.pathname === "/") window.history.replaceState(null, "", `/chat/${id}`);
      }
      Promise.all([api.getConversation(id), api.listMessages(id)])
        .then(([conversation, rows]) => {
          if (viewRef.current !== view) return;
          setTitle(conversation.title);
          setMessages(rows.map(fromApi));
        })
        .catch(() => undefined);
      void refreshConversations();
    },
    [conversationId, refreshConversations],
  );

  return {
    conversationId,
    title,
    project,
    libraryId,
    libraryName,
    selectLibrary,
    clearLibrary,
    messages,
    loading,
    loadError,
    streaming,
    presence,
    send,
    stop,
    followVoice,
  };
}
