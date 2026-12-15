"""What the legal agent adds on top of the official search: each act's "passport" (status,
live check, editions), a warning when an act has lost force, the clauses that concern the
owner's district, and task drafts made from those clauses.

Everything here is read from the stored official text and LEX.UZ's own status labels.
Task drafts are drafts: they become Devonxona tasks only when the owner confirms them, one by
one, with an assignee, on the «Yangi qarorlar» page.
"""

from __future__ import annotations

import re
import uuid
from typing import Any

from sqlalchemy import select

from ezo_api.core.text import normalize
from ezo_api.db.models import Decision, LegalDocument
from ezo_api.decisions import service as watch_service
from ezo_api.knowledge.retrieval.sources import SourceRef
from ezo_api.official.local_clauses import DEFAULT_REGION, LocalClause, local_clauses, repeal_notice
from ezo_api.tools.official_tools import legal_extra, legal_header, revision_texts

MAX_PASSPORTS = 4
LOST_FORCE = ("repealed", "expired")

LOCAL_ASK = re.compile(
    r"tuman(?:imiz|ga|imizga)\b|xatirchi|bizga\s+tegishli|bizning\s+tuman|hududimiz|"
    r"hokimlik(?:ka|imiz|lar(?:ga)?)\b|mahalliy\s+hokim|joylarda|tegishli\s+band|"
    r"туман(?:имиз|га|имизга)\b|хатирчи|бизга\s+тегишли|ҳокимлик(?:ка|имиз|лар(?:га)?)\b|"
    r"тегишли\s+банд|нашего\s+района|наш\w*\s+район|касает\w*\s+район|хокимият\w*\s+район|"
    r"our\s+district|for\s+the\s+district|local\s+(?:government|hokimiyat)"
)
DRAFT_ASK = re.compile(
    r"topshiriq\w*\s+(?:loyiha|tayyorla|qil|tuz|chiqar)|loyiha\w*\s+(?:topshiriq|tayyorla)|"
    r"топшириқ\w*\s+(?:лойиҳа|тайёрла|туз)|лойиҳа\w*\s+топшириқ|"
    r"проект\w*\s+поручени|подготов\w*\s+поручени|task\s+drafts?|draft\s+(?:the\s+)?tasks?"
)


def wants_local(text: str) -> bool:
    norm = normalize(text)
    return bool(LOCAL_ASK.search(norm) or DRAFT_ASK.search(norm))


def wants_drafts(text: str) -> bool:
    return bool(DRAFT_ASK.search(normalize(text)))


async def passports(
    tools: Any, legal_ids: list[str], states: dict[str, str], numbers: dict[str, int]
) -> list[dict[str, Any]]:
    """One card per act the answer rests on: what it is, whether it is in force (as LEX.UZ
    labels it), what this turn's live check found, and how many editions Hamroh holds."""
    cards: list[dict[str, Any]] = []
    for legal_id in legal_ids[:MAX_PASSPORTS]:
        legal = await tools.session.get(LegalDocument, uuid.UUID(legal_id))
        if legal is None:
            continue
        history = await revision_texts(tools, legal)
        current = history[-1][1] if history else ""
        cards.append(
            {
                "id": legal_id,
                "n": numbers.get(legal_id, 0),
                "title": legal.title[:300],
                "number": legal.document_number,
                "type": legal.document_type,
                "adopted_on": legal.adopted_on.isoformat() if legal.adopted_on else None,
                "status": legal.status,
                "status_source": legal.status_source,
                "check": states.get(legal_id, "stored"),
                "checked_at": legal.last_checked_at.isoformat() if legal.last_checked_at else None,
                "retrieved_at": legal.last_retrieved_at.isoformat()
                if legal.last_retrieved_at
                else None,
                "editions": len(history),
                "url": legal.official_url,
                "repeal_notice": repeal_notice(current) if legal.status in LOST_FORCE else None,
            }
        )
    return cards


def lost_force_note(card: dict[str, Any]) -> str:
    label = card.get("number") or card.get("title")
    notice = card.get("repeal_notice")
    return (
        f"WARNING: {label} has LOST FORCE (LEX.UZ status: {card.get('status')}). Say this in the "
        "FIRST sentence of the answer and do not present its rules as current law; give them only "
        "as history."
        + (
            f" LEX.UZ's own notice in the act: «{notice}». If it names the act that replaced it, "
            "offer to read that act (the user can say its number)."
            if notice
            else " Suggest asking which act replaced it."
        )
    )


async def region_of(tools: Any) -> str:
    watch = await watch_service.watch_for(tools.session, tools.user_id)
    return (watch.region or "").strip()


async def local_sources(
    tools: Any, legal: LegalDocument, region: str
) -> tuple[list[SourceRef], list[LocalClause], int]:
    """The clauses of the act that concern the district, as citable official sources, and how
    many clauses the act has in all."""
    from ezo_api.official.local_clauses import clauses as all_clauses

    history = await revision_texts(tools, legal)
    text = history[-1][1] if history else ""
    found = local_clauses(text, region)
    header = legal_header(legal)
    refs = [
        SourceRef(
            kind="web_page",
            title=legal.title,
            excerpt=f"{header}\nClause: {clause.label}\n---\n{clause.text}",
            source_name="LEX.UZ (official)",
            url=legal.official_url,
            heading=clause.label,
            primary=True,
            reliability=1.0,
            extra={"legal": legal_extra(legal), "local_clause": clause.label},
        )
        for clause in found
    ]
    return refs, found, len(all_clauses(text))


def _draft_title(clause: LocalClause) -> str:
    body = re.sub(r"^\s*\d{1,4}\s*[-–.]\s*(?:modda\s*\.?)?\s*", "", " ".join(clause.text.split()))
    return body[:400]


async def save_drafts(tools: Any, legal: LegalDocument, found: list[LocalClause]) -> Decision:
    """The clauses as task drafts on the «Yangi qarorlar» page (one draft list per act). A
    draft that already became a task keeps its task; nothing is assigned or sent here."""
    # Stored as a hand-added list (the table allows lexuz|manual); the id marks its act.
    source_id = f"legal:{legal.connector}:{legal.source_doc_id}:{legal.language}"[:64]
    decision: Decision | None = await tools.session.scalar(
        select(Decision).where(
            Decision.user_id == tools.user_id,
            Decision.source == "manual",
            Decision.source_id == source_id,
        )
    )
    ref = legal.document_number or ""
    drafts = [
        {
            "title": _draft_title(clause),
            "responsible": clause.responsible,
            "due_on": None,
            "deadline_text": clause.deadline,
            "for_us": True,
            "task_id": None,
            "clause": clause.label,
        }
        for clause in found
    ]
    if decision is None:
        decision = Decision(
            user_id=tools.user_id,
            source="manual",
            source_id=source_id,
            title=legal.title[:2000],
            url=legal.official_url[:500],
            issuer=(legal.authority or "")[:600],
            doc_type=(legal.document_type or "")[:80],
            number=ref[:80],
            adopted_on=legal.adopted_on,
            score=10,
            reasons=["Huquqiy agent: tumanga tegishli bandlar"],
            status="analysed",
            assignments=drafts,
        )
        tools.session.add(decision)
    else:
        kept = [a for a in decision.assignments if a.get("task_id")]
        done = {a.get("clause") for a in kept}
        decision.assignments = kept + [d for d in drafts if d["clause"] not in done]
        decision.status = "analysed"
    decision.summary = (
        f"Hamroh {legal.document_number or legal.title[:80]} matnidan tumanga tegishli "
        f"{len(found)} ta bandni topdi va ular bo‘yicha topshiriq loyihalarini tayyorladi. "
        "Har birini ijrochi bilan tasdiqlang — shundan keyingina topshiriq yaratiladi."
    )
    await tools.session.flush()
    return decision


def clauses_note(label: str, region: str, refs: list[SourceRef], total: int) -> str:
    numbers = ", ".join(f"[{r.n}]" for r in refs)
    place = region or f"{DEFAULT_REGION} (default; the owner can set it on «Yangi qarorlar»)"
    return (
        f"Hamroh read all {total} clauses of {label} and found {len(refs)} that concern the "
        f"owner's district ({place}): sources {numbers}. List each: the clause label, what it "
        "requires, who is responsible and the deadline exactly as the text writes them "
        "(write «muddat ko‘rsatilmagan» / «mas’ul ko‘rsatilmagan» when the text names none). "
        "Cite every clause with its [n]."
    )


def no_clauses_note(label: str, region: str, total: int) -> str:
    return (
        f"Hamroh read all {total} clauses of {label} and found none that names "
        f"{region or DEFAULT_REGION} or addresses district/city hokimiyats. Say so plainly; do "
        "not invent local tasks."
    )


def drafts_note(decision: Decision, count: int) -> str:
    return (
        f"Hamroh prepared {count} task drafts from these clauses (NOT created yet). The owner "
        f"reviews them on «Yangi qarorlar» (/decisions?open={decision.id}), picks an assignee "
        "for each and confirms; only then do they become Devonxona tasks. End the answer by "
        "asking whether to show them (e.g. «Ko‘rsatishimni xohlaysizmi?»)."
    )


def renumber(legal: dict[str, Any], sources: list[SourceRef]) -> None:
    """Point the cards at the citation numbers the answer finally uses (a combined answer
    renumbers every part's sources)."""
    acts: dict[str, int] = {}
    clauses: dict[str, int] = {}
    for source in sources:
        value = (source.extra.get("legal") or {}).get("legal_document_id")
        if not value:
            continue
        acts.setdefault(str(value), source.n)
        label = source.extra.get("local_clause")
        if label:
            clauses.setdefault(str(label), source.n)
    for card in legal.get("acts") or []:
        card["n"] = acts.get(card.get("id", ""), card.get("n", 0))
    for clause in legal.get("clauses") or []:
        clause["n"] = clauses.get(clause.get("label", ""), clause.get("n", 0))
