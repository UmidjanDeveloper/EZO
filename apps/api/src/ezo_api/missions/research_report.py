"""Research → sourced report → presentation, as one durable mission.

Stages run in order; each writes its result into the mission row before the next starts:

    research      the research agent gathers sources (same limits and evidence checks as
                  chat); the model writes a report with [n] citations; citation numbers
                  that match no source are removed; no sources → the stage fails (a report
                  without sources is not made)
    report        create_document: a Word report (+PDF/MD) with a "Manbalar" list
    presentation  create_presentation: a PPTX deck built from the report's sections

Durability and control:
- a restart loses at most the stage that was running; `advance` resumes from the first
  unfinished stage and never repeats a finished one;
- a stage that may have created its file before the crash looks for that file first
  (tagged with the mission ID) instead of creating a second copy;
- the runner holds a lease; a second runner cannot work on the same mission, and an
  expired lease (dead runner) lets `resume` take over;
- cancel takes effect between stages; a stage error ends the mission `failed` with the
  stage named, and `resume` retries from that stage only.
"""

from __future__ import annotations

import logging
import re
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import and_, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ezo_api.agents.base import AgentTurn, GatherContext
from ezo_api.agents.catalog import AGENTS
from ezo_api.agents.research import RESEARCH_INSTRUCTIONS, ResearchAgent
from ezo_api.core.intent import Intent, IntentResult
from ezo_api.db.base import utcnow
from ezo_api.db.models import Artifact, ResearchMission
from ezo_api.knowledge.retrieval.citations import format_sources_for_prompt, verify_citations
from ezo_api.knowledge.retrieval.sources import SourceRef, number_sources
from ezo_api.providers.types import ChatMessage, ChatRequest, TextDelta
from ezo_api.services import Services
from ezo_api.tools.base import ToolContext

logger = logging.getLogger(__name__)

LEASE_SECONDS = 300
STAGES = ("research", "report", "presentation")
MAX_SLIDE_SECTIONS = 8
REPORT_PROMPT = (
    RESEARCH_INSTRUCTIONS
    + "\n\nWrite a short report in Markdown for the question below, in the user's language: "
    "a '# ' title, then '## ' sections (summary first), each with a few sentences or "
    "bullets. Cite every fact with its source number in square brackets. Do not add a "
    "source list (Optimus adds it). If the sources do not answer a part, say so in a final "
    "'## Topilmadi' section."
)


class StageError(Exception):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


@dataclass(slots=True)
class StageContext:
    services: Services
    session: AsyncSession
    mission: ResearchMission

    def tools(self) -> ToolContext:
        return ToolContext(
            session=self.session,
            services=self.services,
            user_id=self.mission.user_id,
            conversation_id=self.mission.conversation_id,
        )


# --- create / control ------------------------------------------------------------------


async def create_mission(
    session: AsyncSession,
    user_id: uuid.UUID,
    question: str,
    idempotency_key: str,
    conversation_id: uuid.UUID | None = None,
) -> tuple[ResearchMission, bool]:
    """(mission, created). The same key returns the existing mission (a retried request
    never starts a second one)."""
    existing = await session.scalar(
        select(ResearchMission).where(
            ResearchMission.user_id == user_id,
            ResearchMission.idempotency_key == idempotency_key,
        )
    )
    if existing is not None:
        return existing, False
    mission = ResearchMission(
        user_id=user_id,
        idempotency_key=idempotency_key,
        question=question.strip(),
        conversation_id=conversation_id,
        status="queued",
        stage="research",
        state={},
        stage_errors=[],
    )
    session.add(mission)
    await session.flush()
    return mission, True


def stalled(mission: ResearchMission, now: datetime | None = None) -> bool:
    """Running, but its runner's lease ran out: the runner died (restart, crash)."""
    now = now or utcnow()
    return mission.status == "running" and (
        mission.lease_until is None or mission.lease_until < now
    )


async def request_cancel(session: AsyncSession, mission: ResearchMission) -> None:
    mission.cancel_requested = True
    if mission.status in ("queued", "failed") or stalled(mission):
        mission.status, mission.finished_at, mission.lease_until = "cancelled", utcnow(), None
    await session.flush()


async def prepare_resume(session: AsyncSession, mission: ResearchMission) -> bool:
    """A failed or stalled mission goes back to the queue at its first unfinished stage.
    Finished stages are kept. Returns False when there is nothing to resume."""
    if mission.status == "failed" or stalled(mission):
        mission.status, mission.error, mission.lease_until = "queued", None, None
        await session.flush()
        return True
    return mission.status == "queued"


# --- the runner ------------------------------------------------------------------------


async def _claim(services: Services, mission_id: uuid.UUID) -> bool:
    now = utcnow()
    async with services.db.sessionmaker() as session:
        result = await session.execute(
            update(ResearchMission)
            .where(
                ResearchMission.id == mission_id,
                ResearchMission.cancel_requested.is_(False),
                or_(
                    ResearchMission.status == "queued",
                    and_(
                        ResearchMission.status == "running",
                        or_(
                            ResearchMission.lease_until.is_(None),
                            ResearchMission.lease_until < now,
                        ),
                    ),
                ),
            )
            .values(
                status="running",
                lease_until=now + timedelta(seconds=LEASE_SECONDS),
                attempts=ResearchMission.attempts + 1,
            )
        )
        await session.commit()
        return bool(result.rowcount)  # type: ignore[attr-defined]


async def advance(services: Services, mission_id: uuid.UUID) -> None:
    """Run the mission's remaining stages (returns at once when another runner holds it)."""
    if not await _claim(services, mission_id):
        return
    while True:
        async with services.db.sessionmaker() as session:
            mission = await session.get(ResearchMission, mission_id)
            if mission is None:
                return
            if mission.cancel_requested:
                mission.status, mission.finished_at, mission.lease_until = (
                    "cancelled",
                    utcnow(),
                    None,
                )
                await session.commit()
                return
            if mission.stage == "done":
                mission.status, mission.finished_at, mission.lease_until = (
                    "completed",
                    utcnow(),
                    None,
                )
                await session.commit()
                return
            stage = mission.stage
            try:
                result = await RUNNERS[stage](StageContext(services, session, mission))
            except Exception as exc:
                await session.rollback()
                message = exc.message if isinstance(exc, StageError) else type(exc).__name__
                if not isinstance(exc, StageError):
                    logger.exception("mission %s stage %s crashed", mission_id, stage)
                await _fail(services, mission_id, stage, message)
                return
            mission.state = {**(mission.state or {}), **result}
            mission.stage = STAGES[STAGES.index(stage) + 1] if stage != STAGES[-1] else "done"
            mission.lease_until = utcnow() + timedelta(seconds=LEASE_SECONDS)
            await session.commit()


async def _fail(services: Services, mission_id: uuid.UUID, stage: str, message: str) -> None:
    async with services.db.sessionmaker() as session:
        mission = await session.get(ResearchMission, mission_id)
        if mission is None:
            return
        mission.stage_errors = [
            *(mission.stage_errors or []),
            {"stage": stage, "error": message, "at": utcnow().isoformat(timespec="seconds")},
        ]
        mission.status, mission.error, mission.lease_until = "failed", f"{stage}: {message}", None
        mission.finished_at = utcnow()
        await session.commit()


# --- stages ----------------------------------------------------------------------------


async def _research(ctx: StageContext) -> dict[str, Any]:
    spec = AGENTS[Intent.RESEARCH]
    gathered = await ResearchAgent().gather(
        GatherContext(
            turn=AgentTurn(
                text=ctx.mission.question,
                language="uz",
                intent=IntentResult(Intent.RESEARCH, 1.0, ("mission",), {}),
                requested=spec,
            ),
            tools=ctx.tools(),
            history_hint="",
        )
    )
    sources = number_sources([s for s in gathered.sources if s.excerpt.strip()])
    if not sources:
        notes = " ".join(gathered.notes)[:400]
        raise StageError(
            "No sources were found, so no report was made (a report without sources would "
            "be unverified)." + (f" Details: {notes}" if notes else "")
        )
    markdown = await _write_report(ctx, sources, gathered.notes)
    check = verify_citations(markdown, sources)
    cited = check.cited or sources
    return {
        "report_markdown": check.text,
        "sources": [
            {"n": s.n, "title": s.title, "url": s.url, "date": s.date, "kind": s.kind}
            for s in sources
        ],
        "cited": [s.n for s in cited],
        "removed_citations": check.invalid_numbers,
        "notes": gathered.notes[-3:],
    }


async def _write_report(ctx: StageContext, sources: list[SourceRef], notes: list[str]) -> str:
    router = ctx.services.router
    if router.is_offline:
        raise StageError("No AI model is configured, so the report could not be written.")
    system = (
        REPORT_PROMPT
        + "\n\n"
        + "\n".join(notes)
        + "\n\nSources:\n"
        + format_sources_for_prompt(sources)
    )
    request = ChatRequest(
        model="",
        messages=[ChatMessage("user", ctx.mission.question[:2000])],
        system=system,
        max_output_tokens=2500,
    )
    parts: list[str] = []
    async for event in router.open("chat").stream(request):
        if isinstance(event, TextDelta):
            parts.append(event.text)
    text = "".join(parts).strip()
    if not text:
        raise StageError("The model returned an empty report.")
    return text


def _source_list(state: dict[str, Any]) -> str:
    lines = ["## Manbalar", ""]
    for source in state.get("sources", []):
        date = f", {source['date']}" if source.get("date") else ""
        link = f" — {source['url']}" if source.get("url") else ""
        lines.append(f"{source['n']}. {source['title']}{date}{link}")
    return "\n".join(lines)


async def _existing_artifact(ctx: StageContext, stage: str) -> Artifact | None:
    """The file a crashed earlier attempt of this stage already made (idempotency)."""
    rows = await ctx.session.scalars(
        select(Artifact).where(
            Artifact.user_id == ctx.mission.user_id,
            Artifact.created_at >= ctx.mission.created_at,
        )
    )
    mission_id = str(ctx.mission.id)
    for artifact in rows:
        meta = artifact.meta or {}
        if meta.get("mission_id") == mission_id and meta.get("mission_stage") == stage:
            return artifact
    return None


async def _tag(ctx: StageContext, artifact_id: str, stage: str) -> None:
    artifact = await ctx.session.get(Artifact, uuid.UUID(artifact_id))
    if artifact is not None:
        artifact.meta = {
            **(artifact.meta or {}),
            "mission_id": str(ctx.mission.id),
            "mission_stage": stage,
        }


def _title(markdown: str, fallback: str) -> str:
    match = re.search(r"^#\s+(.+)$", markdown, re.MULTILINE)
    return (match.group(1).strip() if match else fallback)[:200]


def _refs(state: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        {"n": s["n"], "title": s["title"], "url": s.get("url"), "date": s.get("date")}
        for s in state.get("sources", [])
    ][:50]


async def _report(ctx: StageContext) -> dict[str, Any]:
    if (found := await _existing_artifact(ctx, "report")) is not None:
        return {"report_artifact_id": str(found.id), "report_reused": True}
    state = ctx.mission.state or {}
    markdown = state["report_markdown"].rstrip() + "\n\n" + _source_list(state)
    result = await ctx.services.tools.execute(
        "create_document",
        {
            "title": _title(markdown, ctx.mission.question),
            "markdown": markdown,
            "format": "docx",
            "artifact_type": "report",
            "source_references": _refs(state),
        },
        ctx.tools(),
    )
    if not result.ok:
        raise StageError(result.error or "The report file could not be made.")
    artifact_id = str(result.data["artifact"]["id"])
    await _tag(ctx, artifact_id, "report")
    return {"report_artifact_id": artifact_id}


def deck_from_report(markdown: str, state: dict[str, Any], question: str) -> dict[str, Any]:
    """A deck spec from the report: cover, one slide per section, a sources slide."""
    title = _title(markdown, question)
    slides: list[dict[str, Any]] = [{"layout": "cover", "title": title, "subtitle": question}]
    for block in re.split(r"^##\s+", markdown, flags=re.MULTILINE)[1 : MAX_SLIDE_SECTIONS + 1]:
        heading, _, body = block.partition("\n")
        bullets = [
            re.sub(r"^\s*[-*\d.]+\s*", "", line).strip()
            for line in re.split(r"\n+|(?<=[.!?])\s+(?=[A-ZА-ЯЎҚҒҲ])", body)
            if line.strip() and not line.strip().startswith("#")
        ]
        bullets = [b[:180] for b in bullets if b][:5]
        if bullets:
            slides.append({"layout": "bullets", "title": heading.strip()[:120], "bullets": bullets})
    sources = [
        f"[{s['n']}] {s['title']}" + (f" ({s['date']})" if s.get("date") else "")
        for s in state.get("sources", [])
    ][:8]
    if sources:
        slides.append({"layout": "bullets", "title": "Manbalar", "bullets": sources})
    return {"title": title, "subtitle": question[:160], "language": "uz", "slides": slides}


async def _presentation(ctx: StageContext) -> dict[str, Any]:
    if (found := await _existing_artifact(ctx, "presentation")) is not None:
        return {"presentation_artifact_id": str(found.id), "presentation_reused": True}
    state = ctx.mission.state or {}
    deck = deck_from_report(state["report_markdown"], state, ctx.mission.question)
    result = await ctx.services.tools.execute(
        "create_presentation", {"deck": deck, "source_references": _refs(state)}, ctx.tools()
    )
    if not result.ok:
        raise StageError(result.error or "The presentation could not be made.")
    artifact_id = str(result.data["artifact"]["id"])
    await _tag(ctx, artifact_id, "presentation")
    return {"presentation_artifact_id": artifact_id, "slides": result.data.get("slides")}


RUNNERS: dict[str, Callable[[StageContext], Awaitable[dict[str, Any]]]] = {
    "research": _research,
    "report": _report,
    "presentation": _presentation,
}


def mission_out(mission: ResearchMission) -> dict[str, Any]:
    state = mission.state or {}
    return {
        "id": str(mission.id),
        "question": mission.question,
        "status": mission.status,
        "stage": mission.stage,
        "stalled": stalled(mission),
        "cancel_requested": mission.cancel_requested,
        "attempts": mission.attempts,
        "error": mission.error,
        "stage_errors": mission.stage_errors or [],
        "report_artifact_id": state.get("report_artifact_id"),
        "presentation_artifact_id": state.get("presentation_artifact_id"),
        "sources": state.get("sources", []),
        "created_at": mission.created_at.isoformat() if mission.created_at else None,
        "finished_at": mission.finished_at.isoformat() if mission.finished_at else None,
    }
