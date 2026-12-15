"""Recall across chats: earlier conversations, meetings, tasks and decisions.

Memories hold short facts. "What did we decide at Monday's meeting?" or "Do you remember
what I said about the gas line?" needs the records themselves: the user's other chats,
their meeting notes, the tasks given and the government decisions they track. A recall
question is answered from those rows (the user's own, newest first), each hit with its
date and place so the reply can say where it comes from, and nothing is invented when
nothing matches.
"""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Literal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ezo_api.core import dialect
from ezo_api.core.text import normalize
from ezo_api.db.models import Conversation, Decision, GovTask, Meeting, Message
from ezo_api.memory.scoring import relevance, stem_tokens

RecallKind = Literal["chat", "meeting", "task", "decision"]

MAX_MESSAGES_SCANNED = 3000
MAX_ROWS_SCANNED = 400
MIN_RELEVANCE = 0.18
SNIPPET_CHARS = 260
DEFAULT_LIMIT = 6

_RECALL = re.compile(
    r"(eslaysanmi|eslaysizmi|esingdami|esingizdami|esingda bormi|eslab ko'r|eslatib ber|"
    r"oldingi (suhbat|chat|gap)|o'tgan (safar|suhbat|yig'ilish|hafta|oy|kun)|avval(roq)? "
    r"(aytgan|gaplash|kelish)|nima (deb )?(kelishgan|kelishdik|qaror qil|gaplashgan|"
    r"gaplashdik|degan edim|degandim|deganman)|qanday qaror|qaysi topshiriq|yig'ilishda|"
    r"majlisda|kengashda|aytgan edim|aytgandim|aytganman|gaplashgan edik|gaplashgandik|"
    r"kelishgan edik|kelishgandik|\w{2,}gan edi(m|k|ngiz|ngizmi|mi)?\b|"
    r"\besla(ng|ngchi|sang|ysan)?\b(?!\s*(qol|olasan))|"
    r"do you remember|remember (when|what|that)|last time|earlier (we|i|you)|"
    r"we (discussed|talked|decided|agreed)|what did (we|i|you) (say|decide|agree|discuss)|"
    r"in the meeting|previous (chat|conversation)|"
    r"помнишь|помните|в прошлый раз|мы (обсуждали|говорили|решили|договорились)|"
    r"на совещании|на собрании|что мы решили|о чем мы говорили|о чём мы говорили|ранее)"
)
_RECALL_WORDS = set(
    """
    eslaysanmi eslaysizmi esingdami esingizdami esingda bormi eslab eslatib ko'r ber oldingi
    o'tgan avval avvalroq safar suhbat suhbatda chat gap gaplash gaplashgan gaplashdik edik
    gaplashgandik kelishgan kelishdik kelishgandik qaror qildik qilgan edi aytgan aytgandim
    aytganman edim degan degandim deganman qanday qaysi nima haqida kecha bugun hafta oy
    oldin remember when what that last time earlier we discussed talked decided agreed say
    did previous conversation about помнишь помните прошлый раз обсуждали говорили решили
    договорились что ранее вчера сегодня неделе месяце
    """.split()
)
_RECALL_STEMS = {word[:5] for word in _RECALL_WORDS}
_MEETING_WORDS = re.compile(r"(yig'ilish|majlis|kengash|meeting|совещани|собрани|планёрк)")
_TASK_WORDS = re.compile(r"(topshiriq|vazifa|task|assignment|поручени|задач)")
_DECISION_WORDS = re.compile(r"(qaror|farmon|buyruq|decree|decision|resolution|постановлени|указ)")


@dataclass(frozen=True, slots=True)
class RecallHit:
    kind: RecallKind
    ref: uuid.UUID
    title: str
    on: date
    snippet: str
    score: float
    link: str

    def as_dict(self) -> dict[str, object]:
        return {
            "kind": self.kind,
            "id": str(self.ref),
            "title": self.title,
            "on": self.on.isoformat(),
            "snippet": self.snippet,
            "score": round(self.score, 3),
            "link": self.link,
        }

    def as_note(self) -> str:
        label = {"chat": "chat", "meeting": "meeting", "task": "task", "decision": "decision"}
        return f"[{label[self.kind]} «{self.title}», {self.on.isoformat()}] {self.snippet}"


def wants_recall(text: str) -> bool:
    """The user asks about something said, decided or assigned earlier."""
    return _RECALL.search(dialect.both(text)) is not None


def window(text: str, today: date) -> tuple[date, date] | None:
    """The dates a question points to ("kecha", "last week" …), inclusive, or None."""
    lowered = normalize(text)
    if re.search(r"\b(kecha|yesterday|вчера)\b", lowered):
        return today - timedelta(days=1), today - timedelta(days=1)
    if re.search(r"\b(bugun|today|сегодня)\b", lowered):
        return today, today
    if re.search(r"(o'tgan hafta|last week|на прошлой неделе)", lowered):
        start = today - timedelta(days=today.weekday() + 7)
        return start, start + timedelta(days=6)
    if re.search(r"(shu hafta|bu hafta|this week|на этой неделе)", lowered):
        return today - timedelta(days=today.weekday()), today
    if re.search(r"(o'tgan oy|last month|в прошлом месяце)", lowered):
        first = today.replace(day=1)
        end = first - timedelta(days=1)
        return end.replace(day=1), end
    return None


def topic_stems(text: str) -> set[str]:
    """What the question is about, without the recall words themselves."""
    return {s for s in stem_tokens(text) if s not in _RECALL_STEMS}


def _snippet(text: str, query: set[str]) -> str:
    flat = " ".join(text.split())
    if len(flat) <= SNIPPET_CHARS:
        return flat
    lowered = normalize(flat)
    starts = [lowered.find(stem) for stem in query if stem and stem in lowered]
    first = min((s for s in starts if s >= 0), default=0)
    begin = max(0, first - SNIPPET_CHARS // 3)
    piece = flat[begin : begin + SNIPPET_CHARS].strip()
    return ("…" if begin else "") + piece + ("…" if begin + SNIPPET_CHARS < len(flat) else "")


def _day(value: datetime | date) -> date:
    return value.date() if isinstance(value, datetime) else value


def _inside(day: date, span: tuple[date, date] | None) -> bool:
    return span is None or span[0] <= day <= span[1]


def _score(query: set[str], text: str, span: tuple[date, date] | None) -> float | None:
    """Relevance, or a small constant when only a date range was asked ("kecha nima …")."""
    if query:
        rel = relevance(query, text)
        return rel if rel >= MIN_RELEVANCE else None
    return 0.2 if span is not None else None


async def recall(
    db: AsyncSession,
    user_id: uuid.UUID,
    text: str,
    *,
    today: date,
    exclude_conversation: uuid.UUID | None = None,
    limit: int = DEFAULT_LIMIT,
) -> list[RecallHit]:
    """The user's own earlier records that answer a recall question, best first."""
    query = topic_stems(text)
    span = window(text, today)
    if not query and span is None:
        return []
    lowered = normalize(text)
    boost: dict[RecallKind, float] = {
        "chat": 0.0,
        "meeting": 0.15 if _MEETING_WORDS.search(lowered) else 0.0,
        "task": 0.15 if _TASK_WORDS.search(lowered) else 0.0,
        "decision": 0.15 if _DECISION_WORDS.search(lowered) else 0.0,
    }
    hits: list[RecallHit] = []

    statement = (
        select(Message, Conversation.title)
        .join(Conversation, Conversation.id == Message.conversation_id)
        .where(Conversation.user_id == user_id, Message.role.in_(("user", "assistant")))
    )
    if exclude_conversation is not None:
        statement = statement.where(Conversation.id != exclude_conversation)
    messages = (
        await db.execute(statement.order_by(Message.created_at.desc()).limit(MAX_MESSAGES_SCANNED))
    ).all()
    best_per_chat: dict[uuid.UUID, RecallHit] = {}
    for message, title in messages:
        day = _day(message.created_at)
        if not _inside(day, span):
            continue
        score = _score(query, message.content, span)
        if score is None:
            continue
        if message.role == "user":
            score += 0.05  # the user's own words are the better witness of what was said
        known = best_per_chat.get(message.conversation_id)
        if known is None or score > known.score:
            best_per_chat[message.conversation_id] = RecallHit(
                "chat",
                message.conversation_id,
                title or "Suhbat",
                day,
                _snippet(message.content, query),
                score,
                f"/chat/{message.conversation_id}",
            )
    hits.extend(best_per_chat.values())

    meetings = await db.scalars(
        select(Meeting)
        .where(Meeting.user_id == user_id)
        .order_by(Meeting.held_on.desc())
        .limit(MAX_ROWS_SCANNED)
    )
    for meeting in meetings:
        if not _inside(meeting.held_on, span):
            continue
        body = f"{meeting.title}\n{meeting.notes}"
        score = _score(query, body, span)
        if score is not None:
            hits.append(
                RecallHit(
                    "meeting",
                    meeting.id,
                    meeting.title,
                    meeting.held_on,
                    _snippet(meeting.notes or meeting.title, query),
                    score + boost["meeting"],
                    "/chancery",
                )
            )

    tasks = await db.scalars(
        select(GovTask)
        .where(GovTask.user_id == user_id)
        .order_by(GovTask.created_at.desc())
        .limit(MAX_ROWS_SCANNED)
    )
    for task in tasks:
        day = _day(task.created_at)
        if not _inside(day, span):
            continue
        body = f"{task.title}\n{task.assignee_name}\n{task.notes}"
        score = _score(query, body, span)
        if score is not None:
            parts = [task.title]
            if task.assignee_name:
                parts.append(f"mas'ul: {task.assignee_name}")
            if task.due_on:
                parts.append(f"muddat: {task.due_on.isoformat()}")
            parts.append(f"holat: {task.status}")
            hits.append(
                RecallHit(
                    "task",
                    task.id,
                    task.number,
                    day,
                    _snippet(" · ".join(parts), query),
                    score + boost["task"],
                    "/chancery",
                )
            )

    decisions = await db.scalars(
        select(Decision)
        .where(Decision.user_id == user_id)
        .order_by(Decision.created_at.desc())
        .limit(MAX_ROWS_SCANNED)
    )
    for decision in decisions:
        day = decision.adopted_on or _day(decision.created_at)
        if not _inside(day, span):
            continue
        body = f"{decision.title}\n{decision.summary}"
        score = _score(query, body, span)
        if score is not None:
            hits.append(
                RecallHit(
                    "decision",
                    decision.id,
                    (decision.number or decision.doc_type or "Qaror")[:80],
                    day,
                    _snippet(decision.summary or decision.title, query),
                    score + boost["decision"],
                    "/decisions",
                )
            )

    hits.sort(key=lambda hit: (hit.score, hit.on), reverse=True)
    return hits[:limit]
