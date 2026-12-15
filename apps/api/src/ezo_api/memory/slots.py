"""Which fact a memory is about, so a newer statement can replace a stale one.

Some facts hold one value at a time: where the user lives, where they work, their
position, the language they want answers in, their favourite <thing>. When a new
statement fills the same slot with a different value, the old memory is out of date:
it is replaced and kept in the memory's history (so the change can be seen and undone)
instead of living on next to the new one and contradicting it.

Statements with no slot (preferences, goals, decisions) never replace each other unless
the user marks a correction ("aslida…", "endi…", "actually…", "теперь…"): then the most
similar memory of the same category is the one corrected.
"""

from __future__ import annotations

import re

from ezo_api.core.text import normalize

_SLOTS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "lives_in",
        re.compile(
            r"\b(yashayman|yashaydi|istiqomat qilaman|istiqomat qiladi|i live in|i'm living in|"
            r"lives in|living in|я живу|живу в|живет в|живёт в)\b"
        ),
    ),
    (
        "position",
        re.compile(
            r"\b(lavozimim|lavozimi|bo'lib ishlayman|bo'lib ishlaydi|my position|my job title|"
            r"my role is|моя должность|должность пользователя|works as|i work as|"
            r"я работаю как)\b"
        ),
    ),
    (
        "works_at",
        re.compile(
            r"\b(ishlayman|ishlaydi|i work at|i work in|works at|works in|я работаю в|"
            r"работает в)\b"
        ),
    ),
    (
        "reply_language",
        re.compile(
            r"(tilida (javob|gapir)|tilida yoz|answer in \w+|reply in \w+|respond in \w+|"
            r"speak \w+ to me|отвечай на \w+|говори на \w+|пиши на \w+)"
        ),
    ),
)
_FAVOURITE = re.compile(
    r"\b(?:sevimli|eng yoqtirgan|my favou?rite|user's favou?rite|мой любимый|моя любимая|"
    r"моё любимое|мое любимое|любимый|любимая)\s+([\w']{3,24})"
)
_CORRECTION = re.compile(
    r"\b(endi|aslida|hozir esa|o'zgardi|o'zgartirdim|ko'chdim|ko'chib o'tdim|endilikda|"
    r"now|actually|no longer|moved to|anymore|changed|теперь|на самом деле|переехал|"
    r"переехала|больше не|уже не)\b"
)


def slot_of(content: str) -> str | None:
    """The single-valued fact a statement fills, or None."""
    text = normalize(content)
    for key, pattern in _SLOTS:
        if pattern.search(text):
            return key
    match = _FAVOURITE.search(text)
    if match:
        thing = match.group(1)
        if len(thing) > 4:  # Uzbek possessive: "rangim", "rangi" → "rang"
            thing = re.sub(r"(ingiz|im|i)$", "", thing)
        return "favourite:" + thing
    return None


def is_correction(content: str) -> bool:
    """The user says an earlier fact changed or was wrong."""
    return _CORRECTION.search(normalize(content)) is not None
