"""EzoCore: the turn pipeline behind every conversation.

    prepare  -> detect language, classify intent, select agent,
                persist the user message and open an AgentRun
    execute  -> load context, retrieve memory, plan, compose the prompt,
                stream from the routed model (with fallback), verify quality,
                persist the reply, capture memories, close the AgentRun

Every step is recorded in the AgentRun trace (names, timings, summaries —
never hidden model reasoning).
"""

from __future__ import annotations

import asyncio
import logging
import re
import uuid
from collections.abc import AsyncIterator, Callable, Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime
from typing import TYPE_CHECKING, Any, Literal
from zoneinfo import ZoneInfo

import anyio
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ezo_api.academic.requests import citation_request, wants_research_plan
from ezo_api.agents import legal_insight
from ezo_api.agents.base import AgentPlan, AgentTurn, GatherContext, Gathered
from ezo_api.agents.catalog import AGENTS
from ezo_api.agents.developer import wants_project_edit
from ezo_api.agents.district import wants_district, wants_district_follow_up
from ezo_api.agents.evidence import sub_questions
from ezo_api.agents.learning import wants_learning
from ezo_api.agents.references import latest_artifact
from ezo_api.agents.registry import AgentRegistry, AgentSelection
from ezo_api.agents.student_adapter import STUDENT_SPEC, StudentAdapterAgent, wants_student
from ezo_api.apis.router import live_needs
from ezo_api.core import dialect, messages
from ezo_api.core.attachment_follow_up import reuse_recent_attachments
from ezo_api.core.grounding import freshness, needs_grounding, place_context
from ezo_api.core.intent import Intent, IntentResult, classify_intent
from ezo_api.core.language import (
    DEFAULT_LANGUAGE,
    SUPPORTED_LANGUAGES,
    Language,
    detect_language,
)
from ezo_api.core.text import normalize
from ezo_api.core.trace import Tracer
from ezo_api.core.web_routing import WebRoute, is_chat, is_follow_up, route_web
from ezo_api.db.base import utcnow
from ezo_api.db.models import (
    AgentRun,
    Conversation,
    DistrictProject,
    KnowledgeDocument,
    KnowledgeLibrary,
    Message,
    Project,
    User,
)
from ezo_api.db.models.artifacts import ARTIFACT_TYPES
from ezo_api.documents.pdf.requests import parse_pdf_request
from ezo_api.education.catalog import wants_education
from ezo_api.improve import tuning
from ezo_api.jarvis.pc import parse_pc_command
from ezo_api.knowledge.retrieval.citations import (
    CITATION_RULES,
    format_sources_for_prompt,
    verify_citations,
)
from ezo_api.knowledge.retrieval.sources import number_sources
from ezo_api.memory import recall as recall_records
from ezo_api.memory.consent import memory_policy
from ezo_api.memory.model_extraction import extract_with_model
from ezo_api.memory.service import MemoryIndex, MemoryService, RetrievedMemory
from ezo_api.personality.profile import HumorLevel, PersonalityProfile
from ezo_api.personality.prompt import (
    PromptContext,
    PromptMemory,
    build_system_prompt,
    first_name,
)
from ezo_api.providers.router import (
    AllProvidersFailedError,
    ModelRouter,
    RoutedStream,
    RoutingConfigError,
    StreamInterruptedError,
)
from ezo_api.providers.types import ChatMessage, ChatRequest, StreamEnd, TextDelta, Usage
from ezo_api.reasoning import composite as composite_agent
from ezo_api.reasoning import decompose
from ezo_api.reasoning.verify import check_reply, conflicts, legal_coverage
from ezo_api.schedule.requests import wants_schedule
from ezo_api.skills.service import find_skill
from ezo_api.tools.base import ToolContext
from ezo_api.translation.requests import wants_translation
from ezo_api.twin.command import atlas_command
from ezo_api.visual.kinds import wants_edit as wants_visual_edit
from ezo_api.weather import default_place, places_in, wants_weather
from ezo_api.writing.catalog import wants_writing

if TYPE_CHECKING:
    from ezo_api.services import Services

# "Internetdan qidir", "search the web": the research agent's job, even without web search.
# "12 * 7 nechta?", "5 ning kvadrati necha?": arithmetic, not a lookup.
# A developer request that is a task (write/fix/build code), not a question about the world.
_CODE_TASK = re.compile(
    r"\b(yoz|tuz|tuzat|yarat|qur|debug|fix|write|build|implement|refactor|o'rnat|install|"
    r"deploy|kod\w*|code|script|функци|напиши|исправ|установ)"
)
_ASKS_FOR_WEB = re.compile(r"internet|\bweb\b|google|saytlar|интернет|в сети|гугл")

# Agents whose answers come from retrieval: in a library-scoped conversation they answer
# only from that library's sources.
LIBRARY_ANSWER_AGENTS = frozenset({"general", "research", "knowledge_os"})

logger = logging.getLogger(__name__)

TITLE_MAX_CHARS = 60
TRUNCATION_REASONS = {"max_tokens", "length", "MAX_TOKENS"}


class TurnError(Exception):
    """A request problem detected before streaming starts (maps to 4xx)."""

    def __init__(self, status: int, code: str, message: str) -> None:
        self.status = status
        self.code = code
        self.message = message
        super().__init__(message)


@dataclass(frozen=True, slots=True)
class TurnInput:
    text: str
    conversation_id: uuid.UUID | None = None
    project_id: uuid.UUID | None = None
    library_id: uuid.UUID | None = None
    clear_library: bool = False
    forced_agent: str | None = None
    channel: Literal["text", "voice"] = "text"
    speech_seconds: float | None = None
    attachments: tuple[uuid.UUID, ...] = ()
    # Language the speech recogniser heard; used when the words themselves are ambiguous.
    language_hint: Language | None = None


@dataclass(slots=True)
class PreparedTurn:
    user: User
    conversation: Conversation
    project: Project | None
    user_message: Message
    run: AgentRun
    language: str
    language_is_fixed: bool
    intent: IntentResult
    selection: AgentSelection
    tracer: Tracer
    created_conversation: bool
    channel: Literal["text", "voice"] = "text"
    speech_seconds: float | None = None
    attachments: tuple[uuid.UUID, ...] = ()
    library: KnowledgeLibrary | None = None
    task_text: str | None = None
    """The request the agent carries out, when it is not the message itself: "Yubordimku,
    tepada turibdi" re-runs the earlier request on the file attached to it."""


@dataclass(frozen=True, slots=True)
class CoreMeta:
    conversation_id: uuid.UUID
    conversation_title: str
    created_conversation: bool
    user_message_id: uuid.UUID
    run_id: uuid.UUID
    intent: str
    intent_confidence: float
    agent: str
    requested_agent: str
    requested_agent_available: bool
    language: str
    library_id: uuid.UUID | None = None
    library_name: str | None = None
    type: Literal["meta"] = "meta"


@dataclass(frozen=True, slots=True)
class CoreActivity:
    """What Hamroh is visibly doing before it answers: searching, reading, working…"""

    stage: str
    type: Literal["activity"] = "activity"


@dataclass(frozen=True, slots=True)
class CoreDelta:
    text: str
    type: Literal["delta"] = "delta"


@dataclass(frozen=True, slots=True)
class CoreDone:
    message: Message
    run: AgentRun
    type: Literal["done"] = "done"


@dataclass(frozen=True, slots=True)
class CoreError:
    code: str
    message: str
    hint: str
    run_id: uuid.UUID
    attempts: list[dict[str, Any]] = field(default_factory=list)
    type: Literal["error"] = "error"


CoreEvent = CoreMeta | CoreActivity | CoreDelta | CoreDone | CoreError


def make_title(text: str) -> str:
    title = " ".join(text.split())
    if len(title) <= TITLE_MAX_CHARS:
        return title
    cut = title[:TITLE_MAX_CHARS].rsplit(" ", 1)[0]
    return (cut or title[:TITLE_MAX_CHARS]) + "…"


async def _owned_attachments(
    session: AsyncSession, user_id: uuid.UUID, ids: tuple[uuid.UUID, ...]
) -> tuple[tuple[uuid.UUID, ...], list[str]]:
    """The attached files (in the given order) and their names; another user's (or an
    unknown) file is an error."""
    if not ids:
        return (), []
    rows = (
        await session.execute(
            select(
                KnowledgeDocument.id,
                KnowledgeDocument.filename,
                KnowledgeDocument.title,
                KnowledgeDocument.meta,
            ).where(KnowledgeDocument.id.in_(ids), KnowledgeDocument.user_id == user_id)
        )
    ).all()
    # A file read by iLovePDF is stored as "<name>.txt": show the name the user uploaded.
    names = {
        row.id: (row.meta or {}).get("source_filename") or row.filename or row.title for row in rows
    }
    if any(i not in names for i in ids):
        raise TurnError(404, "attachment_not_found", "An attached file was not found.")
    return ids, [names[i] for i in ids]


def _is_device_workflow(text: str) -> bool:
    """ "Downloads ichidagi eng oxirgi faylni PDF'ga aylantir va Telegram orqali Baxtiyorga
    yubor": the JARVIS document workflow on the paired computer (each step approved)."""
    from ezo_api.jarvis.planner import PlanError, plan_document_workflow

    try:
        plan_document_workflow(text)
    except PlanError as exc:
        # A Downloads + "latest" request with a missing detail still belongs to the computer
        # agent, which explains what is missing.
        return exc.code == "recipient_unclear"
    return True


async def _wants_data_analysis(session: AsyncSession, user_id: uuid.UUID, turn: TurnInput) -> bool:
    """Analysis words plus an attached spreadsheet (or, without attachments, a request that
    names a table/Excel file while one was uploaded)."""
    from ezo_api.agents.data_analyst import wants_analysis
    from ezo_api.analytics.table import CSV_MIMES, XLSX_MIME

    mimes = (XLSX_MIME, *CSV_MIMES)
    if turn.attachments:
        found = await session.scalar(
            select(KnowledgeDocument.id).where(
                KnowledgeDocument.id.in_(turn.attachments),
                KnowledgeDocument.user_id == user_id,
                KnowledgeDocument.mime_type.in_(mimes),
            )
        )
        return found is not None and wants_analysis(turn.text, has_sheet=True)
    return wants_analysis(turn.text, has_sheet=False) and (
        await session.scalar(
            select(KnowledgeDocument.id)
            .where(KnowledgeDocument.user_id == user_id, KnowledgeDocument.mime_type.in_(mimes))
            .limit(1)
        )
        is not None
    )


async def _names_district_project(session: AsyncSession, user_id: uuid.UUID, text: str) -> bool:
    from ezo_api.account.workspace import owner_id

    space = await owner_id(session, user_id)  # the hokim asks about the hokimiyat's projects
    names = list(
        await session.scalars(
            select(DistrictProject.name).where(DistrictProject.user_id == space).limit(200)
        )
    )
    if not names:
        return False
    if wants_district(text, names):
        return True
    from ezo_api.district import ask

    if not ask.WHY.search(normalize(text)):
        return False
    # "Uyshun mahallasi nega ishlamayapti?": a mahalla the hokimiyat's platforms list.
    rows = list(
        await session.scalars(
            select(DistrictProject).where(
                DistrictProject.user_id == space, DistrictProject.snapshot.is_not(None)
            )
        )
    )
    found = ask.asked_about(text, rows)
    return found is not None and found.project is not None


async def _follows_weather(session: AsyncSession, conversation_id: uuid.UUID, text: str) -> bool:
    """A bare place ("Xatirchi", "Samarqandda-chi?") right after a weather question: the
    user is answering "which place?", so the weather is read for that place."""
    if len(text.split()) > 3 or not places_in(text):
        return False
    previous = await session.scalar(
        select(Message.content)
        .where(Message.conversation_id == conversation_id, Message.role == "user")
        .order_by(Message.created_at.desc())
        .limit(1)
    )  # the current message is saved after routing, so this is the one before it
    return previous is not None and wants_weather(previous)


async def _previous_user_text(session: AsyncSession, conversation_id: uuid.UUID) -> str | None:
    """The conversation's previous user message (the current one is saved after routing)."""
    return await session.scalar(
        select(Message.content)
        .where(Message.conversation_id == conversation_id, Message.role == "user")
        .order_by(Message.created_at.desc())
        .limit(1)
    )


async def _wants_dispatch(
    session: AsyncSession, user_id: uuid.UUID, conversation_id: uuid.UUID, text: str, created: bool
) -> bool:
    """A Telegram task/meeting message, the "ha"/"yo'q" answer to its read-back, or a
    question about the answers to one already sent."""
    from ezo_api.dispatch import intent as dispatch_intent
    from ezo_api.dispatch.service import latest_draft, latest_sent

    if dispatch_intent.wants_dispatch(text):
        return True
    if not created and (dispatch_intent.is_confirm(text) or dispatch_intent.is_cancel(text)):
        return await latest_draft(session, user_id, conversation_id) is not None
    if not created:
        from ezo_api.dispatch.service import draft_words, needs_place

        draft = await latest_draft(session, user_id, conversation_id)
        if draft is not None:
            # The answer to "Yig'ilish qayerda bo'ladi?" ("Hokimiyatda", "Uyshun mahallasida").
            if needs_place(draft) and len(text.split()) <= 15:
                return True
            # "Umidjonga xabar yuborilsin: ..." — the owner's "ha" as a live voice passes it on.
            if dispatch_intent.restates(text, draft_words(draft)):
                return True
    if dispatch_intent.wants_status(text) or dispatch_intent.wants_report_out(text):
        return await latest_sent(session, user_id, meeting_first=False) is not None
    return False


async def _follows_district(session: AsyncSession, conversation_id: uuid.UUID, text: str) -> bool:
    """The previous answer in this conversation came from the District Center and this
    message asks to warn or write to someone ("Madaminga yubor", "uni ogohlantir")."""
    previous = await session.scalar(
        select(Message.agent)
        .where(Message.conversation_id == conversation_id, Message.role == "assistant")
        .order_by(Message.created_at.desc())
        .limit(1)
    )
    return previous == AGENTS[Intent.DISTRICT].key and wants_district_follow_up(text)


async def _latest_artifact_is_project(
    session: AsyncSession, user_id: uuid.UUID, conversation_id: uuid.UUID
) -> bool:
    latest = await latest_artifact(session, user_id, conversation_id, ARTIFACT_TYPES)
    return (
        latest is not None
        and latest.artifact_type == "code"
        and (latest.meta or {}).get("action") == "code_project"
    )


async def _latest_artifact_is_image(
    session: AsyncSession, user_id: uuid.UUID, conversation_id: uuid.UUID
) -> bool:
    latest = await latest_artifact(session, user_id, conversation_id, ARTIFACT_TYPES)
    return latest is not None and latest.artifact_type == "image"


# Tools whose success means a real file exists for the user (see `_verify`).
ARTIFACT_TOOLS = frozenset(
    {
        "create_document",
        "create_spreadsheet",
        "create_presentation",
        "create_graphic",
        "generate_image",
        "edit_image",
        "office_pdf",
        "ocr_export",
        "pdf_tool",
        "sheet_ops",
        "extract_tables",
        "build_project",
    }
)


class EzoCore:
    def __init__(
        self,
        router: ModelRouter,
        agents: AgentRegistry,
        personality: PersonalityProfile,
        timezone: str,
        context_message_limit: int,
        context_char_budget: int,
        max_output_tokens: int,
    ) -> None:
        self.router = router
        self.agents = agents
        self.personality = personality
        self.tz = ZoneInfo(timezone)
        self.context_message_limit = context_message_limit
        self.context_char_budget = context_char_budget
        self.max_output_tokens = max_output_tokens
        # Set by build_services once all services exist (tools need them).
        self.services: Services | None = None
        self.memory_index: MemoryIndex | None = None

    # ------------------------------------------------------------------ prepare

    def _wants_live_data(self, text: str, current: Intent) -> bool:
        """A question one of the enabled public data APIs answers ("100 USD necha so'm?")."""
        services = self.services
        hub = services.apis if services is not None else None
        if services is None or hub is None:
            return False
        if route_web(text).reason == "asks_for_web":
            return False  # explicit web requests are not silently answered from a data API
        if current == Intent.RESEARCH and (
            services.web_search is not None or _ASKS_FOR_WEB.search(normalize(text))
        ):
            return False  # web research answers it, or says honestly that it is not set up
        if current not in (Intent.GENERAL, Intent.RESEARCH):
            return False  # specialised agents (developer, documents, ...) keep their requests
        settings = services.settings
        needs = live_needs(
            text,
            default=default_place(settings.weather_place),
            today=datetime.now(ZoneInfo(settings.timezone)).date(),
            enabled=hub.enabled,
        )
        return bool(needs)

    async def _web_route(
        self,
        session: AsyncSession,
        conversation: Conversation,
        created: bool,
        text: str,
        current: Intent,
    ) -> WebRoute | None:
        """The web route of a general or developer message that needs the internet (None:
        the current agent keeps it). Chat, translation, editing and arithmetic never do."""
        previous = (
            await _previous_user_text(session, conversation.id)
            if not created and is_follow_up(text)
            else None
        )
        route = route_web(
            text,
            previous_user=previous,
            library_scope=conversation.library_id is not None,
            data_api=lambda t: self._wants_live_data(t, Intent.GENERAL),
        )
        if route.kind not in ("world_fact", "time_dependent", "web_search"):
            return None
        if (
            current == Intent.DEVELOPER
            and route.kind != "web_search"
            and _CODE_TASK.search(normalize(text))
        ):
            return None  # "Python'da fayl o'qish kodini yoz": the developer agent's task
        return route

    async def prepare(self, session: AsyncSession, user: User, turn: TurnInput) -> PreparedTurn:
        tracer = Tracer()
        conversation, project, library, created = await self._load_conversation(session, user, turn)
        said = turn.text
        task_text: str | None = None
        reused: tuple[uuid.UUID, ...] = ()
        if not turn.attachments and turn.forced_agent is None and not created:
            # "Yubordimku, tepada turibdi", "shu faylni qisqacha aytib ber": about the file
            # attached a moment ago in this conversation.
            found = await reuse_recent_attachments(session, conversation.id, turn.text)
            if found is not None and not await _wants_dispatch(
                session, user.id, conversation.id, turn.text, created
            ):
                try:
                    reused, _ = await _owned_attachments(session, user.id, found.attachments)
                except TurnError:
                    reused = ()  # the file was deleted since
                if reused:
                    task_text = found.task_text
                    turn = replace(turn, attachments=reused, text=task_text or turn.text)

        preferences = user.preferences or {}
        fixed = preferences.get("response_language")
        with tracer.step("detect_language") as step:
            if fixed in SUPPORTED_LANGUAGES:
                language, language_is_fixed = str(fixed), True
                step.summary = f"{language} (user preference)"
            else:
                fallback = turn.language_hint or DEFAULT_LANGUAGE
                language, language_is_fixed = detect_language(turn.text, fallback), False
                step.summary = language

        with tracer.step("classify_intent") as step:
            intent = classify_intent(turn.text)
            library_only = (
                conversation.library_id is not None
                and turn.forced_agent is None
                and not turn.attachments
            )
            if library_only and not wants_learning(turn.text, intent.intent):
                # Library-only mode: the answer comes from the selected library, and nothing
                # of the question goes to the internet (no web search, no weather or other
                # data API, no page fetch), whatever the question looks like. Working on
                # the library itself (analysing what was learned) stays with the learning
                # agent below.
                intent = IntentResult(Intent.RESEARCH, 1.0, ("library_only",), intent.scores)
            elif (
                turn.forced_agent is None
                and not turn.attachments
                and wants_learning(turn.text, intent.intent)
            ):
                # "Shu website'ni o'rgan: https://…", "github:owner/repo ni o'rgan",
                # "O'rgangan manbalaringni ko'rsat": the Knowledge OS reads the source.
                intent = IntentResult(Intent.LEARNING, 1.0, ("learning",), intent.scores)
            elif (
                turn.forced_agent is None
                and not turn.attachments
                and await _wants_dispatch(session, user.id, conversation.id, turn.text, created)
            ):
                # "Madamga ayt, shu topshiriqni bugunoq bajarsin", "Ertaga yig'ilish haqida
                # barchaga xabar ber", then "ha" / "kim keladi?": a Telegram dispatch.
                intent = IntentResult(Intent.CHANCERY, 1.0, ("telegram_dispatch",), intent.scores)
            elif turn.forced_agent is None and await _wants_data_analysis(session, user.id, turn):
                # "Shu Excel'ni tahlil qil", "trend va prognoz": computed statistics + charts.
                intent = IntentResult(Intent.DATA, 1.0, ("data_analysis",), intent.scores)
            elif turn.forced_agent is None and not turn.attachments and wants_schedule(turn.text):
                # "Har dushanba soat 9 da haftalik hisobot tayyorla": a recurring job (Jadval).
                intent = IntentResult(Intent.SCHEDULE, 1.0, ("recurring",), intent.scores)
            elif (
                turn.forced_agent is None
                and not turn.attachments
                and intent.intent
                in (Intent.GENERAL, Intent.RESEARCH, Intent.DISTRICT, Intent.BUSINESS)
                and (atlas := atlas_command(turn.text)) is not None
            ):
                # "Xatirchining raqamli egizagini ko'rsat", "Xatirchining bugungi holati
                # qanday?", "Eng muammoli mahallalar", "Xaritani yop": Hamroh's own map and
                # dated figures (the twin), never a web search about the district.
                intent = IntentResult(Intent.DISTRICT, 1.0, ("atlas", atlas.kind), intent.scores)
            elif (
                turn.forced_agent is None
                and not turn.attachments
                and intent.intent in (Intent.GENERAL, Intent.RESEARCH)
                and (
                    wants_weather(turn.text)
                    or (not created and await _follows_weather(session, conversation.id, turn.text))
                )
            ):
                # "Bugun ob-havo qanday?", "Ertaga Samarqandda yomg'ir yog'adimi?": live
                # numbers from Open-Meteo (the general agent reads them; nothing is guessed).
                intent = IntentResult(Intent.GENERAL, 1.0, ("weather",), intent.scores)
            elif (
                turn.forced_agent is None
                and not turn.attachments
                and intent.intent != Intent.SKILL
                and await find_skill(session, user.id, turn.text) is not None
            ):
                # "Kredit kalkulyatori: 50 mln, 24 oy" names an approved skill of the owner.
                intent = IntentResult(Intent.SKILL, 1.0, ("approved_skill",), intent.scores)
            elif (
                turn.forced_agent is None
                and not turn.attachments
                and not created
                and await _follows_district(session, conversation.id, turn.text)
            ):
                # "Nega bandlikda xatlov ketmayapti?" … then "Shu bo'yicha Madaminga yubor":
                # the request goes to the person about the project just discussed.
                intent = IntentResult(Intent.DISTRICT, 1.0, ("district_follow_up",), intent.scores)
            elif (
                turn.forced_agent is None
                and not turn.attachments
                and intent.intent in (Intent.GENERAL, Intent.DEVELOPER, Intent.DOCUMENT)
                and (parse_pc_command(turn.text) is not None or _is_device_workflow(turn.text))
            ):
                # "Kalkulyatorni och", "Yuklamalar papkasida nima bor?": one approved action on
                # the owner's paired computer.
                intent = IntentResult(Intent.COMPUTER, 1.0, ("pc_command",), intent.scores)
            elif (
                turn.forced_agent is None
                and intent.intent
                in (Intent.GENERAL, Intent.RESEARCH, Intent.DOCUMENT, Intent.BUSINESS)
                and await _names_district_project(session, user.id, turn.text)
            ):
                # "Xatlov qalay ketyapti?", "Aliyevni ogohlantir" about the account's own
                # district projects: the District Center answers from stored numbers.
                intent = IntentResult(Intent.DISTRICT, 1.0, ("district_project",), intent.scores)
            elif (
                intent.intent == Intent.GENERAL
                and turn.forced_agent is None
                and wants_visual_edit(turn.text)
                and await _latest_artifact_is_image(session, user.id, conversation.id)
            ):
                # "Fonini ko'k qil" right after an image: a change to that image.
                intent = IntentResult(Intent.VISUAL, 1.0, ("image_follow_up",), intent.scores)
            elif (
                intent.intent == Intent.GENERAL
                and turn.forced_agent is None
                and wants_project_edit(turn.text)
                and await _latest_artifact_is_project(session, user.id, conversation.id)
            ):
                # "Tugmani ko'k qil", "kontakt sahifasini qo'sh" right after a built website.
                intent = IntentResult(Intent.DEVELOPER, 1.0, ("project_follow_up",), intent.scores)
            elif (
                intent.intent
                in (
                    Intent.GENERAL,
                    Intent.LEGAL_RESEARCH,
                    Intent.RESEARCH,
                    Intent.BUSINESS,
                )
                and turn.forced_agent is None
                and wants_translation(turn.text)
            ):
                # "Inglizchaga tarjima qil: …", "Kirillga o'gir", "Glossariyga qo'sh: …":
                # translation work, whatever the text is about (not language practice;
                # presentations and images keep their own agents).
                intent = IntentResult(Intent.DOCUMENT, 1.0, ("translation",), intent.scores)
            elif (
                turn.forced_agent is None
                and (wants_research_plan(turn.text) or citation_request(turn.text) is not None)
                and intent.intent in (Intent.GENERAL, Intent.RESEARCH, Intent.BUSINESS)
            ):
                # "Ilmiy manbalarni top, tadqiqot rejasini tuz", "APA formatiga o'tkaz":
                # literature, plan and reference list as files.
                intent = IntentResult(Intent.DOCUMENT, 1.0, ("academic",), intent.scores)
            elif (
                turn.forced_agent is None
                and (education := wants_education(turn.text)) is not None
                and (
                    intent.intent in (Intent.GENERAL, Intent.RESEARCH, Intent.BUSINESS)
                    or (intent.intent == Intent.PRESENTATION and education.key == "lesson")
                )
            ):
                # "Test tuz", "dars ishlanmasi (taqdimoti bilan)", "o'qish rejasi":
                # teaching materials (Word + Excel, slides for lessons).
                intent = IntentResult(Intent.DOCUMENT, 1.0, ("education",), intent.scores)
            elif (
                intent.intent == Intent.GENERAL
                and turn.forced_agent is None
                and wants_writing(normalize(turn.text)) is not None
            ):
                # "Tushuntirish xati yoz", "CV tayyorla": a document to draft.
                intent = IntentResult(Intent.DOCUMENT, 1.0, ("writing",), intent.scores)
            elif (
                intent.intent == Intent.GENERAL
                and turn.forced_agent is None
                and (turn.attachments or parse_pdf_request(turn.text))
            ):
                # Files attached to the message (or a recognised PDF operation such as
                # "2-betni o'chir"): the request is about documents.
                intent = IntentResult(Intent.DOCUMENT, 1.0, ("attached_files",), intent.scores)
            elif turn.forced_agent is None and wants_student(turn.text):
                intent = IntentResult(Intent.GENERAL, 1.0, ("student",), intent.scores)
            elif (
                intent.intent == Intent.GENERAL
                and turn.forced_agent is None
                and not turn.attachments
                and needs_grounding(turn.text)
                and (place := place_context(turn.text)) is not None
                and freshness(turn.text) != "news"
                and is_chat(turn.text) is None  # "Bu matnni tahrir qil: …Xatirchi…" is editing
            ):
                # "Xatirchi tumanida nechta maktab bor?", "Xatirchi aholisi qancha?": a fact
                # about a district is searched and read, never answered from memory (and not
                # with a country-wide statistic).
                intent = IntentResult(
                    Intent.RESEARCH, 1.0, ("grounding", place.name), intent.scores
                )
            elif (
                turn.forced_agent is None
                and not turn.attachments
                and self._wants_live_data(turn.text, intent.intent)
            ):
                # "100 USD necha so'm?", "O'zbekiston aholisi qancha?", "Oxirgi zilzilalar":
                # live numbers from the public data APIs (ezo_api.apis) the question needs.
                intent = IntentResult(Intent.GENERAL, 1.0, ("live_data",), intent.scores)
            elif (
                intent.intent in (Intent.GENERAL, Intent.DEVELOPER)
                and turn.forced_agent is None
                and not turn.attachments
                and (
                    web_route := await self._web_route(
                        session, conversation, created, turn.text, intent.intent
                    )
                )
                is not None
            ):
                # "Navoiy viloyati hokimi kim?", "iPhone 16 qachon chiqarilgan?", "Bugun
                # dunyoda nima bo'ldi?", "Python 3.14 qachon chiqdi?", then "Qaysi sanada?":
                # facts about the world go to research (search, read, cite), never memory.
                intent = IntentResult(
                    Intent.RESEARCH,
                    0.9,
                    ("grounding", web_route.kind, web_route.reason),
                    intent.scores,
                )
            step.summary = f"{intent.intent.value} ({intent.confidence:.2f})" + (
                f" signals={list(intent.signals)}" if intent.signals else ""
            )

        with tracer.step("select_agent") as step:
            if self.services and self.services.settings.deployment_profile == "free-beta":
                selection = self.agents.select(Intent.GENERAL, "general")
            elif turn.forced_agent == "student" or (
                turn.forced_agent is None and wants_student(turn.text)
            ):
                selection = AgentSelection(agent=StudentAdapterAgent(), requested=STUDENT_SPEC)
            else:
                selection = self.agents.select(intent.intent, turn.forced_agent)
                if turn.forced_agent is None and turn.channel != "voice" and not turn.attachments:
                    selection = await self._decomposed(session, user.id, turn.text, selection)
            step.summary = selection.agent.spec.key + (
                f" covering unavailable {selection.requested.key}" if selection.is_fallback else ""
            )
            if isinstance(selection.agent, composite_agent.CompositeAgent):
                step.summary += " parts=" + ",".join(
                    agent.spec.key for _, agent in selection.agent.parts
                )

        attachments, attachment_names = await _owned_attachments(session, user.id, turn.attachments)
        if reused:
            # Not shown as this message's own files; remembered for the next follow-up.
            files: dict[str, Any] = {"reused_attachments": [str(a) for a in attachments]} | (
                {"task_text": task_text} if task_text else {}
            )
        elif attachments:
            files = {
                "attachments": [str(a) for a in attachments],
                "attachment_names": attachment_names,
            }
        else:
            files = {}
        user_message = Message(
            conversation_id=conversation.id,
            role="user",
            content=said,
            language=language,
            meta={"channel": turn.channel} | files,
        )
        run = AgentRun(
            user_id=user.id,
            conversation_id=conversation.id,
            status="running",
            intent=intent.intent.value,
            intent_confidence=intent.confidence,
            agent=selection.agent.spec.key,
            language=language,
            steps=[],
            attempts=[],
            tool_calls=[],
        )
        conversation.updated_at = utcnow()
        conversation.archived_at = None  # writing in an archived conversation brings it back
        session.add_all([user_message, run])
        await session.commit()

        return PreparedTurn(
            user=user,
            conversation=conversation,
            project=project,
            user_message=user_message,
            run=run,
            language=language,
            language_is_fixed=language_is_fixed,
            intent=intent,
            selection=selection,
            tracer=tracer,
            created_conversation=created,
            channel=turn.channel,
            speech_seconds=turn.speech_seconds,
            attachments=attachments,
            library=library,
            task_text=task_text,
        )

    async def _decomposed(
        self, session: AsyncSession, user_id: uuid.UUID, text: str, selection: AgentSelection
    ) -> AgentSelection:
        """Several read-only specialists for a request with independent parts."""
        if self.services is None or not decompose.is_candidate(text):
            return selection
        pieces = decompose.pieces(text)[: decompose.MAX_PARTS + 2]
        named = [await _names_district_project(session, user_id, piece) for piece in pieces]
        district = frozenset(i for i, hit in enumerate(named) if hit)
        parts = decompose.split(text, district)
        if not parts:
            return selection
        sqlite = session.get_bind().dialect.name == "sqlite"
        built = composite_agent.build(
            selection.agent,
            parts,
            self.agents.for_intent,
            parallel=not sqlite,
            session_factory=self.services.db.sessionmaker,
        )
        return selection if built is None else AgentSelection(built, selection.requested)

    async def _load_conversation(
        self, session: AsyncSession, user: User, turn: TurnInput
    ) -> tuple[Conversation, Project | None, KnowledgeLibrary | None, bool]:
        library: KnowledgeLibrary | None = None

        if turn.conversation_id is not None:
            conversation = await session.get(Conversation, turn.conversation_id)
            if conversation is None or conversation.user_id != user.id:
                raise TurnError(404, "conversation_not_found", "Conversation not found.")
            project = (
                await session.get(Project, conversation.project_id)
                if conversation.project_id
                else None
            )
            if turn.clear_library:
                conversation.library_id = None
            elif turn.library_id is not None:
                lib_check = await session.get(KnowledgeLibrary, turn.library_id)
                if lib_check is None:
                    raise TurnError(404, "library_not_found", "Knowledge library not found.")
                if lib_check.user_id != user.id:
                    raise TurnError(404, "library_not_found", "Knowledge library not found.")
                conversation.library_id = turn.library_id
            created = False
        else:
            project = None
            if turn.project_id is not None:
                project = await session.get(Project, turn.project_id)
                if project is None or project.user_id != user.id:
                    raise TurnError(404, "project_not_found", "Project not found.")
            target_lib_id = turn.library_id if not turn.clear_library else None
            if target_lib_id is not None:
                lib_check = await session.get(KnowledgeLibrary, target_lib_id)
                if lib_check is None:
                    raise TurnError(404, "library_not_found", "Knowledge library not found.")
                if lib_check.user_id != user.id:
                    raise TurnError(404, "library_not_found", "Knowledge library not found.")
            conversation = Conversation(
                user_id=user.id,
                project_id=project.id if project else None,
                library_id=target_lib_id,
                title=make_title(turn.text),
            )
            session.add(conversation)
            await session.flush()
            created = True

        if conversation.library_id is not None:
            library = await session.get(KnowledgeLibrary, conversation.library_id)
            if library is None:
                raise TurnError(404, "library_not_found", "Knowledge library not found.")
            if library.user_id != user.id:
                raise TurnError(404, "library_not_found", "Knowledge library not found.")

        return conversation, project, library, created

    # ------------------------------------------------------------------ execute

    async def execute(
        self, session: AsyncSession, prepared: PreparedTurn
    ) -> AsyncIterator[CoreEvent]:
        selection = prepared.selection
        yield CoreMeta(
            conversation_id=prepared.conversation.id,
            conversation_title=prepared.conversation.title,
            created_conversation=prepared.created_conversation,
            user_message_id=prepared.user_message.id,
            run_id=prepared.run.id,
            intent=prepared.intent.intent.value,
            intent_confidence=prepared.intent.confidence,
            agent=selection.agent.spec.key,
            requested_agent=selection.requested.key,
            requested_agent_available=selection.requested.available,
            language=prepared.language,
            library_id=prepared.library.id if prepared.library else None,
            library_name=prepared.library.name if prepared.library else None,
        )

        tracer = prepared.tracer
        routed: RoutedStream | None = None
        try:
            history = await self._load_history(session, prepared)
            memories = await self._retrieve_memories(session, prepared)
            recalled = await self._recall(session, prepared)
            plan = self._plan(prepared)
            gathered = Gathered()
            async for item in self._gather_with_activity(session, prepared, history):
                if isinstance(item, CoreActivity):
                    yield item
                else:
                    gathered = item
            system_prompt = self._compose_prompt(prepared, plan, memories, gathered, recalled)

            # Approved runtime changes (paused / preferred providers), re-read every 30 s.
            await tuning.sync(self.router, session)
            with tracer.step("route_model") as step:
                routed = self.router.open(plan.route)
                step.summary = f"route={plan.route} candidates=" + ",".join(
                    f"{c.provider.name}/{c.model}" for c in routed.candidates
                )
            prepared.run.route = plan.route

            request = ChatRequest(
                model="",  # filled per candidate by the router
                messages=history,
                system=system_prompt,
                max_output_tokens=self.max_output_tokens,
                hints={"language": prepared.language, "agent": selection.agent.spec.key},
            )
            parts: list[str] = []
            end: StreamEnd | None = None
            with tracer.step("generate") as step:
                async for event in routed.stream(request):
                    if isinstance(event, TextDelta):
                        parts.append(event.text)
                        yield CoreDelta(event.text)
                    else:
                        end = event
                selected = routed.selected
                step.summary = (
                    f"{selected.provider.name}/{end.model if end else selected.model}"
                    if selected
                    else ""
                )

            reply, quality = self._verify(prepared, "".join(parts), end, gathered)
            if recalled:
                quality["recalled"] = [hit.as_dict() for hit in recalled]
            if quality.get("appended"):
                yield CoreDelta(str(quality["appended"]))

            with tracer.step("verify_citations") as step:
                check = verify_citations(reply, gathered.sources)
                reply = check.text
                quality["citations"] = len(check.cited)
                if check.invalid_numbers:
                    quality["invalid_citations_removed"] = check.invalid_numbers
                step.summary = (
                    f"sources={len(gathered.sources)} cited={len(check.cited)} "
                    f"removed={check.invalid_numbers}"
                )
            with tracer.step("fact_check") as step:
                facts = check_reply(reply, gathered)
                verification: dict[str, Any] = {}
                if facts is not None:
                    verification["facts"] = facts.as_dict()
                if gathered.conflicts:
                    verification["conflicts"] = gathered.conflicts
                if isinstance(selection.agent, composite_agent.CompositeAgent):
                    verification["parts"] = selection.agent.outline()
                legal_turn = prepared.intent.intent == Intent.LEGAL_RESEARCH
                if gathered.legal or legal_turn:
                    grounded = bool(gathered.legal or gathered.sources)
                    coverage = legal_coverage(reply) if grounded else None
                    legal = dict(gathered.legal)
                    if coverage is not None:
                        legal["coverage"] = coverage.as_dict()
                    if legal:
                        verification["legal"] = legal
                if verification:
                    quality["verification"] = verification
                step.summary = (
                    f"checked={facts.checked} supported={facts.supported}" if facts else "skipped"
                ) + f" conflicts={len(gathered.conflicts)}"
            quality["citation_sources"] = [source.to_metadata() for source in check.cited]
            # Attach only source slices extracted by the connector, never model markdown.
            for index, part in enumerate(gathered.official_parts, start=len(gathered.sources) + 1):
                part.n = index
                quality["citation_sources"].append(
                    {**part.to_metadata(), "excerpt": part.excerpt, "official_part": True}
                )
            if gathered.verbatim:
                # The official text itself, character for character, after every rewrite of
                # the model's reply: no model or citation step ever touches it.
                block = "\n\n" + "\n\n".join(gathered.verbatim)
                reply += block
                quality["verbatim"] = len(gathered.verbatim)
                yield CoreDelta(block)

            message = await self._finish_success(
                session, prepared, routed, end, reply, quality, memories, gathered
            )
            yield CoreDone(message=message, run=prepared.run)
        except (AllProvidersFailedError, StreamInterruptedError, RoutingConfigError) as exc:
            yield await self._finish_failure(session, prepared, routed, exc)
        except BaseException as exc:
            # Includes client disconnects (cancellation): record the failure in the
            # trace, shielded from the cancellation, then let the exception propagate.
            with anyio.CancelScope(shield=True):
                await self._record_abort(session, prepared, routed, exc)
            raise

    async def _load_history(
        self, session: AsyncSession, prepared: PreparedTurn
    ) -> list[ChatMessage]:
        with prepared.tracer.step("load_context") as step:
            rows = (
                await session.scalars(
                    select(Message)
                    .where(Message.conversation_id == prepared.conversation.id)
                    .order_by(Message.created_at.desc())
                    .limit(self.context_message_limit)
                )
            ).all()
            history: list[ChatMessage] = []
            used = 0
            for row in rows:  # newest first
                if row.role not in ("user", "assistant"):
                    continue
                if history and used + len(row.content) > self.context_char_budget:
                    break
                used += len(row.content)
                history.append(ChatMessage(row.role, row.content))  # type: ignore[arg-type]
            history.reverse()
            step.summary = f"{len(history)} messages, {used} chars"
            return history

    async def _retrieve_memories(
        self, session: AsyncSession, prepared: PreparedTurn
    ) -> list[RetrievedMemory]:
        with prepared.tracer.step("retrieve_memory") as step:
            if not memory_policy(prepared.user.preferences).recall:
                step.summary = "disabled: memory recall is off (consent revoked or recall off)"
                return []
            retrieved = await MemoryService(session, self.memory_index).retrieve(
                prepared.user.id,
                prepared.user_message.content,
                prepared.conversation.project_id,
            )
            step.summary = f"{len(retrieved)} memories"
            return retrieved

    async def _recall(
        self, session: AsyncSession, prepared: PreparedTurn
    ) -> list[recall_records.RecallHit]:
        """Earlier chats, meetings, tasks and decisions when the user asks about them."""
        with prepared.tracer.step("recall") as step:
            text = prepared.user_message.content
            if not recall_records.wants_recall(text):
                step.summary = "not a recall question"
                return []
            if not memory_policy(prepared.user.preferences).recall:
                step.summary = "disabled: memory recall is off (consent revoked or recall off)"
                return []
            hits = await recall_records.recall(
                session,
                prepared.user.id,
                text,
                today=datetime.now(self.tz).date(),
                exclude_conversation=prepared.conversation.id,
            )
            step.summary = f"{len(hits)} records: " + ",".join(h.kind for h in hits)
            return hits

    async def _gather_with_activity(
        self, session: AsyncSession, prepared: PreparedTurn, history: list[ChatMessage]
    ) -> AsyncIterator[CoreActivity | Gathered]:
        """Run the gather step and stream the visible stage of each tool as it starts."""
        stages: asyncio.Queue[str] = asyncio.Queue()
        task = asyncio.create_task(self._gather(session, prepared, history, stages.put_nowait))
        last = ""
        try:
            while True:
                getter = asyncio.ensure_future(stages.get())
                done, _ = await asyncio.wait({task, getter}, return_when=asyncio.FIRST_COMPLETED)
                if getter not in done:
                    getter.cancel()
                    break
                stage = getter.result()
                if stage != last:
                    last = stage
                    yield CoreActivity(stage)
            yield task.result()
        finally:
            if not task.done():  # the client went away mid-gather
                task.cancel()
                with anyio.CancelScope(shield=True):
                    await asyncio.gather(task, return_exceptions=True)

    async def _gather(
        self,
        session: AsyncSession,
        prepared: PreparedTurn,
        history: list[ChatMessage],
        on_activity: Callable[[str], None] | None = None,
    ) -> Gathered:
        """Let the agent collect sources with tools (knowledge base, web)."""
        with prepared.tracer.step("gather") as step:
            if self.services is None:
                step.summary = "tools unavailable"
                return Gathered()
            earlier_user = [m.content for m in history[:-1] if m.role == "user"]
            selection = prepared.selection
            gathered = await selection.agent.gather(
                GatherContext(
                    turn=AgentTurn(
                        text=prepared.task_text or prepared.user_message.content,
                        language=prepared.language,
                        intent=prepared.intent,
                        requested=selection.requested,
                        channel=prepared.channel,
                        speech_seconds=prepared.speech_seconds,
                        attachments=prepared.attachments,
                    ),
                    tools=ToolContext(
                        session=session,
                        services=self.services,
                        user_id=prepared.user.id,
                        run_id=prepared.run.id,
                        project_scope=prepared.conversation.project_id,
                        library_scope=prepared.conversation.library_id,
                        conversation_id=prepared.conversation.id,
                        on_activity=on_activity,
                    ),
                    history_hint=earlier_user[-1][:500] if earlier_user else "",
                )
            )
            number_sources(gathered.sources)
            if gathered.legal:
                legal_insight.renumber(gathered.legal, gathered.sources)
            if isinstance(selection.agent, composite_agent.CompositeAgent):
                note = composite_agent.part_map_note(gathered.sources)
                if note:
                    gathered.notes.append(note)
            found = conflicts(gathered.sources, sub_questions(prepared.user_message.content))
            gathered.notes.extend(conflict.note() for conflict in found)
            if found:
                gathered.conflicts = [conflict.as_dict() for conflict in found]
            step.summary = f"sources={len(gathered.sources)} tools=" + ",".join(
                f"{c['tool']}:{'ok' if c['ok'] else 'failed'}" for c in gathered.tool_calls
            )
            return gathered

    def _plan(self, prepared: PreparedTurn) -> AgentPlan:
        with prepared.tracer.step("plan") as step:
            selection = prepared.selection
            plan = selection.agent.plan(
                AgentTurn(
                    text=prepared.task_text or prepared.user_message.content,
                    language=prepared.language,
                    intent=prepared.intent,
                    requested=selection.requested,
                    channel=prepared.channel,
                    speech_seconds=prepared.speech_seconds,
                    attachments=prepared.attachments,
                )
            )
            step.summary = f"route={plan.route} mode={plan.context_mode} steps={len(plan.steps)}"
            return plan

    @staticmethod
    def _dialect_note(prepared: PreparedTurn) -> tuple[str, ...]:
        """A literary reading of colloquial / dialect Uzbek, so the model is not misled
        by "boratti" or "otchotni opkel" (the user's own words stay as they said them)."""
        if prepared.language != "uz":
            return ()
        reading = dialect.standardize(prepared.user_message.content)
        if len(reading.changes) < 2 or len(reading.text) > 600:
            return ()
        pairs = ", ".join(f"{said} = {literary}" for said, literary in reading.changes[:8])
        return (
            "The user speaks colloquial or dialect Uzbek. Literary reading of their message: "
            f"«{reading.text}» ({pairs}). Understand it this way; answer in clear literary "
            "Uzbek without correcting how they speak.",
        )

    def _compose_prompt(
        self,
        prepared: PreparedTurn,
        plan: AgentPlan,
        memories: list[RetrievedMemory],
        gathered: Gathered,
        recalled: Sequence[recall_records.RecallHit] = (),
    ) -> str:
        with prepared.tracer.step("compose_prompt") as step:
            humor_pref = (prepared.user.preferences or {}).get("humor", "default")
            humor: HumorLevel = (
                humor_pref if humor_pref in ("off", "light", "normal") else self.personality.humor
            )
            project = prepared.project
            instructions = plan.instructions
            if prepared.library is not None:
                lib_desc = (
                    f" ({prepared.library.description})" if prepared.library.description else ""
                )
                if prepared.selection.agent.spec.key in LIBRARY_ANSWER_AGENTS:
                    instructions += (
                        f"\n\nSelected Knowledge Library: '{prepared.library.name}'{lib_desc}.\n"
                        "The user has scoped this conversation to this knowledge library only. "
                        "Answer strictly based on the retrieved sources from this library. "
                        "If the retrieved sources do not contain enough information to answer, "
                        "clearly and explicitly state that this knowledge library has no "
                        "relevant info."
                    )
                else:
                    # Translation, writing, practice, slides…: the task decides; the library
                    # is context, and only sources marked as from it may be called so.
                    instructions += (
                        f"\n\nThis conversation is linked to the knowledge library "
                        f"'{prepared.library.name}'. Do the requested task normally; call "
                        "something 'from this library' only when its source says so."
                    )
            prompt = build_system_prompt(
                self.personality,
                PromptContext(
                    mode=plan.context_mode,
                    language=prepared.language,
                    language_is_fixed=prepared.language_is_fixed,
                    humor=humor,
                    now=datetime.now(self.tz),
                    project_name=project.name if project else None,
                    project_description=project.description if project else None,
                    memories=[
                        PromptMemory(m.memory.memory_type, m.memory.category, m.memory.content)
                        for m in memories
                    ],
                    agent_instructions=instructions,
                    sources=(
                        CITATION_RULES + "\n\n" + format_sources_for_prompt(gathered.sources)
                        if gathered.sources
                        else ""
                    ),
                    notes=(
                        *gathered.notes,
                        *self._dialect_note(prepared),
                        *(
                            (
                                "The user asks about something from earlier. These are their "
                                "own records that match (cite the date and the place when you "
                                "use one; if none answers the question, say you found nothing "
                                "rather than guessing):",
                                *(hit.as_note() for hit in recalled),
                            )
                            if recalled
                            else ()
                        ),
                    ),
                    voice=prepared.channel == "voice",
                    user_first_name=first_name(prepared.user),
                    user_role=getattr(prepared.user, "role", "user") or "user",
                ),
            )
            step.summary = (
                f"mode={plan.context_mode} channel={prepared.channel} humor={humor} "
                f"chars={len(prompt)}"
            )
            return prompt

    def _verify(
        self,
        prepared: PreparedTurn,
        raw_reply: str,
        end: StreamEnd | None,
        gathered: Gathered | None = None,
    ) -> tuple[str, dict[str, Any]]:
        """Quality checks on the final reply (cheap, deterministic)."""
        with prepared.tracer.step("verify") as step:
            reply = raw_reply.strip()
            finish = end.finish_reason if end else None
            quality: dict[str, Any] = {"finish_reason": finish, "truncated": False}
            if not reply:
                reply = messages.text(
                    "refusal" if finish == "refusal" else "empty_reply", prepared.language
                )
                quality["appended"] = reply
                quality["replaced_empty"] = True
            elif finish in TRUNCATION_REASONS:
                notice = "\n\n" + messages.text("truncated", prepared.language)
                reply += notice
                quality["appended"] = notice
                quality["truncated"] = True
            failed = [
                c
                for c in (gathered.tool_calls if gathered else [])
                if c["tool"] in ARTIFACT_TOOLS and not c["ok"]
            ]
            if failed and not (gathered and gathered.artifacts):
                # Never let a model's wording ("Taqdimot tayyor") stand for a file that the
                # tool did not create (audit F19). The notice is fixed text, not generated.
                error = str(failed[-1].get("error") or "tool failed")[:200]
                notice = "\n\n" + messages.text("artifact_not_created", prepared.language).format(
                    error=error
                )
                reply += notice
                quality["artifact_failed"] = True
                quality["appended"] = (quality.get("appended") or "") + notice
            step.summary = (
                ", ".join(f"{k}={v}" for k, v in quality.items() if k != "appended" and v) or "ok"
            )
            return reply, quality

    async def _finish_success(
        self,
        session: AsyncSession,
        prepared: PreparedTurn,
        routed: RoutedStream,
        end: StreamEnd | None,
        reply: str,
        quality: dict[str, Any],
        memories: list[RetrievedMemory],
        gathered: Gathered,
    ) -> Message:
        run = prepared.run
        selected = routed.selected
        usage = end.usage if end else Usage()

        saved_memories = 0
        updated_memories: list[dict[str, str]] = []
        with prepared.tracer.step("save_memory") as step:
            policy = memory_policy(prepared.user.preferences)
            has_consent = policy.consent
            if policy.capture and not (
                self.services and self.services.settings.deployment_profile == "free-beta"
            ):
                # Facts about the user said in their own words ("Men hokimiyatda ...").
                found = await extract_with_model(self.router, prepared.user_message.content)
                capture = await MemoryService(session, self.memory_index).capture_from_message(
                    prepared.user.id,
                    prepared.user_message.content,
                    prepared.conversation.id,
                    prepared.conversation.project_id,
                    extra=found,
                )
                saved_memories = len(capture.created)
                updated_memories = [
                    {
                        "id": str(m.id),
                        "content": m.content,
                        "previous": str((m.history or [{}])[-1].get("content", "")),
                    }
                    for m in capture.updated
                ]
                step.summary = (
                    f"created={len(capture.created)} reinforced={len(capture.reinforced)} "
                    f"updated={len(capture.updated)} "
                    f"skipped_sensitive={capture.skipped_sensitive}"
                )
            elif not has_consent:
                step.summary = "disabled: explicit memory consent required"
            else:
                step.summary = "disabled: auto_memory is turned off in preferences"

        message = Message(
            conversation_id=prepared.conversation.id,
            role="assistant",
            content=reply,
            language=prepared.language,
            agent=prepared.selection.agent.spec.key,
            agent_run_id=run.id,
            meta={
                "provider": selected.provider.name if selected else None,
                "model": end.model if end else (selected.model if selected else None),
                "route": run.route,
                "requested_agent": prepared.selection.requested.key,
                "requested_agent_available": prepared.selection.requested.available,
                "finish_reason": quality.get("finish_reason"),
                "truncated": quality.get("truncated", False),
                "memories_used": [str(m.memory.id) for m in memories],
                "memories_saved": saved_memories,
                **({"memories_updated": updated_memories} if updated_memories else {}),
                **({"recalled": quality["recalled"]} if quality.get("recalled") else {}),
                "citations": quality.get("citation_sources", []),
                "sources_considered": len(gathered.sources),
                "artifacts": gathered.artifacts,
                **(
                    {"verification": quality["verification"]} if quality.get("verification") else {}
                ),
                **({"district_notices": gathered.notices} if gathered.notices else {}),
                **({"dispatches": gathered.dispatches} if gathered.dispatches else {}),
                **({"presentation": gathered.presentation} if gathered.presentation else {}),
            },
        )
        session.add(message)

        run.status = "completed"
        run.provider = selected.provider.name if selected else None
        run.model = end.model if end else (selected.model if selected else None)
        run.input_tokens = usage.input_tokens
        run.output_tokens = usage.output_tokens
        run.attempts = [a.as_dict() for a in routed.attempts]
        run.tool_calls = gathered.tool_calls
        run.latency_ms = prepared.tracer.elapsed_ms()
        run.steps = prepared.tracer.as_list()
        run.finished_at = utcnow()
        prepared.conversation.updated_at = utcnow()
        await session.commit()
        return message

    async def _finish_failure(
        self,
        session: AsyncSession,
        prepared: PreparedTurn,
        routed: RoutedStream | None,
        exc: Exception,
    ) -> CoreError:
        language = prepared.language
        if isinstance(exc, AllProvidersFailedError):
            code, message = "all_providers_failed", messages.text("all_providers_failed", language)
            hints = sorted({a.error_kind or "unknown" for a in exc.attempts})
            hint = _provider_hint(hints, language)
        elif isinstance(exc, StreamInterruptedError):
            code, message = "stream_interrupted", messages.text("stream_interrupted", language)
            hint = exc.error.hint
        else:
            code, message = "config_error", messages.text("config_error", language)
            hint = str(exc)
        logger.warning("Turn failed (%s): %s", code, exc)

        run = prepared.run
        attempts = [a.as_dict() for a in routed.attempts] if routed else []
        run.status = "failed"
        run.error = f"{code}: {exc}"[:2000]
        run.attempts = attempts
        run.latency_ms = prepared.tracer.elapsed_ms()
        run.steps = prepared.tracer.as_list()
        run.finished_at = utcnow()
        await session.commit()
        return CoreError(code=code, message=message, hint=hint, run_id=run.id, attempts=attempts)

    async def _record_abort(
        self,
        session: AsyncSession,
        prepared: PreparedTurn,
        routed: RoutedStream | None,
        exc: BaseException,
    ) -> None:
        try:
            await session.rollback()
            run = await session.get(AgentRun, prepared.run.id)
            if run is None:
                return
            run.status = "failed"
            run.error = f"aborted: {type(exc).__name__}: {exc}"[:2000]
            run.attempts = [a.as_dict() for a in routed.attempts] if routed else []
            run.steps = prepared.tracer.as_list()
            run.latency_ms = prepared.tracer.elapsed_ms()
            run.finished_at = utcnow()
            await session.commit()
        except Exception:
            logger.exception("Could not record aborted run %s", prepared.run.id)
        if not isinstance(exc, Exception):
            logger.info("Turn %s aborted (%s)", prepared.run.id, type(exc).__name__)
        else:
            logger.error("Turn %s crashed", prepared.run.id, exc_info=exc)


def _provider_hint(kinds: list[str], language: str = "en") -> str:
    if "auth" in kinds:
        return messages.text("hint_auth", language)
    if "model_not_found" in kinds:
        return messages.text("hint_model", language)
    if "rate_limit" in kinds:
        return messages.text("hint_rate", language)
    if "unavailable" in kinds or "timeout" in kinds:
        return messages.text("hint_network", language)
    return messages.text("hint_other", language)
