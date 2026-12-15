"""One answer from several specialists working side by side.

Each part of the request goes to its own read-only agent. The agents gather at the same
time (each with its own database session, so one slow web search never holds up the
legal lookup), within one deadline. Their sources and notes are merged, labelled by part,
and Hamroh answers every part under its own heading from that combined evidence.
"""

from __future__ import annotations

import asyncio
import dataclasses
import logging
import time
from collections.abc import Callable, Sequence
from contextlib import AbstractAsyncContextManager, nullcontext
from typing import Any

from ezo_api.agents.base import Agent, AgentPlan, AgentTurn, GatherContext, Gathered
from ezo_api.agents.catalog import AGENTS
from ezo_api.core.intent import Intent, IntentResult
from ezo_api.reasoning.decompose import Part

logger = logging.getLogger(__name__)

PART_SECONDS = 55.0
_ROUTE_RANK = {"research": 3, "reasoning": 2, "chat": 1}

COMPOSITE_INSTRUCTIONS = (
    "This request has {n} separate parts. Specialists gathered evidence for each part in "
    "parallel; every source and note below is labelled with its part.\n"
    "- Answer each part under its own short heading, in the order asked, then give one short "
    "joint conclusion only if the parts depend on each other.\n"
    "- Use for each part only the evidence labelled for it (or clearly shared). If a part's "
    "evidence is missing or its specialist failed, say so for that part; never fill it in.\n"
    "- Keep every figure with its source number and date.\n"
    "Parts:\n{parts}\n\nSpecialist rules for each part:\n{rules}"
)


@dataclasses.dataclass(frozen=True, slots=True)
class PartOutcome:
    part: Part
    agent: str
    ok: bool
    seconds: float
    sources: int
    error: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "question": self.part.question,
            "agent": self.agent,
            "ok": self.ok,
            "seconds": round(self.seconds, 1),
            "sources": self.sources,
            **({"error": self.error} if self.error else {}),
        }


class CompositeAgent(Agent):
    """Runs the read-only agents of each part at once and merges what they found."""

    def __init__(
        self,
        primary: Agent,
        parts: Sequence[tuple[Part, Agent]],
        *,
        parallel: bool = True,
        session_factory: Callable[[], AbstractAsyncContextManager[Any]] | None = None,
        part_seconds: float = PART_SECONDS,
    ) -> None:
        self.spec = primary.spec
        self.primary = primary
        self.parts = list(parts)
        self.parallel = parallel
        self.session_factory = session_factory
        self.part_seconds = part_seconds
        self.outcomes: list[PartOutcome] = []

    def _turn(self, turn: AgentTurn, part: Part) -> AgentTurn:
        return dataclasses.replace(
            turn,
            text=part.question,
            intent=IntentResult(part.intent, 1.0, ("decomposed",), {}),
            requested=AGENTS[part.intent],
        )

    def plan(self, turn: AgentTurn) -> AgentPlan:
        base = self.primary.plan(turn)
        plans = [(part, agent.plan(self._turn(turn, part))) for part, agent in self.parts]
        route = max([base.route, *(p.route for _, p in plans)], key=lambda r: _ROUTE_RANK.get(r, 0))
        listed = "\n".join(f"{i}. {part.question}" for i, (part, _) in enumerate(plans, 1))
        rules = "\n\n".join(
            f"[Part {i} · {AGENTS[part.intent].names.get('en', part.intent.value)}]\n"
            f"{plan.instructions}"
            for i, (part, plan) in enumerate(plans, 1)
        )
        steps = tuple(
            dict.fromkeys(
                ["decompose", *base.steps, *(s for _, p in plans for s in p.steps), "cross_check"]
            )
        )
        return AgentPlan(
            route=route,
            context_mode=base.context_mode,
            instructions=COMPOSITE_INSTRUCTIONS.format(n=len(plans), parts=listed, rules=rules),
            steps=steps,
        )

    async def _one(self, ctx: GatherContext, index: int, part: Part, agent: Agent) -> Gathered:
        started = time.monotonic()
        label = AGENTS[part.intent].names.get("en", part.intent.value)
        opener: AbstractAsyncContextManager[Any] = (
            self.session_factory() if self.session_factory and self.parallel else nullcontext()
        )
        try:
            async with opener as session:
                tools = ctx.tools
                if session is not None:
                    tools = dataclasses.replace(ctx.tools, session=session)
                gathered = await asyncio.wait_for(
                    agent.gather(
                        GatherContext(self._turn(ctx.turn, part), tools, ctx.history_hint)
                    ),
                    self.part_seconds,
                )
                if session is not None:
                    await session.commit()
        except Exception as exc:  # one specialist failing never sinks the other parts
            kind = "timeout" if isinstance(exc, TimeoutError) else type(exc).__name__
            logger.warning("Part %s (%s) failed: %s", index, label, kind)
            self.outcomes.append(
                PartOutcome(part, agent.spec.key, False, time.monotonic() - started, 0, kind)
            )
            failed = Gathered()
            failed.notes.append(
                f"[Part {index}] The {label} specialist could not finish ({kind}). Tell the "
                "user this part has no checked answer yet."
            )
            return failed
        self.outcomes.append(
            PartOutcome(
                part, agent.spec.key, True, time.monotonic() - started, len(gathered.sources)
            )
        )
        return gathered

    async def gather(self, ctx: GatherContext) -> Gathered:
        self.outcomes = []
        if ctx.tools.on_activity:
            ctx.tools.on_activity("planning")
        jobs = [self._one(ctx, i, part, agent) for i, (part, agent) in enumerate(self.parts, 1)]
        if self.parallel:
            results = list(await asyncio.gather(*jobs))
        else:
            results = [await job for job in jobs]
        merged = Gathered()
        for index, ((part, _), found) in enumerate(zip(self.parts, results, strict=True), 1):
            tag = f"Part {index}: {part.question[:120]}"
            for source in found.sources:
                source.extra["part"] = index
            merged.sources.extend(found.sources)
            merged.notes.extend(
                note if note.startswith(f"[Part {index}]") else f"[{tag}] {note}"
                for note in found.notes
            )
            merged.tool_calls.extend(found.tool_calls)
            merged.artifacts.extend(found.artifacts)
            merged.notices.extend(found.notices)
            merged.dispatches.extend(found.dispatches)
            merged.official_parts.extend(found.official_parts)
            merged.verbatim.extend(found.verbatim)
            merged.legal.update(found.legal)
        return merged

    def outline(self) -> list[dict[str, Any]]:
        order = {id(part): i for i, (part, _) in enumerate(self.parts)}
        done = sorted(self.outcomes, key=lambda o: order.get(id(o.part), 0))
        if done:
            return [o.as_dict() for o in done]
        return [{"question": p.question, "agent": a.spec.key} for p, a in self.parts]


def build(
    primary: Agent,
    parts: Sequence[Part],
    agents_for: Callable[[Intent], Agent | None],
    **options: Any,
) -> CompositeAgent | None:
    """A composite when at least two parts have a working, distinct specialist."""
    chosen: list[tuple[Part, Agent]] = []
    for part in parts:
        agent = agents_for(part.intent)
        if agent is not None and agent.spec.intent == part.intent:
            chosen.append((part, agent))
    if len({agent.spec.key for _, agent in chosen}) < 2:
        return None
    return CompositeAgent(primary, chosen, **options)


def part_map_note(sources: Sequence[Any]) -> str | None:
    """Which numbered sources belong to which part (written once sources are numbered)."""
    by_part: dict[int, list[int]] = {}
    for source in sources:
        part = source.extra.get("part")
        if isinstance(part, int) and source.n > 0:
            by_part.setdefault(part, []).append(source.n)
    if not by_part:
        return None
    listed = "; ".join(
        f"Part {part} → " + ", ".join(f"[{n}]" for n in numbers)
        for part, numbers in sorted(by_part.items())
    )
    return f"Sources by part: {listed}. A part with no sources listed has no gathered evidence."
