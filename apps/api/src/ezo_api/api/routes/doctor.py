"""Hamroh doctor (super admin): errors and their causes, agent speed, knowledge freshness,
the self-test gate and supervised runtime changes with rollback.

Reading the diagnosis calls no model and no paid API. Applying or rolling back a change
needs the admin's step-up check; applying also needs a passing self-test.
"""

from __future__ import annotations

import uuid
from datetime import timedelta
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import select

from ezo_api.api.deps import ServicesDep, SessionDep, SuperAdminUser, rate_limit
from ezo_api.db.base import utcnow
from ezo_api.db.models import EvalRun, RuntimeChange
from ezo_api.improve import changes, diagnose
from ezo_api.improve.tuning import sync
from ezo_api.security import step_up
from ezo_api.security.audit import audit

router = APIRouter(
    prefix="/api/admin/doctor",
    tags=["doctor"],
    dependencies=[Depends(rate_limit("default"))],
)


def _eval(run: EvalRun | None) -> dict[str, Any] | None:
    if run is None:
        return None
    return {
        "id": str(run.id),
        "trigger": run.trigger,
        "passed": run.passed,
        "suites": run.suites,
        "version": run.version,
        "duration_ms": run.duration_ms,
        "created_at": run.created_at.isoformat(),
    }


def _refused(error: changes.ChangeError) -> HTTPException:
    return HTTPException(error.status, detail={"code": error.code, "message": error.message})


@router.get("")
async def overview(
    services: ServicesDep,
    session: SessionDep,
    _: SuperAdminUser,
    days: int = Query(default=7, ge=1, le=30),
) -> dict[str, Any]:
    """The diagnosis of the last `days` days, with suggested changes."""
    await sync(services.router, session, force=True)
    watched = await changes.watch(session, services.router)
    since = utcnow() - timedelta(days=days)
    runs = await diagnose.recent_runs(session, since)
    groups = await diagnose.error_groups(session, runs, since)
    open_now = await changes.open_changes(session)
    recent = list(
        await session.scalars(
            select(RuntimeChange).order_by(RuntimeChange.created_at.desc()).limit(20)
        )
    )
    last_gate = await session.scalar(select(EvalRun).order_by(EvalRun.created_at.desc()).limit(1))
    await session.commit()
    return {
        "days": days,
        "turns": diagnose.turn_health(runs),
        "errors": groups[:40],
        "agents": diagnose.agent_scores(runs),
        "knowledge": await diagnose.knowledge_health(session),
        "suggestions": changes.suggestions(groups, services.router, open_now),
        "changes": [changes.as_dict(c) for c in recent],
        "watched": watched,
        "self_test": _eval(last_gate),
        "routing": {
            "providers": sorted(services.router.providers),
            "paused": sorted(services.router.paused),
            "preferred": services.router.tuned_preferred or services.router.preferred_provider,
        },
    }


@router.post("/self-test")
async def self_test(session: SessionDep, user: SuperAdminUser) -> dict[str, Any]:
    """Run the offline suites now (no model, no paid API) and keep the result."""
    run = await changes.record_gate(session, user.id, "manual")
    audit(session, user.id, "improve.self_test", "eval_run", str(run.id), {"passed": run.passed})
    await session.commit()
    return _eval(run) or {}


class ChangeIn(BaseModel):
    kind: Literal["pause_provider", "prefer_provider"]
    target: str = Field(min_length=1, max_length=60)
    reason: str = Field(min_length=3, max_length=1000)
    evidence: dict[str, Any] | None = None
    from_diagnosis: bool = False


@router.post("/changes", status_code=201)
async def propose_change(
    body: ChangeIn, services: ServicesDep, session: SessionDep, user: SuperAdminUser
) -> dict[str, Any]:
    try:
        change = await changes.propose(
            session,
            services.router,
            kind=body.kind,
            target=body.target,
            reason=body.reason,
            evidence=body.evidence,
            origin="doctor" if body.from_diagnosis else "admin",
            user_id=user.id,
        )
    except changes.ChangeError as error:
        raise _refused(error) from error
    await session.commit()
    return changes.as_dict(change)


async def _change(session: SessionDep, change_id: uuid.UUID) -> RuntimeChange:
    change = await session.get(RuntimeChange, change_id)
    if change is None:
        raise HTTPException(404, detail={"code": "not_found", "message": "O‘zgarish topilmadi."})
    return change


@router.post("/changes/{change_id}/apply")
async def apply_change(
    change_id: uuid.UUID,
    request: Request,
    services: ServicesDep,
    session: SessionDep,
    user: SuperAdminUser,
) -> dict[str, Any]:
    """Approve and apply: step-up check, then the self-test, then the change goes live."""
    await step_up.require(session, user, services.settings, request)
    change = await _change(session, change_id)
    try:
        await changes.apply(session, services.router, change, user.id)
    except changes.ChangeError as error:
        await session.commit()  # the failed self-test and the audit row are kept
        raise _refused(error) from error
    await session.commit()
    return changes.as_dict(change)


@router.post("/changes/{change_id}/rollback")
async def rollback_change(
    change_id: uuid.UUID,
    request: Request,
    services: ServicesDep,
    session: SessionDep,
    user: SuperAdminUser,
) -> dict[str, Any]:
    await step_up.require(session, user, services.settings, request)
    change = await _change(session, change_id)
    try:
        await changes.end(
            session, services.router, change, user.id, status="rolled_back", why="admin"
        )
    except changes.ChangeError as error:
        raise _refused(error) from error
    await session.commit()
    return changes.as_dict(change)


@router.post("/changes/{change_id}/reject")
async def reject_change(
    change_id: uuid.UUID, services: ServicesDep, session: SessionDep, user: SuperAdminUser
) -> dict[str, Any]:
    change = await _change(session, change_id)
    try:
        await changes.end(session, services.router, change, user.id, status="rejected", why="admin")
    except changes.ChangeError as error:
        raise _refused(error) from error
    await session.commit()
    return changes.as_dict(change)
