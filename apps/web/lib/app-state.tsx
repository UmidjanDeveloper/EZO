"use client";

import type { Conversation, SystemStatus, User, UserRole } from "@ezo/shared";
import type { ApiError } from "@ezo/shared";
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { api } from "./api";
import { toApiError as asApiError } from "./use-api-data";

interface AppState {
  status: SystemStatus | null;
  statusError: ApiError | null;
  conversations: Conversation[];
  refreshConversations: () => Promise<void>;
  refreshStatus: () => Promise<void>;
  showDebug: boolean;
  setShowDebug: (value: boolean) => void;
  /** The signed-in account (null until loaded, or when it could not be loaded). */
  me: User | null;
  /** "checking" until /api/me answers; "signed-out" after a 401. */
  auth: "checking" | "signed-in" | "signed-out" | "unknown";
  /** "super_admin" | "hokim" | "user" (menu only; the API enforces roles). */
  role: UserRole;
  /** After the profile page saves: the account as the API returned it. */
  updateMe: (user: User) => void;
}

const AppContext = createContext<AppState | null>(null);


export function AppProvider({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<SystemStatus | null>(null);
  const [statusError, setStatusError] = useState<ApiError | null>(null);
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [showDebug, setShowDebug] = useState(false);
  const [me, setMe] = useState<User | null>(null);
  const [auth, setAuth] = useState<AppState["auth"]>("checking");

  const refreshStatus = useCallback(async () => {
    try {
      setStatus(await api.status());
      setStatusError(null);
    } catch (error) {
      setStatusError(asApiError(error));
    }
  }, []);

  const refreshConversations = useCallback(async () => {
    try {
      setConversations(await api.listConversations());
    } catch (error) {
      setStatusError(asApiError(error));
    }
  }, []);

  // Initial load; later refreshes are triggered by the screens.
  useEffect(() => {
    let cancelled = false;
    // Resolve authentication independently of the sidebar and status requests.
    void api.me().then((user) => {
      if (cancelled) return;
      setMe(user);
      setAuth("signed-in");
    }).catch((error: unknown) => {
      if (!cancelled) setAuth(asApiError(error).status === 401 ? "signed-out" : "unknown");
    });
    void Promise.allSettled([api.status(), api.listConversations()]).then(([statusResult, listResult]) => {
      if (cancelled) return;
      if (statusResult.status === "fulfilled") setStatus(statusResult.value);
      else setStatusError(asApiError(statusResult.reason));
      if (listResult.status === "fulfilled") setConversations(listResult.value);
    });
    return () => {
      cancelled = true;
    };
  }, []);

  // Local mode has one owner and no sign-in: the interface shows everything. The API
  // still enforces roles on every request; this only decides what the menu shows.
  const role: UserRole = status?.auth_mode === "token" ? (me?.role ?? "user") : "super_admin";
  const value = useMemo(
    () => ({ status, statusError, conversations, refreshConversations, refreshStatus, showDebug, setShowDebug, me, auth, role, updateMe: setMe }),
    [status, statusError, conversations, refreshConversations, refreshStatus, showDebug, me, auth, role],
  );
  return <AppContext.Provider value={value}>{children}</AppContext.Provider>;
}

export function useApp(): AppState {
  const value = useContext(AppContext);
  if (!value) throw new Error("useApp must be used inside AppProvider");
  return value;
}
