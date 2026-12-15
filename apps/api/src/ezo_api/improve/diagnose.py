"""What went wrong, why, and which agents are slow: read from Hamroh's own run traces.

Only stored traces are read (agent runs, provider attempts, tool calls, documents and learned
sources). Nothing here calls a model or a paid API.
"""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ezo_api.db.base import utcnow
from ezo_api.db.models import AgentRun, KnowledgeDocument, LearnedSource, ToolCall

MAX_RUNS = 5000
MAX_TOOL_ERRORS = 1000
SLOW_P95_MS = 20_000
STALE_SOURCE_DAYS = 30
MIN_RUNS_TO_JUDGE = 5

# Why it failed and what fixes it, in the admin's language (Uzbek; the panel translates
# the headings). `remedy` names the runtime change Hamroh may propose for it.
CAUSES: dict[str, dict[str, str | None]] = {
    "auth": {
        "cause": "Provayder API kalitni rad etdi (kalit eskirgan, o‘chirilgan yoki noto‘g‘ri).",
        "fix": "Kalitni yangilang. Shu vaqtgacha provayderni pauzaga qo‘yish mumkin.",
        "remedy": "pause_provider",
    },
    "rate_limit": {
        "cause": "Limit yoki kredit tugagan: provayder so‘rovlarni cheklayapti.",
        "fix": "Balansni tekshiring. Vaqtincha boshqa provayderni birinchi qo‘ying.",
        "remedy": "prefer_provider",
    },
    "unavailable": {
        "cause": "Provayderga ulanib bo‘lmadi (tarmoq yoki provayder ishlamayapti).",
        "fix": "Boshqa provayderni birinchi qo‘ying; provayder tiklangach qaytaring.",
        "remedy": "prefer_provider",
    },
    "timeout": {
        "cause": "Provayder javobi juda kech keldi.",
        "fix": "Tezroq provayderni birinchi qo‘ying yoki javob uzunligini kamaytiring.",
        "remedy": "prefer_provider",
    },
    "model_not_found": {
        "cause": "models.toml dagi model nomi bu kalit uchun mavjud emas.",
        "fix": "Model nomini tuzatish — kod o‘zgarishi (taklif → ko‘rib chiqish → CI).",
        "remedy": None,
    },
    "bad_request": {
        "cause": "Provayder so‘rov shaklini qabul qilmadi.",
        "fix": "Kod xatosi: so‘rov shaklini tuzatish kerak (taklif → ko‘rib chiqish → CI).",
        "remedy": None,
    },
    "tool": {
        "cause": "Agent ishlatgan vosita xato qaytardi.",
        "fix": "Vosita xatosi matnini ko‘ring; tashqi xizmat bo‘lsa, ulanishini tekshiring.",
        "remedy": None,
    },
    "pipeline": {
        "cause": "Javob tayyorlash jarayonida kutilmagan xato.",
        "fix": "Namuna yurishlarni oching va xatoni dasturchiga yuboring.",
        "remedy": None,
    },
    "unknown": {
        "cause": "Turi aniqlanmagan provayder xatosi.",
        "fix": "Namuna yurishlarni oching; takrorlansa, dasturchiga yuboring.",
        "remedy": None,
    },
}

_UUID = re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", re.I)
_NUMBER = re.compile(r"\d+")
_QUOTED = re.compile(r"(['\"]).{1,80}?\1")
_SECRETISH = re.compile(r"\b(sk|key|pk|xi|AIza)[-_A-Za-z0-9]{12,}\b")


def signature(text: str | None) -> str:
    """The error's shape: ids, numbers and quoted values replaced, so repeats group."""
    if not text:
        return "—"
    clean = _SECRETISH.sub("<key>", text)
    clean = _UUID.sub("<id>", clean)
    clean = _QUOTED.sub("<…>", clean)
    clean = _NUMBER.sub("#", clean)
    return " ".join(clean.split())[:140]


@dataclass
class ErrorGroup:
    kind: str
    source: str
    signature: str
    count: int = 0
    first_seen: datetime | None = None
    last_seen: datetime | None = None
    runs: list[str] = field(default_factory=list)
    recovered: int = 0  # provider failures another provider answered for

    def add(self, at: datetime, run_id: str | None, recovered: bool) -> None:
        self.count += 1
        self.first_seen = at if self.first_seen is None else min(self.first_seen, at)
        self.last_seen = at if self.last_seen is None else max(self.last_seen, at)
        if run_id and len(self.runs) < 3 and run_id not in self.runs:
            self.runs.append(run_id)
        self.recovered += int(recovered)

    def as_dict(self) -> dict[str, Any]:
        info = CAUSES.get(self.kind, CAUSES["unknown"])
        return {
            "kind": self.kind,
            "source": self.source,
            "signature": self.signature,
            "count": self.count,
            "recovered": self.recovered,
            "first_seen": self.first_seen.isoformat() if self.first_seen else None,
            "last_seen": self.last_seen.isoformat() if self.last_seen else None,
            "sample_runs": self.runs,
            "cause": info["cause"],
            "fix": info["fix"],
            "remedy": info["remedy"],
        }


async def recent_runs(session: AsyncSession, since: datetime) -> list[AgentRun]:
    rows = await session.scalars(
        select(AgentRun)
        .where(AgentRun.created_at >= since)
        .order_by(AgentRun.created_at.desc())
        .limit(MAX_RUNS)
    )
    return list(rows)


async def error_groups(
    session: AsyncSession, runs: list[AgentRun], since: datetime
) -> list[dict[str, Any]]:
    groups: dict[tuple[str, str, str], ErrorGroup] = {}

    def group(kind: str, source: str, text: str | None) -> ErrorGroup:
        sig = signature(text)
        key = (kind, source, sig)
        if key not in groups:
            groups[key] = ErrorGroup(kind, source, sig)
        return groups[key]

    for run in runs:
        answered = run.status == "completed"
        for attempt in run.attempts or []:
            if attempt.get("status") != "failed":
                continue
            kind = str(attempt.get("error_kind") or "unknown")
            group(kind, f"provider:{attempt.get('provider')}", attempt.get("error")).add(
                run.created_at, str(run.id), answered
            )
        if run.status == "failed" and not any(
            a.get("status") == "failed" for a in run.attempts or []
        ):
            group("pipeline", f"agent:{run.agent or 'general'}", run.error).add(
                run.created_at, str(run.id), False
            )

    tool_rows = await session.scalars(
        select(ToolCall)
        .where(ToolCall.created_at >= since, ToolCall.status == "error")
        .order_by(ToolCall.created_at.desc())
        .limit(MAX_TOOL_ERRORS)
    )
    for call in tool_rows:
        group("tool", f"tool:{call.tool_name}", call.error).add(
            call.created_at, str(call.agent_run_id) if call.agent_run_id else None, False
        )

    ordered = sorted(groups.values(), key=lambda g: (-g.count, g.source))
    return [g.as_dict() for g in ordered]


def _percentile(values: list[int], share: float) -> int:
    if not values:
        return 0
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, round(share * (len(ordered) - 1))))
    return ordered[index]


def agent_scores(runs: list[AgentRun]) -> list[dict[str, Any]]:
    """Each agent's success, speed and fallbacks; `status` is ok, slow or failing."""
    by_agent: dict[str, list[AgentRun]] = defaultdict(list)
    for run in runs:
        if run.status in ("completed", "failed"):
            by_agent[run.agent or "general"].append(run)
    all_latency = [r.latency_ms for r in runs if r.latency_ms]
    overall_p50 = _percentile([v for v in all_latency if v is not None], 0.5)

    rows: list[dict[str, Any]] = []
    for agent, items in by_agent.items():
        latency = [r.latency_ms for r in items if r.latency_ms is not None]
        failed = sum(r.status == "failed" for r in items)
        fallbacks = sum(any(a.get("status") == "failed" for a in r.attempts or []) for r in items)
        p50, p95 = _percentile(latency, 0.5), _percentile(latency, 0.95)
        success = 1 - failed / len(items)
        speed = max(0.0, min(1.0, 1 - (p95 - 5000) / 25000)) if latency else 1.0
        status = "ok"
        reasons: list[str] = []
        if len(items) >= MIN_RUNS_TO_JUDGE:
            if failed / len(items) > 0.1:
                status = "failing"
                reasons.append(f"{round(100 * failed / len(items))}% xato")
            if p95 > SLOW_P95_MS or (overall_p50 and p50 > 2 * overall_p50 and p50 > 8000):
                status = "slow" if status == "ok" else status
                reasons.append(f"p95 {p95 / 1000:.1f} s")
        tokens = [(r.input_tokens or 0) + (r.output_tokens or 0) for r in items]
        rows.append(
            {
                "agent": agent,
                "runs": len(items),
                "failed": failed,
                "success_rate": round(success, 3),
                "fallback_rate": round(fallbacks / len(items), 3),
                "p50_ms": p50,
                "p95_ms": p95,
                "avg_tokens": round(sum(tokens) / len(tokens)) if tokens else 0,
                "score": round(100 * (0.7 * success + 0.3 * speed)),
                "status": status,
                "reasons": reasons,
                "judged": len(items) >= MIN_RUNS_TO_JUDGE,
            }
        )
    return sorted(rows, key=lambda r: (r["status"] == "ok", r["score"]))


async def knowledge_health(session: AsyncSession, now: datetime | None = None) -> dict[str, Any]:
    """Knowledge Hamroh answers from: what failed to read and what was not re-checked."""
    now = now or utcnow()
    by_status = dict(
        (
            await session.execute(
                select(KnowledgeDocument.status, func.count()).group_by(KnowledgeDocument.status)
            )
        ).all()
    )
    stale_before = now - timedelta(days=STALE_SOURCE_DAYS)
    sources = list(
        await session.scalars(select(LearnedSource).order_by(LearnedSource.title).limit(500))
    )
    stale = [
        s
        for s in sources
        if s.status in ("indexed", "partial")
        and (s.last_checked_at or s.indexed_at or s.created_at) < stale_before
    ]
    failed_sources = [s for s in sources if s.status == "failed"]
    documents = sum(int(v) for v in by_status.values())
    indexed = int(by_status.get("indexed", 0))
    return {
        "documents": documents,
        "indexed": indexed,
        "partial": int(by_status.get("partial", 0)),
        "failed": int(by_status.get("failed", 0)),
        "pending": int(by_status.get("queued", 0)) + int(by_status.get("processing", 0)),
        "readable_share": round(indexed / documents, 3) if documents else 1.0,
        "sources": len(sources),
        "stale_sources": [
            {
                "id": str(s.id),
                "title": s.title,
                "checked": (s.last_checked_at or s.indexed_at or s.created_at).isoformat(),
            }
            for s in stale[:10]
        ],
        "stale_count": len(stale),
        "failed_sources": [{"id": str(s.id), "title": s.title} for s in failed_sources[:10]],
        "stale_days": STALE_SOURCE_DAYS,
    }


def turn_health(runs: list[AgentRun]) -> dict[str, Any]:
    """Share of turns that ended in an answer, and how fast."""
    done = [r for r in runs if r.status in ("completed", "failed")]
    failed = sum(r.status == "failed" for r in done)
    latency = [r.latency_ms for r in done if r.latency_ms is not None]
    return {
        "turns": len(done),
        "failed": failed,
        "failure_rate": round(failed / len(done), 4) if done else 0.0,
        "p50_ms": _percentile(latency, 0.5),
        "p95_ms": _percentile(latency, 0.95),
    }
