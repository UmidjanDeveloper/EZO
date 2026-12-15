"""LegalResearchAgent: answers about Uzbekistan's legislation from official texts only.

Workflow (each step is a logged tool call):

    official_search (synchronized official texts, both Uzbek scripts; outdated acts
    only for history questions)
    → verify_official_document for the top act(s) when its source is enabled
      verified → status as recorded; changed → new revision, search again;
      failed   → the last verified time is disclosed, "in force" is never claimed
    → optional revision comparison ("eski va yangi tahrirni solishtir")
    → answer with numbered citations (EzoCore verifies the citation numbers)

Without synchronized official documents Hamroh says so and gives general orientation only.
Laws are never "remembered" from model weights as facts.
"""

from __future__ import annotations

import re
import uuid
from typing import Any

from sqlalchemy import select

from ezo_api.agents import legal_insight as insight
from ezo_api.agents.base import (
    Agent,
    AgentPlan,
    AgentTurn,
    GatherContext,
    Gathered,
    call_tool,
    run_tool,
)
from ezo_api.agents.catalog import AGENTS
from ezo_api.core.intent import Intent
from ezo_api.core.text import normalize
from ezo_api.db.models import LegalDocument
from ezo_api.documents.compare import compare_texts
from ezo_api.knowledge.retrieval.sources import SourceRef, number_sources
from ezo_api.official.base import OfficialSourceError
from ezo_api.official.collections import COLLECTIONS
from ezo_api.official.lookup import (
    act_number,
    act_year,
    article_number,
    article_text,
    clause_number,
    clause_text,
    constitution_scope,
    find_act,
    find_by_number,
    lexuz_document_link,
    listed_year,
    named_act,
    whole_text,
)
from ezo_api.official.sync import official_knowledge_ids
from ezo_api.tools.official_tools import revision_texts
from ezo_api.translation.translit import to_cyrillic

MAX_LIVE_CHECKS = 2
_COLLECTION = re.compile(
    r"(asosiy|kerakli|barcha|hamma|zarur|основн|необходим|core|essential)\w*\s+"
    r"(qonun|hujjat|akt|норматив|закон|документ|act|law)\w*.{0,60}?"
    r"(o'rgan|yukla|o'qib chiq|sinxron|изучи|загрузи|learn|load)|"
    r"hokimiyat\w*\s+(uchun\s+)?(to'plam|qonun|hujjat)\w*.{0,40}?(o'rgan|yukla)|"
    r"lex\.?uz\w*.{0,40}?(o'rgan|yukla|o'qib chiq|изучи|learn)"
)


def wants_collection(text: str) -> bool:
    """ "Hokimiyat uchun asosiy qonunlarni o'rgan", "lex.uz'ni o'rganib chiq" — the ready-made
    set of core acts (not one named act: "Mehnat kodeksini o'rgan" reads that code)."""
    return (
        bool(_COLLECTION.search(normalize(text)))
        and named_act(text) is None
        and lexuz_document_link(text) is None
    )


_HISTORY = re.compile(
    r"\b(eski|oldingi|avvalgi|tahrir|redaksiya|tarix|o'zgargan|solishtir|previous|old version|"
    r"revision|history|compare|прежн|предыдущ|редакци|истори|сравн|изменил|эски|олдинги|таҳрир|солиштир)"
)
_COMPARE = re.compile(
    r"\b(solishtir|farq|o'zgargan|compare|differen|сравн|отлич|изменил|солиштир|фарқ)"
)

LEGAL_INSTRUCTIONS = (
    "Role: legal research assistant for Uzbekistan. Answer ONLY from the numbered official "
    "sources below.\n"
    "- For every act you rely on give: official title, number, adoption date, status, the "
    "article/section, the date Hamroh last retrieved it, and the official URL — exactly as the "
    "source header states; cite with [n].\n"
    "- Status: repeat the status line exactly. If it is 'not confirmed', say the status could "
    "not be confirmed and NEVER say the act is currently in force.\n"
    "- Never invent document numbers, dates, articles, quotes or acts. If the sources do not "
    "answer the question, say exactly what is missing.\n"
    "- Quote article text only from the sources, word for word with every comma and period "
    "as written; mark paraphrases as such.\n"
    "- End with one line: informational help, not legal advice; check https://lex.uz for the "
    "authoritative text."
)
NO_SOURCES_NOTE = (
    "No synchronized official legal documents are available in this Hamroh installation, so no "
    "official text was consulted. Say this plainly. Give only general orientation; do NOT state "
    "document numbers, dates, article contents or whether an act is in force unless you are "
    "certain, and tell the user to verify on https://lex.uz. The owner can enable LEX.UZ "
    "(EZO_OFFICIAL_SOURCES=lexuz in .env, after reviewing its terms); then Hamroh reads the core "
    "acts (“hokimiyat uchun asosiy qonunlarni o‘rgan”) and any act a question names."
)
NO_ACT_NAMED_NOTE = (
    "LEX.UZ is connected: Hamroh reads acts from it live. This question named no act Hamroh "
    "could find (no LEX.UZ link, official number or exact title), and no act has been read into "
    "this installation yet, so no official text was consulted. Say this plainly and do NOT say "
    "LEX.UZ is unavailable or not connected. Do not state document numbers, dates or article "
    "contents from memory. Ask which act is meant (its LEX.UZ link or exact title); for the "
    "newest acts offer «yangi qarorlarni tekshir», and for the hokimiyat's core laws offer "
    "«hokimiyat uchun asosiy qonunlarni o‘rgan»."
)
UNKNOWN_NUMBER_NOTE = (
    "The user named the official number {number}. Hamroh could not find an act with this number "
    "(neither among the acts it has read nor in LEX.UZ's search by number). Say so plainly, do "
    "not guess which act it is, and ask for the act's year, its LEX.UZ link or its exact title."
)
VERBATIM_NOTE = (
    "The exact official text of {part} (from LEX.UZ, unchanged, every period and comma as "
    "published) is appended automatically below your answer. Do NOT re-type it in full and do "
    "not present a paraphrase as a quote: write a short answer (the act's title, number, date, "
    "status and what this part says, with [n] citations) and say that the exact official text "
    "follows below."
)
_WHOLE = re.compile(
    r"\b(to'liq|to'la|butun|aynan|so'zma-so'z|asl matn|matnini|nuqta|vergul|полн\w+|текст\w*"
    r"|дословно|слово в слово|full text|verbatim|word for word|exact text|тўлиқ|матни)"
)
_LABELS = {
    "uz": ("Asl matn", "LEX.UZ, o‘zgartirishsiz", "Manba", "modda", "band", "to‘liq matn"),
    "ru": (
        "Официальный текст",
        "LEX.UZ, без изменений",
        "Источник",
        "статья",
        "пункт",
        "полный текст",
    ),
    "en": ("Official text", "LEX.UZ, unchanged", "Source", "article", "clause", "full text"),
}
NO_MATCH_NOTE = (
    "The synchronized official documents contain nothing relevant to this question. Say so; do "
    "not answer from memory as if it were official. Suggest synchronizing the relevant act."
)


class LegalResearchAgent(Agent):
    spec = AGENTS[Intent.LEGAL_RESEARCH]

    def plan(self, turn: AgentTurn) -> AgentPlan:
        return AgentPlan(
            route=self.spec.route,
            context_mode=self.spec.context_mode,
            instructions=LEGAL_INSTRUCTIONS,
            steps=(
                "official_search",
                "live_verification",
                "compare_revisions",
                "compose_prompt",
                "generate",
            ),
        )

    async def gather(self, ctx: GatherContext) -> Gathered:
        gathered = Gathered()
        tools = ctx.tools
        text = ctx.turn.text
        norm = normalize(text)
        link = lexuz_document_link(text) or constitution_scope(text)
        fresh: set[str] = set()
        number_reported = False
        if "lexuz" in tools.services.settings.official_sources:
            if wants_collection(text):
                await self._start_collection(ctx, gathered)
                return gathered
            if link:
                if not await official_knowledge_ids(
                    tools.session,
                    tools.user_id,
                    include_outdated=True,
                    lexuz_id=link[0],
                    language=link[1],
                ):
                    await self._sync_act(ctx, gathered, link[0], link[1], fresh=fresh)
            elif act_number(text) and await self._fetch_numbered_act(ctx, gathered, fresh):
                number_reported = True
            else:
                await self._fetch_named_act(ctx, gathered, fresh)
        elif link:
            gathered.notes.append("LEX.UZ live import is disabled on this server.")
        if not await official_knowledge_ids(tools.session, tools.user_id, include_outdated=True):
            number = act_number(text)
            lexuz = "lexuz" in tools.services.settings.official_sources
            if number and lexuz:
                if not number_reported:
                    gathered.notes.append(UNKNOWN_NUMBER_NOTE.format(number=number))
            elif lexuz:
                gathered.notes.append(NO_ACT_NAMED_NOTE)
            else:
                gathered.notes.append(NO_SOURCES_NOTE)
            return gathered
        # The one act the question means (its link, official number or name), so the search
        # and the named article come from that act and not from whichever act ranks first.
        scope = link or await _stored_act(tools, text)
        number = act_number(text)
        if scope is None and number and named_act(text) is None and not number_reported:
            gathered.notes.append(UNKNOWN_NUMBER_NOTE.format(number=number))
        include_outdated = bool(_HISTORY.search(norm))
        args: dict[str, Any] = {
            "query": text[:500],
            "limit": 5,
            "include_outdated": include_outdated or bool(scope),
        }
        if scope:
            args.update(lexuz_id=scope[0], language=scope[1])
            article = article_number(text)
            if article:
                args["article"] = article
        sources = await run_tool(gathered, tools, "official_search", args)
        if not sources:
            await self._verbatim(ctx, gathered, scope)
            if not gathered.verbatim:
                gathered.notes.append(NO_MATCH_NOTE)
            return gathered

        changed = False
        checked: list[str] = []
        states: dict[str, str] = {}
        for legal_id in _distinct_legal_ids(sources)[:MAX_LIVE_CHECKS]:
            legal = await tools.session.get(LegalDocument, uuid.UUID(legal_id))
            if legal is not None and legal.source_doc_id in fresh:
                states[legal_id] = "fresh"
                # Read from LEX.UZ seconds ago in this turn: a second fetch adds nothing.
                checked.append(
                    f"{legal.document_number or legal.title[:80]}: read live from LEX.UZ for "
                    f"this question at {legal.last_retrieved_at}; repeat its status line "
                    "exactly as the source header states it."
                )
                continue
            result = await call_tool(
                gathered, tools, "verify_official_document", {"legal_document_id": legal_id}
            )
            data = result.data or {}
            legal = await tools.session.get(LegalDocument, uuid.UUID(legal_id))
            label = (legal.document_number or legal.title[:80]) if legal else legal_id
            state = data.get("state")
            states[legal_id] = str(state or "failed")
            last = data.get("last_verified_at") or "unknown"
            not_current = "do not claim the act is currently in force."
            if state == "verified":
                checked.append(
                    f"{label}: the official text was re-checked live at "
                    f"{data.get('checked_at')} and is unchanged."
                )
            elif state == "changed":
                changed = True
                checked.append(
                    f"{label}: the official text changed; Hamroh saved the new revision and "
                    "uses it."
                )
            elif state == "disabled":
                checked.append(
                    f"{label}: live verification is not possible right now "
                    f"({data.get('message')}). Last verified retrieval: {last}. Say this and "
                    + not_current
                )
            else:
                checked.append(
                    f"{label}: live verification FAILED ({result.error}). Last verified "
                    f"retrieval: {last}. Tell the user this date and " + not_current
                )
        if changed:
            sources = await run_tool(gathered, tools, "official_search", args)
        if checked:
            gathered.notes.append("Currentness checks:\n- " + "\n- ".join(checked))

        changes: dict[str, Any] = {}
        if _COMPARE.search(norm):
            note = await self._comparison(ctx, sources, changes)
            if note:
                gathered.notes.append(note)
        gathered.sources = number_sources(sources)
        if insight.wants_local(text):
            await self._local_clauses(ctx, gathered, scope)
        ids = _distinct_legal_ids(gathered.sources)
        numbers: dict[str, int] = {}
        for source in gathered.sources:
            value = (source.extra.get("legal") or {}).get("legal_document_id")
            if value:
                numbers.setdefault(str(value), source.n)
        acts = await insight.passports(tools, ids, states, numbers)
        for card in acts:
            if card["id"] in changes:
                card["comparison"] = changes[card["id"]]
        gathered.legal["acts"] = acts
        if not include_outdated:
            for card in acts:
                if card["status"] in insight.LOST_FORCE:
                    gathered.notes.append(insight.lost_force_note(card))
        await self._verbatim(ctx, gathered, scope)
        return gathered

    async def _local_clauses(
        self, ctx: GatherContext, gathered: Gathered, scope: tuple[str, str] | None
    ) -> None:
        """ "Bu qarorning tumanimizga tegishli bandlari", "…bo'yicha topshiriq loyihalarini
        tayyorla": the act's clauses that concern the district, cited, and on request saved as
        task drafts for the owner to confirm."""
        tools = ctx.tools
        legal: LegalDocument | None = None
        if scope is not None:
            legal = await tools.session.scalar(
                select(LegalDocument).where(
                    LegalDocument.user_id == tools.user_id,
                    LegalDocument.source_doc_id == scope[0],
                    LegalDocument.language == scope[1],
                    LegalDocument.duplicate_of_id.is_(None),
                )
            )
        if legal is None:
            ids = _distinct_legal_ids(gathered.sources)
            legal = await tools.session.get(LegalDocument, uuid.UUID(ids[0])) if ids else None
        if legal is None:
            return
        region = await insight.region_of(tools)
        refs, found, total = await insight.local_sources(tools, legal, region)
        label = legal.document_number or legal.title[:120]
        gathered.tool_calls.append(
            {
                "tool": "local_clauses",
                "ok": True,
                "summary": f"{label}: {len(found)}/{total}",
                "error": None,
            }
        )
        gathered.legal["clauses"] = [c.as_dict() for c in found]
        gathered.legal["clauses_total"] = total
        if not refs:
            gathered.notes.append(insight.no_clauses_note(label, region, total))
            return
        gathered.sources = number_sources(gathered.sources + refs)
        for clause, ref in zip(gathered.legal["clauses"], refs, strict=True):
            clause["n"] = ref.n
        gathered.notes.append(insight.clauses_note(label, region, refs, total))
        if insight.wants_drafts(ctx.turn.text):
            decision = await insight.save_drafts(tools, legal, found)
            gathered.legal["drafts"] = {"decision_id": str(decision.id), "count": len(found)}
            gathered.notes.append(insight.drafts_note(decision, len(found)))

    async def _start_collection(self, ctx: GatherContext, gathered: Gathered) -> None:
        """ "Hokimiyat uchun asosiy qonunlarni o'rgan": read the ready-made set in the
        background (about 15 s per act at LEX.UZ's polite pace)."""
        tools = ctx.tools
        services = tools.services
        collection = COLLECTIONS["hokimiyat"]
        try:
            run_id = await services.official.start_detached(
                services.db.sessionmaker,
                tools.user_id,
                collection.connector,
                [i.source_doc_id for i in collection.items],
                collection.language,
            )
        except OfficialSourceError as exc:
            gathered.tool_calls.append(
                {"tool": "official_collection", "ok": False, "summary": "", "error": exc.message}
            )
            gathered.notes.append(f"Starting the LEX.UZ reading failed: {exc.message}. Say so.")
            return
        gathered.tool_calls.append(
            {
                "tool": "official_collection",
                "ok": True,
                "summary": f"{collection.key}: {len(collection.items)} acts, run {run_id}",
                "error": None,
            }
        )
        minutes = max(1, round(len(collection.items) * 15 / 60))
        titles = "; ".join(i.title for i in collection.items)
        gathered.notes.append(
            f"Hamroh STARTED reading {len(collection.items)} core acts from LEX.UZ in the "
            "background "
            f"(about {minutes} minutes at LEX.UZ's polite pace; nothing is finished yet): "
            f"{titles}. Tell the user the list in their language, that Hamroh reads each act's "
            "full official text and its status from LEX.UZ, and that they can ask questions "
            "about these acts once it is done. Any other act is fetched when a question names "
            "it (e.g. “Oila kodeksi bo‘yicha …”)."
        )

    async def _fetch_named_act(
        self, ctx: GatherContext, gathered: Gathered, fresh: set[str]
    ) -> None:
        """The question names an act Hamroh has not read yet: find it on LEX.UZ and read it now
        (one act per question; about 15–30 s)."""
        tools = ctx.tools
        services = tools.services
        act = named_act(ctx.turn.text)
        if act is None:
            return
        want = to_cyrillic(act.queries()[0]).lower() if act.queries() else ""
        titles = await tools.session.scalars(
            select(LegalDocument.title).where(LegalDocument.user_id == tools.user_id)
        )
        if want and any(want in to_cyrillic(t or "").lower() for t in titles):
            return
        if tools.on_activity is not None:
            tools.on_activity("searching")
        try:
            connector = services.official.connector("lexuz")
            client = services.official.client(connector, max_requests=4)
            hit = await find_act(connector, client, act)  # type: ignore[arg-type]
        except OfficialSourceError as exc:
            gathered.tool_calls.append(
                {"tool": "lexuz_find", "ok": False, "summary": "", "error": exc.message}
            )
            gathered.notes.append(
                f"Hamroh tried to find the act on LEX.UZ but could not ({exc.message}). Say so."
            )
            return
        if hit is None:
            gathered.tool_calls.append(
                {"tool": "lexuz_find", "ok": True, "summary": "no match", "error": None}
            )
            gathered.notes.append(
                "Hamroh searched LEX.UZ for the act the user named and found no matching act. "
                "Say so and ask for its exact title or LEX.UZ number."
            )
            return
        gathered.tool_calls.append(
            {"tool": "lexuz_find", "ok": True, "summary": f"{hit.source_doc_id}", "error": None}
        )
        await self._sync_act(ctx, gathered, hit.source_doc_id, "uz", title=hit.title, fresh=fresh)

    async def _fetch_numbered_act(
        self, ctx: GatherContext, gathered: Gathered, fresh: set[str]
    ) -> bool:
        """The question names an act by its official number ("PF-60", "ПҚ-5 2024 йил"): find it
        with LEX.UZ's search by number and read it now. Numbers restart each year in some
        series, so the year the question gives picks the act; without one the newest act is
        read and the others with the same number are named. True when the outcome (read, or
        not found) has been reported; False lets the title search try."""
        tools = ctx.tools
        text = ctx.turn.text
        number = act_number(text)
        if number is None:
            return False
        year = act_year(text)
        if await _stored_act(tools, text) is not None:
            if year is None:
                gathered.notes.append(
                    f"Official numbers like {number} restart each year. The answer is about the "
                    f"act {number} Hamroh has already read; state its adoption date from the "
                    "source header, and say the user can name the year if another act is meant."
                )
            return True
        if tools.on_activity is not None:
            tools.on_activity("searching")
        try:
            connector = tools.services.official.connector("lexuz")
            client = tools.services.official.client(connector, max_requests=4)
            hit, others = await find_by_number(connector, client, number, year)  # type: ignore[arg-type]
        except OfficialSourceError as exc:
            gathered.tool_calls.append(
                {"tool": "lexuz_number", "ok": False, "summary": "", "error": exc.message}
            )
            gathered.notes.append(
                f"Hamroh tried to find {number} on LEX.UZ but could not ({exc.message}). Say so."
            )
            return True
        listed = "; ".join(f"{h.title} ({h.details})" if h.details else h.title for h in others[:5])
        if hit is None:
            gathered.tool_calls.append(
                {
                    "tool": "lexuz_number",
                    "ok": True,
                    "summary": f"{number}: no match",
                    "error": None,
                }
            )
            if others and year is not None:
                gathered.notes.append(
                    f"LEX.UZ has no act {number} adopted in {year}. Acts with this number in "
                    f"other years: {listed}. Say so and ask which one is meant."
                )
                return True
            if named_act(text) is not None:
                return False
            gathered.notes.append(UNKNOWN_NUMBER_NOTE.format(number=number))
            return True
        gathered.tool_calls.append(
            {
                "tool": "lexuz_number",
                "ok": True,
                "summary": f"{number} {listed_year(hit) or ''}: {hit.source_doc_id}".strip(),
                "error": None,
            }
        )
        if others:
            gathered.notes.append(
                f"Official numbers restart each year: besides the act Hamroh read ({hit.details}), "
                f"LEX.UZ lists other acts numbered {number}: {listed}. Mention in one line that "
                "the answer is about the act of that date and the user can name the year for "
                "another one."
            )
        await self._sync_act(ctx, gathered, hit.source_doc_id, "uz", title=hit.title, fresh=fresh)
        return True

    async def _verbatim(
        self, ctx: GatherContext, gathered: Gathered, scope: tuple[str, str] | None
    ) -> None:
        """The article, clause or whole text the user asked for, exactly as LEX.UZ publishes
        it, shown under the answer (EzoCore appends it after the model's reply)."""
        if scope is None or gathered.verbatim:
            return
        text = ctx.turn.text
        article = article_number(text)
        clause = None if article else clause_number(text)
        whole = not article and not clause and bool(_WHOLE.search(normalize(text)))
        if not (article or clause or whole):
            return
        tools = ctx.tools
        legal = await tools.session.scalar(
            select(LegalDocument).where(
                LegalDocument.user_id == tools.user_id,
                LegalDocument.connector == "lexuz",
                LegalDocument.source_doc_id == scope[0],
                LegalDocument.language == scope[1],
                LegalDocument.duplicate_of_id.is_(None),
            )
        )
        if legal is None:
            return
        history = await revision_texts(tools, legal)
        body = history[-1][1] if history else ""
        title_word, unchanged, source_word, art_word, clause_word, whole_word = _LABELS.get(
            ctx.turn.language, _LABELS["uz"]
        )
        if article:
            part, label = article_text(body, article), f"{article}-{art_word}"
        elif clause:
            part, label = clause_text(body, clause), f"{clause}-{clause_word}"
        else:
            part, label = whole_text(body), whole_word
        if article and ctx.turn.language != "uz":
            label = f"{art_word} {article}"
        if clause and ctx.turn.language != "uz":
            label = f"{clause_word} {clause}"
        if not part:
            gathered.notes.append(
                f"The {label} of {legal.document_number or legal.title} could not be cut out of "
                "the stored official text as a separate part (it is missing or too long to show "
                "at once). Say so, quote only what the numbered sources show word for word, and "
                f"give the official URL {legal.official_url}."
            )
            return
        act = legal.document_number or legal.title
        dated = f", {legal.adopted_on:%d.%m.%Y}" if legal.adopted_on else ""
        fence = "```"
        while fence in part:
            fence += "`"
        if article or clause:
            gathered.official_parts.append(
                SourceRef(
                    kind="web_page",
                    title=legal.title,
                    source_name="LEX.UZ",
                    url=legal.official_url,
                    heading=label,
                    excerpt=part,
                    primary=True,
                    date=legal.adopted_on.isoformat() if legal.adopted_on else None,
                )
            )
        gathered.verbatim.append(
            f"**{title_word}: {act}{dated} — {label}** ({unchanged})\n\n"
            f"{fence}lexuz\n{part}\n{fence}\n\n"
            f"{source_word}: {legal.official_url}"
        )
        gathered.notes.append(VERBATIM_NOTE.format(part=label))

    async def _sync_act(
        self,
        ctx: GatherContext,
        gathered: Gathered,
        doc_id: str,
        language: str,
        *,
        title: str | None = None,
        fresh: set[str] | None = None,
    ) -> None:
        tools = ctx.tools
        if tools.on_activity is not None:
            tools.on_activity("reading")
        async with ctx.tools.services.db.sessionmaker() as session:
            try:
                run = await ctx.tools.services.official.start(
                    session, tools.user_id, "lexuz", [doc_id], language
                )
            except OfficialSourceError as exc:
                gathered.notes.append(f"Reading the act from LEX.UZ failed: {exc.message}.")
                return
            ok = run.status in ("completed",) and not run.counts.get("failed")
            gathered.tool_calls.append(
                {
                    "tool": "official_sync",
                    "ok": ok,
                    "summary": f"lexuz {doc_id}: {run.status}",
                    "error": run.error,
                }
            )
            if ok:
                if fresh is not None:
                    fresh.add(doc_id)
                label = f"«{title}» (LEX.UZ {doc_id})" if title else f"document {doc_id}"
                gathered.notes.append(
                    f"Hamroh just read {label} from LEX.UZ for "
                    "this question; mention that in one short line."
                )

    async def _comparison(
        self, ctx: GatherContext, sources: list[SourceRef], changes: dict[str, Any]
    ) -> str | None:
        ids = _distinct_legal_ids(sources)
        if not ids:
            return None
        legal = await ctx.tools.session.get(LegalDocument, uuid.UUID(ids[0]))
        if legal is None:
            return None
        history = await revision_texts(ctx.tools, legal)
        if len(history) < 2:
            return (
                f"Only one revision of {legal.document_number or legal.title} has been retrieved "
                "by Hamroh, so no earlier text is available to compare. Say so."
            )
        (old, old_text), (new, new_text) = history[-2], history[-1]
        if not old_text.strip() or not new_text.strip():
            return "A stored edition is missing its text. No comparison is possible."
        comparison = compare_texts(old_text, new_text)

        # Use precisely the editions compared in this answer. Keep the stored
        # message small even for a wholesale replacement of a code.
        def excerpt(value: str) -> str:
            return value if len(value) <= 600 else value[:600] + "…"

        pairs = list(comparison.changed[:12])
        pairs.extend((line, "") for line in comparison.removed[:12])
        pairs.extend(("", line) for line in comparison.added[:12])
        changes[str(legal.id)] = {
            "before": old.revision_number,
            "after": new.revision_number,
            "total": len(comparison.changed) + len(comparison.removed) + len(comparison.added),
            "rows": [{"old": excerpt(a), "new": excerpt(b)} for a, b in pairs[:12]],
        }
        return (
            f"Revision comparison of {legal.document_number or legal.title} "
            "(Hamroh-retrieved texts: "
            f"revision {old.revision_number} retrieved {old.retrieved_at:%Y-%m-%d} vs revision "
            f"{new.revision_number} retrieved {new.retrieved_at:%Y-%m-%d}; these are Hamroh's "
            "retrieval dates, not official amendment dates):\n" + comparison.to_markdown(limit=15)
        )


def _distinct_legal_ids(sources: list[SourceRef]) -> list[str]:
    ids: list[str] = []
    for source in sources:
        legal: dict[str, Any] = source.extra.get("legal") or {}
        value = legal.get("legal_document_id")
        if value and value not in ids:
            ids.append(str(value))
    return ids


async def _stored_act(tools: Any, text: str) -> tuple[str, str] | None:
    """The LEX.UZ act Hamroh has already read that the question names by its official
    number or its title; None when the question names none (or several match equally)."""
    number = act_number(text)
    act = named_act(text)
    if number is None and act is None:
        return None
    rows = (
        await tools.session.scalars(
            select(LegalDocument).where(
                LegalDocument.user_id == tools.user_id,
                LegalDocument.connector == "lexuz",
                LegalDocument.duplicate_of_id.is_(None),
            )
        )
    ).all()
    if number is not None:
        year = act_year(text)
        by_number = [
            r
            for r in rows
            if act_number(r.document_number or "") == number
            and (year is None or r.adopted_on is None or r.adopted_on.year == year)
        ]
        if by_number:
            best = min(by_number, key=lambda r: (r.status != "in_force", r.language != "uz"))
            return best.source_doc_id, best.language
    if act is not None and act.queries():
        want = to_cyrillic(act.queries()[0]).lower()
        named = [r for r in rows if want in to_cyrillic(r.title or "").lower()]
        if named:
            best = min(
                named,
                key=lambda r: (
                    not to_cyrillic(r.title or "").lower().strip(' «»"').endswith(want),
                    r.status != "in_force",
                    len(r.title or ""),
                ),
            )
            return best.source_doc_id, best.language
    return None
