"""Research missions API: research → sourced report → presentation, durable and resumable.

POST /api/missions                       start (Idempotency-Key header: a retry returns the
                                         same mission instead of starting a second one)
GET  /api/missions/{id}                  status, current stage, stage errors, artifacts
POST /api/missions/{id}/cancel           stop between stages
POST /api/missions/{id}/resume           continue a failed or stalled mission from its
                                         first unfinished stage (finished stages are kept)

`run=inline` waits for the mission in the request (tests, small missions); otherwise it runs
after the response and the client follows GET.
"""

from __future__ import annotations

import uuid
from typing import Any, Literal

from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, Query
from pydantic import BaseModel, Field

from ezo_api.api.deps import CurrentUser, ServicesDep, SessionDep, rate_limit
from ezo_api.db.models import Conversation, ResearchMission
from ezo_api.missions.research_report import (
    advance,
    create_mission,
    mission_out,
    prepare_resume,
    request_cancel,
)
from ezo_api.security.audit import audit

router = APIRouter(prefix="/api/missions", tags=["missions"])


class MissionIn(BaseModel):
    question: str = Field(min_length=3, max_length=2_000)
    conversation_id: uuid.UUID | None = None


async def _own(session: SessionDep, user_id: uuid.UUID, mission_id: uuid.UUID) -> ResearchMission:
    mission = await session.get(ResearchMission, mission_id)
    if mission is None or mission.user_id != user_id:
        raise HTTPException(404, "Mission not found.")
    return mission


async def _start(
    services: ServicesDep, tasks: BackgroundTasks, mission_id: uuid.UUID, run: str
) -> None:
    if run == "inline":
        await advance(services, mission_id)
    else:
        tasks.add_task(advance, services, mission_id)


@router.post("", status_code=201, dependencies=[Depends(rate_limit("chat"))])
async def start_mission(
    body: MissionIn,
    user: CurrentUser,
    session: SessionDep,
    services: ServicesDep,
    tasks: BackgroundTasks,
    idempotency_key: str | None = Header(default=None, max_length=120),
    run: Literal["background", "inline"] = Query(default="background"),
) -> dict[str, Any]:
    if body.conversation_id is not None:
        conversation = await session.get(Conversation, body.conversation_id)
        if conversation is None or conversation.user_id != user.id:
            raise HTTPException(404, "Conversation not found.")
    key = idempotency_key or f"auto:{uuid.uuid4()}"
    mission, created = await create_mission(
        session, user.id, body.question, key, body.conversation_id
    )
    if created:
        audit(session, user.id, "mission.created", "research_mission", mission.id)
    await session.commit()
    if created:
        await _start(services, tasks, mission.id, run)
        await session.refresh(mission)
    return {**mission_out(mission), "created": created}


@router.get("/{mission_id}", dependencies=[Depends(rate_limit("default"))])
async def get_mission(
    mission_id: uuid.UUID, user: CurrentUser, session: SessionDep
) -> dict[str, Any]:
    return mission_out(await _own(session, user.id, mission_id))


@router.post("/{mission_id}/cancel", dependencies=[Depends(rate_limit("default"))])
async def cancel_mission(
    mission_id: uuid.UUID, user: CurrentUser, session: SessionDep
) -> dict[str, Any]:
    mission = await _own(session, user.id, mission_id)
    if mission.status in ("completed", "cancelled"):
        return mission_out(mission)
    await request_cancel(session, mission)
    await session.commit()
    return mission_out(mission)


@router.post("/{mission_id}/resume", dependencies=[Depends(rate_limit("chat"))])
async def resume_mission(
    mission_id: uuid.UUID,
    user: CurrentUser,
    session: SessionDep,
    services: ServicesDep,
    tasks: BackgroundTasks,
    run: Literal["background", "inline"] = Query(default="background"),
) -> dict[str, Any]:
    mission = await _own(session, user.id, mission_id)
    if mission.cancel_requested or mission.status in ("completed", "cancelled"):
        raise HTTPException(409, f"The mission is {mission.status}; nothing to resume.")
    if not await prepare_resume(session, mission):
        raise HTTPException(409, "The mission is still running.")
    await session.commit()
    await _start(services, tasks, mission.id, run)
    await session.refresh(mission)
    return mission_out(mission)
