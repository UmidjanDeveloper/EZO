# ruff: noqa: E501
"""DecisionsAgent (Yangi qarorlar): "Yangi qarorlar bormi?", "Prezidentning oxirgi
qarorlari", "PQ-411 bo'yicha bizga qanday topshiriqlar bor?".

The words are read without a model. "Tekshir/yangi" checks LEX.UZ's feed now; a named act
number ("PQ-411", "PF-247", "VM 661") is read for its assignments. Everything shown comes
from Hamroh's notes: act numbers, titles, links and the assignments Hamroh read from the act.
"""

from __future__ import annotations

import re

from sqlalchemy import select

from ezo_api.agents.base import Agent, AgentPlan, AgentTurn, GatherContext, Gathered
from ezo_api.agents.catalog import AGENTS
from ezo_api.core.intent import Intent
from ezo_api.core.text import normalize
from ezo_api.db.models import Decision
from ezo_api.decisions import service as watch_service
from ezo_api.decisions.feed import FeedError
from ezo_api.knowledge.retrieval.sources import SourceRef
from ezo_api.official.base import OfficialSourceError

INSTRUCTIONS = (
    "Role: Hamroh's new-decisions watch for a district/city hokimiyat. Using ONLY Hamroh's notes, "
    "list the acts (type, number, date, title, why it matters, link) and, when given, the "
    "assignments addressed to local hokimiyats with their deadlines. Do not invent acts, "
    "numbers, tasks or dates. Offer to turn assignments into Devonxona tasks on the «Yangi "
    "qarorlar» page. Cite each numbered LEX.UZ source you use with [n]. Answer in the user's language."
)

_NUMBER = re.compile(
    r"\b(pq|pf|f|пқ|пф|ф|o'rq|ўрқ)\s*[-–]?\s*(\d{1,5})\b|\b(?:vm|vazirlar mahkamasi\w*)\D{0,20}(\d{2,5})\b"
)
_CHECK = re.compile(
    r"\b(tekshir|yangi|bugungi|bugun|oxirgi|so'nggi|new|latest|check|новы|новост|нового|последн|провер)"
)
_PREFIX = {"пқ": "PQ", "пф": "PF", "ф": "F", "ўрқ": "O‘RQ", "o'rq": "O‘RQ"}


def act_number(text: str) -> str | None:
    found = _NUMBER.search(normalize(text))
    if not found:
        return None
    if found.group(3):
        return found.group(3)
    prefix = found.group(1)
    return f"{_PREFIX.get(prefix, prefix.upper())}-{found.group(2)}"


def _attach_act(gathered: Gathered, act: Decision) -> None:
    # Feed metadata is evidence of the act's identity, never its verbatim articles.
    if act.source != "lexuz" or not act.url or not act.title:
        return
    gathered.sources.append(
        SourceRef(
            kind="web",
            source_name="LEX.UZ",
            title=" · ".join(filter(None, [act.number, act.title])),
            excerpt=act.title,
            url=act.url,
            date=act.adopted_on.isoformat() if act.adopted_on else None,
            primary=True,
        )
    )


class DecisionsAgent(Agent):
    spec = AGENTS[Intent.DECISIONS]

    def plan(self, turn: AgentTurn) -> AgentPlan:
        return AgentPlan(
            route="chat",
            context_mode="technical",
            instructions=INSTRUCTIONS,
            steps=("read_request", "check_or_read_act", "generate"),
        )

    async def gather(self, ctx: GatherContext) -> Gathered:
        gathered = Gathered()
        tools = ctx.tools
        services = tools.services
        db = tools.session
        watch = await watch_service.watch_for(db, tools.user_id)
        text = ctx.turn.text
        number = act_number(text)
        if number:
            decision = await db.scalar(
                select(Decision)
                .where(Decision.user_id == tools.user_id, Decision.number == number)
                .order_by(Decision.created_at.desc())
                .limit(1)
            )
            if decision is None:
                gathered.notes.append(
                    f"No act numbered {number} is in Hamroh's list of new acts (it lists what "
                    "LEX.UZ published since the watch started). Suggest checking the number or "
                    "pasting the act's text on the «Yangi qarorlar» page."
                )
                return gathered
            _attach_act(gathered, decision)
            if decision.status != "analysed":
                try:
                    await watch_service.analyse(services, db, decision, watch)
                    gathered.tool_calls.append(
                        {"tool": "read_act", "ok": True, "summary": number, "error": None}
                    )
                except watch_service.DecisionError as exc:
                    gathered.tool_calls.append(
                        {"tool": "read_act", "ok": False, "summary": number, "error": exc.code}
                    )
                    gathered.notes.append(
                        f"Hamroh could not read {number}: {exc.message} Say so plainly; give the "
                        f"link {decision.url}."
                    )
                    return gathered
            gathered.notes.append(self._act(decision))
            return gathered

        if _CHECK.search(normalize(text)):
            try:
                result = await watch_service.check(services, db, watch)
                gathered.tool_calls.append(
                    {
                        "tool": "check_lexuz",
                        "ok": True,
                        "summary": f"{result.new} new, {result.important} important",
                        "error": None,
                    }
                )
            except (OfficialSourceError, FeedError) as exc:
                message = getattr(exc, "message", None) or str(exc)
                gathered.tool_calls.append(
                    {"tool": "check_lexuz", "ok": False, "summary": "", "error": message[:200]}
                )
                gathered.notes.append(
                    f"LEX.UZ could not be checked right now ({message}). Use the acts Hamroh already has."
                )
        rows = list(
            await db.scalars(
                select(Decision)
                .where(
                    Decision.user_id == tools.user_id,
                    Decision.score >= watch.min_score,
                    Decision.status != "dismissed",
                )
                .order_by(Decision.adopted_on.desc().nulls_last(), Decision.score.desc())
                .limit(8)
            )
        )
        if not rows:
            gathered.notes.append(
                "Hamroh has no important new acts for the owner yet. On the «Yangi qarorlar» page "
                "they can set their region and topics (e.g. «Navoiy viloyati, Xatirchi tumani»; "
                "«bandlik, maktab, suv») so Hamroh knows what matters."
            )
            return gathered
        for row in rows:
            _attach_act(gathered, row)
        lines = [self._line(d) for d in rows]
        gathered.notes.append(
            "Important new acts for the owner (newest first):\n"
            + "\n".join(lines)
            + "\nTo see an act's assignments the owner can ask e.g. «"
            + (rows[0].number or "PQ-…")
            + " bo'yicha topshiriqlar»."
        )
        if not watch.region:
            gathered.notes.append(
                "The owner has not set their region/district yet; mention they can on the "
                "«Yangi qarorlar» page."
            )
        return gathered

    @staticmethod
    def _line(d: Decision) -> str:
        head = " ".join(p for p in (d.doc_type, d.number) if p)
        when = f" ({d.adopted_on:%d.%m.%Y})" if d.adopted_on else ""
        why = f" — {'; '.join(d.reasons[:2])}" if d.reasons else ""
        return f"- {head}{when}: {d.title}{why}. {d.url}"

    @classmethod
    def _act(cls, d: Decision) -> str:
        parts = [cls._line(d), f"Summary Hamroh read: {d.summary or '—'}"]
        ours = [a for a in d.assignments if a.get("for_us")]
        others = [a for a in d.assignments if not a.get("for_us")]
        if ours:
            parts.append("Assignments for local hokimiyats:")
            parts += [cls._task(a) for a in ours[:20]]
        if others:
            parts.append(f"Other bodies' assignments ({len(others)}):")
            parts += [cls._task(a) for a in others[:8]]
        if not d.assignments:
            parts.append("Hamroh found no assignments in this act.")
        return "\n".join(parts)

    @staticmethod
    def _task(a: dict[str, object]) -> str:
        due = a.get("due_on") or a.get("deadline_text") or "muddat ko'rsatilmagan"
        who = f" [{a['responsible']}]" if a.get("responsible") else ""
        made = f" (task {a['task_number']})" if a.get("task_number") else ""
        return f"  • {a['title']}{who} — {due}{made}"
