"""GeneralAgent: Optimus's companion for natural conversation.

It also covers for specialized agents that are not available yet, using the
limitation notes from the catalog so it never pretends to have their tools.
"""

from __future__ import annotations

import asyncio
import re
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from ezo_api import weather
from ezo_api.agents.base import Agent, AgentPlan, AgentTurn, GatherContext, Gathered, run_tool
from ezo_api.agents.catalog import AGENTS
from ezo_api.apis import router as api_router
from ezo_api.apis.core import ApiResult
from ezo_api.apis.tool import LIVE_RULES, live_note, run_chain
from ezo_api.core.intent import Intent
from ezo_api.core.text import normalize
from ezo_api.knowledge.retrieval.keyword import has_searchable_documents
from ezo_api.knowledge.retrieval.sources import SourceRef
from ezo_api.personality.profile import ContextMode

# Signals that a general request needs deeper reasoning than quick chat.
_DEEP = re.compile(
    r"\b(tahlil|batafsil|chuqur|isbotla|strategiya|reja tuz|analy[sz]e|in detail|step by step|"
    r"pros and cons|trade.?offs?|strategy|plan for|подробно|проанализируй|стратеги|по шагам)"
)
_PROFESSIONAL = re.compile(
    r"\b(meeting|majlis|uchrashuv|hisobot|report|rasmiy|official|klient|client|mijoz|"
    r"совещани|отчёт|отчет|официальн|клиент)"
)

GENERAL_INSTRUCTIONS = (
    "Role: general companion. Help with conversation, ideas, goals, planning and everyday "
    "questions. When the user discusses goals, help make them concrete. Offer motivation "
    "only when it is genuinely appropriate. Optimus itself can send Telegram messages to staff "
    "linked on the JARVIS page (read back first, sent only after the user's yes), so never "
    "claim you cannot send Telegram messages; if such a request reached you, ask whom to "
    "send it to and what, e.g. \"Umidga xabar yubor: ertaga soat 9 da yig'ilish\". Only Optimus's "
    "dispatch step prepares such a message (a card appears under the reply): never write a "
    'read-back or ask "Yuboraymi?" yourself, and never say a message was sent.'
)


class GeneralAgent(Agent):
    spec = AGENTS[Intent.GENERAL]

    def plan(self, turn: AgentTurn) -> AgentPlan:
        text = normalize(turn.text)
        requested = turn.requested
        covering = requested.key != self.spec.key

        if covering:
            route = requested.route
            mode: ContextMode = requested.context_mode
            instructions = (
                f"{GENERAL_INSTRUCTIONS}\n\nThe user's request is best served by Optimus's "
                f"{requested.names['en']}. {requested.limitation_note}"
            )
            steps = (
                "classify_intent",
                "select_agent:fallback_to_general",
                "compose_prompt",
                "generate",
                "verify",
                "save_memory",
            )
        else:
            deep = bool(_DEEP.search(text)) or len(turn.text) > 1_500
            route = "reasoning" if deep else self.spec.route
            mode = "professional" if _PROFESSIONAL.search(text) else self.spec.context_mode
            instructions = GENERAL_INSTRUCTIONS
            steps = (
                "classify_intent",
                "select_agent",
                "compose_prompt",
                "generate",
                "verify",
                "save_memory",
            )

        return AgentPlan(route=route, context_mode=mode, instructions=instructions, steps=steps)

    async def gather(self, ctx: GatherContext) -> Gathered:
        """Look into the user's files when they may be relevant (no extra tools otherwise)."""
        gathered = Gathered()
        tools = ctx.tools
        signals = ctx.turn.intent.signals
        if "weather" in signals or "live_data" in signals:
            await _live(ctx, gathered, weather_too="weather" in signals)
            return gathered
        if tools.services.settings.deployment_profile == "free-beta":
            return gathered
        if tools.library_scope is not None:
            gathered.sources = await run_tool(
                gathered,
                tools,
                "knowledge_search",
                {
                    "query": ctx.turn.text[:500],
                    "limit": 5,
                    "strict": False,
                    "library_id": str(tools.library_scope),
                },
            )
            if not gathered.sources:
                gathered.notes.append(
                    "The selected knowledge library does not contain relevant information for "
                    "this query. Inform the user clearly that no relevant information was found."
                )
            return gathered

        if not await has_searchable_documents(tools.session, tools.user_id, tools.project_scope):
            return gathered
        about_documents = ctx.turn.requested.key == "document"
        gathered.sources = await run_tool(
            gathered,
            tools,
            "knowledge_search",
            {"query": ctx.turn.text[:500], "limit": 5, "strict": not about_documents},
        )
        return gathered


async def _live(ctx: GatherContext, gathered: Gathered, *, weather_too: bool) -> None:
    """Live numbers from the public data APIs the question needs (never a guess)."""
    settings = ctx.tools.services.settings
    default = weather.default_place(settings.weather_place)
    today = datetime.now(ZoneInfo(settings.timezone)).date()
    needs = api_router.plan(ctx.turn.text, default=default, today=today)
    jobs: list[Any] = [
        run_chain(gathered, ctx.tools, [(name, dict(args)) for name, args in need.calls])
        for need in needs
    ]
    asked_weather = weather_too or weather.wants_weather(ctx.turn.text)
    if asked_weather:
        jobs.append(_weather(ctx, gathered))
    results = await asyncio.gather(*jobs)
    answered = False
    for need, result in zip(needs, results, strict=False):
        assert isinstance(result, ApiResult)
        gathered.notes.append(live_note(need.topic, result, need.note))
        if result.ok:
            answered = True
            gathered.sources.append(
                SourceRef(
                    kind="web",
                    title=f"{result.provider}: {need.topic}",
                    excerpt=f"data_as_of {result.data_as_of or '-'}; {result.tool}",
                    source_name=result.provider,
                    url=result.source_url or None,
                    reliability=0.8,
                )
            )
    if answered:
        gathered.notes.append(LIVE_RULES)


async def _weather(ctx: GatherContext, gathered: Gathered) -> None:
    """ "Bugun ob-havo qanday?": live numbers (MET Norway / Open-Meteo), never a guess."""
    settings = ctx.tools.services.settings

    async def chain(calls: list[tuple[str, dict[str, Any]]]) -> ApiResult:
        return await run_chain(gathered, ctx.tools, calls)

    found = await weather.report(
        chain,
        ctx.turn.text,
        default=weather.default_place(settings.weather_place),
        timezone=settings.timezone,
    )
    gathered.notes.extend(found.notes)
    if found.source_name:
        names = ", ".join(p.name for p in found.places if p.name not in found.failed)
        gathered.sources.append(
            SourceRef(
                kind="web",
                title=f"{found.source_name} ob-havo: {names}",
                excerpt="\n".join(n for n in found.notes if n.startswith(("LIVE", "PAST")))[:1500],
                source_name=found.source_name,
                url=found.source_url or None,
                reliability=0.8,
            )
        )
