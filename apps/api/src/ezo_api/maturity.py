"""How finished each Optimus capability is — the single source used by the API and the docs.

Labels:
- ``planned``      not implemented; Optimus says so and never pretends it ran
- ``experimental`` works in tests, interfaces may change, not for real work yet
- ``alpha``        usable end to end, tested, but young (expect rough edges)
- ``beta``         used for real work for a while, few known problems
- ``stable``       mature; changes are backwards compatible

Phases refer to ROADMAP.md (the one authoritative roadmap).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

Maturity = Literal["planned", "experimental", "alpha", "beta", "stable"]
MATURITY_LEVELS: tuple[Maturity, ...] = ("planned", "experimental", "alpha", "beta", "stable")


@dataclass(frozen=True, slots=True)
class Feature:
    key: str
    name: str
    phase: str
    maturity: Maturity
    note: str = ""


# Capabilities that are not agents. Keep in sync with ROADMAP.md (a test checks the keys).
FEATURES: tuple[Feature, ...] = (
    Feature("chat_core", "EzoCore chat, routing, personality", "Foundation", "alpha"),
    Feature("memory", "Memory (profile, project, semantic)", "Foundation", "alpha"),
    Feature("knowledge", "Files, knowledge base and citations", "Knowledge", "alpha"),
    Feature(
        "knowledge_os",
        "Learned sources: websites, GitHub repositories, PyPI / npm packages, libraries",
        "Knowledge OS",
        "experimental",
        "K1: registry and secure reading; skills (SkillForge) are not built",
    ),
    Feature("voice_turns", "Turn-by-turn voice (browser / OpenAI / VoiceStudio)", "Voice", "alpha"),
    Feature("presence", "Optimus orb activity states", "Voice", "alpha"),
    Feature("artifacts", "Artifacts with versions and exports", "Artifacts", "alpha"),
    Feature(
        "story_projects",
        "Story projects (scenes, narration, timeline)",
        "Artifacts",
        "experimental",
        "API only, no dedicated UI yet",
    ),
    Feature("documents", "DOCX / PDF / XLSX / CSV generation", "Documents", "alpha"),
    Feature(
        "presentations",
        "Slide engine, PPTX / PDF / web export, layout QA",
        "Presentations",
        "alpha",
    ),
    Feature(
        "orchestration",
        "Native multi-agent missions",
        "Orchestration foundation",
        "experimental",
        "in-memory, not started from chat yet",
    ),
    Feature(
        "visual",
        "Images, image edits, diagrams, social graphics, logo concepts, deck visuals",
        "Phase 2",
        "alpha",
        "generated pictures need an OpenAI or Gemini key; text is always drawn by Optimus",
    ),
    Feature(
        "ezo_office",
        "OCR + Optimus Office: PDF tools, scans, DOCX fidelity, long documents",
        "Phase 3",
        "alpha",
        "OCR needs Tesseract (in the Docker image); summaries and translations need a model; "
        "layout Word is not pixel-exact; Word footnotes/comments not edited",
    ),
    Feature(
        "professional_writing",
        "Professional writing: 30 official, academic and career document types, "
        "organization profiles",
        "Professional writing",
        "alpha",
        "drafts need an AI key (templates work offline); official papers stay drafts "
        "until a person approves them",
    ),
    Feature(
        "translation",
        "Translation: text and documents (uz Latin/Cyrillic, ru, en), glossary, quality "
        "checks, bilingual Word files, turn-based voice interpretation",
        "Translation",
        "alpha",
        "translation needs an AI key; Latin/Cyrillic conversion and the glossary work "
        "offline; interpretation is turn-based, not simultaneous",
    ),
    Feature(
        "education",
        "Teaching and study materials: lesson packages (Word, Excel, slides), quizzes with "
        "answer keys, syllabi, rubrics, study plans",
        "Phase 4",
        "alpha",
        "content needs an AI key (templates work offline); Optimus checks answer keys, timing, "
        "weights and points but a teacher must review the content",
    ),
    Feature(
        "academic_career",
        "Academic research assistance (OpenAlex literature, research plans, six citation "
        "styles, defense questions) and career documents (career profile, CV, letters, "
        "interview preparation)",
        "Phase 4",
        "alpha",
        "plans and letters need an AI key; literature search, citation formatting and the CV "
        "from the profile do not; OpenAlex live access was not verified from the build sandbox",
    ),
    Feature("jobs", "Durable tasks, jobs and background worker", "Phase 5", "planned"),
    Feature(
        "missions",
        "Persistent native missions in chat",
        "Phase 6",
        "experimental",
        "one durable mission type over the API: research → sourced report → presentation "
        "(/api/missions: idempotent, resumable, cancellable); not yet started from chat",
    ),
    Feature(
        "official_sources",
        "Official legal sources: connector framework, LEX.UZ proof of concept, sync",
        "Phase 7",
        "experimental",
        "LEX.UZ off by default; live access not yet verified; other sources not reviewed",
    ),
    Feature(
        "realtime_voice",
        "Live speech-to-speech with barge-in (Gemini Live, OpenAI Realtime)",
        "Phase 8",
        "experimental",
        "needs GEMINI_API_KEY or OPENAI_API_KEY (paid per minute); provider calls are "
        "tested against fakes, not yet against the live services from the build sandbox",
    ),
    Feature("data_analyst", "Data analyst agent and dashboards", "Phase 10", "planned"),
    Feature(
        "browser_agent",
        "Approved browser actions",
        "Phase 11",
        "experimental",
        "Chrome side panel: click / type / scroll one approved step at a time on the tab the "
        "user invoked Optimus on, each result checked; no navigation, no automatic submit; tested "
        "on scripted pages in Chromium, not yet on real sites",
    ),
    Feature("video", "Video / motion studio", "Phase 12", "planned"),
    Feature(
        "ruflo",
        "Optional Ruflo orchestration provider",
        "Phase 14",
        "planned",
        "audited; off by default",
    ),
)
