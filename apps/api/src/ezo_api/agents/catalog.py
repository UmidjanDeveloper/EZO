"""Catalog of Optimus agents, their roadmap phase and maturity.

Agents that are not implemented yet are listed as ``planned`` with the roadmap
phase that will deliver them (ROADMAP.md). EzoCore never pretends an
unavailable agent ran: availability is derived from the maturity label.
"""

from __future__ import annotations

from dataclasses import dataclass

from ezo_api.core.intent import Intent
from ezo_api.maturity import Maturity
from ezo_api.personality.profile import ContextMode


@dataclass(frozen=True, slots=True)
class AgentSpec:
    key: str
    intent: Intent
    names: dict[str, str]  # uz / en / ru
    description: str
    maturity: Maturity
    phase: str
    """Roadmap section that delivered (or will deliver) the agent."""
    context_mode: ContextMode
    route: str
    limitation_note: str = ""
    """Extra instructions for GeneralAgent when it covers for this agent."""

    @property
    def available(self) -> bool:
        return self.maturity != "planned"


AGENTS: dict[Intent, AgentSpec] = {
    spec.intent: spec
    for spec in [
        AgentSpec(
            "general",
            Intent.GENERAL,
            {"uz": "Umumiy hamroh", "en": "General Companion", "ru": "Общий компаньон"},
            "Natural conversation, brainstorming, goals and personal assistance.",
            maturity="alpha",
            phase="Foundation",
            context_mode="casual",
            route="chat",
        ),
        AgentSpec(
            "presentation",
            Intent.PRESENTATION,
            {"uz": "Taqdimot agenti", "en": "Presentation Agent", "ru": "Агент презентаций"},
            "Narrative, slide architecture, layout QA and PPTX/PDF/web export.",
            maturity="alpha",
            phase="Presentations",
            context_mode="professional",
            route="reasoning",
        ),
        AgentSpec(
            "developer",
            Intent.DEVELOPER,
            {"uz": "Dasturchi agent", "en": "Developer Agent", "ru": "Агент-разработчик"},
            "Builds websites, programs and bots as downloadable projects (ZIP, one-file "
            "website with preview) and changes them on request; explains and debugs code. "
            "Generated code is not run by Optimus.",
            maturity="alpha",
            phase="Phase 9",
            context_mode="technical",
            route="coding",
            limitation_note=(
                "The Developer Agent (repository access, running tests, git) is not available "
                "yet. You cannot see the user's repository or run code. Help with the code the "
                "user pastes, and ask them to paste relevant files or error messages. Never "
                "claim code works unless it was actually run."
            ),
        ),
        AgentSpec(
            "legal_research",
            Intent.LEGAL_RESEARCH,
            {
                "uz": "Huquqiy tadqiqot agenti",
                "en": "Legal Research Agent",
                "ru": "Агент правовых исследований",
            },
            "Uzbekistan legislation from synchronized official texts (LEX.UZ proof of "
            "concept), with status, dates and live currentness checks.",
            maturity="experimental",
            phase="Phase 7",
            context_mode="professional",
            route="reasoning",
        ),
        AgentSpec(
            "research",
            Intent.RESEARCH,
            {"uz": "Tadqiqot agenti", "en": "Research Agent", "ru": "Исследовательский агент"},
            "Current web research, source comparison and citations.",
            maturity="alpha",
            phase="Knowledge",
            context_mode="professional",
            route="research",
        ),
        AgentSpec(
            "document",
            Intent.DOCUMENT,
            {"uz": "Hujjat agenti", "en": "Document Agent", "ru": "Агент документов"},
            "Reading, creating, editing, comparing and converting DOCX, PDF, XLSX and CSV.",
            maturity="alpha",
            phase="Documents",
            context_mode="professional",
            route="chat",
        ),
        AgentSpec(
            "business",
            Intent.BUSINESS,
            {"uz": "Biznes agenti", "en": "Business Agent", "ru": "Бизнес-агент"},
            "Idea evaluation, market and competitor research (web, cited), pricing, unit "
            "economics computed by Optimus, SWOT and a business plan; every number labelled as a "
            "sourced fact, a computation, an estimate or an assumption.",
            maturity="alpha",
            phase="Phase 13",
            context_mode="professional",
            route="reasoning",
        ),
        AgentSpec(
            "visual",
            Intent.VISUAL,
            {"uz": "Vizual agent", "en": "Visual Agent", "ru": "Визуальный агент"},
            "Image generation and editing, diagrams, social graphics, logo concepts.",
            maturity="alpha",
            phase="Phase 2",
            context_mode="casual",
            route="chat",
        ),
        AgentSpec(
            "data_analyst",
            Intent.DATA,
            {"uz": "Ma’lumot tahlilchisi", "en": "Data Analyst", "ru": "Аналитик данных"},
            "Analyses an Excel/CSV table: statistics, trends over time, a cautious linear "
            "forecast, unusual values, group totals and correlations — every number computed "
            "by Optimus — and returns an Excel file with charts.",
            maturity="alpha",
            phase="Phase 10 — Data Analyst",
            context_mode="technical",
            route="chat",
        ),
        AgentSpec(
            "decisions",
            Intent.DECISIONS,
            {"uz": "Yangi qarorlar", "en": "New decisions", "ru": "Новые решения"},
            "Watches LEX.UZ for new decrees, resolutions and laws, scores them for the owner's "
            "district, reads an act's (or pasted meeting minutes') assignments for local "
            "hokimiyats and turns chosen ones into Devonxona tasks.",
            maturity="alpha",
            phase="Hokimiyat hand-over (2026-12)",
            context_mode="technical",
            route="chat",
        ),
        AgentSpec(
            "schedule",
            Intent.SCHEDULE,
            {"uz": "Jadval", "en": "Schedule", "ru": "Расписание"},
            "Runs Optimus's recurring jobs in the background — weekly/monthly office report, "
            "deadline reminders, district project sync, LEX.UZ re-check — and keeps the results.",
            maturity="alpha",
            phase="Phase 5 — Durable tasks, jobs and worker",
            context_mode="technical",
            route="chat",
        ),
        AgentSpec(
            "skill",
            Intent.SKILL,
            {"uz": "Ko‘nikmalar", "en": "Skills", "ru": "Навыки"},
            "Writes small Python tools for itself; each runs only after the owner approves its "
            "exact code, and only in a locked container without network.",
            maturity="experimental",
            phase="Knowledge OS — K1, K2 & K3 done (2026-10-19, Knowledge OS & SkillForge prompt)",
            context_mode="technical",
            route="coding",
        ),
        AgentSpec(
            "computer",
            Intent.COMPUTER,
            {"uz": "Kompyuter", "en": "Computer", "ru": "Компьютер"},
            "Opens an allowed app, a file in Downloads/Documents/Desktop or an https site, and "
            "lists those folders on the paired computer — each action only after the owner "
            "approves it.",
            maturity="experimental",
            phase="Phase 15",
            context_mode="technical",
            route="chat",
        ),
        AgentSpec(
            "chancery",
            Intent.CHANCERY,
            {"uz": "Devonxona", "en": "Office (devonxona)", "ru": "Канцелярия"},
            "Citizens' appeals register with deadlines and reply letters, meeting minutes with "
            "a task register, reminders (sent only after approval) and weekly/monthly reports.",
            maturity="alpha",
            phase="District",
            context_mode="professional",
            route="chat",
        ),
        AgentSpec(
            "district",
            Intent.DISTRICT,
            {"uz": "Tuman markazi", "en": "District Center", "ru": "Районный центр"},
            "District projects (xatlov, bandlik…): progress from the official API, Excel or "
            "manual entries, who is behind, and warnings sent by Telegram/SMS only after the "
            "owner approves each one.",
            maturity="alpha",
            phase="District",
            context_mode="professional",
            route="chat",
        ),
        AgentSpec(
            "knowledge_os",
            Intent.LEARNING,
            {"uz": "Bilim tizimi", "en": "Knowledge OS", "ru": "Система знаний"},
            "Learns websites, GitHub repositories and PyPI/npm packages into named knowledge "
            "libraries (read-only: nothing from a source is executed or installed).",
            maturity="experimental",
            phase="Knowledge OS",
            context_mode="technical",
            route="chat",
        ),
    ]
}
