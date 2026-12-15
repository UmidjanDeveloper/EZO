/**
 * Typed client for the Hamroh API. Works in the browser and in Node.
 */

import { SseParser } from "./sse";
import type {
  DoctorChange,
  DoctorChangeKind,
  DoctorOverview,
  DoctorSelfTest,
  MorningBrief,
  TwinFeatureImport,
  TwinObservationImport,
  TwinOverview,
  AgentRun,
  KnowledgeLibrary,
  LearnedSource,
  LearnedSourceDetail,
  LearnSourceRequest,
  LibraryCapabilityReport,
  SourceCapabilityAnalysis,
  OrganizationFile,
  OrganizationProfile,
  OrganizationProfileInput,
  WritingDocumentType,
  Artifact,
  ArtifactDetail,
  ArtifactType,
  ChatRequestBody,
  ChatStreamEvent,
  Conversation,
  KnowledgeDocument,
  KnowledgeDocumentDetail,
  KnowledgeOverview,
  KnowledgeSearchResult,
  KnowledgeUploadResult,
  Memory,
  MeetingTranscript,
  RecallResult,
  StepUpMethod,
  StepUpStatus,
  MemoryCategory,
  Message,
  Preferences,
  Project,
  Story,
  StorySummary,
  SystemStatus,
  User,
  VoiceStatus,
  LanguageCode,
  RealtimeElevenLabsSession,
  RealtimeGeminiSession,
  RealtimeOpenAISession,
  RealtimeToolResult,
  RealtimeTurnResult,
  VoiceTranscript,
  CareerProfile,
  GlossaryTerm,
  GlossaryTermInput,
  TranslateRequest,
  TranslateResult,
  TransliterateResult,
  Appeal,
  GovMeeting,
  GovTask,
  DecisionInfo,
  DecisionWatchInfo,
  ScheduledJobInfo,
  ScheduledRunInfo,
  ScheduleKind,
  SkillDetail,
  SkillSummary,
  Dispatch,
  DistrictChannels,
  DistrictMember,
  DistrictNotice,
  DistrictPerson,
  DistrictProject,
  DistrictProjectInput,
  DistrictSnapshot,
  DistrictSummary,
} from "./types";

export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    message: string,
    readonly hint?: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

export interface ApiClientOptions {
  /** API base URL, or a function returning it (resolved on every request). */
  baseUrl: string | (() => string);
  /** Returns the API token when Hamroh runs with EZO_AUTH_MODE=token. */
  getToken?: () => string | null | undefined;
  fetchImpl?: typeof fetch;
  /** Returns the error text in the user's language for a known error code (else undefined:
   * the server's own message is kept). */
  localizeError?: (code: string, status: number) => string | undefined;
}

const STREAM_EVENTS = new Set(["meta", "activity", "delta", "done", "error"]);

export function createApiClient(options: ApiClientOptions) {
  const baseUrl = () =>
    (typeof options.baseUrl === "function" ? options.baseUrl() : options.baseUrl).replace(/\/+$/, "");
  const doFetch: typeof fetch = options.fetchImpl ?? ((...args) => fetch(...args));

  function headers(json: boolean): HeadersInit {
    const result: Record<string, string> = {};
    if (json) result["Content-Type"] = "application/json";
    const token = options.getToken?.();
    if (token) result["Authorization"] = `Bearer ${token}`;
    return result;
  }

  async function send(path: string, init: RequestInit = {}): Promise<Response> {
    const base = baseUrl();
    let response: Response;
    try {
      response = await doFetch(`${base}${path}`, {
        ...init,
        // FormData sets its own multipart Content-Type (with boundary).
        headers: {
          ...headers(init.body !== undefined && !(init.body instanceof FormData)),
          ...(init.headers ?? {}),
        },
      });
    } catch {
      throw new ApiError(
        0,
        "network_error",
        options.localizeError?.("network_error", 0) ?? "Cannot reach the Hamroh API. Is it running?",
        `Tried ${base}. Start it with: python scripts/ezo.py dev`,
      );
    }
    if (!response.ok) {
      const error = await toApiError(response);
      const text = options.localizeError?.(error.code, error.status);
      throw text ? new ApiError(error.status, error.code, text, error.hint) : error;
    }
    return response;
  }

  async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
    const response = await send(path, init);
    if (response.status === 204) return undefined as T;
    return (await response.json()) as T;
  }

  const json = (body: unknown): RequestInit => ({ body: JSON.stringify(body) });

  /** Download a file, keeping the server's (UTF-8) filename. Works with token auth. */
  async function fetchFile(path: string): Promise<{ blob: Blob; filename: string }> {
    const response = await send(path);
    const disposition = response.headers.get("Content-Disposition") ?? "";
    const encoded = /filename\*=UTF-8''([^;]+)/i.exec(disposition)?.[1];
    const plain = /filename="([^"]+)"/i.exec(disposition)?.[1];
    const filename = encoded ? decodeURIComponent(encoded) : (plain ?? "artifact");
    return { blob: await response.blob(), filename };
  }

  return {
    get baseUrl() {
      return baseUrl();
    },

    /** Public probe; `version` is omitted in production. */
    health: () => request<{ status: string; database: string; version?: string }>("/api/health"),
    status: () => request<SystemStatus>("/api/status"),
    /** Owner only: one tiny real request per configured AI provider ("ok", "auth", ...). */
    testProviders: () =>
      request<{ offline: boolean; providers: { name: string; display_name: string; result: string; key_warning: string | null }[] }>(
        "/api/status/providers/test",
        { method: "POST" },
      ),
    me: () => request<User>("/api/me"),

    // Devonxona (office)
    appeals: () => request<Appeal[]>("/api/chancery/appeals"),
    createAppeal: (body: {
      applicant: string;
      summary: string;
      contact?: string;
      channel?: string;
      received_on?: string | null;
      due_on?: string | null;
      assignee?: string;
    }) => request<Appeal>("/api/chancery/appeals", { method: "POST", ...json(body) }),
    updateAppeal: (id: string, body: { status?: Appeal["status"]; due_on?: string; assignee?: string }) =>
      request<Appeal>(`/api/chancery/appeals/${id}`, { method: "PATCH", ...json(body) }),
    govTasks: () => request<GovTask[]>("/api/chancery/tasks"),
    myActivity: () => request<{managed_totp:boolean;capture:boolean;recall:boolean;speaker:boolean;events:{action:string;at:string}[]}>("/api/chancery/activity"),
    doctor: (days = 7) => request<DoctorOverview>(`/api/admin/doctor?days=${days}`),
    doctorSelfTest: () => request<DoctorSelfTest>("/api/admin/doctor/self-test", { method: "POST" }),
    doctorPropose: (body: {
      kind: DoctorChangeKind;
      target: string;
      reason: string;
      evidence?: Record<string, unknown>;
      from_diagnosis?: boolean;
    }) => request<DoctorChange>("/api/admin/doctor/changes", { method: "POST", ...json(body) }),
    doctorApply: (id: string) =>
      request<DoctorChange>(`/api/admin/doctor/changes/${id}/apply`, { method: "POST" }),
    doctorRollback: (id: string) =>
      request<DoctorChange>(`/api/admin/doctor/changes/${id}/rollback`, { method: "POST" }),
    doctorReject: (id: string) =>
      request<DoctorChange>(`/api/admin/doctor/changes/${id}/reject`, { method: "POST" }),
    twin: () => request<TwinOverview>("/api/twin"),
    twinImportObservations: (body: TwinObservationImport) =>
      request<{ rows: number }>("/api/twin/observations", { method: "POST", ...json(body) }),
    twinImportFeatures: (body: TwinFeatureImport) =>
      request<{ rows: number }>("/api/twin/features", { method: "POST", ...json(body) }),
    twinDeleteFeature: (id: string) => request<void>(`/api/twin/features/${id}`, { method: "DELETE" }),
    morningBrief: (language: string) =>
      request<MorningBrief>(`/api/chancery/morning?language=${encodeURIComponent(language)}`),
    briefTotals: () => request<{day:string;agenda?:{id:string;title:string;place:string;time:string}[];overdue:number;due:number;previous:number;current:number;appeals:number}>("/api/chancery/brief"),
    draftTaskNotice: (id: string) => request<DistrictNotice>(`/api/chancery/tasks/${id}/notice`, {method:"POST"}),
    createGovTask: (body: { title: string; assignee?: string; due_on?: string | null }) =>
      request<GovTask>("/api/chancery/tasks", { method: "POST", ...json(body) }),
    updateGovTask: (id: string, body: { status?: GovTask["status"]; due_on?: string }) =>
      request<GovTask>(`/api/chancery/tasks/${id}`, { method: "PATCH", ...json(body) }),
    meetings: () => request<GovMeeting[]>("/api/chancery/meetings"),
    localMinutes: (notes: string, tasks: {title:string; assignee:string; due_on:string|null}[]) =>
      request<{id:string;minutes_artifact_id:string;tasks:number}>("/api/chancery/meetings/local", {method:"POST", ...json({notes,tasks})}),

    // Sign-in for owner-invited accounts (EZO_AUTH_MODE=token)
    inviteInfo: (code: string) =>
      request<{ email: string; display_name: string; expires_at: string }>("/api/auth/invite", { method: "POST", ...json({ code }) }),
    acceptInvite: (code: string, password: string, otp?: string) =>
      request<{ token: string; user: { email: string; display_name: string } }>("/api/auth/accept-invite", {
        method: "POST",
        ...json({ otp, code, password }),
      }),
    login: (email: string, password: string, otp?: string) =>
      request<{ token: string; user: { email: string; display_name: string } }>("/api/auth/login", {
        method: "POST",
        ...json({ otp, email, password }),
      }),
    logout: () => request<void>("/api/auth/logout", { method: "POST" }),
    /**
     * Self sign-up. "verify_email": a confirmation link went to the address (opening it
     * activates the account); "pending": the admin or the hokim approves it.
     */
    signup: (body: { email: string; first_name: string; last_name?: string; password: string; position?: string }) =>
      request<{ status: "pending" | "verify_email"; message: string }>("/api/auth/signup", { method: "POST", ...json(body) }),
    verifyEmail: (code: string, otp?: string) =>
      request<{ token: string; user: { email: string; display_name: string } }>("/api/auth/verify-email", {
        method: "POST",
        ...json({ otp, code }),
      }),
    forgotPassword: (email: string) =>
      request<{ status: "sent"; message: string }>("/api/auth/forgot-password", { method: "POST", ...json({ email }) }),
    resetPassword: (code: string, password: string, otp?: string) =>
      request<{ token: string; user: { email: string; display_name: string } }>("/api/auth/reset-password", {
        method: "POST",
        ...json({ otp, code, password }),
      }),

    // Mening profilim
    updateProfile: (body: { first_name: string; last_name: string }) =>
      request<User>("/api/me/profile", { method: "PATCH", ...json(body) }),
    uploadAvatar: (file: Blob, filename: string) => {
      const form = new FormData();
      form.append("file", file, filename);
      return request<User>("/api/me/avatar", { method: "PUT", body: form });
    },
    deleteAvatar: () => request<User>("/api/me/avatar", { method: "DELETE" }),
    /** The photo as a Blob (token auth cannot go in an <img src>). */
    avatar: async () => (await fetchFile("/api/me/avatar")).blob,
    changePassword: (currentPassword: string, newPassword: string) =>
      request<{ status: "changed"; signed_out_elsewhere: number }>("/api/me/password", {
        method: "POST",
        ...json({ current_password: currentPassword, new_password: newPassword }),
      }),
    /** First admin sign-in: the installation key (EZO_API_TOKEN) sets the admin password. */
    ownerSetup: (setupKey: string, password: string, otp?: string) =>
      request<{ token: string; user: { email: string; display_name: string } }>("/api/auth/owner-setup", {
        method: "POST",
        ...json({ otp, setup_key: setupKey, password }),
      }),

    // Yangi qarorlar (decisions watch)
    decisions: (params: { important?: boolean; status?: DecisionInfo["status"] } = {}) => {
      const query = new URLSearchParams();
      if (params.important) query.set("important", "true");
      if (params.status) query.set("status", params.status);
      const qs = query.toString();
      return request<{ items: DecisionInfo[]; important_new: number; watch: DecisionWatchInfo }>(
        `/api/decisions${qs ? `?${qs}` : ""}`,
      );
    },
    decision: (id: string) => request<DecisionInfo>(`/api/decisions/${id}`),
    checkDecisions: () =>
      request<{ new: number; important: number; notified: boolean }>("/api/decisions/check", { method: "POST" }),
    analyseDecision: (id: string) => request<DecisionInfo>(`/api/decisions/${id}/analyse`, { method: "POST" }),
    decisionTasks: (id: string, picks: { index: number; assignee?: string }[]) =>
      request<{ created: { id: string; number: string; title: string }[]; decision: DecisionInfo }>(
        `/api/decisions/${id}/tasks`,
        { method: "POST", ...json({ picks }) },
      ),
    setDecisionStatus: (id: string, status: "new" | "seen" | "dismissed") =>
      request<DecisionInfo>(`/api/decisions/${id}`, { method: "PATCH", ...json({ status }) }),
    addMeetingText: (body: { title: string; text: string; kind?: string }) =>
      request<DecisionInfo>("/api/decisions/manual", { method: "POST", ...json(body) }),
    decisionWatch: () => request<DecisionWatchInfo>("/api/decisions/watch"),
    updateDecisionWatch: (
      body: Partial<Pick<DecisionWatchInfo, "enabled" | "region" | "keywords" | "min_score">> & {
        notify_recipient_id?: string | null;
        clear_recipient?: boolean;
      },
    ) => request<DecisionWatchInfo>("/api/decisions/watch", { method: "PUT", ...json(body) }),
    // Jadval (schedule)
    schedule: () => request<{ jobs: ScheduledJobInfo[]; runs: ScheduledRunInfo[] }>("/api/schedule"),
    createScheduledJob: (body: {
      kind: ScheduleKind;
      weekdays?: string;
      at_time?: string;
      month_day?: number | null;
      notify_recipient_id?: string | null;
    }) => request<ScheduledJobInfo>("/api/schedule", { method: "POST", ...json(body) }),
    updateScheduledJob: (
      id: string,
      body: { enabled?: boolean; notify_recipient_id?: string | null; clear_notify?: boolean },
    ) => request<ScheduledJobInfo>(`/api/schedule/${id}`, { method: "PATCH", ...json(body) }),
    runScheduledJob: (id: string) => request<ScheduledRunInfo>(`/api/schedule/${id}/run`, { method: "POST" }),
    deleteScheduledJob: (id: string) => request<void>(`/api/schedule/${id}`, { method: "DELETE" }),

    // Skills (Ko'nikmalar)
    skills: () => request<{ worker: boolean; skills: SkillSummary[] }>("/api/skills"),
    skill: (id: string) => request<SkillDetail>(`/api/skills/${id}`),
    approveSkill: (id: string, code_sha256: string) =>
      request<SkillDetail>(`/api/skills/${id}/approve`, { method: "POST", ...json({ code_sha256 }) }),
    disableSkill: (id: string) => request<SkillDetail>(`/api/skills/${id}/disable`, { method: "POST" }),
    deleteSkill: (id: string) => request<void>(`/api/skills/${id}`, { method: "DELETE" }),

    // District center (Tuman markazi)
    districtChannels: () => request<DistrictChannels>("/api/district/channels"),
    districtProjects: () => request<DistrictProject[]>("/api/district/projects"),
    /** A Word report with charts: one project, or every active project without an id. */
    districtReport: (id?: string) =>
      fetchFile(id ? `/api/district/projects/${id}/report` : "/api/district/report"),
    importAreaRates: (id:string,body:{source:string;observed_on:string;areas:{name:string;percent:number}[];confirmed:true}) =>
      request<{rows:number}>(`/api/district/projects/${id}/unemployment`,{method:"POST",...json(body)}),
    districtProject: (id: string) =>
      request<{ project: DistrictProject; summary: DistrictSummary; people: DistrictPerson[]; snapshot?: DistrictSnapshot | null }>(
        `/api/district/projects/${id}`,
      ),
    createDistrictProject: (body: DistrictProjectInput) =>
      request<DistrictProject>("/api/district/projects", { method: "POST", ...json(body) }),
    updateDistrictProject: (id: string, body: Partial<DistrictProjectInput>) =>
      request<DistrictProject>(`/api/district/projects/${id}`, { method: "PATCH", ...json(body) }),
    deleteDistrictProject: (id: string) => request<void>(`/api/district/projects/${id}`, { method: "DELETE" }),
    importDistrictTable: (id: string, file: Blob, filename: string) => {
      const form = new FormData();
      form.append("file", file, filename);
      return request<{ rows: number; created_people: number; updated: number; unchanged: number }>(
        `/api/district/projects/${id}/import`,
        { method: "POST", body: form },
      );
    },
    syncDistrictProject: (id: string) =>
      request<{ ok: boolean; error: string | null; updated: number; created_people: number; indicators?: number }>(
        `/api/district/projects/${id}/sync`,
        { method: "POST" },
      ),
    setDistrictProgress: (projectId: string, memberId: string, body: { target?: number; done?: number }) =>
      request<{ updated: number }>(`/api/district/projects/${projectId}/progress/${memberId}`, {
        method: "PUT",
        ...json(body),
      }),
    districtMembers: () => request<DistrictMember[]>("/api/district/members"),
    createDistrictMember: (body: Omit<DistrictMember, "id">) =>
      request<DistrictMember>("/api/district/members", { method: "POST", ...json(body) }),
    updateDistrictMember: (id: string, body: Omit<DistrictMember, "id">) =>
      request<DistrictMember>(`/api/district/members/${id}`, { method: "PATCH", ...json(body) }),
    telegramWebhookStatus: () =>
      request<{ token_set: boolean; secret_set: boolean; mode: "webhook" | "polling"; telegram?: { set?: boolean; pending_updates?: number; last_error?: string; error?: string } }>(
        "/api/telegram/webhook/status",
      ),
    registerTelegramWebhook: () => request<{ ok: boolean }>("/api/telegram/webhook/register", { method: "POST" }),
    dispatch: (id: string) => request<Dispatch>(`/api/dispatches/${id}`),
    sendDispatch: (id: string) => request<Dispatch>(`/api/dispatches/${id}/send`, { method: "POST" }),
    cancelDispatch: (id: string) => request<Dispatch>(`/api/dispatches/${id}/cancel`, { method: "POST" }),
    sendDispatchReport: (id: string) =>
      request<{ summary: string }>(`/api/dispatches/${id}/report`, { method: "POST" }),
    districtNotices: () => request<DistrictNotice[]>("/api/district/notices"),
    draftDistrictNotice: (projectId: string, memberId: string, extra = "") =>
      request<DistrictNotice>("/api/district/notices", {
        method: "POST",
        ...json({ project_id: projectId, member_id: memberId, extra }),
      }),
    sendDistrictNotice: (id: string, text?: string) =>
      request<DistrictNotice>(`/api/district/notices/${id}/send`, { method: "POST", ...json({ text: text ?? null }) }),
    cancelDistrictNotice: (id: string) =>
      request<DistrictNotice>(`/api/district/notices/${id}/cancel`, { method: "POST" }),
    updatePreferences: (prefs: Partial<Preferences>) =>
      request<User>("/api/me/preferences", { method: "PATCH", ...json(prefs) }),

    listConversations: (projectId?: string) =>
      request<Conversation[]>(
        `/api/conversations${projectId ? `?project_id=${encodeURIComponent(projectId)}` : ""}`,
      ),
    listArchivedConversations: () => request<Conversation[]>("/api/conversations?archived=true"),
    getConversation: (id: string) => request<Conversation>(`/api/conversations/${id}`),
    listMessages: (id: string) => request<Message[]>(`/api/conversations/${id}/messages`),
    renameConversation: (id: string, title: string) =>
      request<Conversation>(`/api/conversations/${id}`, { method: "PATCH", ...json({ title }) }),
    updateConversation: (
      id: string,
      changes: { title?: string; project_id?: string | null; library_id?: string | null; pinned?: boolean; archived?: boolean },
    ) =>
      request<Conversation>(`/api/conversations/${id}`, { method: "PATCH", ...json(changes) }),
    deleteConversation: (id: string) =>
      request<void>(`/api/conversations/${id}`, { method: "DELETE" }),

    listProjects: () => request<Project[]>("/api/projects"),
    getProject: (id: string) => request<Project>(`/api/projects/${id}`),
    createProject: (name: string, description = "") =>
      request<Project>("/api/projects", { method: "POST", ...json({ name, description }) }),
    updateProject: (id: string, changes: Partial<Pick<Project, "name" | "description" | "status">>) =>
      request<Project>(`/api/projects/${id}`, { method: "PATCH", ...json(changes) }),
    deleteProject: (id: string) => request<void>(`/api/projects/${id}`, { method: "DELETE" }),

    listMemories: (filter: { memoryType?: "profile" | "project"; projectId?: string } = {}) => {
      const params = new URLSearchParams();
      if (filter.memoryType) params.set("memory_type", filter.memoryType);
      if (filter.projectId) params.set("project_id", filter.projectId);
      const query = params.toString();
      return request<Memory[]>(`/api/memories${query ? `?${query}` : ""}`);
    },
    createMemory: (memory: {
      content: string;
      category?: MemoryCategory;
      memory_type?: "profile" | "project";
      project_id?: string | null;
      importance?: number;
    }) => request<Memory>("/api/memories", { method: "POST", ...json(memory) }),
    updateMemory: (id: string, changes: { content?: string; importance?: number }) =>
      request<Memory>(`/api/memories/${id}`, { method: "PATCH", ...json(changes) }),
    deleteMemory: (id: string) => request<void>(`/api/memories/${id}`, { method: "DELETE" }),
    deleteAllMemories: () => request<void>("/api/memories?confirm=true", { method: "DELETE" }),
    /** Undo the last automatic update of a memory: the previous version comes back. */
    revertMemory: (id: string) => request<Memory>(`/api/memories/${id}/revert`, { method: "POST" }),
    /** A sensitive memory's text (needs a recent step-up check). */
    revealMemory: (id: string) => request<Memory>(`/api/memories/${id}/reveal`),
    /** Search the user's own earlier chats, meetings, tasks and decisions. */
    recall: (q: string) => request<RecallResult>(`/api/memories/recall?q=${encodeURIComponent(q)}`),
    stepUpStatus: () => request<StepUpStatus>("/api/auth/step-up"),
    /** A fresh TOTP code (or the password) opens confidential data for a few minutes. */
    stepUp: (proof: { otp?: string; password?: string }) =>
      request<{ elevated: boolean; until: string; method: StepUpMethod }>("/api/auth/step-up", {
        method: "POST",
        ...json(proof),
      }),

    knowledgeStatus: () => request<KnowledgeOverview>("/api/knowledge/status"),
    listDocuments: (filter?: string | { projectId?: string; libraryId?: string }) => {
      const params = new URLSearchParams();
      if (typeof filter === "string") {
        if (filter) params.set("project_id", filter);
      } else if (filter) {
        if (filter.projectId) params.set("project_id", filter.projectId);
        if (filter.libraryId) params.set("library_id", filter.libraryId);
      }
      const query = params.toString();
      return request<KnowledgeDocument[]>(`/api/knowledge/documents${query ? `?${query}` : ""}`);
    },
    getDocument: (id: string) => request<KnowledgeDocumentDetail>(`/api/knowledge/documents/${id}`),
    /** Upload a file to Hamroh's knowledge base (PDF, DOCX, XLSX, CSV, TXT, Markdown, images). */
    uploadDocument: (file: Blob, filename: string, projectId?: string | null) => {
      const form = new FormData();
      form.append("file", file, filename);
      if (projectId) form.append("project_id", projectId);
      return request<KnowledgeUploadResult>("/api/knowledge/documents", { method: "POST", body: form });
    },
    addUrl: (url: string, projectId?: string | null) =>
      request<KnowledgeUploadResult>("/api/knowledge/urls", {
        method: "POST",
        ...json({ url, project_id: projectId ?? null }),
      }),
    reindexDocument: (id: string) =>
      request<KnowledgeDocument>(`/api/knowledge/documents/${id}/reindex`, { method: "POST" }),
    deleteDocument: (id: string) => request<void>(`/api/knowledge/documents/${id}`, { method: "DELETE" }),
    searchKnowledge: (
      query: string,
      options?: { projectId?: string | null; libraryId?: string | null } | string | null,
    ) => {
      const payload: { query: string; project_id?: string | null; library_id?: string | null } = { query };
      if (typeof options === "string") {
        payload.project_id = options;
      } else if (options) {
        if (options.projectId !== undefined) payload.project_id = options.projectId;
        if (options.libraryId !== undefined) payload.library_id = options.libraryId;
      }
      return request<KnowledgeSearchResult>("/api/knowledge/search", {
        method: "POST",
        ...json(payload),
      });
    },

    /** Knowledge OS: libraries and learned sources (websites, GitHub, PyPI, npm). */
    knowledgeLibraries: () => request<KnowledgeLibrary[]>("/api/learning/libraries"),
    knowledgeLibrary: (id: string) => request<KnowledgeLibrary>(`/api/learning/libraries/${id}`),
    createKnowledgeLibrary: (name: string, description = "") =>
      request<KnowledgeLibrary>("/api/learning/libraries", { method: "POST", ...json({ name, description }) }),
    deleteKnowledgeLibrary: (id: string) => request<void>(`/api/learning/libraries/${id}`, { method: "DELETE" }),
    learnedSources: (libraryId?: string) =>
      request<LearnedSource[]>(
        `/api/learning/sources${libraryId ? `?library_id=${encodeURIComponent(libraryId)}` : ""}`,
      ),
    /** Register a source and start reading it (status starts at "queued"). */
    learnSource: (body: LearnSourceRequest) =>
      request<LearnedSource>("/api/learning/sources", { method: "POST", ...json(body) }),
    learnedSource: (id: string) => request<LearnedSourceDetail>(`/api/learning/sources/${id}`),
    refreshLearnedSource: (id: string) =>
      request<LearnedSource>(`/api/learning/sources/${id}/refresh`, { method: "POST" }),
    deleteLearnedSource: (id: string) => request<void>(`/api/learning/sources/${id}`, { method: "DELETE" }),
    analyzeKnowledgeLibrary: (id: string) =>
      request<LibraryCapabilityReport>(`/api/learning/libraries/${id}/analyze`, { method: "POST" }),
    getLibraryCapabilities: (id: string) =>
      request<LibraryCapabilityReport>(`/api/learning/libraries/${id}/capabilities`),
    analyzeLearnedSource: (id: string) =>
      request<SourceCapabilityAnalysis>(`/api/learning/sources/${id}/analyze`, { method: "POST" }),
    getSourceCapabilities: (id: string) =>
      request<SourceCapabilityAnalysis>(`/api/learning/sources/${id}/capabilities`),

    speakerStatus: () => request<{ available: boolean; enrolled: boolean; name: string | null }>("/api/voice/speaker"),
    enrollSpeaker: (audio: Blob, name: string) => {
      const body = new FormData(); body.append("file", audio, "sample.wav"); body.append("name", name); body.append("consent", "true");
      return request<{ enrolled: boolean; name: string }>("/api/voice/speaker", { method: "POST", body });
    },
    forgetSpeaker: () => request<void>("/api/voice/speaker", { method: "DELETE" }),
    verifySpeaker: (audio: Blob, meetingConsent = false) => {
      const body = new FormData(); body.append("file", audio, "sample.wav");
      if (meetingConsent) {
        body.append("meeting", "true");
        body.append("consent", "true");
      }
      return request<{ guest_sample?: number[]; threshold?: number; status: "recognized" | "unknown" | "uncertain" | "not_enrolled"; name: string | null }>("/api/voice/speaker/verify", { method: "POST", body });
    },
    voiceStatus: () => request<VoiceStatus>("/api/voice/status"),
    /** Live voice (OpenAI Realtime): send the WebRTC offer, get the answer. */
    realtimeOpenAI: (sdp: string, language: LanguageCode | null, signal?: AbortSignal, conversationId: string | null = null) =>
      request<RealtimeOpenAISession>("/api/voice/realtime/openai", { method: "POST", signal, ...json({ sdp, language, conversation_id: conversationId }) }),
    /** Live voice (Gemini Live): a single-use socket address with the setup locked in. */
    /** The owner's ElevenLabs agent: a short-lived conversation token (the key stays on the server). */
    realtimeElevenLabs: (language: LanguageCode | null, signal?: AbortSignal, conversationId: string | null = null) =>
      request<RealtimeElevenLabsSession>("/api/voice/realtime/elevenlabs", { method: "POST", signal, ...json({ language, conversation_id: conversationId }) }),
    realtimeGemini: (language: LanguageCode | null, signal?: AbortSignal, conversationId: string | null = null, focus = false) =>
      request<RealtimeGeminiSession>("/api/voice/realtime/gemini", { method: "POST", signal, ...json({ language, conversation_id: conversationId, focus }) }),
    /** The live voice asks Hamroh itself (one ordinary chat turn). */
    realtimeTool: (
      body: { token: string; name: string; arguments: Record<string, unknown>; conversation_id: string | null; language: LanguageCode | null },
      signal?: AbortSignal,
    ) => request<RealtimeToolResult>("/api/voice/realtime/tool", { method: "POST", signal, ...json(body) }),
    /** A finished live-voice exchange: kept in the chat and read for facts about the user. */
    realtimeTurn: (body: {
      token: string;
      heard: string;
      said: string;
      tool_used: boolean;
      speaker_status?: "recognized" | "unknown" | "uncertain" | null;
      conversation_id: string | null;
      language: LanguageCode | null;
    }) => request<RealtimeTurnResult>("/api/voice/realtime/turn", { method: "POST", keepalive: true, ...json(body) }),
    realtimeSpeak: async (token: string, text: string, language: LanguageCode | null, signal?: AbortSignal): Promise<Blob> => {
      const response = await send("/api/voice/realtime/speak", { method: "POST", ...json({ token, text, language }), signal });
      return response.blob();
    },
    realtimeHangup: (token: string) =>
      request<void>("/api/voice/realtime/hangup", { method: "POST", keepalive: true, ...json({ token }) }),
    organizations: () => request<OrganizationProfile[]>("/api/writing/organizations"),
    createOrganization: (body: OrganizationProfileInput) =>
      request<OrganizationProfile>("/api/writing/organizations", { method: "POST", ...json(body) }),
    updateOrganization: (id: string, body: OrganizationProfileInput) =>
      request<OrganizationProfile>(`/api/writing/organizations/${id}`, { method: "PUT", ...json(body) }),
    deleteOrganization: (id: string) => request<void>(`/api/writing/organizations/${id}`, { method: "DELETE" }),
    documentTypes: () => request<WritingDocumentType[]>("/api/writing/document-types"),
    /** Logo (PNG, JPEG, WebP; re-encoded to PNG by the API). */
    uploadOrganizationLogo: (id: string, file: Blob, filename: string) => {
      const form = new FormData();
      form.append("file", file, filename);
      return request<OrganizationProfile>(`/api/writing/organizations/${id}/logo`, { method: "PUT", body: form });
    },
    organizationLogo: (id: string) => fetchFile(`/api/writing/organizations/${id}/logo`),
    deleteOrganizationLogo: (id: string) =>
      request<void>(`/api/writing/organizations/${id}/logo`, { method: "DELETE" }),
    organizationFiles: (id: string) => request<OrganizationFile[]>(`/api/writing/organizations/${id}/files`),
    /** An approved DOCX template (`{{matn}}` marks where the text goes) or an example document. */
    uploadOrganizationFile: (
      id: string,
      file: Blob,
      filename: string,
      kind: OrganizationFile["kind"],
      options: { title?: string; docType?: string | null } = {},
    ) => {
      const form = new FormData();
      form.append("file", file, filename);
      form.append("kind", kind);
      if (options.title) form.append("title", options.title);
      if (options.docType) form.append("doc_type", options.docType);
      return request<OrganizationFile>(`/api/writing/organizations/${id}/files`, { method: "POST", body: form });
    },
    downloadOrganizationFile: (id: string, fileId: string) =>
      fetchFile(`/api/writing/organizations/${id}/files/${fileId}/download`),
    deleteOrganizationFile: (id: string, fileId: string) =>
      request<void>(`/api/writing/organizations/${id}/files/${fileId}`, { method: "DELETE" }),
    /** ZIP: profile.json, logo, templates and examples. */
    exportOrganization: (id: string) => fetchFile(`/api/writing/organizations/${id}/export`),
    translate: (body: TranslateRequest) =>
      request<TranslateResult>("/api/translation/translate", { method: "POST", ...json(body) }),
    /** Uzbek Latin ↔ Cyrillic by fixed rules (no AI model, works offline). */
    transliterate: (text: string, to: "latin" | "cyrillic") =>
      request<TransliterateResult>("/api/translation/transliterate", { method: "POST", ...json({ text, to }) }),
    glossary: () => request<GlossaryTerm[]>("/api/translation/glossary"),
    careerProfile: () => request<CareerProfile | null>("/api/career/profile"),
    saveCareerProfile: (body: CareerProfile) =>
      request<CareerProfile>("/api/career/profile", { method: "PUT", ...json(body) }),
    deleteCareerProfile: () => request<void>("/api/career/profile", { method: "DELETE" }),
    createGlossaryTerm: (body: GlossaryTermInput) =>
      request<GlossaryTerm>("/api/translation/glossary", { method: "POST", ...json(body) }),
    deleteGlossaryTerm: (id: string) => request<void>(`/api/translation/glossary/${id}`, { method: "DELETE" }),
    /** Send a short recording; the API transcribes it and keeps no audio. */
    transcribe: (audio: Blob, filename: string, language?: string | null, signal?: AbortSignal) => {
      const form = new FormData();
      form.append("audio", audio, filename);
      if (language) form.append("language", language);
      return request<VoiceTranscript>("/api/voice/transcribe", { method: "POST", body: form, signal });
    },
    /** A meeting recording split by speaker; every participant must have agreed. */
    meetingTranscript: (
      audio: Blob,
      filename: string,
      options: { consent: boolean; speakers?: number | null; language?: string | null },
    ) => {
      const form = new FormData();
      form.append("audio", audio, filename);
      form.append("consent", options.consent ? "true" : "false");
      if (options.speakers) form.append("speakers", String(options.speakers));
      if (options.language) form.append("language", options.language);
      return request<MeetingTranscript>("/api/voice/meeting", { method: "POST", body: form });
    },
    /** Speaker turns from a pasted transcript ("Ism: matn" lines). */
    meetingParse: (text: string) =>
      request<MeetingTranscript>("/api/voice/meeting/parse", { method: "POST", ...json({ text }) }),
    /** Read text aloud with the server voice; resolves to MP3 audio. */
    speak: async (text: string, language?: string | null, signal?: AbortSignal): Promise<Blob> => {
      const response = await send("/api/voice/speak", { method: "POST", ...json({ text, language }), signal });
      return response.blob();
    },
    /** As `speak`, plus which provider actually produced the audio (the X-EZO-Voice-Provider header). */
    speakWithProvider: async (text: string, language?: string | null, signal?: AbortSignal): Promise<{ audio: Blob; provider: string | null }> => {
      const response = await send("/api/voice/speak", { method: "POST", ...json({ text, language }), signal });
      return { audio: await response.blob(), provider: response.headers.get("X-EZO-Voice-Provider") };
    },

    listArtifacts: (filter: { projectId?: string; conversationId?: string; type?: ArtifactType } = {}) => {
      const params = new URLSearchParams();
      if (filter.projectId) params.set("project_id", filter.projectId);
      if (filter.conversationId) params.set("conversation_id", filter.conversationId);
      if (filter.type) params.set("type", filter.type);
      const query = params.toString();
      return request<Artifact[]>(`/api/artifacts${query ? `?${query}` : ""}`);
    },
    getArtifact: (id: string) => request<ArtifactDetail>(`/api/artifacts/${id}`),
    /** Save text (e.g. one of Hamroh's answers) as a document artifact. */
    createArtifact: (body: {
      title: string;
      content: string;
      type?: ArtifactType;
      format?: "markdown" | "text" | "csv" | "json" | "html";
      project_id?: string | null;
      conversation_id?: string | null;
      message_id?: string | null;
    }) => request<Artifact>("/api/artifacts", { method: "POST", ...json(body) }),
    renameArtifact: (id: string, title: string) =>
      request<Artifact>(`/api/artifacts/${id}`, { method: "PATCH", ...json({ title }) }),
    /** Edit a text artifact; the previous version is kept. */
    addArtifactVersion: (id: string, content: string, changeSummary = "") =>
      request<ArtifactDetail>(`/api/artifacts/${id}/versions`, {
        method: "POST",
        ...json({ content, change_summary: changeSummary }),
      }),
    restoreArtifactVersion: (id: string, version: number) =>
      request<ArtifactDetail>(`/api/artifacts/${id}/versions/${version}/restore`, { method: "POST" }),
    artifactText: (id: string, version: number) =>
      request<{ version_number: number; filename: string; text: string }>(`/api/artifacts/${id}/versions/${version}/text`),
    downloadArtifact: (id: string, version: number) =>
      fetchFile(`/api/artifacts/${id}/versions/${version}/download`),
    /** A derived file of a version: "pdf", "html", "docx", "markdown", "csv", "preview-1", … */
    downloadExport: (id: string, version: number, name: string) =>
      fetchFile(`/api/artifacts/${id}/versions/${version}/exports/${encodeURIComponent(name)}`),
    deleteArtifact: (id: string) => request<void>(`/api/artifacts/${id}?confirm=true`, { method: "DELETE" }),

    listStories: (projectId?: string) =>
      request<StorySummary[]>(`/api/stories${projectId ? `?project_id=${encodeURIComponent(projectId)}` : ""}`),
    getStory: (id: string) => request<Story>(`/api/stories/${id}`),

    getAgentRun: (id: string) => request<AgentRun>(`/api/agent-runs/${id}`),

    /**
     * Send a chat message and receive the reply as a stream of events.
     * Pass an AbortSignal to stop generation.
     */
    async *streamChat(body: ChatRequestBody, signal?: AbortSignal): AsyncGenerator<ChatStreamEvent> {
      const response = await send("/api/chat/stream", {
        method: "POST",
        body: JSON.stringify(body),
        signal,
      });
      if (!response.body) throw new ApiError(0, "no_stream", "The browser cannot read streams.");
      const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
      const parser = new SseParser();
      try {
        while (true) {
          const { value, done } = await reader.read();
          const raw = done ? parser.flush() : parser.push(value);
          for (const event of raw) {
            if (STREAM_EVENTS.has(event.event)) {
              yield { type: event.event, data: JSON.parse(event.data) } as ChatStreamEvent;
            }
          }
          if (done) break;
        }
      } finally {
        reader.releaseLock();
      }
    },
  };
}

export type ApiClient = ReturnType<typeof createApiClient>;

async function toApiError(response: Response): Promise<ApiError> {
  try {
    const body = (await response.json()) as {
      error?: { code?: string; message?: string; hint?: string };
    };
    const error = body.error ?? {};
    return new ApiError(
      response.status,
      error.code ?? `http_${response.status}`,
      error.message ?? response.statusText,
      error.hint,
    );
  } catch {
    return new ApiError(response.status, `http_${response.status}`, response.statusText);
  }
}
