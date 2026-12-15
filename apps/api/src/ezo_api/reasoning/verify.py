"""Checks around the answer, without a model: figures that disagree between independent
sources (before the answer is written) and figures in the reply that no source contains
(after it is written).

A figure is only "supported" when the same value appears in what Hamroh actually read:
a page, an official text slice, or the data an office agent loaded from the database.
"""

from __future__ import annotations

import contextlib
import re
from dataclasses import dataclass, field
from typing import Any

from ezo_api.agents.base import Gathered
from ezo_api.agents.evidence import site_of
from ezo_api.knowledge.retrieval.sources import SourceRef

# 12,5 | 12.5 | 1 234 | 1 234,5 | 1,234,567 | 45% | 3 500 000
_NUMBER = re.compile(
    r"(?<![\w.,])(\d{1,3}(?:[   ](?=\d{3}\b)\d{3})+(?:[.,]\d+)?|\d+(?:[.,]\d+)*)"
    r"(\s?%|\s?(?:foiz|фоиз|процент|percent))?",
    re.IGNORECASE,
)
_CITATION = re.compile(r"\[\d+(?:\s*[,–-]\s*\d+)*\]")
_CODE = re.compile(r"```.*?```", re.DOTALL)
_URL = re.compile(r"https?://\S+")
_SENTENCE = re.compile(r"(?<=[.!?\n])\s+")
_LIST_MARK = re.compile(r"^\s*\d+[.)]\s", re.MULTILINE)
# "4-modda", "PQ-60", "2-band": references, checked by the legal agent's own citations.
_REFERENCE = re.compile(r"[-–]\s*(?:modda|band|qism|son|модда|банд|қисм|сон|статья|пункт)", re.I)
MAX_LISTED = 6


@dataclass(frozen=True, slots=True)
class Figure:
    text: str
    values: tuple[float, ...]
    percent: bool


def _values(raw: str) -> tuple[float, ...]:
    """Every value a written number can mean ("1,234" is 1234 or 1.234)."""
    compact = re.sub(r"[   ]", "", raw)
    found: set[float] = set()
    if compact.count(",") + compact.count(".") <= 1:
        with contextlib.suppress(ValueError):
            found.add(float(compact.replace(",", ".")))
    for separator in (",", "."):
        if re.fullmatch(rf"\d{{1,3}}(?:\{separator}\d{{3}})+", compact):
            found.add(float(compact.replace(separator, "")))
    if not found:
        with contextlib.suppress(ValueError):
            found.add(float(compact.replace(",", "")))
    return tuple(sorted(found))


def figures(text: str) -> list[Figure]:
    cleaned = _URL.sub(" ", _CITATION.sub(" ", _CODE.sub(" ", text)))
    cleaned = _LIST_MARK.sub(" ", cleaned)
    out: list[Figure] = []
    for match in _NUMBER.finditer(cleaned):
        tail = cleaned[match.end() : match.end() + 8]
        if _REFERENCE.match(tail):
            continue
        values = _values(match.group(1))
        if values:
            out.append(Figure(match.group(0).strip(), values, bool(match.group(2))))
    return out


def worth_checking(figure: Figure) -> bool:
    """Percentages, decimals and amounts; not years, small counts or list numbers."""
    value = figure.values[0]
    if figure.percent:
        return True
    small_or_year = value < 100 or 1900 <= value <= 2100
    return not (len(figure.values) == 1 and value.is_integer() and small_or_year)


def _matches(wanted: float, pool: set[float]) -> bool:
    for have in pool:
        if have == wanted:
            return True
        # The reply may round the source ("12.46" → "12.5"; 3 499 870 → "3.5 mln" is not
        # matched on purpose: a rewritten unit is not the same written figure).
        if have and abs(have - wanted) / abs(have) <= 0.005:
            return True
    return False


def evidence_text(gathered: Gathered) -> str:
    parts = [s.excerpt for s in gathered.sources if s.excerpt]
    parts += [s.excerpt for s in gathered.official_parts if s.excerpt]
    parts += gathered.verbatim
    parts += gathered.notes
    return "\n".join(parts)


@dataclass(slots=True)
class FactCheck:
    checked: int = 0
    supported: int = 0
    unsupported: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "checked": self.checked,
            "supported": self.supported,
            "unsupported": self.unsupported[:MAX_LISTED],
        }


def check_reply(reply: str, gathered: Gathered) -> FactCheck | None:
    """The reply's figures against the evidence; None when there was nothing to check
    against (a chat without sources) or the reply has no figure worth checking."""
    evidence = evidence_text(gathered)
    if not evidence.strip():
        return None
    pools: dict[bool, set[float]] = {True: set(), False: set()}
    for source in figures(evidence):
        pools[source.percent].update(source.values)
    result = FactCheck()
    seen: set[str] = set()
    for figure in figures(reply):
        if not worth_checking(figure) or figure.text in seen:
            continue
        seen.add(figure.text)
        result.checked += 1
        if any(_matches(value, pools[figure.percent]) for value in figure.values):
            result.supported += 1
        else:
            result.unsupported.append(figure.text)
    return result if result.checked else None


@dataclass(frozen=True, slots=True)
class Conflict:
    question: str
    readings: tuple[tuple[int, str, str], ...]
    """(source number, site, the figure as written)."""

    def note(self) -> str:
        listed = "; ".join(f"[{n}] {site}: {text}" for n, site, text in self.readings)
        return (
            f"CONFLICTING FIGURES for «{self.question}»: {listed}. Tell the user the sources "
            "disagree, give each figure with its source and date, and say which source is more "
            "reliable (official/primary first) and why. Never average them."
        )

    def as_dict(self) -> dict[str, Any]:
        return {
            "question": self.question,
            "readings": [{"n": n, "site": site, "figure": text} for n, site, text in self.readings],
        }


def _lead_figure(passage: str, percent: bool) -> Figure | None:
    for figure in figures(passage):
        if figure.percent == percent and worth_checking(figure):
            return figure
    return None


def conflicts(sources: list[SourceRef], questions: list[str]) -> list[Conflict]:
    """Independent read pages whose passages for the same part give different figures.

    Uses the passages the research agent already matched to each part of the question
    (`extra["supports"]`, `extra["support_passage"]`); copies of one text are one source."""
    found: list[Conflict] = []
    for index, question in enumerate(questions):
        group = [
            s
            for s in sources
            if index in s.extra.get("supports", [])
            and s.extra.get("support_passage")
            and "duplicate_of" not in s.extra
            and s.n > 0
        ]
        if len({site_of(s.url) for s in group}) < 2:
            continue
        percent = any("%" in str(s.extra["support_passage"]) for s in group)
        readings: dict[str, tuple[int, str, Figure]] = {}
        for source in group:
            figure = _lead_figure(str(source.extra["support_passage"]), percent)
            site = site_of(source.url)
            if figure is not None and site not in readings:
                readings[site] = (source.n, site, figure)
        if len(readings) < 2:
            continue
        values = [r[2].values[0] for r in readings.values()]
        low, high = min(values), max(values)
        if low > 0 and high / low > 1.02:
            found.append(
                Conflict(
                    question,
                    tuple((n, site, figure.text) for n, site, figure in readings.values()),
                )
            )
    return found


_SENTENCE = re.compile(r"(?<=[.!?…])\s+|\n+")
_LEADING_CITE = re.compile(r"^((?:\[\d{1,3}\]\s*)+)")
_CITE = re.compile(r"\[\d{1,3}\]")
_LEGAL_CLAIM = re.compile(
    r"modda|band|qonun|kodeks|qaror|farmon|nizom|majbur|huquq|taqiqlan|belgilan|jarima|muddat|"
    r"модда|банд|қонун|кодекс|қарор|фармон|мажбур|ҳуқуқ|статья|пункт|закон|постановлен|указ|"
    r"обязан|запрещ|штраф|срок|article|clause|law|decree|resolution|must|shall|prohibit|fine",
    re.I,
)
_NOT_CLAIM = re.compile(
    r"maslahat emas|huquqiy maslahat|lex\.uz.{0,40}(tekshir|qarang)|legal advice|"
    r"юридическ\w+ консультац|не является|tekshirib ko.ring|ko.rsatishimni xohlaysizmi",
    re.I,
)


@dataclass(slots=True)
class LegalCoverage:
    claims: int
    cited: int
    uncited: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {"claims": self.claims, "cited": self.cited, "uncited": self.uncited[:3]}


def legal_coverage(reply: str) -> LegalCoverage | None:
    """How many of the reply's legal statements carry a citation [n]. A statement is a
    sentence or list item that speaks about a rule (article, clause, law, duty, fine,
    deadline …); questions and the closing disclaimer do not count. None when there is none."""
    pieces = [p.strip() for p in _SENTENCE.split(_CODE.sub(" ", reply)) if p and p.strip()]
    sentences: list[str] = []
    for piece in pieces:
        lead = _LEADING_CITE.match(piece)
        if lead and sentences:  # "… qiladi. [2]" — the number belongs to the sentence before
            sentences[-1] += " " + lead.group(1).strip()
            piece = piece[lead.end() :].strip()
        if piece:
            sentences.append(piece)
    claims = [
        s
        for s in sentences
        if len(s) >= 25
        and not s.rstrip().endswith("?")
        and _LEGAL_CLAIM.search(s)
        and not _NOT_CLAIM.search(s)
        and not s.lstrip().startswith("#")
    ]
    if not claims:
        return None
    uncited = [s for s in claims if not _CITE.search(s)]
    return LegalCoverage(
        claims=len(claims),
        cited=len(claims) - len(uncited),
        uncited=[(s[:117] + "…") if len(s) > 120 else s for s in uncited],
    )
