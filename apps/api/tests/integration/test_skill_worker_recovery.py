"""Skill worker crash recovery: a run left "running" by a dead worker is closed honestly
after its lease and is never re-run automatically (its outcome is unknown)."""

from __future__ import annotations

import asyncio
import hashlib
import time
from datetime import timedelta
from typing import Any

from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy import select

from ezo_api.db.base import utcnow
from ezo_api.db.models import Skill, SkillRun, User
from ezo_api.skills.sandbox import SandboxResult
from ezo_api.skills.worker import LEASE_SECONDS, reconcile_stale_runs, run_once

CODE = "def run(data):\n    return {'ok': True}\n"


class SlowSandbox:
    def __init__(self, seconds: float = 0.0) -> None:
        self.seconds = seconds
        self.calls = 0

    def run(self, code: str, data: Any) -> SandboxResult:
        self.calls += 1
        time.sleep(self.seconds)
        return SandboxResult(True, {"ok": True}, None, 5)


async def _skill(app: FastAPI, client: AsyncClient) -> Skill:
    await client.get("/api/personal/profile")
    sha = hashlib.sha256(CODE.encode()).hexdigest()
    async with app.state.services.db.sessionmaker() as session:
        user = await session.scalar(select(User))
        assert user is not None
        skill = Skill(
            user_id=user.id, name="t", code=CODE, code_sha256=sha, status="approved",
            approved_sha256=sha, approved_at=utcnow(),
        )  # fmt: skip
        session.add(skill)
        await session.commit()
        return skill


async def _add_run(app: FastAPI, skill: Skill, **values: Any) -> SkillRun:
    async with app.state.services.db.sessionmaker() as session:
        run = SkillRun(
            user_id=skill.user_id, skill_id=skill.id, code_sha256=skill.code_sha256, input={},
            **values,
        )  # fmt: skip
        session.add(run)
        await session.commit()
        return run


async def _get(app: FastAPI, run: SkillRun) -> SkillRun:
    async with app.state.services.db.sessionmaker() as session:
        found = await session.get(SkillRun, run.id)
        assert found is not None
        return found


async def test_a_run_left_by_a_dead_worker_is_closed_not_rerun(
    app: FastAPI, client: AsyncClient
) -> None:
    skill = await _skill(app, client)
    old = utcnow() - timedelta(seconds=LEASE_SECONDS + 5)
    dead = await _add_run(app, skill, status="running", worker_id="w-dead", started_at=old)
    alive = await _add_run(app, skill, status="running", worker_id="w-live", started_at=utcnow())
    db = app.state.services.db

    assert await reconcile_stale_runs(db) == 1
    closed = await _get(app, dead)
    assert closed.status == "failed" and closed.finished_at is not None
    assert "w-dead" in (closed.error or "") and "result is unknown" in (closed.error or "")
    assert "not run again automatically" in (closed.error or "")
    assert (await _get(app, alive)).status == "running"  # inside its lease: untouched
    assert await reconcile_stale_runs(db) == 0  # idempotent

    # The worker that restarts does not pick the closed run up again.
    sandbox = SlowSandbox()
    assert await run_once(db, sandbox, "w-new") is False
    assert sandbox.calls == 0


async def test_a_presumed_dead_worker_cannot_overwrite_the_closed_record(
    app: FastAPI, client: AsyncClient
) -> None:
    skill = await _skill(app, client)
    run = await _add_run(app, skill, status="queued")
    db = app.state.services.db
    sandbox = SlowSandbox(0.4)

    async def reconcile_meanwhile() -> int:
        await asyncio.sleep(0.15)
        return await reconcile_stale_runs(db, now=utcnow() + timedelta(seconds=LEASE_SECONDS + 1))

    claimed, closed = await asyncio.gather(run_once(db, sandbox, "w-slow"), reconcile_meanwhile())
    assert claimed is True and closed == 1 and sandbox.calls == 1
    final = await _get(app, run)
    assert final.status == "failed" and "result is unknown" in (final.error or "")
    assert final.output is None
