"""Applied runtime changes, read into the model router.

Serverless instances share nothing but the database, so each instance re-reads the applied
changes at most every `REFRESH_SECONDS` (one small indexed query) before it routes a turn.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ezo_api.db.models import RuntimeChange
from ezo_api.providers.router import ModelRouter

logger = logging.getLogger(__name__)

REFRESH_SECONDS = 30.0


def apply_rows(router: ModelRouter, rows: list[RuntimeChange]) -> None:
    paused = {r.target for r in rows if r.kind == "pause_provider"}
    preferred = [r for r in rows if r.kind == "prefer_provider"]
    router.paused = frozenset(paused)
    # The newest approved preference wins; a paused provider is never put first.
    latest = max(preferred, key=lambda r: r.applied_at or r.created_at, default=None)
    router.tuned_preferred = latest.target if latest and latest.target not in paused else None


async def sync(
    router: ModelRouter,
    session: AsyncSession,
    *,
    force: bool = False,
    clock: Callable[[], float] = time.monotonic,
) -> None:
    now = clock()
    if (
        not force
        and router.tuning_checked_at is not None
        and now - router.tuning_checked_at < REFRESH_SECONDS
    ):
        return
    router.tuning_checked_at = now
    try:
        # A savepoint, so a failed read never poisons the turn's transaction.
        async with session.begin_nested():
            rows = list(
                await session.scalars(
                    select(RuntimeChange).where(RuntimeChange.status == "applied")
                )
            )
    except Exception:
        # A database without the table yet (deploy before migration) keeps the defaults.
        logger.warning("Runtime changes could not be read; routing uses the defaults")
        return
    apply_rows(router, rows)
