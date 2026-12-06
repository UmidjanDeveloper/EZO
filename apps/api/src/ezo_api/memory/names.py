"""Explicit self-introductions; never infer a name from a question or a voice."""

from __future__ import annotations

import re

from ezo_api.core.text import normalize

_DECLARATION = re.compile(
    r"^(?:mening ismim|ismim|менинг исмим|исмим|my name is|call me|меня зовут)"
    r"\s*[:—-]?\s+([\w' -]{2,70}?)(?:[,.!;]|$)",
    re.IGNORECASE,
)
_CANONICAL = re.compile(r"^Foydalanuvchining ismi:? (.+)\.$")
_QUESTION = re.compile(r"\b(nima|kim|qanday|what|who|remember|eslaysan|eslaysiz|eslab)\b")


def declared_name(text: str) -> str | None:
    text = text.strip()
    if "?" in text:
        return None
    match = _DECLARATION.match(normalize(text))
    if match is None or _QUESTION.search(match[1]):
        return None
    name = text[match.start(1) : match.end(1)].strip()
    words = name.split()
    if not 1 <= len(words) <= 4 or any(not any(c.isalpha() for c in w) for w in words):
        return None
    return " ".join(words)


def is_name_memory(content: str) -> bool:
    return bool(_CANONICAL.match(content)) or declared_name(content) is not None
