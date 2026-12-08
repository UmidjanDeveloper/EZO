"""Memories a model finds in a user message, beyond the fixed patterns of `extraction`.

The patterns catch "mening ismim ...", "eslab qol ..."; people also say who they are and
how they work in their own words ("Men hokimiyatda bosh mutaxassisman", "Hisobotlarni
doim jadval bilan yoz"). When a message talks about the user themself, one short call on
the cheap chat route lists the lasting facts about the user it contains. The same
sensitivity filter as for patterns applies before anything is stored, and the whole step
is skipped silently when no model answers.
"""

from __future__ import annotations

import logging
import re

from ezo_api.agents.llm import complete, extract_json
from ezo_api.core.text import normalize
from ezo_api.memory.extraction import MAX_MEMORY_CHARS, MemoryCandidate
from ezo_api.providers.router import ModelRouter
from ezo_api.providers.types import ChatMessage

logger = logging.getLogger(__name__)

MAX_INPUT_CHARS = 3_000
MAX_MEMORIES = 5
CATEGORIES = {"personal", "preference", "goal", "learning", "decision", "fact"}

# The message talks about the speaker (first person) in Uzbek, English or Russian.
_ABOUT_ME = re.compile(
    r"\b(men|meni|mening|menga|mendan|menda|biz|bizning|bizda|ismim|"
    r"\w{3,}man|\w{3,}miz|i|i'm|i've|my|me|we|our|я|меня|мне|мой|моя|мои|мы|наш|"
    # The live voice passes the user's words on in the third person.
    r"foydalanuvchi\w*|the user|пользовател\w*)\b"
)

SYSTEM = """You keep the long-term memory of Optimus, a personal assistant.
From the user's message, list only lasting facts about the USER themself that will help in
later conversations: their name, job title, workplace, duties, projects, the people they work
with (role and name only), how they want answers written, their habits, character, goals and
decisions. Skip questions, requests, one-off tasks and facts about the world.
Never include passwords, keys, card or passport numbers, phone numbers, health or money details.
Write each memory as one short third-person sentence in the language of the message
(Uzbek example: "Foydalanuvchining ismi Umid.").
Reply with JSON only: {"memories": [{"content": "...", "category": "personal|preference|goal|
decision|fact", "importance": 0.5-1.0}]}. Name and job are 0.9. Return {"memories": []} when
there is nothing lasting about the user."""


_SENTENCES = re.compile(r"(?<=[.!?…])\s+|\n+")


def mentions_self(text: str) -> bool:
    """A statement (not only a question) in which the user talks about themself."""
    statements = [s for s in _SENTENCES.split(text) if s.strip() and not s.strip().endswith("?")]
    return any(_ABOUT_ME.search(normalize(s)) for s in statements)


async def extract_with_model(router: ModelRouter | None, text: str) -> list[MemoryCandidate]:
    """Model-found memories (empty when offline, not about the user, or on any failure)."""
    text = text.strip()
    if router is None or router.is_offline or len(text) < 8 or not mentions_self(text):
        return []
    try:
        completion = await complete(
            router,
            "chat",
            system=SYSTEM,
            messages=[ChatMessage("user", text[:MAX_INPUT_CHARS])],
            max_output_tokens=500,
        )
    except Exception as exc:  # memory must never break the turn
        logger.warning("Memory extraction skipped: %s", type(exc).__name__)
        return []
    data = extract_json(completion.text) or {}
    items = data.get("memories")
    if not isinstance(items, list):
        return []
    found: list[MemoryCandidate] = []
    for item in items[:MAX_MEMORIES]:
        if not isinstance(item, dict):
            continue
        content = str(item.get("content") or "").strip()[:MAX_MEMORY_CHARS]
        if len(content) < 4:
            continue
        category = str(item.get("category") or "fact")
        try:
            importance = float(item.get("importance", 0.7))
        except (TypeError, ValueError):
            importance = 0.7
        found.append(
            MemoryCandidate(
                content=content,
                category=category if category in CATEGORIES else "fact",
                importance=min(1.0, max(0.55, importance)),
                confidence=0.75,
                explicit=False,
            )
        )
    return found
