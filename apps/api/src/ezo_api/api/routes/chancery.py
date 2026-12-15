"""Devonxona API: appeals, tasks and meetings of the signed-in account."""

from __future__ import annotations

import asyncio
import uuid
from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from ezo_api.api.deps import CurrentUser, ServicesDep, SessionDep, rate_limit
from ezo_api.chancery import service as office
from ezo_api.chancery.agenda import agenda
from ezo_api.db.models import Appeal, GovTask, Meeting
from ezo_api.security.audit import audit

router = APIRouter(
    prefix="/api/chancery", tags=["chancery"], dependencies=[Depends(rate_limit("default"))]
)


class AppealIn(BaseModel):
    applicant: str = Field(min_length=2, max_length=200)
    summary: str = Field(min_length=3, max_length=5000)
    contact: str = Field(default="", max_length=300)
    channel: str = Field(default="other", max_length=24)
    received_on: date | None = None
    due_on: date | None = None
    assignee: str = Field(default="", max_length=160)


class AppealPatch(BaseModel):
    status: str | None = Field(default=None, pattern="^(new|in_progress|answered|closed)$")
    due_on: date | None = None
    assignee: str | None = Field(default=None, max_length=160)


class TaskIn(BaseModel):
    title: str = Field(min_length=3, max_length=2000)
    assignee: str = Field(default="", max_length=160)
    due_on: date | None = None


class TaskPatch(BaseModel):
    status: str | None = Field(default=None, pattern="^(open|done|cancelled)$")
    due_on: date | None = None


def _appeal_out(appeal: Appeal, on: date) -> dict[str, Any]:
    return {
        "id": str(appeal.id),
        "number": appeal.number,
        "applicant": appeal.applicant,
        "contact": appeal.contact,
        "channel": appeal.channel,
        "summary": appeal.summary,
        "received_on": appeal.received_on.isoformat(),
        "due_on": appeal.due_on.isoformat(),
        "assignee": appeal.assignee_name,
        "assignee_known": appeal.assignee_member_id is not None,
        "status": appeal.status,
        "state": office.appeal_state(appeal, on),
        "answered_on": appeal.answered_on.isoformat() if appeal.answered_on else None,
        "answer_artifact_id": str(appeal.answer_artifact_id) if appeal.answer_artifact_id else None,
    }


def _task_out(task: GovTask, on: date) -> dict[str, Any]:
    return {
        "id": str(task.id),
        "number": task.number,
        "title": task.title,
        "assignee": task.assignee_name,
        "assignee_known": task.assignee_member_id is not None,
        "due_on": task.due_on.isoformat() if task.due_on else None,
        "status": task.status,
        "state": office.task_state(task, on),
        "done_on": task.done_on.isoformat() if task.done_on else None,
        "meeting_id": str(task.meeting_id) if task.meeting_id else None,
    }


@router.get("/appeals")
async def list_appeals(
    user: CurrentUser, session: SessionDep, services: ServicesDep
) -> list[dict[str, Any]]:
    on = office.today(services.settings.timezone)
    rows = await session.scalars(
        select(Appeal)
        .where(Appeal.user_id == user.id)
        .order_by(Appeal.received_on.desc(), Appeal.number.desc())
        .limit(500)
    )
    return [_appeal_out(a, on) for a in rows]


@router.post("/appeals", status_code=201)
async def create_appeal(
    body: AppealIn, user: CurrentUser, session: SessionDep, services: ServicesDep
) -> dict[str, Any]:
    on = office.today(services.settings.timezone)
    try:
        appeal = await office.create_appeal(
            session,
            user.id,
            applicant=body.applicant,
            summary=body.summary,
            contact=body.contact,
            channel=body.channel,
            received_on=min(body.received_on or on, on),
            due_on=body.due_on,
            assignee=body.assignee,
        )
    except office.ChanceryError as exc:
        raise HTTPException(exc.status, detail={"code": exc.code, "message": exc.message}) from exc
    audit(
        session,
        user.id,
        "chancery.appeal_create",
        "gov_appeal",
        appeal.id,
        {"number": appeal.number},
    )
    await session.commit()
    return _appeal_out(appeal, on)


@router.patch("/appeals/{appeal_id}")
async def patch_appeal(
    appeal_id: uuid.UUID,
    body: AppealPatch,
    user: CurrentUser,
    session: SessionDep,
    services: ServicesDep,
) -> dict[str, Any]:
    on = office.today(services.settings.timezone)
    appeal = await session.get(Appeal, appeal_id)
    if appeal is None or appeal.user_id != user.id:
        raise HTTPException(404, detail={"code": "not_found", "message": "Appeal not found."})
    if body.status:
        appeal.status = body.status
        appeal.answered_on = on if body.status == "answered" else appeal.answered_on
    if body.due_on:
        appeal.due_on = body.due_on
    if body.assignee is not None:
        member = await office.find_member(session, user.id, body.assignee)
        appeal.assignee_member_id = member.id if member else None
        appeal.assignee_name = member.full_name if member else " ".join(body.assignee.split())
    await session.commit()
    return _appeal_out(appeal, on)


@router.get("/tasks")
async def list_tasks(
    user: CurrentUser, session: SessionDep, services: ServicesDep
) -> list[dict[str, Any]]:
    on = office.today(services.settings.timezone)
    rows = await session.scalars(
        select(GovTask)
        .where(GovTask.user_id == user.id)
        .order_by(GovTask.status, GovTask.due_on.is_(None), GovTask.due_on)
        .limit(500)
    )
    return [_task_out(t, on) for t in rows]


@router.post("/tasks", status_code=201)
async def create_task(
    body: TaskIn, user: CurrentUser, session: SessionDep, services: ServicesDep
) -> dict[str, Any]:
    on = office.today(services.settings.timezone)
    task = await office.create_task(
        session, user.id, office.TaskInput(body.title, body.assignee, body.due_on)
    )
    audit(session, user.id, "chancery.task_create", "task", task.id)
    await session.commit()
    return _task_out(task, on)


@router.patch("/tasks/{task_id}")
async def patch_task(
    task_id: uuid.UUID,
    body: TaskPatch,
    user: CurrentUser,
    session: SessionDep,
    services: ServicesDep,
) -> dict[str, Any]:
    on = office.today(services.settings.timezone)
    task = await session.get(GovTask, task_id)
    if task is None or task.user_id != user.id:
        raise HTTPException(404, detail={"code": "not_found", "message": "Task not found."})
    if body.status:
        task.status = body.status
        task.done_on = on if body.status == "done" else None
    if body.due_on:
        task.due_on = body.due_on
    audit(session, user.id, "chancery.task_update", "task", task.id, {"status": task.status})
    await session.commit()
    return _task_out(task, on)


@router.get("/meetings")
async def list_meetings(user: CurrentUser, session: SessionDep) -> list[dict[str, Any]]:
    rows = await session.scalars(
        select(Meeting)
        .where(Meeting.user_id == user.id)
        .order_by(Meeting.held_on.desc())
        .limit(200)
    )
    return [
        {
            "id": str(m.id),
            "title": m.title,
            "held_on": m.held_on.isoformat(),
            "minutes_artifact_id": str(m.minutes_artifact_id) if m.minutes_artifact_id else None,
        }
        for m in rows
    ]


class LocalMinutes(BaseModel):
    notes: str = Field(min_length=1, max_length=30000)
    tasks: list[TaskIn] = Field(default_factory=list, max_length=30)


@router.post("/meetings/local", status_code=201)
async def local_minutes(
    body: LocalMinutes, user: CurrentUser, session: SessionDep, services: ServicesDep
) -> dict[str, Any]:
    """Use only the signed-in user's edited text. No transcription, inference or dispatch."""
    from ezo_api.tools.document_tools import render_document

    if not body.notes.strip() or any(not task.title.strip() for task in body.tasks):
        raise HTTPException(422, detail="Empty minutes or task")
    day = office.today(services.settings.timezone)
    title = f"Bayonnoma · {day:%d.%m.%Y}"
    meeting, tasks = await office.create_meeting(
        session,
        user.id,
        title=title,
        held_on=day,
        notes=body.notes,
        tasks=[office.TaskInput(t.title, t.assignee, t.due_on) for t in body.tasks],
    )
    lines = [f"# {title}", "", body.notes]
    if tasks:
        lines.extend(["", "## Topshiriqlar"])
        lines.extend(
            f"- {t.number} · {t.title} · {t.assignee_name or '—'} · {t.due_on or '—'}"
            for t in tasks
        )
    files = await asyncio.to_thread(render_document, "\n".join(lines), title, "docx")
    artifact = await services.artifacts.create(
        session,
        user.id,
        title=title,
        artifact_type="document",
        filename="Bayonnoma.docx",
        data=files["docx"],
        exports={"pdf": ("Bayonnoma.pdf", files["pdf"])},
        metadata={"action": "local_minutes", "meeting_id": str(meeting.id)},
    )
    meeting.minutes_artifact_id = artifact.artifact.id
    result = {
        "id": str(meeting.id),
        "minutes_artifact_id": str(artifact.artifact.id),
        "tasks": len(tasks),
    }
    audit(session, user.id, "chancery.local_minutes", "meeting", meeting.id, {"tasks": len(tasks)})
    await session.commit()
    return result


@router.post("/tasks/{task_id}/notice", status_code=201)
async def draft_task_notice(
    task_id: uuid.UUID, user: CurrentUser, session: SessionDep, services: ServicesDep
) -> dict[str, Any]:
    """Copy only an explicitly selected assignment to a shared draft. Never send here."""
    from ezo_api.account import workspace
    from ezo_api.db.models import DistrictMember, DistrictNotice
    from ezo_api.dispatch.service import can_send
    from ezo_api.district import service as district

    if not can_send(user, services.settings.owner_email):
        raise HTTPException(403, detail="Not permitted")
    task = await session.get(GovTask, task_id)
    if not task or task.user_id != user.id:
        raise HTTPException(404, detail="Task not found")
    space = await workspace.owner_id(session, user.id)
    person = (
        await session.get(DistrictMember, task.assignee_member_id)
        if task.assignee_member_id
        else None
    )
    if not person and space != user.id and task.assignee_name:
        matches = list(
            await session.scalars(
                select(DistrictMember)
                .where(
                    DistrictMember.user_id == space, DistrictMember.full_name == task.assignee_name
                )
                .limit(2)
            )
        )
        person = matches[0] if len(matches) == 1 else None
    if (
        not person
        or person.user_id != space
        or person.full_name != task.assignee_name
        or task.status != "open"
    ):
        raise HTTPException(409, detail="Check the task and exact recipient")
    sender = await district.sender_name(session, space)
    deadline = f" Muddat: {task.due_on:%d.%m.%Y}." if task.due_on else ""
    text = f"Hurmatli {person.full_name}! {task.number} · {task.title[:420]}.{deadline} — {sender}"
    notice = DistrictNotice(
        user_id=space,
        member_id=person.id,
        recipient_name=person.full_name,
        text=text,
        channels=district.available_channels(services.settings, person),
        sender=sender,
        status="draft",
    )
    session.add(notice)
    await session.flush()
    result = district.notice_out(notice)
    audit(
        session, user.id, "chancery.task_notice_draft", "task", task.id, {"notice": str(notice.id)}
    )
    await session.commit()
    return result


@router.get("/brief")
async def brief_totals(
    user: CurrentUser, session: SessionDep, services: ServicesDep
) -> dict[str, Any]:
    """Totals across the entire register, independent of the detail list page size."""
    from calendar import monthrange

    day = office.today(services.settings.timezone)
    previous = day.replace(
        year=day.year - 1, day=min(day.day, monthrange(day.year - 1, day.month)[1])
    )
    counts = (
        await session.execute(
            select(
                func.count().filter(GovTask.status == "open", GovTask.due_on < day),
                func.count().filter(GovTask.status == "open", GovTask.due_on == day),
                func.count().filter(
                    GovTask.status == "done",
                    GovTask.done_on.between(previous.replace(month=1, day=1), previous),
                ),
                func.count().filter(
                    GovTask.status == "done",
                    GovTask.done_on.between(day.replace(month=1, day=1), day),
                ),
            ).where(GovTask.user_id == user.id)
        )
    ).one()
    appeals = await session.scalar(
        select(func.count())
        .select_from(Appeal)
        .where(
            Appeal.user_id == user.id,
            Appeal.status.not_in(("answered", "closed")),
            Appeal.due_on < day,
        )
    )
    return {
        "day": day.isoformat(),
        "agenda": await agenda(session, user.id, day, services.settings.timezone),
        "overdue": counts[0],
        "due": counts[1],
        "previous": counts[2],
        "current": counts[3],
        "appeals": appeals,
    }


@router.get("/morning")
async def morning_brief(
    user: CurrentUser,
    session: SessionDep,
    services: ServicesDep,
    response: Response,
    language: str = "uz",
) -> dict[str, Any]:
    """Today's spoken briefing from the database: meetings, unfinished tasks, mahallas whose
    unemployment rose, and a new act's clauses with task drafts to confirm."""
    from ezo_api.briefing.morning import compose
    from ezo_api.personality.prompt import first_name

    response.headers["Cache-Control"] = "private, no-store"
    lang = language if language in ("uz", "ru", "en") else "uz"
    return await compose(
        session,
        user.id,
        timezone=services.settings.timezone,
        name=first_name(user),
        lang=lang,  # type: ignore[arg-type]
    )


@router.get("/activity")
async def my_activity(
    user: CurrentUser, session: SessionDep, services: ServicesDep, response: Response
) -> dict[str, Any]:
    """Only the current account's event types and timestamps, with no message bodies."""
    from ezo_api.db.models import AuditLog
    from ezo_api.memory.consent import memory_policy
    from ezo_api.voice import speakers

    response.headers["Cache-Control"] = "private, no-store"
    settings = services.settings
    rows = await session.execute(
        select(AuditLog.action, AuditLog.created_at)
        .where(AuditLog.user_id == user.id)
        .order_by(AuditLog.created_at.desc())
        .limit(20)
    )
    memory = memory_policy(user.preferences)
    return {
        "managed_totp": settings.auth_mode == "token"
        and user.email.strip().lower() in settings.totp_keys,
        "capture": memory.capture,
        "recall": memory.recall,
        "speaker": settings.speaker_recognition and speakers.available(),
        "events": [{"action": action, "at": at.isoformat()} for action, at in rows],
    }
