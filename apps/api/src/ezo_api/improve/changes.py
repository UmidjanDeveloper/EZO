"""Supervised runtime changes: suggest from the diagnosis, apply after approval and a passing
self-test, watch the result, roll back by hand or automatically.

Only two kinds exist, both reversible and both inside what the code already supports:
`pause_provider` (leave a model provider out of routing) and `prefer_provider` (try one
first). Code changes go through the separate proposal → review → CI flow.
"""

from __future__ import annotations

import os
import uuid
from collections import Counter
from datetime import datetime, timedelta
from typing import Any, Literal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ezo_api.db.base import utcnow
from ezo_api.db.models import AgentRun, EvalRun, RuntimeChange
from ezo_api.improve import diagnose, gate
from ezo_api.improve.tuning import apply_rows
from ezo_api.providers.router import ModelRouter
from ezo_api.security.audit import audit

Kind = Literal["pause_provider", "prefer_provider"]
KINDS: tuple[Kind, ...] = ("pause_provider", "prefer_provider")
SUGGEST_MIN_FAILURES = 3
BASELINE_HOURS = 24
WATCH_MIN_TURNS = 10
WATCH_HOURS = 24
# Rolled back when the failure rate after the change exceeds both bounds.
WORSE_FACTOR = 1.5
WORSE_MARGIN = 0.05


class ChangeError(Exception):
    def __init__(self, code: str, message: str, status: int = 409) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


def as_dict(change: RuntimeChange) -> dict[str, Any]:
    return {
        "id": str(change.id),
        "kind": change.kind,
        "target": change.target,
        "reason": change.reason,
        "evidence": change.evidence,
        "status": change.status,
        "origin": change.origin,
        "baseline": change.baseline,
        "gate": change.gate,
        "outcome": change.outcome,
        "created_at": change.created_at.isoformat(),
        "applied_at": change.applied_at.isoformat() if change.applied_at else None,
        "ended_at": change.ended_at.isoformat() if change.ended_at else None,
    }


async def open_changes(session: AsyncSession) -> list[RuntimeChange]:
    return list(
        await session.scalars(
            select(RuntimeChange).where(RuntimeChange.status.in_(("proposed", "applied")))
        )
    )


def suggestions(
    groups: list[dict[str, Any]], router: ModelRouter, existing: list[RuntimeChange]
) -> list[dict[str, Any]]:
    """Runtime changes the diagnosis supports (never more than one per kind and provider)."""
    configured = set(router.providers)
    taken = {(c.kind, c.target) for c in existing}
    failures: Counter[str] = Counter()
    for group in groups:
        if group["source"].startswith("provider:"):
            failures[group["source"].split(":", 1)[1]] += int(group["count"])
    found: list[dict[str, Any]] = []
    for group in groups:
        if not group["source"].startswith("provider:") or group["count"] < SUGGEST_MIN_FAILURES:
            continue
        provider = group["source"].split(":", 1)[1]
        others = sorted(configured - {provider} - set(router.paused), key=lambda p: failures[p])
        if provider not in configured or not others:
            continue  # pausing or demoting the only provider would leave nothing to answer
        if group["remedy"] == "pause_provider" and ("pause_provider", provider) not in taken:
            found.append(
                {
                    "kind": "pause_provider",
                    "target": provider,
                    "reason": f"{provider}: {group['cause']} ({group['count']} marta)",
                    "evidence": {"group": group["signature"], "count": group["count"]},
                }
            )
            taken.add(("pause_provider", provider))
        elif group["remedy"] == "prefer_provider":
            try:
                first = router.candidates("chat")[0].provider.name
            except Exception:
                first = None
            better = others[0]
            if first == provider and ("prefer_provider", better) not in taken:
                found.append(
                    {
                        "kind": "prefer_provider",
                        "target": better,
                        "reason": (
                            f"{provider}: {group['cause']} ({group['count']} marta) — "
                            f"{better} birinchi bo‘lsin"
                        ),
                        "evidence": {
                            "group": group["signature"],
                            "count": group["count"],
                            "instead_of": provider,
                        },
                    }
                )
                taken.add(("prefer_provider", better))
    return found


async def propose(
    session: AsyncSession,
    router: ModelRouter,
    *,
    kind: str,
    target: str,
    reason: str,
    evidence: dict[str, Any] | None,
    origin: str,
    user_id: uuid.UUID | None,
) -> RuntimeChange:
    if kind not in KINDS:
        raise ChangeError("unknown_kind", "Bunday o‘zgarish turi yo‘q.", 422)
    if target not in router.providers:
        raise ChangeError("unknown_provider", "Bu provayder sozlanmagan.", 422)
    if any(c.kind == kind and c.target == target for c in await open_changes(session)):
        raise ChangeError("duplicate", "Bu o‘zgarish allaqachon taklif qilingan yoki qo‘llangan.")
    change = RuntimeChange(
        kind=kind,
        target=target,
        reason=reason[:1000],
        evidence=evidence or {},
        origin=origin,
        proposed_by=user_id,
    )
    session.add(change)
    await session.flush()
    audit(
        session,
        user_id,
        "improve.change_proposed",
        "runtime_change",
        str(change.id),
        {"kind": kind, "target": target, "origin": origin},
    )
    return change


async def record_gate(session: AsyncSession, user_id: uuid.UUID | None, trigger: str) -> EvalRun:
    result = gate.run()
    row = EvalRun(
        user_id=user_id,
        trigger=trigger,
        passed=bool(result["passed"]),
        suites=result["suites"],
        version=(os.environ.get("VERCEL_GIT_COMMIT_SHA") or os.environ.get("EZO_VERSION") or "")[
            :64
        ]
        or None,
        duration_ms=int(result["duration_ms"]),
    )
    session.add(row)
    await session.flush()
    return row


async def _health(session: AsyncSession, since: datetime, until: datetime) -> dict[str, Any]:
    runs = list(
        await session.scalars(
            select(AgentRun)
            .where(AgentRun.created_at >= since, AgentRun.created_at < until)
            .limit(diagnose.MAX_RUNS)
        )
    )
    return diagnose.turn_health(runs)


async def _applied(session: AsyncSession) -> list[RuntimeChange]:
    return list(
        await session.scalars(select(RuntimeChange).where(RuntimeChange.status == "applied"))
    )


async def apply(
    session: AsyncSession, router: ModelRouter, change: RuntimeChange, user_id: uuid.UUID
) -> RuntimeChange:
    if change.status != "proposed":
        raise ChangeError("not_proposed", "Faqat taklif holatidagi o‘zgarish qo‘llanadi.")
    if change.target not in router.providers:
        raise ChangeError("unknown_provider", "Bu provayder endi sozlanmagan.")
    applied = await _applied(session)
    if change.kind == "pause_provider":
        paused = {c.target for c in applied if c.kind == "pause_provider"} | {change.target}
        if not set(router.providers) - paused:
            raise ChangeError(
                "last_provider", "Hamma provayder pauzada qoladi — bu o‘zgarish qo‘llanmaydi."
            )
    run = await record_gate(session, user_id, "apply")
    change.gate = {"eval_run": str(run.id), "passed": run.passed, "suites": run.suites}
    if not run.passed:
        audit(
            session,
            user_id,
            "improve.change_blocked",
            "runtime_change",
            str(change.id),
            {"reason": "self_test_failed"},
        )
        raise ChangeError(
            "self_test_failed", "O‘z-o‘zini tekshirish o‘tmadi — o‘zgarish qo‘llanmadi."
        )
    now = utcnow()
    change.baseline = await _health(session, now - timedelta(hours=BASELINE_HOURS), now)
    change.status = "applied"
    change.applied_at = now
    change.decided_by = user_id
    await session.flush()
    apply_rows(router, [*applied, change])
    audit(
        session,
        user_id,
        "improve.change_applied",
        "runtime_change",
        str(change.id),
        {"kind": change.kind, "target": change.target, "baseline": change.baseline},
    )
    return change


async def end(
    session: AsyncSession,
    router: ModelRouter,
    change: RuntimeChange,
    user_id: uuid.UUID | None,
    *,
    status: Literal["rolled_back", "rejected"],
    why: str,
) -> RuntimeChange:
    allowed = "applied" if status == "rolled_back" else "proposed"
    if change.status != allowed:
        raise ChangeError("wrong_state", "Bu o‘zgarish bu holatda emas.")
    change.status = status
    change.ended_at = utcnow()
    change.decided_by = user_id
    change.outcome = {**change.outcome, "ended": why}
    await session.flush()
    apply_rows(router, await _applied(session))
    audit(
        session,
        user_id,
        "improve.auto_rollback" if why == "auto" else f"improve.change_{status}",
        "runtime_change",
        str(change.id),
        {"kind": change.kind, "target": change.target, "outcome": change.outcome},
    )
    return change


async def watch(session: AsyncSession, router: ModelRouter) -> list[dict[str, Any]]:
    """Compare each applied change's turns with its baseline; roll back what made it worse."""
    verdicts: list[dict[str, Any]] = []
    now = utcnow()
    for change in await _applied(session):
        if change.applied_at is None:
            continue
        after = await _health(session, change.applied_at, now)
        before = change.baseline or {}
        base_rate = float(before.get("failure_rate") or 0.0)
        rate = float(after["failure_rate"])
        worse = (
            after["turns"] >= WATCH_MIN_TURNS
            and rate > base_rate * WORSE_FACTOR
            and rate > base_rate + WORSE_MARGIN
        )
        settled = now - change.applied_at >= timedelta(hours=WATCH_HOURS)
        verdict = "worse" if worse else ("holding" if settled else "watching")
        change.outcome = {**change.outcome, "after": after, "verdict": verdict}
        if worse:
            await end(session, router, change, None, status="rolled_back", why="auto")
        verdicts.append({"id": str(change.id), "verdict": verdict, "after": after})
    await session.flush()
    return verdicts
