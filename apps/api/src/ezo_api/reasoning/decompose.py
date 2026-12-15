"""Split one request into independent parts, each for the specialist that knows it.

Deterministic and model-free: the same words always give the same plan, so a plan can be
tested and explained. Only read-only specialists take part; anything that creates files,
sends messages or changes data stays with the single agent of the whole request.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from ezo_api.core.intent import MIN_SCORE, Intent, classify_intent
from ezo_api.core.text import normalize

# Specialists that only read: safe to run side by side for one answer.
READ_ONLY: tuple[Intent, ...] = (
    Intent.RESEARCH,
    Intent.LEGAL_RESEARCH,
    Intent.DECISIONS,
    Intent.CHANCERY,
    Intent.DISTRICT,
)
MAX_PARTS = 4
MIN_WORDS = 3

# Sentence ends and the joins people use between separate requests.
_SPLIT = re.compile(
    r"(?:[?;!]|\.(?=\s|$))\s*"
    r"|\s*,?\s+(?:va\s+(?:yana|shuningdek)|hamda|shuningdek|keyin|so'ng|undan\s+keyin|"
    r"ва\s+яна|ҳамда|шунингдек|кейин|"
    r"and\s+(?:also|then)|also|then|"
    r"а\s+также|кроме\s+того|затем|потом)\s+",
    re.IGNORECASE,
)
# A plain "va" joins two requests when a request verb ends the clause before it
# ("4-moddani tushuntir va ...") or starts the clause after it ("... va solishtirib ber").
_VERB = (
    r"(?:ber|ko'rsat|tushuntir|top|solishtir|aniqla|tekshir|ayt|izohla|"
    r"бер|кўрсат|тушунтир|топ|солиштир|аниқла|текшир|айт|изоҳла|"
    r"show|explain|find|compare|check|tell|list|"
    r"покажи|объясни|найди|сравни|проверь|скажи)"
)
_AND = re.compile(r"\s+(?:va|ва|and|и)\s+", re.IGNORECASE)
_ENDS_WITH_VERB = re.compile(rf"\w*{_VERB}(?:ing|инг|ib|иб)?$", re.IGNORECASE)
_STARTS_WITH_VERB = re.compile(rf"^(?:\S+\s+){{0,4}}?\S*{_VERB}\b", re.IGNORECASE)
_LEAD = re.compile(
    r"^(?:shuningdek|yana|hamda|keyin|also|then|а также|кроме того|затем|шунингдек|кейин)[,\s]+",
    re.IGNORECASE,
)
_WORD = re.compile(r"\w+", re.UNICODE)


@dataclass(frozen=True, slots=True)
class Part:
    question: str
    intent: Intent


def _split_and(chunk: str) -> list[str]:
    out: list[str] = []
    start = 0
    for match in _AND.finditer(chunk):
        left = chunk[start : match.start()].strip()
        right = chunk[match.end() :]
        if _ENDS_WITH_VERB.search(left) or _STARTS_WITH_VERB.search(right):
            out.append(left)
            start = match.end()
    out.append(chunk[start:])
    return out


def _pieces(text: str) -> list[str]:
    pieces: list[str] = []
    for chunk in _SPLIT.split(text):
        if chunk and chunk.strip():
            for piece in _split_and(chunk):
                piece = _LEAD.sub("", piece.strip(" ,.")).strip(" ,.")
                if piece:
                    pieces.append(piece)
    return pieces


def _intent_of(piece: str, district: frozenset[int], index: int) -> Intent:
    if index in district:
        return Intent.DISTRICT
    result = classify_intent(piece)
    best = result.scores.get(result.intent.value, 0.0)
    if result.intent in READ_ONLY and best >= MIN_SCORE:
        return result.intent
    return Intent.GENERAL


def split(text: str, district_pieces: frozenset[int] = frozenset()) -> list[Part]:
    """The request's parts, or [] when it is one specialist's job.

    `district_pieces` holds the indexes (in `pieces(text)`) that name one of the account's
    district projects, which only the caller can know (it needs the database)."""
    pieces = _pieces(text)
    if len(pieces) < 2:
        return []
    parts: list[Part] = []
    carried = ""
    for index, piece in enumerate(pieces):
        intent = _intent_of(piece, district_pieces, index)
        if intent == Intent.GENERAL or len(_WORD.findall(piece)) < MIN_WORDS:
            # A general or short clause ("iltimos", "aholisi") belongs to a neighbour part.
            if parts:
                last = parts[-1]
                parts[-1] = Part(f"{last.question}, {piece}", last.intent)
            else:
                carried = f"{carried} {piece}".strip()
            continue
        if carried:
            piece, carried = f"{carried}, {piece}", ""
        if parts and parts[-1].intent == intent:
            last = parts[-1]
            parts[-1] = Part(f"{last.question}; {piece}", intent)
            continue
        parts.append(Part(piece, intent))
    if len({p.intent for p in parts}) < 2:
        return []
    return parts[:MAX_PARTS]


def pieces(text: str) -> list[str]:
    """The raw clauses `split` looks at (the caller checks them for project names)."""
    return _pieces(text)


def is_candidate(text: str) -> bool:
    """Cheap pre-check before any database lookup: two or more clauses, enough words."""
    return len(_WORD.findall(normalize(text))) >= 2 * MIN_WORDS and len(_pieces(text)) >= 2
