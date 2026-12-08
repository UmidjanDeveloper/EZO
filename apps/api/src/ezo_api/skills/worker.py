"""`python -m ezo_api.skills.worker --image sha256:…` — runs queued skill runs.

The only Optimus process that talks to Docker for skills (runs as the `skill-worker` service of
the `skills` Compose profile, like the document worker). It re-checks that the run's code
hash is still the owner-approved one before running it.

Crash recovery (lease + reconciliation): a claimed run holds a lease of `LEASE_SECONDS`
from its start. The sandbox kills every run after `TIMEOUT_SECONDS`, so a run still
"running" after its lease cannot be alive in any worker: its worker died (crash, restart,
OOM kill). `reconcile_stale_runs` closes such runs as failed with a plain explanation and
does NOT run them again: the outcome of the interrupted run is unknown, so repeating it is
the owner's decision, never automatic. Every worker reconciles at start and then every
`RECONCILE_EVERY_SECONDS`.
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import logging
import signal
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import or_, select, update

from ezo_api.db.base import utcnow
from ezo_api.db.models import Skill, SkillRun
from ezo_api.db.session import Database
from ezo_api.settings import Settings
from ezo_api.skills.sandbox import TIMEOUT_SECONDS, SandboxError, SkillSandbox

logger = logging.getLogger("ezo.skills.worker")
LEASE_SECONDS = TIMEOUT_SECONDS * 3 + 60
RECONCILE_EVERY_SECONDS = 60.0
INTERRUPTED = (
    "The skill worker stopped during this run (worker {worker}), so its result is unknown. "
    "It was not run again automatically; start it again if you still need it."
)


async def reconcile_stale_runs(db: Database, now: datetime | None = None) -> int:
    """Close runs whose lease ran out (their worker died). Returns how many were closed."""
    now = now or utcnow()
    cutoff = now - timedelta(seconds=LEASE_SECONDS)
    async with db.sessionmaker() as session:
        stale = list(
            await session.scalars(
                select(SkillRun).where(
                    SkillRun.status == "running",
                    or_(SkillRun.started_at.is_(None), SkillRun.started_at < cutoff),
                )
            )
        )
        closed = 0
        for run in stale:
            result = await session.execute(
                update(SkillRun)
                .where(SkillRun.id == run.id, SkillRun.status == "running")
                .values(
                    status="failed",
                    error=INTERRUPTED.format(worker=run.worker_id or "unknown"),
                    finished_at=now,
                )
            )
            closed += result.rowcount  # type: ignore[attr-defined]
        await session.commit()
    if closed:
        logger.warning("closed %d skill run(s) left running by a stopped worker", closed)
    return closed


async def run_once(db: Database, sandbox: Any, worker_id: str) -> bool:
    """Claim and run one queued run. Returns False when nothing was queued."""
    async with db.sessionmaker() as session:
        run = await session.scalar(
            select(SkillRun)
            .where(SkillRun.status == "queued")
            .order_by(SkillRun.created_at)
            .limit(1)
        )
        if run is None:
            return False
        claimed = await session.execute(
            update(SkillRun)
            .where(SkillRun.id == run.id, SkillRun.status == "queued")
            .values(status="running", worker_id=worker_id, started_at=utcnow())
        )
        await session.commit()
        if claimed.rowcount != 1:  # type: ignore[attr-defined]
            return True  # another worker took it
        run = await session.get(SkillRun, run.id, populate_existing=True)
        assert run is not None
        skill = await session.get(Skill, run.skill_id)
        if (
            skill is None
            or skill.approved_sha256 != run.code_sha256
            or skill.code_sha256 != run.code_sha256
        ):
            run.status, run.error, run.finished_at = (
                "failed",
                "The approved code changed; nothing was run.",
                utcnow(),
            )
            await session.commit()
            return True
        code, data = skill.code, run.input
    try:
        result = await asyncio.to_thread(sandbox.run, code, data)
        values: dict[str, Any] = {
            "status": "completed" if result.ok else "failed",
            "output": result.result if result.ok else None,
            "error": result.error,
            "duration_ms": result.duration_ms,
        }
    except SandboxError as exc:
        values = {"status": "failed", "error": exc.message}
    async with db.sessionmaker() as session:
        # Only our own, still-running claim is finished: a run that reconciliation already
        # closed (this worker was presumed dead) keeps that honest record.
        await session.execute(
            update(SkillRun)
            .where(
                SkillRun.id == run.id,
                SkillRun.status == "running",
                SkillRun.worker_id == worker_id,
            )
            .values(finished_at=utcnow(), **values)
        )
        await session.commit()
    logger.info("skill run %s %s", run.id, values["status"])
    return True


async def serve(image: str, worker_id: str, poll_seconds: float = 0.5) -> None:
    settings = Settings()
    db = Database(settings.database_url)
    sandbox = SkillSandbox(image)
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, stop.set)
    logger.info("Optimus skill worker %s ready (image %s)", worker_id, image)
    next_reconcile = 0.0
    try:
        while not stop.is_set():
            if loop.time() >= next_reconcile:
                try:
                    await reconcile_stale_runs(db)
                except Exception:
                    logger.exception("skill run reconciliation failed")
                next_reconcile = loop.time() + RECONCILE_EVERY_SECONDS
            try:
                busy = await run_once(db, sandbox, worker_id)
            except Exception:
                logger.exception("skill worker step failed")
                busy = False
            if not busy:
                with contextlib.suppress(TimeoutError):
                    await asyncio.wait_for(stop.wait(), timeout=poll_seconds)
    finally:
        await db.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m ezo_api.skills.worker")
    parser.add_argument("--image", required=True, help="immutable image ID (sha256:…)")
    parser.add_argument("--worker-id", default="local-skills-1")
    args = parser.parse_args()
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    asyncio.run(serve(args.image, args.worker_id))


if __name__ == "__main__":
    main()
