/**
 * Types for the Hamroh HTTP API.
 * Keep in sync with apps/api/src/ezo_api/schemas/api.py.
 */

export type LanguageCode = "uz" | "en" | "ru";
export type ResponseLanguage = "auto" | LanguageCode;
export type HumorPreference = "default" | "off" | "light" | "normal";

export interface Preferences {
  ui_language: LanguageCode;
  response_language: ResponseLanguage;
  humor: HumorPreference;
  auto_memory: boolean;
  memory_consent?: boolean;
  memory_recall?: boolean | null;
}

export interface User {
  id: string;
  email: string;
  display_name: string;
  preferences: Preferences;
  /** "super_admin" (admin), "hokim" or "user" (xodim). */
  role?: UserRole;
  first_name?: string | null;
  last_name?: string | null;
  email_verified?: boolean;
  /** Set when the person has a profile photo (served by GET /api/me/avatar). */
  avatar_updated_at?: string | null;
}

export type UserRole = "user" | "hokim" | "super_admin";

export interface Project {
  id: string;
  name: string;
  description: string;
  status: "active" | "archived";
  created_at: string;
  updated_at: string;
}

export interface Conversation {
  id: string;
  title: string;
  project_id: string | null;
  library_id?: string | null;
  pinned_at?: string | null;
  archived_at?: string | null;
  created_at: string;
  updated_at: string;
}

export interface ConversationUpdate {
  title?: string;
  project_id?: string | null;
  library_id?: string | null;
}

export type ChatChannel = "text" | "voice";

export interface MessageMetadata {
  channel?: ChatChannel;
  provider?: string | null;
  model?: string | null;
  route?: string | null;
  requested_agent?: string;
  requested_agent_available?: boolean;
  finish_reason?: string | null;
  truncated?: boolean;
  memories_used?: string[];
  memories_saved?: number;
  /** Stale memories this turn replaced (the old text stays in the memory's history). */
  memories_updated?: { id: string; content: string; previous: string }[];
  /** The user's own earlier records this answer was given (recall questions). */
  recalled?: RecallHit[];
  /** Sources the answer actually cites, verified by the API (never invented). */
  citations?: SourceCitation[];
  sources_considered?: number;
  /** Files Hamroh created (or the user saved) in this turn. */
  artifacts?: ArtifactRef[];
  /** District warning drafts made in this turn (sent only after the owner approves). */
  district_notices?: DistrictNotice[];
  /** Telegram tasks / meeting notices drafted, sent or summarised in this turn. */
  dispatches?: Dispatch[];
  /** An Atlas command's structured result (see HamrohPresentation). */
  presentation?: HamrohPresentation;
  /** Uploaded documents attached to a user message (ids, and their names). */
  attachments?: string[];
  attachment_names?: string[];
  /** How the answer was built and checked: parts run in parallel, figures, conflicts. */
  verification?: AnswerVerification;
}

/** One part of a request answered by its own specialist. */
export interface AnswerPart {
  question: string;
  agent: string;
  ok?: boolean;
  seconds?: number;
  sources?: number;
  error?: string;
}

export interface AnswerVerification {
  parts?: AnswerPart[];
  /** Figures in the reply found (or not) in what Hamroh read. */
  facts?: { checked: number; supported: number; unsupported: string[] };
  /** Independent sources that give different figures for the same thing. */
  conflicts?: { question: string; readings: { n: number; site: string; figure: string }[] }[];
  /** Legal answers: each act's passport, the district's clauses, task drafts, citation coverage. */
  legal?: LegalVerification;
}

export interface LegalActPassport {
  id: string;
  n: number;
  title: string;
  number: string | null;
  type: string | null;
  adopted_on: string | null;
  /** As LEX.UZ labels it: in_force | repealed | expired | not_yet_in_force | unknown */
  status: string;
  status_source: string;
  /** This turn's live check: fresh | verified | changed | disabled | failed | stored */
  check: string;
  checked_at: string | null;
  retrieved_at: string | null;
  editions: number;
  url: string;
  repeal_notice: string | null;
  comparison?: {
    before: number;
    after: number;
    total: number;
    rows: { old: string; new: string }[];
  };
}

export interface LegalClause {
  n?: number;
  label: string;
  excerpt: string;
  reasons: string[];
  responsible: string;
  deadline: string;
}

export interface LegalVerification {
  acts?: LegalActPassport[];
  clauses?: LegalClause[];
  clauses_total?: number;
  drafts?: { decision_id: string; count: number };
  coverage?: { claims: number; cited: number; uncited: string[] };
}

/** One numbered source behind an answer: a file passage or a web page. */
export interface SourceCitation {
  official_part?: boolean;
  n: number;
  kind: "file" | "web_page" | "web";
  title: string;
  excerpt: string;
  source_name: string;
  url: string | null;
  date: string | null;
  version?: string | null;
  license?: string | null;
  last_checked_at?: string | null;
  freshness_status?: "current" | "changed" | "not_recently_checked" | null;
  freshness_note?: string | null;
  document_id: string | null;
  revision_number: number | null;
  chunk_index: number | null;
  page_start: number | null;
  page_end: number | null;
  heading: string | null;
  location: string;
  reliability: number;
  primary: boolean;
}

export type KnowledgeStatus = "queued" | "processing" | "indexed" | "partial" | "needs_ocr" | "failed";

export interface KnowledgeDocument {
  id: string;
  title: string;
  filename: string | null;
  source_id: string;
  source_type: "upload" | "url" | "connector";
  source_name: string;
  project_id: string | null;
  mime_type: string;
  source_url: string | null;
  size_bytes: number;
  language: string | null;
  status: KnowledgeStatus;
  error: string | null;
  chunk_count: number;
  current_revision: number | null;
  created_at: string;
  updated_at: string;
  indexed_at: string | null;
  metadata: Record<string, unknown>;
}

export interface KnowledgeDocumentDetail extends KnowledgeDocument {
  revisions: { id: string; revision_number: number; content_hash: string; chars: number; created_at: string; current: boolean }[];
  chunks_preview: { chunk_index: number; text: string; metadata: Record<string, unknown> }[];
}

export interface KnowledgeUploadResult {
  document: KnowledgeDocument;
  duplicate: boolean;
  new_revision: boolean;
}

export interface KnowledgeOverview {
  vector_store: string;
  embedding_model: string | null;
  semantic_search: boolean;
  web_search: string | null;
  max_upload_mb: number;
  allowed_extensions: string[];
  documents: number;
  chunks: number;
  by_status: Record<string, number>;
}

export interface KnowledgeSearchResult {
  mode: "hybrid" | "keyword" | "vector" | "none";
  results: SourceCitation[];
  diagnostics: Record<string, unknown>;
}

export interface Message {
  id: string;
  conversation_id: string;
  role: "user" | "assistant";
  content: string;
  language: string | null;
  agent: string | null;
  agent_run_id: string | null;
  metadata: MessageMetadata;
  created_at: string;
}

export type MemoryCategory = "preference" | "personal" | "goal" | "learning" | "decision" | "fact";

export interface Memory {
  id: string;
  memory_type: "profile" | "project";
  category: MemoryCategory | string;
  content: string;
  project_id: string | null;
  source: "auto" | "user" | string;
  source_conversation_id: string | null;
  confidence: number;
  importance: number;
  sensitive: boolean;
  last_accessed: string | null;
  created_at: string;
  updated_at: string;
  /** Earlier versions a newer statement replaced, newest last. */
  history?: MemoryVersion[];
  /** A sensitive memory listed without its text until a step-up check opens it. */
  masked?: boolean;
}

export interface MemoryVersion {
  content: string;
  until: string;
  reason: string;
}

export type RecallKind = "chat" | "meeting" | "task" | "decision";

export interface RecallHit {
  kind: RecallKind;
  id: string;
  title: string;
  on: string;
  snippet: string;
  score: number;
  link: string;
}

export interface RecallResult {
  enabled: boolean;
  hits: RecallHit[];
}

export type StepUpMethod = "none" | "owner_token" | "totp" | "password" | "unavailable";

export interface StepUpStatus {
  method: StepUpMethod;
  elevated: boolean;
  until: string | null;
  minutes: number;
}

export interface MeetingSegment {
  speaker: string;
  text: string;
  start: number;
  end: number;
}

export interface MeetingSpeaker {
  id: string;
  turns: number;
  words: number;
  seconds: number;
  share: number;
}

export interface MeetingTranscript {
  diarized: boolean;
  language: string | null;
  provider: string;
  segments: MeetingSegment[];
  speakers: MeetingSpeaker[];
}

export interface TraceStep {
  name: string;
  status: string;
  duration_ms: number;
  summary: string;
}

export interface ProviderAttempt {
  provider: string;
  model: string;
  status: "ok" | "failed";
  latency_ms: number;
  error_kind: string | null;
  error: string | null;
}

export interface AgentRun {
  id: string;
  conversation_id: string | null;
  status: "running" | "completed" | "failed";
  intent: string | null;
  intent_confidence: number | null;
  agent: string | null;
  language: string | null;
  route: string | null;
  provider: string | null;
  model: string | null;
  latency_ms: number | null;
  input_tokens: number | null;
  output_tokens: number | null;
  steps: TraceStep[];
  attempts: ProviderAttempt[];
  tool_calls: unknown[];
  error: string | null;
  created_at: string;
  finished_at: string | null;
}

export interface ProviderStatus {
  name: string;
  display_name: string;
  configured: boolean;
  capabilities: string[];
  /** "unexpected_key_format" when the configured key does not look like one the provider issues. */
  key_warning?: string | null;
  /** Last outcome in the running API: "ok" or an error kind such as "auth". */
  last_result?: string | null;
}

export interface AgentInfo {
  key: string;
  names: Record<LanguageCode, string>;
  description: string;
  available: boolean;
  /** planned | experimental | alpha | beta | stable */
  maturity: Maturity;
  /** Roadmap section (ROADMAP.md). */
  phase: string;
}

export type Maturity = "planned" | "experimental" | "alpha" | "beta" | "stable";

export interface FeatureInfo {
  key: string;
  name: string;
  phase: string;
  maturity: Maturity;
  note: string;
}

export interface RouteCandidate {
  provider: string;
  model: string;
  effort: string | null;
}

export interface ImageProviderInfo {
  name: string;
  model: string;
  /** Can also edit existing images. */
  edit: boolean;
}

export interface SystemStatus {
  deployment_profile?: "full" | "free-beta";
  /** "local": one owner without sign-in; "token": accounts sign in with roles. */
  auth_mode?: "local" | "token";
  disabled_capabilities?: string[];
  version: string;
  environment: string;
  database: string;
  offline_mode: boolean;
  providers: ProviderStatus[];
  routing: {
    offline: boolean;
    preferred_provider: string | null;
    routes: Record<string, { description: string; active_candidates: RouteCandidate[] }>;
  };
  agents: AgentInfo[];
  features: FeatureInfo[];
  /** Image providers in fallback order; empty when no image generation is configured. */
  image_providers: ImageProviderInfo[];
  personality: {
    name: string;
    tagline: string;
    traits: string[];
    humor: string;
    modes: Record<string, string>;
  };
  debug_traces: boolean;
}

/* ---- streaming chat events (Server-Sent Events) ---- */

export interface ChatMetaEvent {
  conversation_id: string;
  conversation_title: string;
  created_conversation: boolean;
  user_message_id: string;
  run_id: string;
  intent: string;
  intent_confidence: number;
  agent: string;
  requested_agent: string;
  requested_agent_available: boolean;
  language: LanguageCode;
  library_id?: string | null;
  library_name?: string | null;
}

export interface ChatDeltaEvent {
  text: string;
}

export interface ChatDoneEvent {
  message: Message;
  run: {
    id: string;
    provider: string | null;
    model: string | null;
    latency_ms: number | null;
    input_tokens: number | null;
    output_tokens: number | null;
  };
}

export interface ChatErrorEvent {
  code: string;
  message: string;
  hint: string;
  run_id: string;
  attempts: ProviderAttempt[];
}

/** What Hamroh is visibly doing before it answers: "searching", "reading", "working", … */
export interface ChatActivityEvent {
  stage: string;
}

export type ChatStreamEvent =
  | { type: "meta"; data: ChatMetaEvent }
  | { type: "activity"; data: ChatActivityEvent }
  | { type: "delta"; data: ChatDeltaEvent }
  | { type: "done"; data: ChatDoneEvent }
  | { type: "error"; data: ChatErrorEvent };

export interface ChatRequestBody {
  message: string;
  conversation_id?: string | null;
  project_id?: string | null;
  library_id?: string | null;
  clear_library?: boolean;
  agent?: string | null;
  /** "voice" asks Hamroh for short, spoken-style replies. */
  channel?: ChatChannel;
  /** Measured speaking time of a voice message, in seconds (Language Coach). */
  speech_seconds?: number | null;
  /** Language the speech recogniser heard (voice turns); used when the words are ambiguous. */
  language_hint?: LanguageCode | null;
  /** Uploaded documents this message is about, in the user's order (max 20). */
  attachments?: string[];
}

export interface VoiceAttempt {
  provider: string;
  ok: boolean;
  kind: string | null;
  message: string | null;
}

/** Server-side speech providers. Empty lists mean the browser's speech features are used. */
export interface VoiceStatus {
  speech_to_text: string[];
  text_to_speech: string[];
  realtime: boolean;
  /** Live speech-to-speech providers in the order to try; [] = turn-by-turn voice only. */
  realtime_providers?: RealtimeProvider[];
  realtime_max_minutes?: number;
  realtime_output_voice?: "native" | "elevenlabs";
  max_audio_mb: number;
  stores_audio: boolean;
  browser_fallback: boolean;
  /** Per provider: ok, or resting after repeated failures. */
  health?: Record<string, { state: "ok" | "resting"; failures: number; retry_in: number; last_error: string | null }>;
}

export type RealtimeProvider = "elevenlabs" | "gemini" | "openai";

/** OpenAI Realtime: the answer to the browser's WebRTC offer and the signed session. */
export interface RealtimeOpenAISession {
  conversation_id?: string | null;
  sdp: string;
  token: string;
  max_seconds: number;
}

/** Gemini Live: a single-use socket address and the setup locked into it. */
export interface RealtimeElevenLabsSession {
  context?: string;
  conversation_id?: string | null;
  conversation_token: string;
  token: string;
  max_seconds: number;
}

export interface RealtimeGeminiSession {
  output_voice?: "native" | "elevenlabs";
  conversation_id?: string | null;
  ws_url: string;
  setup: Record<string, unknown>;
  token: string;
  max_seconds: number;
}

export interface RealtimeToolResult {
  output: string;
  ok: boolean;
  conversation_id: string | null;
  /** The agent that answered (e.g. "research"), for the voice stage. */
  agent?: string | null;
  /** A Telegram message was prepared in this answer. */
  dispatched?: boolean;
  citations?: SourceCitation[];
  /** Hamroh's structured result (an Atlas command), the same one the screen uses. */
  presentation?: HamrohPresentation | null;
}

/**
 * Hamroh's structured answer to an Atlas command, built from the twin's dated rows. The
 * 3D screen (view, mahalla, indicator, layer) and the voice (`speech`) use the same one.
 */
export interface HamrohPresentation {
  intent: string;
  agent: string;
  visualization: "atlas_map" | "atlas_blocks" | "atlas_trend" | "atlas_decision" | "atlas_compare" | "none";
  action: "show" | "close" | "back" | "simulate";
  selected_area: string | null;
  indicator: string | null;
  layer: string | null;
  data: Record<string, unknown>;
  sources: string[];
  /** True only when the numbers come from imported, dated rows. */
  verified: boolean;
  /** What the data does not have, said aloud instead of a guess. */
  missing: string[];
  speech: string;
  follow_up_actions: string[];
}

/** One finished live-voice exchange as the server kept it. */
export interface RealtimeTurnResult {
  conversation_id: string | null;
  /** The exchange was written into the chat (not already saved by the `ezo` tool). */
  saved: boolean;
  memories_saved: number;
  /** A Telegram order ("Umiddan so'ra, ...") the live model answered itself: pass it to Hamroh now. */
  pass_to_tool?: boolean;
}

export interface VoiceTranscript {
  text: string;
  language: string | null;
  provider: string;
  attempts: VoiceAttempt[];
}

export type ArtifactType =
  | "document"
  | "spreadsheet"
  | "presentation"
  | "image"
  | "video"
  | "audio"
  | "code"
  | "report"
  | "research"
  | "other";

export interface ArtifactRef {
  id: string;
  title: string;
  type: ArtifactType | string;
  version: number;
  /** The main file's name ("Navoiy viloyati.docx"), so the card can show its format. */
  filename?: string | null;
}

/** One immutable version of an artifact. */
/** A file derived from a version: a presentation's PDF, web version and slide previews, … */
export interface ArtifactExport {
  name: string;
  filename: string;
  mime_type: string;
  size: number;
}

export interface ArtifactVersion {
  id: string;
  version_number: number;
  filename: string;
  mime_type: string;
  file_size: number;
  content_hash: string;
  provider: string | null;
  model: string | null;
  created_by: string;
  change_summary: string | null;
  parent_version_id: string | null;
  generation_metadata: Record<string, unknown>;
  source_references: SourceCitation[];
  created_at: string;
  current: boolean;
  is_text: boolean;
  exports: ArtifactExport[];
}

export interface Artifact {
  id: string;
  title: string;
  type: ArtifactType;
  status: "draft" | "generating" | "ready" | "failed";
  project_id: string | null;
  conversation_id: string | null;
  created_by_agent: string | null;
  provider: string | null;
  model: string | null;
  metadata: Record<string, unknown>;
  source_references: SourceCitation[];
  current_version: ArtifactVersion | null;
  version_count: number;
  created_at: string;
  updated_at: string;
}

export interface ArtifactDetail extends Artifact {
  versions: ArtifactVersion[];
}

export interface StoryScene {
  id: string;
  index: number;
  title: string;
  purpose: string;
  layout: string;
  text: string;
  visual_direction: string;
  speaker_notes: string;
  duration_seconds: number;
  transition: string;
  metadata: Record<string, unknown>;
  narration: { text: string; voice: string; timing: Record<string, unknown> } | null;
  assets: { id: string; scene_id: string | null; asset_type: string; artifact_id: string | null; source: string; metadata: Record<string, unknown> }[];
}

export interface StorySummary {
  id: string;
  title: string;
  goal: string;
  audience: string;
  language: string;
  format: "presentation" | "video" | "both";
  visual_style: string;
  aspect_ratio: string;
  project_id: string | null;
  scene_count: number;
  created_at: string;
  updated_at: string;
}

export interface Story extends StorySummary {
  metadata: Record<string, unknown>;
  scenes: StoryScene[];
  timeline: { scene_id: string; start_seconds: number; end_seconds: number; animation: Record<string, unknown> }[];
  total_seconds: number;
}

/** Who the user writes for: letterhead, contacts, house style (all entered by the user). */
export interface OrganizationProfileInput {
  name: string;
  org_type: "government" | "university" | "school" | "company" | "research" | "nonprofit" | "other";
  department?: string | null;
  address?: string | null;
  phone?: string | null;
  email?: string | null;
  website?: string | null;
  head_position?: string | null;
  head_name?: string | null;
  letterhead?: string | null;
  style_notes?: string | null;
  terminology?: Record<string, string>;
  is_default?: boolean;
  formatting?: OrganizationFormatting;
}

/** Standard document formatting of an organization (A4; centimetres and points). */
export interface OrganizationFormatting {
  font_name: string;
  font_size: number;
  line_spacing: number;
  indent_cm: number;
  margins_cm: { top: number; bottom: number; left: number; right: number };
}

export interface OrganizationProfile extends OrganizationProfileInput {
  id: string;
  has_logo: boolean;
  formatting: OrganizationFormatting;
}

/** An approved DOCX template or an example document of an organization. */
export interface OrganizationFile {
  id: string;
  kind: "template" | "example";
  title: string;
  filename: string;
  mime_type: string;
  size_bytes: number;
  doc_type: string | null;
  /** Templates: whether the {{matn}} marker shows where the text goes. */
  has_marker: boolean | null;
  excerpt: string | null;
}

/** A document type Hamroh can write (Professional Writing catalog). */
export interface WritingDocumentType {
  key: string;
  names: Record<string, string>;
  layout: string;
  mode: string;
  draft: boolean;
}

/** Translation (Stage C). */
export type TranslationLanguage = "uz" | "uz-cyrl" | "ru" | "en";
export type GlossaryLanguage = "uz" | "ru" | "en";
export type TranslationDomain = "general" | "official" | "academic" | "business" | "technical" | "legal";

export interface TranslateRequest {
  text: string;
  target: TranslationLanguage;
  source?: TranslationLanguage | null;
  domain?: TranslationDomain;
  use_glossary?: boolean;
  organization_id?: string | null;
}

/** Hamroh's checks of a translation against its source (warnings, nothing is changed). */
export interface TranslationQuality {
  ok: boolean;
  paragraphs: number;
  missing_numbers: string[];
  extra_numbers: string[];
  links_changed: string[];
  names_to_check: string[];
  terms_missing: string[];
  terms_used: number;
  empty_paragraphs: number[];
  untranslated_paragraphs: number[];
  length_warnings: number[];
  script_note: string | null;
  ambiguities: string[];
}

export interface TranslateResult {
  text: string;
  source_language: TranslationLanguage;
  target_language: TranslationLanguage;
  /** "model" or "transliteration" (Uzbek script change, no AI model). */
  method: string;
  quality: TranslationQuality;
  warnings: string[];
  terms: { source: string; target: string }[];
  provider: string | null;
  model: string | null;
}

export interface TransliterateResult {
  text: string;
  from_script: "latin" | "cyrillic" | null;
  to: "latin" | "cyrillic";
  engine: string;
}

export interface GlossaryTermInput {
  source_language: GlossaryLanguage;
  target_language: GlossaryLanguage;
  source_term: string;
  target_term: string;
  note?: string | null;
  organization_id?: string | null;
}

export interface GlossaryTerm extends GlossaryTermInput {
  id: string;
}

/** Career profile (Stage D): the only facts a CV and application letters are built from. */
export interface CareerExperience {
  role: string;
  organization?: string;
  location?: string;
  start?: string;
  end?: string;
  achievements?: string[];
}

export interface CareerEducation {
  institution: string;
  degree?: string;
  field?: string;
  start?: string;
  end?: string;
  notes?: string;
}

export interface CareerProfile {
  full_name: string;
  headline?: string | null;
  email?: string | null;
  phone?: string | null;
  location?: string | null;
  links?: string[];
  summary?: string | null;
  experience?: CareerExperience[];
  education?: CareerEducation[];
  skills?: string[];
  languages?: { language: string; level?: string }[];
  certificates?: { name: string; issuer?: string; year?: string }[];
}

/** Knowledge OS (K1): named libraries of sources Hamroh has read. Read-only: nothing from a
 * source is executed or installed. */
export interface KnowledgeLibrary {
  id: string;
  name: string;
  description: string;
  sources: number;
  created_at: string;
}

export type LearnedSourceKind = "website" | "github" | "pypi" | "npm";
export type LearnedSourceStatus = "queued" | "inspecting" | "reading" | "indexing" | "indexed" | "partial" | "failed";

export interface LearnedSourceLimits {
  max_pages?: number;
  max_depth?: number;
  max_total_mb?: number;
  max_file_kb?: number;
  max_seconds?: number;
  min_interval_seconds?: number;
  include_code?: boolean;
}

export interface LicenseReview {
  license: string | null;
  category: "permissive" | "copyleft_or_restricted" | "other" | "unknown";
  needs_review: boolean;
  note: string;
}

export interface LearnedSource {
  id: string;
  library_id: string;
  kind: LearnedSourceKind;
  target: string;
  title: string;
  status: LearnedSourceStatus;
  version: string | null;
  license: string | null;
  profile: {
    url?: string;
    access?: string;
    access_note?: string;
    publisher?: string | null;
    description?: string | null;
    license_review?: LicenseReview;
    docs_site?: { url: string; pages_read: number; error?: string };
    [key: string]: unknown;
  };
  limits: LearnedSourceLimits;
  stats: {
    documents?: number;
    indexed?: number;
    keyword_only?: number;
    failed?: number;
    skipped?: number;
    stopped?: string | null;
    seconds?: number;
    content_changed?: boolean;
  };
  security_flags: { kind: string; location: string; excerpt: string }[];
  error: string | null;
  last_checked_at: string | null;
  indexed_at: string | null;
  created_at: string;
  /** Only on POST: false when the source was already in that library. */
  created?: boolean | null;
}

export interface LearnedSourceDetail extends LearnedSource {
  documents: {
    id: string;
    title: string;
    url: string | null;
    status: KnowledgeStatus;
    chunk_count: number;
    size_bytes: number | null;
    error: string | null;
  }[];
}

export interface LearnSourceRequest {
  target: string;
  kind?: "auto" | LearnedSourceKind;
  library_id?: string | null;
  library_name?: string | null;
  limits?: LearnedSourceLimits;
}

/** Knowledge OS K3: Capability Analyzer domain models */
export type EvidenceLevel = "directly_supported" | "inferred" | "unverified";
export type RelevanceLevel = "high" | "medium" | "low" | "irrelevant";
export type CoverageLevel = "full" | "partial" | "none";
export type LicenseRisk = "safe" | "review_needed" | "copyleft" | "unknown";

export interface SourceEvidence {
  document_id?: string | null;
  title: string;
  url?: string | null;
  chunk_id?: string | null;
  excerpt: string;
  evidence_level: EvidenceLevel;
  outdated_warning?: string | null;
}

export interface ExistingEquivalent {
  kind: "tool" | "agent";
  name: string;
  coverage: CoverageLevel;
  notes: string;
}

export interface ProposedCapability {
  id: string;
  name: string;
  title: string;
  description: string;
  category: string;
  relevance: RelevanceLevel;
  relevance_reason: string;
  is_already_supported: boolean;
  existing_equivalents: ExistingEquivalent[];
  missing_functionality: string;
  required_dependencies: string[];
  required_permissions: string[];
  compatibility_notes: string;
  security_notes: string;
  licensing_notes: string;
  evidence: SourceEvidence[];
  confidence: number;
  evidence_gaps: string[];
  recommended_next_step: string;
  status: "proposal";
}

export interface SourceCapabilityAnalysis {
  source_id: string;
  source_title: string;
  source_target: string;
  source_kind: string;
  source_version?: string | null;
  license?: string | null;
  license_risk: LicenseRisk;
  main_purpose: string;
  security_flags_count: number;
  capabilities: ProposedCapability[];
  evidence_gaps: string[];
  is_incomplete: boolean;
  analyzed_at: string;
  status: "proposal";
}

export interface LibraryCapabilityReport {
  library_id: string;
  library_name: string;
  sources_count: number;
  analyzed_sources_count: number;
  capabilities_count: number;
  proposals: ProposedCapability[];
  existing_capabilities_overlap: string[];
  missing_capabilities_highlight: string[];
  security_warnings: string[];
  evidence_limitations: string[];
  status: "proposal";
  generated_at: string;
}

// --- District center (Tuman markazi) ---------------------------------------------------

export interface DistrictSource {
  url?: string;
  /** "records": a list of people; "platform": a connected platform's statistics. */
  format?: "records" | "platform";
  token_env?: string;
  auth_header?: string;
  auth_prefix?: string;
  items_path?: string;
  fields?: Partial<Record<"name" | "target" | "done" | "phone" | "area" | "position" | "external_id", string>>;
}

export interface DistrictSummary {
  target: number;
  done: number;
  percent: number | null;
  expected_share: number | null;
  days_left: number | null;
  behind: number;
}

export interface DistrictPerson {
  member_id: string;
  name: string;
  area: string;
  target: number;
  done: number;
  percent: number | null;
  expected: number | null;
  behind: boolean;
}

export interface DistrictProject {
  id: string;
  name: string;
  aliases: string[];
  description: string;
  unit: string;
  responsible_org: string;
  start_date: string | null;
  deadline: string | null;
  status: "active" | "paused" | "finished";
  source_kind: "manual" | "import" | "api";
  source: DistrictSource;
  last_sync_at: string | null;
  last_sync_error: string | null;
  /** Statistics from a connected platform have been read at least once. */
  connected?: boolean;
  has_unemployment?: boolean;
  summary?: DistrictSummary;
}

/** A connected platform's latest statistics (numbers only, no personal data). */
export interface DistrictSnapshot {
  observed_on?: string;
  previous?: Pick<DistrictSnapshot, "tables" | "time" | "observed_on" | "indicators">;
  format: "platform";
  source: string;
  title: string;
  time: string;
  indicators: { key: string; name: string; value: number; unit: string }[];
  tables: { name: string; incomplete?: boolean; columns: string[]; rows: (string | number)[][] }[];
  pages: Record<string, string>;
}

export interface DistrictProjectInput {
  name: string;
  aliases?: string[];
  description?: string;
  unit?: string;
  responsible_org?: string;
  start_date?: string | null;
  deadline?: string | null;
  source_kind?: "manual" | "import" | "api";
  source?: DistrictSource;
}

export interface DistrictMember {
  id: string;
  full_name: string;
  position: string;
  area: string;
  phone: string | null;
  external_id: string | null;
  telegram_recipient_id: string | null;
}

export interface DistrictNotice {
  id: string;
  project_id: string | null;
  member_id: string | null;
  recipient_name: string;
  text: string;
  channels: ("telegram" | "sms")[];
  status: "draft" | "sent" | "partly_sent" | "failed" | "cancelled";
  sender: string;
  approved_at: string | null;
  results: Record<string, { ok: boolean; id?: string | number; error?: string; unknown?: boolean }>;
  created_at: string | null;
}

/** A task, meeting notice or question to linked Telegram people, with their answers. */
export interface Dispatch {
  id: string;
  kind: "task" | "meeting" | "question";
  title: string;
  text: string;
  when_text: string;
  /** Where a meeting is ("Hokimiyatda"); a meeting is not sent without one. */
  place: string;
  status: "draft" | "sending" | "sent" | "partly_sent" | "failed" | "cancelled";
  /** "sent", "failed" (the text still went) or "" before sending. */
  voice: string;
  voice_error: string;
  sent_at: string | null;
  /** The exact Telegram text each person receives. */
  preview: string;
  recipients: {
    label: string;
    status: "pending" | "sent" | "failed";
    /** "answered": a written answer to a question, in `reason`. */
    response: "attending" | "declined" | "accepted" | "answered" | null;
    reason: string | null;
    error: string | null;
  }[];
  counts: {
    total: number;
    attending: number;
    declined: number;
    accepted: number;
    answered: number;
    waiting: number;
    failed: number;
  };
}

export interface DistrictChannels {
  telegram: boolean;
  sms: boolean;
  sms_sender: string | null;
  can_send: boolean;
  /** False for the hokim: projects are set up by the administrator. */
  can_manage?: boolean;
}

// --- Devonxona (office) -----------------------------------------------------------------

export type AppealState = "new" | "in_progress" | "answered" | "closed" | "overdue" | "due_soon";

export interface Appeal {
  id: string;
  number: string;
  applicant: string;
  contact: string;
  channel: string;
  summary: string;
  received_on: string;
  due_on: string;
  assignee: string;
  assignee_known: boolean;
  status: "new" | "in_progress" | "answered" | "closed";
  state: AppealState;
  answered_on: string | null;
  answer_artifact_id: string | null;
}

export interface GovTask {
  id: string;
  number: string;
  title: string;
  assignee: string;
  assignee_known: boolean;
  due_on: string | null;
  status: "open" | "done" | "cancelled";
  state: "open" | "done" | "cancelled" | "overdue" | "due_soon";
  done_on: string | null;
  meeting_id: string | null;
}

export interface GovMeeting {
  id: string;
  title: string;
  held_on: string;
  minutes_artifact_id: string | null;
}

// Skills (Ko'nikmalar): small tools Hamroh wrote for itself, run only after the owner approved
// the exact code (its SHA-256), in a locked container.
export interface SkillChecks {
  ok?: boolean;
  problems?: string[];
  imports?: string[];
}

export interface SkillSummary {
  id: string;
  name: string;
  description: string;
  input_hint: string;
  status: "draft" | "approved" | "disabled";
  code_sha256: string;
  approved: boolean;
  approved_at: string | null;
  checks: SkillChecks;
  updated_at: string | null;
}

export interface SkillRunInfo {
  id: string;
  status: "queued" | "running" | "completed" | "failed";
  input: unknown;
  output: unknown;
  error: string | null;
  duration_ms: number | null;
  created_at: string | null;
}

export interface SkillDetail extends SkillSummary {
  code: string;
  runs: SkillRunInfo[];
}

// Jadval: Hamroh's recurring jobs (never message other people).
export interface DecisionAssignment {
  title: string;
  responsible: string;
  due_on: string | null;
  deadline_text: string;
  for_us: boolean;
  task_id: string | null;
  task_number?: string;
}

export interface DecisionInfo {
  id: string;
  source: "lexuz" | "manual";
  title: string;
  url: string;
  issuer: string;
  doc_type: string;
  number: string;
  adopted_on: string | null;
  score: number;
  reasons: string[];
  status: "new" | "seen" | "analysed" | "dismissed";
  summary: string;
  assignments: DecisionAssignment[];
  created_at: string;
  analysed_at: string | null;
  text?: string;
  analysis_error?: { code: string; message: string };
}

export interface DecisionWatchInfo {
  enabled: boolean;
  region: string;
  keywords: string;
  min_score: number;
  notify_recipient_id: string | null;
  last_checked_at: string | null;
  last_error: string;
}

export type ScheduleKind = "weekly_report" | "monthly_report" | "deadline_digest" | "district_sync" | "lexuz_recheck" | "morning_brief";

export interface ScheduledJobInfo {
  id: string;
  kind: ScheduleKind;
  title: string;
  when: string;
  weekdays: string;
  at_time: string;
  month_day: number | null;
  enabled: boolean;
  notify_recipient_id: string | null;
  next_run_at: string;
  last_run_at: string | null;
  last_status: "completed" | "failed" | "running" | null;
}

export interface ScheduledRunInfo {
  id: string;
  job_id?: string;
  status: "running" | "completed" | "failed";
  summary: string;
  error: string | null;
  artifact_id: string | null;
  notified: boolean;
  started_at: string;
  finished_at: string | null;
}

/** The spoken morning briefing: every number is a count of real rows. */
export interface MorningBrief {
  day: string;
  generated_at: string;
  greeting: string;
  items: { kind: string; count: number; text: string; link: string; details: string[] }[];
  offer: { question: string; link: string; decision_id: string; drafts: number } | null;
  speech: string;
}

/** Xatirchi digital twin: confirmed, dated figures per mahalla and the objects in each. */
export type TwinIndicatorKey = "unemployment" | "poverty" | "tax_arrears" | "population" | "employment";
export type TwinFeatureKind =
  | "school"
  | "kindergarten"
  | "hospital"
  | "clinic"
  | "construction"
  | "power"
  | "gas"
  | "water"
  | "road";
export type TwinFeatureStatus = "ok" | "problem" | "building";

export interface TwinIndicator {
  key: TwinIndicatorKey;
  dates: string[];
  latest: string | null;
  reported: number;
  average: number | null;
  max: { area: string; value: number } | null;
  sources: string[];
}

export interface TwinFeature {
  id: string;
  area: string;
  kind: TwinFeatureKind;
  name: string;
  status: TwinFeatureStatus;
  note: string;
  source: string;
  observed_on: string;
}

export type TwinReason =
  | { code: "high"; indicator: TwinIndicatorKey; value: number; threshold: number; on: string }
  | { code: "rising"; indicator: TwinIndicatorKey; value: number; previous: number; since: string; on: string }
  | { code: "feature"; kind: TwinFeatureKind; name: string; note: string; on: string };

export interface TwinProblem {
  area: string;
  score: number;
  reasons: TwinReason[];
}

export interface TwinOverview {
  areas: string[];
  indicators: TwinIndicator[];
  /** indicator -> mahalla -> [[ISO day, value], …] ascending */
  series: Partial<Record<TwinIndicatorKey, Record<string, [string, number][]>>>;
  features: TwinFeature[];
  problems: TwinProblem[];
  generated_at: string;
}

export interface TwinObservationImport {
  indicator: TwinIndicatorKey;
  source: string;
  observed_on: string;
  rows: { area: string; value: number }[];
  confirmed: boolean;
}

export interface TwinFeatureImport {
  source: string;
  observed_on: string;
  rows: { area: string; kind: TwinFeatureKind; name: string; status: TwinFeatureStatus; note: string }[];
  confirmed: boolean;
}

// Hamroh doctor (super admin): diagnosis, self-test gate, supervised runtime changes.
export type DoctorErrorKind =
  | "auth" | "rate_limit" | "unavailable" | "timeout" | "model_not_found" | "bad_request"
  | "tool" | "pipeline" | "unknown";
export type DoctorChangeKind = "pause_provider" | "prefer_provider";
export type DoctorChangeStatus = "proposed" | "applied" | "rolled_back" | "rejected";

export interface DoctorErrorGroup {
  kind: DoctorErrorKind;
  source: string;
  signature: string;
  count: number;
  recovered: number;
  first_seen: string | null;
  last_seen: string | null;
  sample_runs: string[];
  cause: string;
  fix: string;
  remedy: DoctorChangeKind | null;
}

export interface DoctorAgentScore {
  agent: string;
  runs: number;
  failed: number;
  success_rate: number;
  fallback_rate: number;
  p50_ms: number;
  p95_ms: number;
  avg_tokens: number;
  score: number;
  status: "ok" | "slow" | "failing";
  reasons: string[];
  judged: boolean;
}

export interface DoctorTurnHealth {
  turns: number;
  failed: number;
  failure_rate: number;
  p50_ms: number;
  p95_ms: number;
}

export interface DoctorKnowledgeHealth {
  documents: number;
  indexed: number;
  partial: number;
  failed: number;
  pending: number;
  readable_share: number;
  sources: number;
  stale_sources: { id: string; title: string; checked: string }[];
  stale_count: number;
  failed_sources: { id: string; title: string }[];
  stale_days: number;
}

export interface DoctorSuite {
  key: string;
  total: number;
  correct: number;
  accuracy: number;
  threshold: number;
  required: boolean;
  skipped: boolean;
  passed: boolean;
  failures: { text: string; expected: string; got: string }[];
}

export interface DoctorSelfTest {
  id: string;
  trigger: string;
  passed: boolean;
  suites: DoctorSuite[];
  version: string | null;
  duration_ms: number;
  created_at: string;
}

export interface DoctorSuggestion {
  kind: DoctorChangeKind;
  target: string;
  reason: string;
  evidence: Record<string, unknown>;
}

export interface DoctorChange {
  id: string;
  kind: DoctorChangeKind;
  target: string;
  reason: string;
  evidence: Record<string, unknown> | null;
  status: DoctorChangeStatus;
  origin: string;
  baseline: DoctorTurnHealth | null;
  gate: { passed?: boolean; suites?: DoctorSuite[] } | null;
  outcome: { verdict?: "worse" | "holding" | "watching"; after?: DoctorTurnHealth; ended?: string } | null;
  created_at: string;
  applied_at: string | null;
  ended_at: string | null;
}

export interface DoctorOverview {
  days: number;
  turns: DoctorTurnHealth;
  errors: DoctorErrorGroup[];
  agents: DoctorAgentScore[];
  knowledge: DoctorKnowledgeHealth;
  suggestions: DoctorSuggestion[];
  changes: DoctorChange[];
  watched: { id: string; verdict: string; after: DoctorTurnHealth }[];
  self_test: DoctorSelfTest | null;
  routing: { providers: string[]; paused: string[]; preferred: string | null };
}
