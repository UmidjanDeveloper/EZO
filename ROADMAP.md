# EZO roadmap

Student V1 review candidate (`feat/student-v1-complete`): the separate native worker,
immutable raw revisions, exact indexed citations, Student UI and provider-backed
excerpt learning are described in [docs/STUDENT_V1_REVIEW.md](docs/STUDENT_V1_REVIEW.md).
Native execution in the public API remains disabled. Dedicated runtime approval,
live-provider quality evaluation and the documented dependency risks remain open;
this is not a production-readiness declaration. Historical milestone counts below
must not be used as this branch's validation results.

The owner-supplied [P0–P9 master roadmap](docs/master/OWNER_ROADMAP_P0_P9.md)
is now the authoritative product plan, supplemented by the eight-upstream/device
requirements. [The acceptance matrix](docs/master/ACCEPTANCE_MATRIX.md) maps that
scope to verified implementation and open gates. The historical Phase0–14 catalog
below remains the naming convention in `apps/api/src/ezo_api/agents/catalog.py`,
`apps/api/src/ezo_api/maturity.py` and older implementation records; it is not a
competing declaration that P0–P9 is complete.

Phase numbers follow the owner's *Universal Professional AI Robot* master prompt (2026-10-18):
Phase 1 Language Coach, Phase 2 Visual Agent, Phase 3 OCR + EZO Office, … Phase 14 optional
Ruflo. Older records in IMPLEMENTATION_STATUS keep the names they had when they were written
(there the Language Coach was "Phase 5" and the Visual Agent "Phase 6").

Maturity labels: **planned** (not built) · **experimental** (works in tests, may change) ·
**alpha** (usable end to end, young) · **beta** · **stable**. Nothing in EZO is beta or stable yet.

A phase is done only when the checks in [Verification](IMPLEMENTATION_STATUS.md#verification-convention)
pass: CI (lint, types, SQLite and PostgreSQL tests, migrations, web build, Playwright, Docker
images) plus the extended local checks listed for that phase.

## Current engineering priority — controlled Student foundation

- Native production processing remains **BLOCKED** pending a verified isolated runtime
  for D4/D6/D7. The coordinated implementation fails closed and removes OCR/Office
  binaries from production while retaining fixture regression coverage.
- Durable stored-text jobs, SQL pagination and the controlled Student text-reading API
  are implemented for independent review; PDF/DOCX/EPUB Student ingestion remains blocked.
  See [current architecture and gates](docs/P0_P1_CONTROLLED_STUDENT_REVIEW.md).
- No deployment, paid infrastructure, real provider use or K4–K7 is authorized here.

## Done

### Foundation — alpha
- Monorepo (pnpm + uv), Docker Compose, `scripts/ezo.py`, CI
- FastAPI, PostgreSQL (SQLite for tests), Alembic, authentication (local owner / token)
- `ModelProvider` (Anthropic, OpenAI, Gemini, offline notice), routing with fallback (`models.toml`)
- EzoCore pipeline: language, intent, agent selection, context, memory, plan, prompt,
  generation, verification, persistence, execution traces (no hidden reasoning stored)
- Personality engine; conversations, projects, streaming chat; memory with sensitivity filter
- Security basics: rate limiting, input limits, audit log, security headers
- Web UI: the EZO orb + conversation history; uz/en/ru, dark/light, mobile

### Knowledge — alpha
- Storage provider (local), validated uploads, parsers (PDF, DOCX, XLSX, CSV, TXT, MD, HTML)
- Ingestion with revisions, vector stores (pgvector / local), hybrid retrieval, citations
- Tool registry with logged calls; ResearchAgent (files + web, ranked sources, dated citations)
- Files page, paperclip upload, sources under answers

### Voice — alpha
- Presence: the orb shows real activity states only
- Turn-by-turn voice: STT/TTS provider interfaces, OpenAI voice, optional VoiceStudio service
  (separate AGPL container, `voice` profile), browser fallback; raw audio is never stored

### Artifacts — alpha
- Artifacts with immutable versions, restore as a new version, exports, safe downloads
- “Yaratilganlar / Created” page and artifact cards in chat
- Story projects (scenes, narration, timeline) — **experimental**, API only

### Documents — alpha
- Format services: DOCX, PDF, XLSX/CSV, Markdown/TXT, diff; `OCRProvider` interface only
- DocumentAgent: create, summarize, translate, proofread, rewrite, formal style, compare,
  spreadsheet analysis and creation, convert (offline)

### Presentations — alpha
- Own slide engine: 24 layouts, 5 themes, font-metric text fitting, native PPTX charts and
  tables, PDF, web version, PNG previews, layout QA with one repair round
- PresentationAgent with sources slide, StoryProject link and edits as new versions

### Sprint 0 — Stabilization
- One roadmap, catalog phases and maturity labels, verification convention (CI vs local)
- Docker images built and smoke-tested in CI, dependency audits, `docs/SECURITY.md`,
  Git workflow and licence decision documented for the owner

### Phase 1 — Language Coach + IELTS — removed (2026-12-04)
- EZO is for hokimiyats only: the language coach, IELTS simulator, multi-language examiner
  and read-aloud pronunciation check were removed with their API, pages and tables
  (migration 0031). Translation stays (Phase 5).

### Phase 2 — Visual Agent — alpha
- `ImageProvider` / `ImageEditProvider` with OpenAI and Gemini adapters; model IDs, quality
  and limits are configuration; fallback that never retries a declined request
- Every image re-encoded and checked (format allowlist, pixel cap, metadata stripped)
- VisualAgent: images, hero and product visuals, edits (conversation image or upload),
  diagrams, social graphics, logo concepts with variants — all versioned image artifacts with
  provider, model, prompt and dimensions
- Text is always drawn by EZO (diagrams, social graphics, logo sheets); without a provider the
  picture is an abstract, clearly labelled placeholder and nothing is claimed
- PresentationAgent: generated images on hero slides (per-deck limit), reused on edits;
  details in [docs/VISUAL_AGENT.md](docs/VISUAL_AGENT.md)

### Professional writing — alpha
- `writing/`: 30 document types (ariza, xizmat xati, bayonnoma, buyruq/qaror loyihasi,
  hisobot, ma'ruza, press-reliz, CV, motivatsion xat, tadqiqot taklifi…) with fields and
  structure; writing modes; Uzbek style rules and a deterministic style check
- Drafts validated: unknown details become placeholders, numbers/dates not given by the
  user are flagged, signing/approval claims are flagged; official papers marked QORALAMA
- Official-layout DOCX (+ PDF via LibreOffice, Markdown, text); templates without a model;
  organization profiles (letterhead, contacts, house style, preferred terms) in Settings

### Translation — alpha
- `translation/`: text translation (uz Latin, uz Cyrillic, ru, en) with domain styles;
  Uzbek Latin ↔ Cyrillic by fixed rules without a model (text, Word files in place)
- Documents reuse the existing pipeline: Word in place (DOCX fidelity), other files through
  Markdown, long files part by part; Cyrillic output converted by EZO, not the model
- Terminology memory (glossary, also per organization; migration 0009), used in prompts and
  checked afterwards; quality checks for numbers, dates, links, names, missing and
  untranslated paragraphs, script; bilingual two-column Word files
- Turn-based voice interpretation API (speech → text → translation → speech); simultaneous
  interpretation is not built (interface only)

### Phase 4 — Education, academic research and career — alpha (2026-10-19, Stage D)
- Teaching and study materials: lesson packages (Word + Excel + slides), quizzes with an
  EZO-built answer key, syllabi, rubrics, study plans, defense and interview questions;
  checks for answers, timing, weights and points; templates without a model
- Academic: OpenAlex literature search, research plans that cite only found works,
  reference lists by EZO in APA, MLA, Chicago, Harvard, IEEE and GOST; pasted reference
  lists formatted with every field verified against the text
- Career: career profile (migration 0010) in Settings, CV built exactly from it, letters
  and interview questions grounded in it
- Not yet: grade books, online tests, profile translation, live OpenAlex verification

### Government work mode — E1 organization profiles alpha (2026-10-19, Stage E)
- E1 (alpha): standard formatting, logo, approved Word templates with the `{{matn}}`
  marker, example documents as style references, terminology, ZIP export, deletion with
  files (migration 0011); used by official letters, other documents ("blankasida") and
  presentations
- Next: E2 secretary (minutes and task registers from notes, documents and — only with a
  real transcription provider — audio), E3 citizen appeals, E4 reports

### District — alpha (2026-11-18)
- District center ("Tuman markazi"): projects (xatlov, bandlik…) with a plan per responsible
  person, progress from an official JSON API (token only in `.env`), an Excel/CSV table or
  manual entry, pace against the deadline and who is behind (migration 0025)
- Chat: "Xatlov qalay ketyapti?" answers from stored numbers; "…ni ogohlantir" makes
  warning drafts; Telegram and SMS (Eskiz.uz) delivery only after the owner presses Send,
  each channel's real result stored and audited
- Next: the real field mapping of the official API once its documentation is available;
  employees reporting their own progress through their accounts or the Telegram bot

### Devonxona — alpha (2026-11-19)
- Citizens' appeals register (M-YYYY-NNNN, 15-day default deadline, overdue/due-soon computed
  daily), reply letters on the letterhead, meeting minutes from notes with a task register
  (T-YYYY-NNNN), reminders as approval-gated notices, weekly/monthly Word reports from the
  database (migration 0026)

### Knowledge OS — K1, K2 & K3 done (2026-10-19, Knowledge OS & SkillForge prompt)
- K1 (done): named knowledge libraries; learned sources — documentation websites
  (one site and folder, robots.txt, polite pacing, page/depth/size/time budgets), GitHub
  repositories (API metadata, licence, commit, file tree; README, docs, manifests, API
  specs, examples and entry points read as text; raw-file fallback), PyPI and npm packages
  (registry facts, README, linked documentation site); prompt-injection passages flagged
  and audit-logged; licence assessment for commercial use; migration 0012; chat ("… ni
  o'rgan", "o'rgangan manbalaringni ko'rsat") and the Knowledge page
- K2 (done): library-scoped retrieval in chat, citations with version/license/last_checked_at,
  freshness indicators (current, changed, not_recently_checked), turn continuity, library switching,
  ownership validation (no cross-user/cross-library leak), no silent fallback on empty/irrelevant results;
  migration 0013.
- K3 (done): capability analyzer service, 10-point structured proposals, EZO tool and agent registry
  comparison, evidence grading (directly_supported/inferred/unverified), cross-source deduplication,
  prompt-injection containment, read-only status guarantee, library & source capability APIs,
  chat analyzer intent, web UI capability inspection panel.
- K4–K6 (done, experimental, 2026-11-19, owner decision "Qafasda + tasdiq bilan"): the skill
  worker (Compose profile `skills`, owner's own PC) runs each skill in a fresh container from
  the pinned API image — no network, read-only root, 256 MiB, 32 PIDs, 20 s, no capabilities,
  UID 10001; EZO drafts a skill from chat ("O'zingga … vositasini qo'sh"), static checks
  (pure-computation imports only), the owner approves the exact code SHA-256 on the
  Ko'nikmalar page (audit-logged), new code clears the approval, the worker re-checks the hash
  before running; chat runs an approved skill by name and answers from its real output;
  migration 0028
- Next: K7 updates (re-learning sources); skills that read the user's own files
- Nothing read from a source is executed or installed; only owner-approved skill code runs

### Orchestration foundation — experimental
- `OrchestrationProvider` interface, native mission runner (in memory), deterministic
  complexity routing, approval gates, Ruflo security boundary and audit
- Not started from chat yet (see Phase 6)

## Universal professional agent master prompt (2026-10-18) — stage map

The owner's master prompt orders work as stages; they map onto this roadmap:
A Office completion → Phase 3 (done) · B Professional writing (done, alpha) ·
C Translation (done, alpha) · D Education & career → Phase 4 (done, alpha) · E Government work mode (E1
organization profiles done, alpha; E2–E4 next) · F Official knowledge → Phase 7 · G Press secretary / Telegram ·
H Durable missions → Phases 5–6 · I Advanced (voice, browser, developer, data, video,
business) → Phases 8–13 · J single-user beta · K SaaS (deferred until the owner approves).

## Next (in this order)

### Phase 3 — OCR + EZO Office ← current (alpha, partially complete — 2026-10-18; native OCR/Office disabled in the production image, see Known limitations)
- **Done:** local Tesseract OCR (uzb, uzb_cyrl, rus, eng) for scans and photos with page
  numbers, line boxes, engine confidence (shown as an engine score), orientation and
  deskew; OCR in ingestion and citations; scan → editable / layout Word and searchable PDF
- **Done:** offline PDF engine: merge, split, delete / extract / move / rotate pages,
  orientation, image ↔ PDF, page numbers, watermark, header/footer, lossless compression,
  metadata cleanup, inspect, page-level compare; chat attachments; uz/ru/en requests
- **Done:** DOCX edits in place that keep formatting (runs, styles, numbering, tables,
  images, headers/footers, hyperlinks), real tracked changes on request, find-and-replace
- **Done:** tables → Excel (Word exact; PDF and scans detected), spreadsheet operations
  (sort, filter, duplicates, totals, group-by) computed by EZO
- **Done:** long documents processed completely (section-aware parts, map-reduce
  summaries, resumable cache, whole-file search for questions); the 40,000-character
  limit is gone
- **Done (2026-10-18, Stage A):** Word/Excel → PDF with LibreOffice (in the Docker image
  and CI), export regression fixtures, conversion limits
- **Done (2026-11-19):** handwriting → text: a handwritten page goes to the AI provider's
  vision model (Tesseract reads print only); unclear words marked [?]; editable Word result
- **Not yet:** editing Word footnotes/comments/charts, an LLM planner for
  sheet operations, a document-viewer UI with page thumbnails beyond the first page

### Phase 5 — Durable tasks, jobs and worker
- **Done (2026-11-19, Jadval):** recurring jobs stored in the database (migration 0029) and
  run by the API's background scheduler with a lease per job (two processes never run one
  job twice; missed times while EZO was off run once): weekly/monthly office report (Word),
  deadline reminders, district project sync, LEX.UZ re-check; created from chat ("Har
  dushanba soat 9 da haftalik hisobot tayyorla") or the Jadval page; results kept per run
  and optionally sent to the owner's own linked Telegram chat; never to other people
- Persistent Task / Job / JobEvent / JobArtifact / JobApproval, `services/worker` with a real
  durable queue, recovery after restarts; chat never depends on the worker being up.
  Student P1 proposes PostgreSQL leases/fencing first to avoid a mandatory new Redis
  service; record/review the queue ADR before implementation. Redis remains an option
  when measured requirements justify it, rather than existing functionality
- Real schedules for personal automations; `S3StorageProvider`, backups and restore

### Phase 6 — Persistent native missions
- Mission tables + migration, missions started from chat for complex requests, progress
  (“3/5 steps”), approval cards for external-impact actions
- **Started (2026-12-06, experimental):** one durable mission type over the API
  (`/api/missions`): research → sourced report → presentation, idempotent, resumable after
  a lease expires, cancellable, with per-stage errors. Not yet started from chat.

### Phase 7 — Uzbekistan government and legal intelligence
- **Done (2026-11-19):** `OfficialSourceConnector` framework, legal documents with revisions,
  rate-limited resumable sync; LEX.UZ connector **verified live** with the owner's
  permission (text, number, status from the official listing, search, fetch by name,
  hokimiyat collection of 12 acts); see [docs/OFFICIAL_SOURCES.md](docs/OFFICIAL_SOURCES.md)
- Next: connectors for president.uz, E-qaror, gov.uz and ministry sites (each after an
  access review); a verified change feed; scheduled re-checks; publication/effective dates

### Phase 8 — Realtime voice
- Streaming STT → streaming response → streaming TTS, barge-in, turn detection, low latency

### Phase 9 — Developer Agent + website builder
- Sandboxed repository tools (no unrestricted shell), approvals for push/deploy/destructive
  changes, inspect → reproduce → patch → test → lint → typecheck → build → diff → report
- OpenCode evaluated as an optional, isolated execution backend only
  ([docs/OPENCODE_INTEGRATION_PLAN.md](docs/OPENCODE_INTEGRATION_PLAN.md)); not installed

### Phase 10 — Data Analyst
- **Done (2026-11-19, alpha):** DataAnalystAgent for an attached Excel/CSV: column
  statistics, trends over a date column (sum per period, change, linear fit R²), a linear
  forecast only when the fit is good (≥ 6 periods, R² ≥ 0.5, always called an estimate),
  robust outlier detection (median/MAD), group totals and strong correlations — all computed
  by EZO; an Excel report with native line and bar charts. The uploaded workbook is never
  opened in the API: CSV is read as text, XLSX from the isolated document worker's text
  (XLSX added to the worker's formats); sheet operations use the same path
- DataAnalystAgent: computed (never guessed) statistics, anomalies, trends, forecasts where
  appropriate, charts, dashboards, reports

### Phase 11 — Browser Agent
- Approved web actions (navigate, fill forms, download); approval before submitting,
  publishing, paying or changing accounts
- **Started (2026-12-06, experimental):** Chrome side panel (`apps/chrome-extension`):
  EZO proposes a short plan; only click / type / scroll on elements that were read; each
  step needs its own click (pay / send / delete / submit need a second confirmation); the
  effect is verified and reported as verified / not verified / unknown. Page text is
  data, never a command. No navigation or automatic form submission yet.

### Controlled self-improvement (2026-12-06, experimental)
- The owner records a routing failure (`/api/admin/governance/improvements/failure-cases`);
  `scripts/self_improve.py` runs a patch on a new worktree/branch, with the failure as a
  regression case, isolated tests (empty environment, no network) and a deterministic
  before/after gate; a DRAFT pull request only on request. Never merges or deploys.

### Phase 12 — Video / Motion
- StoryProject → scenes → visuals → narration → timeline → render → video artifact
  (OpenMontage only as an optional external AGPL service; licences re-checked first)

### Phase 13 — Business
- **Done (2026-11-19, alpha):** BusinessAgent — the owner's own numbers read into JSON and
  the unit economics computed by EZO (margin, break-even, monthly profit, payback); market and
  competitor facts only from cited web results; every number labelled [Fakt: n] / [Hisob] /
  [Taxmin] / [Faraz]; "Biznes reja tuz" also returns a Word plan
- BusinessAgent: idea, competitor and market analysis, pricing, unit economics, SWOT, pitch;
  every number marked as source-backed fact, estimate or assumption

### Phase 14 — optional Ruflo provider
- Only after native missions, approvals, tool permissions and the developer sandbox are
  mature; see [docs/RUFLO_INTEGRATION_PLAN.md](docs/RUFLO_INTEGRATION_PLAN.md). Off by default.

### Phase 15 — JARVIS Mode & OpenJarvis Local Device Companion
- **Done (2026-11-19):** device pairing (code confirmed on the JARVIS page), stored task
  plans with per-step owner authorization bound to a scope hash, signed device results,
  Telegram recipient linking and sending (district notices, employee self-reports), and
  computer control on the paired PC — open an allowed app, list or open a file in
  Downloads/Documents/Desktop, open an https address — each action approved first and off
  by default in the desktop app ("Kompyuterni boshqarish").
- Also done: the reference document chain (newest Downloads file → previous-file percentages
  → PDF → Telegram to a linked recipient, each external step approved) — from the JARVIS
  page and, since 2026-11-19, straight from chat.
- Upstream status per project: [docs/master/UPSTREAM_IMPLEMENTATION_MATRIX.md](docs/master/UPSTREAM_IMPLEMENTATION_MATRIX.md).

### Hokimiyat hand-over (2026-12)
- **Done (2026-12-04):** «Yangi qarorlar» — LEX.UZ's public feed of new acts is checked
  every 30 minutes under the source's rules and scored for the owner's region, district and
  topics; an act's (or pasted meeting minutes') assignments for local hokimiyats are read by
  the AI provider (acts published only as scanned PDFs: the first 10 pages as images), and
  chosen ones become Devonxona tasks. Chat: «Yangi qarorlar bormi?», «PQ-411 bo'yicha
  topshiriqlar». Serverless hosting (Vercel + Supabase) runs this from the cron entry point.
- Next: president.uz (after an access review from the deployed server), connecting the
  owner's other projects, optional Firecrawl provider.

## Known limitations (current)

- Intent and language detection are rule-based (transparent, can misread unusual phrasing).
- Semantic search and semantic memory need an OpenAI or Gemini key for embeddings; without one
  EZO uses keyword search and says so.
- Images and scanned PDFs use Tesseract OCR only where the native tools are installed
  and the test/development native exception is enabled. The production API image ships
  without Tesseract/LibreOffice and refuses native processing until a reviewed isolated
  executor handles it; the Student executor reads text PDF/DOCX/EPUB but has no OCR. OCR confidence is an engine score, not calibrated accuracy.
- Image generation needs an OpenAI or Gemini key; EZO-drawn diagrams work without one.
- Ingestion runs in the API process (resumed at startup); no separate worker yet.
- Voice is turn-by-turn; realtime voice is Phase 8.
- The rate limiter is in memory (one API process).
- Accounts: the owner creates them and sends one-time invite links (EZO_AUTH_MODE=token);
  employees set their own password. No self-signup and no billing.
- The web app shows API errors in uz/ru by their code (`apps/web/lib/i18n/errors.ts`); a
  code not in that list still shows the server's English text.
- Default model names in `apps/api/config/models.toml` and the image model settings must be
  kept current.
- Not yet: Qdrant vector store, S3 storage, model-based reranker (interfaces exist).
