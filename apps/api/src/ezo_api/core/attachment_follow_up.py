"""Files attached a moment ago stay in play for the next messages.

"Shuni Wordga aylantir" + a file, then "Yubordimku, mana tepada turibdi" (or "shu faylni
qisqacha aytib ber"): the follow-up has no attachment of its own, but it is about the file
the user attached just before. Without this, Optimus answers "I don't see a file".
"""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ezo_api.core.text import normalize
from ezo_api.db.models import Message

RECENT_USER_MESSAGES = 3
"""The file must have been attached to one of the user's last few messages."""

# "I already sent it": the user points at the file they attached.
_ALREADY_SENT = re.compile(
    r"\b(yubord|yuklad|biriktird|jo'natd|tashlad|qo'shd|joylad)\w*|"
    r"\b(tepada|yuqorida|tepaga|yuqoriga|tepadagi|yuqoridagi)\b|"
    r"\bko'r(may|ma)\w*|\bko'rinma\w*|"
    r"\b(i )?(already )?(sent|attached|uploaded) (it|the file|you)\b|\babove\b|"
    r"\b(отправил|загрузил|прикрепил|скинул)\w*|\bвыше\b|\bне видишь\b"
)
# The file itself: "shu faylni", "jadvalni", "Wordga", "this file".
_FILE_WORDS = re.compile(
    r"\b(fayl\w*|hujjat\w*|jadval\w*|excel\w*|word\w*|pdf\w*|rasm(ni|da|dagi|ga|lar\w*)?\b|skan\w*|"
    r"file|document|spreadsheet|attachment|файл\w*|документ\w*|таблиц\w*)"
)
# "Shuni qisqacha aytib ber": a pronoun for the file plus a task.
_PRONOUN = re.compile(r"\b(shu|shuni|shundan|ushbu|buni|bundan|o'shani|it|this|это|его)\b")
# A complaint alone ("Yubordimku, mana tepada turibdi") carries no new task of its own.
_MAX_COMPLAINT_WORDS = 8
_TASK_WORDS = re.compile(
    r"\b(aylantir|o'tkaz|tarjima|qisqa|xulosa|tahlil|tuzat|tahrir|yoz|chiqar|ajrat|"
    r"birlashtir|qil|ber|ayt|top|hisobla|solishtir|convert|translate|summar|analy|"
    r"переведи|конверт|сделай|анализ)\w*"
)


@dataclass(frozen=True, slots=True)
class Reused:
    attachments: tuple[uuid.UUID, ...]
    task_text: str | None
    """The earlier request to carry out again, when the new message is only "I sent it"."""


def _is_complaint(norm: str) -> bool:
    """ "Yubordimku mana tepada turibdi": no task of its own, only "the file is there"."""
    words = norm.split()
    if len(words) > _MAX_COMPLAINT_WORDS or not _ALREADY_SENT.search(norm):
        return False
    # "Yubordim, endi uni qisqacha aytib ber" asks for something new.
    return not any(
        _TASK_WORDS.fullmatch(word.strip(".,!?;:"))
        for word in words
        if not _ALREADY_SENT.match(word)
    )


async def reuse_recent_attachments(
    session: AsyncSession, conversation_id: uuid.UUID, text: str
) -> Reused | None:
    """The files of the user's recent message, when `text` (sent without files) is about them."""
    norm = normalize(text)
    about_file = (
        _ALREADY_SENT.search(norm)
        or _FILE_WORDS.search(norm)
        or (_PRONOUN.search(norm) and _TASK_WORDS.search(norm))
    )
    if not about_file:
        return None
    recent = (
        await session.scalars(
            select(Message)
            .where(Message.conversation_id == conversation_id, Message.role == "user")
            .order_by(Message.created_at.desc())
            .limit(RECENT_USER_MESSAGES)
        )
    ).all()
    for message in recent:
        meta = message.meta or {}
        ids = meta.get("attachments") or meta.get("reused_attachments") or []
        if not ids:
            continue
        try:
            attachments = tuple(uuid.UUID(str(i)) for i in ids)
        except ValueError:
            return None
        task = meta.get("task_text") or message.content
        return Reused(attachments, task if _is_complaint(norm) else None)
    return None
