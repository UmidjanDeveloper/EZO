"""Yangi qarorlar API: the watch settings, the list of new acts, reading an act's or a
meeting's assignments, and turning chosen assignments into Devonxona tasks."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ezo_api.api.deps import CurrentUser, ServicesDep, SessionDep, rate_limit
from ezo_api.db.models import Decision, DecisionWatch, TelegramRecipient
from ezo_api.decisions import service as watch_service
from ezo_api.decisions.feed import FeedError
from ezo_api.official.base import OfficialSourceError
from ezo_api.security.audit import audit

router = APIRouter(
    prefix="/api/decisions", tags=["decisions"], dependencies=[Depends(rate_limit("default"))]
)


class WatchIn(BaseModel):
    enabled: bool | None = None
    region: str | None = Field(default=None, max_length=300)
    keywords: str | None = Field(default=None, max_length=2000)
    min_score: int | None = Field(default=None, ge=1, le=10)
    notify_recipient_id: uuid.UUID | None = None
    clear_recipient: bool = False


class ManualIn(BaseModel):
    title: str = Field(min_length=3, max_length=500)
    text: str = Field(min_length=40, max_length=200_000)
    kind: str = Field(default="", max_length=80)


class Pick(BaseModel):
    index: int = Field(ge=0, lt=40)
    assignee: str = Field(default="", max_length=160)


class TasksIn(BaseModel):
    picks: list[Pick] = Field(min_length=1, max_length=40)


class StatusIn(BaseModel):
    status: str = Field(pattern="^(new|seen|dismissed)$")


def _watch_out(watch: DecisionWatch) -> dict[str, Any]:
    return {
        "enabled": watch.enabled,
        "region": watch.region,
        "keywords": watch.keywords,
        "min_score": watch.min_score,
        "notify_recipient_id": str(watch.notify_recipient_id)
        if watch.notify_recipient_id
        else None,
        "last_checked_at": watch.last_checked_at.isoformat() if watch.last_checked_at else None,
        "last_error": watch.last_error,
    }


def _out(d: Decision, *, full: bool = False) -> dict[str, Any]:
    out: dict[str, Any] = {
        "id": str(d.id),
        "source": d.source,
        "title": d.title,
        "url": d.url,
        "issuer": d.issuer,
        "doc_type": d.doc_type,
        "number": d.number,
        "adopted_on": d.adopted_on.isoformat() if d.adopted_on else None,
        "score": d.score,
        "reasons": d.reasons,
        "status": d.status,
        "summary": d.summary,
        "assignments": d.assignments,
        "created_at": d.created_at.isoformat(),
        "analysed_at": d.analysed_at.isoformat() if d.analysed_at else None,
    }
    if full and d.source == "manual":
        out["text"] = d.body
    return out


def _fail(exc: watch_service.DecisionError) -> HTTPException:
    status = {"offline": 503, "source": 502, "bad_index": 422, "empty": 422}.get(exc.code, 502)
    return HTTPException(status, detail={"code": exc.code, "message": exc.message})


async def _own(session: AsyncSession, user_id: uuid.UUID, decision_id: uuid.UUID) -> Decision:
    decision = await session.get(Decision, decision_id)
    if decision is None or decision.user_id != user_id:
        raise HTTPException(404, detail={"code": "not_found", "message": "Decision not found."})
    return decision


@router.get("/watch")
async def get_watch(user: CurrentUser, session: SessionDep) -> dict[str, Any]:
    watch = await watch_service.watch_for(session, user.id)
    await session.commit()
    return _watch_out(watch)


@router.put("/watch")
async def put_watch(body: WatchIn, user: CurrentUser, session: SessionDep) -> dict[str, Any]:
    watch = await watch_service.watch_for(session, user.id)
    if body.enabled is not None:
        watch.enabled = body.enabled
    if body.region is not None:
        watch.region = " ".join(body.region.split())
    if body.keywords is not None:
        watch.keywords = body.keywords.strip()
    if body.min_score is not None:
        watch.min_score = body.min_score
    if body.clear_recipient:
        watch.notify_recipient_id = None
    elif body.notify_recipient_id is not None:
        recipient = await session.get(TelegramRecipient, body.notify_recipient_id)
        if recipient is None or recipient.user_id != user.id or recipient.status != "verified":
            raise HTTPException(
                422,
                detail={"code": "recipient", "message": "Choose one of your linked chats."},
            )
        watch.notify_recipient_id = recipient.id
    if body.region is not None or body.keywords is not None:
        rows = await session.scalars(
            select(Decision).where(Decision.user_id == user.id, Decision.source == "lexuz")
        )
        for decision in rows:
            watch_service._rescore(decision, watch)
    audit(session, user.id, "decisions.watch_update", "decision_watch", watch.id)
    await session.commit()
    return _watch_out(watch)


@router.get("")
async def list_decisions(
    user: CurrentUser,
    session: SessionDep,
    important: bool = False,
    status: str | None = Query(default=None, pattern="^(new|seen|analysed|dismissed)$"),
    limit: int = Query(default=100, ge=1, le=300),
) -> dict[str, Any]:
    watch = await watch_service.watch_for(session, user.id)
    query = select(Decision).where(Decision.user_id == user.id)
    if important:
        query = query.where(Decision.score >= watch.min_score)
    if status:
        query = query.where(Decision.status == status)
    else:
        query = query.where(Decision.status != "dismissed")
    rows = list(
        await session.scalars(
            query.order_by(
                Decision.adopted_on.desc().nulls_last(), Decision.created_at.desc()
            ).limit(limit)
        )
    )
    unread = await session.scalar(
        select(func.count())
        .select_from(Decision)
        .where(
            Decision.user_id == user.id,
            Decision.status == "new",
            Decision.score >= watch.min_score,
        )
    )
    await session.commit()
    return {
        "items": [_out(d) for d in rows],
        "important_new": int(unread or 0),
        "watch": _watch_out(watch),
    }


@router.post("/check")
async def check_now(
    user: CurrentUser, session: SessionDep, services: ServicesDep
) -> dict[str, Any]:
    watch = await watch_service.watch_for(session, user.id)
    try:
        result = await watch_service.check(services, session, watch)
    except (OfficialSourceError, FeedError) as exc:
        message = getattr(exc, "message", None) or str(exc)
        watch.last_error = message[:500]
        await session.commit()
        raise HTTPException(
            502, detail={"code": "source", "message": f"LEX.UZ: {message}"}
        ) from exc
    await session.commit()
    return {"new": result.new, "important": result.important, "notified": result.notified}


@router.post("/manual", status_code=201)
async def add_manual(
    body: ManualIn, user: CurrentUser, session: SessionDep, services: ServicesDep
) -> dict[str, Any]:
    """Pasted minutes of a meeting (e.g. the President's videoselector) or any act's text;
    Optimus reads its assignments right away."""
    watch = await watch_service.watch_for(session, user.id)
    decision = await watch_service.add_manual(
        session, watch, title=body.title, text=body.text, kind=body.kind
    )
    audit(session, user.id, "decisions.manual_add", "decision", decision.id)
    await session.commit()
    try:
        await watch_service.analyse(services, session, decision, watch)
    except watch_service.DecisionError as exc:
        # The text is kept; the owner can ask Optimus to read it again later.
        await session.rollback()
        await session.refresh(decision)
        return {
            **_out(decision, full=True),
            "analysis_error": {"code": exc.code, "message": exc.message},
        }
    await session.commit()
    return _out(decision, full=True)


@router.get("/{decision_id}")
async def get_decision(
    decision_id: uuid.UUID, user: CurrentUser, session: SessionDep
) -> dict[str, Any]:
    decision = await _own(session, user.id, decision_id)
    if decision.status == "new":
        decision.status = "seen"
        await session.commit()
    return _out(decision, full=True)


@router.post("/{decision_id}/analyse")
async def analyse_decision(
    decision_id: uuid.UUID, user: CurrentUser, session: SessionDep, services: ServicesDep
) -> dict[str, Any]:
    decision = await _own(session, user.id, decision_id)
    watch = await watch_service.watch_for(session, user.id)
    if any(a.get("task_id") for a in decision.assignments):
        raise HTTPException(
            409,
            detail={
                "code": "has_tasks",
                "message": "Some assignments are already tasks; Optimus keeps this reading.",
            },
        )
    try:
        await watch_service.analyse(services, session, decision, watch)
    except watch_service.DecisionError as exc:
        raise _fail(exc) from exc
    audit(session, user.id, "decisions.analyse", "decision", decision.id)
    await session.commit()
    return _out(decision, full=True)


@router.post("/{decision_id}/tasks", status_code=201)
async def make_tasks(
    decision_id: uuid.UUID, body: TasksIn, user: CurrentUser, session: SessionDep
) -> dict[str, Any]:
    decision = await _own(session, user.id, decision_id)
    try:
        tasks = await watch_service.to_tasks(
            session, decision, [(p.index, p.assignee) for p in body.picks]
        )
    except watch_service.DecisionError as exc:
        raise _fail(exc) from exc
    audit(
        session,
        user.id,
        "decisions.to_tasks",
        "decision",
        decision.id,
        {"tasks": [t.number for t in tasks]},
    )
    await session.commit()
    return {
        "created": [{"id": str(t.id), "number": t.number, "title": t.title} for t in tasks],
        "decision": _out(decision, full=True),
    }


@router.patch("/{decision_id}")
async def set_status(
    decision_id: uuid.UUID, body: StatusIn, user: CurrentUser, session: SessionDep
) -> dict[str, Any]:
    decision = await _own(session, user.id, decision_id)
    if decision.status == "analysed" and body.status != "dismissed":
        return _out(decision)
    decision.status = body.status
    await session.commit()
    return _out(decision)
