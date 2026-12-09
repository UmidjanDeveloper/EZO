"""“Uyshun mahallasi nega ishlamayapti?” — the mahalla, its numbers and its person.

The hokim asks why one mahalla is behind. Hamroh finds the mahalla in the connected
platforms' tables (or in the words "<name> mahallasi"), takes that mahalla's numbers, and
finds the mahalla's hokim yordamchisi on the hokimiyat's Telegram staff list (by the
position, groups or name the administrator gave them). The question goes out only as a
dispatch DRAFT: nothing is sent until the hokim says “ha” or presses “Yuborish”, and the
written answer comes back to the hokim's report chat.

The platforms themselves are never changed: everything here reads Hamroh's own copy of
their published numbers and Hamroh's own contact list.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from ezo_api.core.text import normalize
from ezo_api.db.models import DistrictProject
from ezo_api.district.platform import fmt

WHY = re.compile(
    r"\b(nega|nimaga|nima\s+uchun|nima\s+sababdan|sabab\w*|ishlamay\w*|ketmay\w*|"
    r"qilinmay\w*|harakat\w*\s+yo'q|sust\w*|orqada\w*|почему|отста\w*|why)\b"
)
_MAHALLA_WORD = re.compile(r"\b([a-z'ʻ’-]{3,})\s+(mahalla\w*|mfy\w*|маҳалла\w*|махалл\w*)\b")
_HEADER = re.compile(r"mahalla|mfy|маҳалла|махалл")
ROLE = re.compile(r"yordamchi|помощник")
MAX_FACT_TABLES = 4
MAX_FACT_COLUMNS = 5


def _tokens(text: str) -> list[str]:
    return [t for t in re.split(r"[^\w']+", normalize(text).replace("-", " ")) if len(t) >= 3]


def _same(word: str, other: str) -> bool:
    """ "uyshun" is "uyshunda", "uyshundagi"; short words must be equal."""
    return word == other or (len(word) >= 4 and other.startswith(word))


def _named(name: str, said: list[str]) -> bool:
    wanted = _tokens(name)
    return bool(wanted) and all(any(_same(w, s) for s in said) for w in wanted)


def known_mahallas(snapshot: dict[str, Any] | None) -> list[str]:
    """The mahalla names a platform's tables list (first column of a "Mahalla" table)."""
    names: dict[str, str] = {}
    for table in (snapshot or {}).get("tables") or []:
        columns = table.get("columns") or []
        if not columns or not _HEADER.search(normalize(str(columns[0]))):
            continue
        for row in table.get("rows") or []:
            if row and isinstance(row[0], str) and row[0].strip():
                names.setdefault(normalize(row[0]), row[0].strip())
    return list(names.values())


@dataclass(slots=True)
class Asked:
    mahalla: str
    project: DistrictProject | None = None
    facts: list[str] = field(default_factory=list)


def asked_about(text: str, rows: list[DistrictProject]) -> Asked | None:
    """The mahalla a "why" question is about, with the project whose tables list it."""
    norm = normalize(text)
    if not WHY.search(norm):
        return None
    said = _tokens(text)
    best: tuple[int, str, DistrictProject] | None = None
    for row in rows:
        if row.status != "active":
            continue
        for name in known_mahallas(row.snapshot):
            if _named(name, said) and (best is None or len(name) > best[0]):
                best = (len(name), name, row)
    if best is not None:
        _, name, row = best
        return Asked(name, row, facts(row.snapshot, name))
    match = _MAHALLA_WORD.search(norm)
    if match and match.group(1) not in ("shu", "bu", "u", "qaysi", "har", "barcha", "boshqa"):
        return Asked(match.group(1).replace("'", "ʻ").capitalize())
    return None


def facts(snapshot: dict[str, Any] | None, mahalla: str) -> list[str]:
    """That mahalla's row in each table: "Table — column: value; ..."."""
    lines: list[str] = []
    wanted = _tokens(mahalla)
    for table in (snapshot or {}).get("tables") or []:
        columns = table.get("columns") or []
        for row in table.get("rows") or []:
            if not row or not isinstance(row[0], str) or _tokens(row[0]) != wanted:
                continue
            cells = []
            for name, value in list(zip(columns[1:], row[1:], strict=False))[:MAX_FACT_COLUMNS]:
                shown = fmt(value) if isinstance(value, int | float) else str(value)
                cells.append(f"{name}: {shown}")
            if cells:
                lines.append(f"{table.get('name') or 'Jadval'} — " + "; ".join(cells))
            break
        if len(lines) >= MAX_FACT_TABLES:
            break
    return lines


def people_of(contacts: list[Any], mahalla: str) -> list[Any]:
    """Contacts whose position, groups or name carry the mahalla; its hokim yordamchisi
    (by position or group) first. `contacts` are dispatch `Contact`s."""
    wanted = _tokens(mahalla)
    found = []
    for contact in contacts:
        person = contact.person
        words = _tokens(" ".join([*contact.names, person.position or "", *(person.groups or [])]))
        if wanted and all(any(_same(w, h) for h in words) for w in wanted):
            role = ROLE.search(normalize(" ".join([person.position or "", *(person.groups or [])])))
            found.append((0 if role else 1, contact))
    found.sort(key=lambda pair: pair[0])
    best = [c for rank, c in found if rank == found[0][0]] if found else []
    return best


def question_text(asked: Asked) -> str:
    project = f"«{asked.project.name}» bo'yicha " if asked.project else ""
    if asked.facts:
        numbers = "\n".join(f"• {line}" for line in asked.facts)
        head = f"{project}{asked.mahalla} mahallasida ko'rsatkichlar orqada qolmoqda:\n{numbers}"
    else:
        head = f"{project}{asked.mahalla} mahallasida ish sust ketayotgani aytildi."
    return (
        f"{head}\n\nNima sababdan shunday bo'layotganini, qanday yordam kerakligini va "
        "qachongacha tuzatilishini qisqacha yozib yuboring."
    )
