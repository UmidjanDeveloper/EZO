"""Yangi qarorlar: checking LEX.UZ's feed for each watching account, scoring new acts,
reading the assignments in an act or pasted meeting minutes, and turning chosen
assignments into Devonxona tasks.

A check reads one public feed page under LEX.UZ's rules (robots, pacing, request budget).
Telegram messages go only to the owner's own linked chat.
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from ezo_api.chancery.service import TaskInput, create_task
from ezo_api.db.base import utcnow
from ezo_api.db.models import Decision, DecisionWatch, GovTask, TelegramRecipient
from ezo_api.decisions.extract import ExtractError, extract
from ezo_api.decisions.feed import FEED_URL, FeedItem, parse_feed
from ezo_api.decisions.relevance import score
from ezo_api.decisions.scan import MAX_PDF_BYTES, PdfContent, pdf_path, read_pdf
from ezo_api.knowledge.parsers.base import ParseError
from ezo_api.knowledge.parsers.text import decode_text
from ezo_api.official.base import DocumentParseError, DocumentRef, OfficialSourceError
from ezo_api.official.registry import CONNECTORS

logger = logging.getLogger(__name__)

CHECK_EVERY = timedelta(minutes=30)
HTML_TEXT_ENOUGH = 1_500
"""Below this, a page that embeds the act's PDF is read from the PDF instead."""
SELF_LABELS = ("men", "o'zim", "ozim", "me", "myself", "owner", "я", "мен", "ўзим")


class DecisionError(RuntimeError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(slots=True)
class CheckResult:
    new: int = 0
    important: int = 0
    notified: bool = False


async def watch_for(db: AsyncSession, user_id: uuid.UUID) -> DecisionWatch:
    query = select(DecisionWatch).where(DecisionWatch.user_id == user_id)
    watch = await db.scalar(query)
    if watch is not None:
        return watch
    # The agenda, legal dashboard and a first settings save can all arrive together.
    # Respect an existing row, including any settings another request just saved.
    create = pg_insert if db.get_bind().dialect.name == "postgresql" else sqlite_insert
    await db.execute(
        create(DecisionWatch)
        .values(user_id=user_id, enabled=True, region="", keywords="", min_score=4)
        .on_conflict_do_nothing(index_elements=[DecisionWatch.user_id])
    )
    return (await db.scalars(query)).one()


async def fetch_feed(services: Any) -> list[FeedItem]:
    connector = CONNECTORS["lexuz"]
    client = services.official.client(connector, max_requests=3)
    page = await client.get(FEED_URL, feed=True)
    return parse_feed(page.data)


def _rescore(decision: Decision, watch: DecisionWatch) -> None:
    result = score(
        title=decision.title,
        issuer=decision.issuer,
        doc_type=decision.doc_type,
        region=watch.region,
        keywords=watch.keywords,
    )
    decision.score, decision.reasons = result.points, result.reasons


async def store_items(
    db: AsyncSession, watch: DecisionWatch, items: list[FeedItem]
) -> list[Decision]:
    """New feed items for this account (ones it already has are skipped)."""
    if not items:
        return []
    known = set(
        await db.scalars(
            select(Decision.source_id).where(
                Decision.user_id == watch.user_id,
                Decision.source == "lexuz",
                Decision.source_id.in_([i.source_id for i in items]),
            )
        )
    )
    created: list[Decision] = []
    for item in items:
        if item.source_id in known:
            continue
        decision = Decision(
            user_id=watch.user_id,
            source="lexuz",
            source_id=item.source_id,
            title=item.title,
            url=item.url,
            issuer=item.issuer,
            doc_type=item.doc_type,
            number=item.number,
            adopted_on=item.adopted_on,
            status="new",
            reasons=[],
            assignments=[],
        )
        _rescore(decision, watch)
        db.add(decision)
        created.append(decision)
    await db.flush()
    return created


async def _recipient(db: AsyncSession, watch: DecisionWatch) -> TelegramRecipient | None:
    if watch.notify_recipient_id is not None:
        recipient = await db.get(TelegramRecipient, watch.notify_recipient_id)
    else:
        rows = await db.scalars(
            select(TelegramRecipient).where(
                TelegramRecipient.user_id == watch.user_id,
                TelegramRecipient.status == "verified",
            )
        )
        own = [r for r in rows if r.label.strip().lower() in SELF_LABELS]
        recipient = own[0] if own else None
    if recipient is None or recipient.status != "verified" or not recipient.chat_id:
        return None
    return recipient


def digest(decisions: list[Decision]) -> str:
    lines = ["Hamroh — yangi muhim qarorlar", ""]
    for d in sorted(decisions, key=lambda d: -d.score)[:10]:
        head = " ".join(p for p in (d.doc_type, d.number) if p)
        lines.append(f"• {head}: {d.title}" if head else f"• {d.title}")
        if d.reasons:
            lines.append("  (" + "; ".join(d.reasons[:2]) + ")")
        if d.url:
            lines.append(f"  {d.url}")
    if len(decisions) > 10:
        lines.append(f"… yana {len(decisions) - 10} ta. Hamroh → Yangi qarorlar sahifasida.")
    return "\n".join(lines)


async def notify(
    services: Any, db: AsyncSession, watch: DecisionWatch, decisions: list[Decision]
) -> bool:
    token = services.settings.telegram_bot_token
    if not decisions or token is None or not token.get_secret_value().strip():
        return False
    recipient = await _recipient(db, watch)
    if recipient is None or recipient.chat_id is None:
        return False
    from ezo_api.jarvis.telegram import TelegramClient, TelegramError, send_text

    client = getattr(services, "district_telegram", None) or TelegramClient(
        token.get_secret_value()
    )
    try:
        await send_text(client, recipient.chat_id, digest(decisions))
    except TelegramError as exc:
        logger.warning("Decisions: Telegram delivery failed: %s", exc.message)
        return False
    now = utcnow()
    for d in decisions:
        d.notified_at = now
    return True


async def check(
    services: Any,
    db: AsyncSession,
    watch: DecisionWatch,
    items: list[FeedItem] | None = None,
) -> CheckResult:
    """Read the feed (unless given), store what is new and tell the owner what matters.

    The very first check only fills the list: it does not send a message about acts the
    owner never asked to be told about."""
    first = watch.last_checked_at is None
    if items is None:
        items = await fetch_feed(services)
    created = await store_items(db, watch, items)
    important = [d for d in created if d.score >= watch.min_score]
    result = CheckResult(new=len(created), important=len(important))
    if important and not first:
        result.notified = await notify(services, db, watch, important)
    watch.last_checked_at = utcnow()
    watch.last_error = ""
    await db.flush()
    return result


async def watch_due(services: Any) -> dict[str, Any]:
    """Cron: check the feed once for every enabled watch not checked in the last 30 minutes."""
    cutoff = utcnow() - CHECK_EVERY
    async with services.db.sessionmaker() as db:
        due = list(
            await db.scalars(
                select(DecisionWatch.id).where(
                    DecisionWatch.enabled.is_(True),
                    (DecisionWatch.last_checked_at.is_(None))
                    | (DecisionWatch.last_checked_at < cutoff),
                )
            )
        )
    if not due:
        return {"watches": 0}
    try:
        items = await fetch_feed(services)
    except (OfficialSourceError, ValueError) as exc:
        message = getattr(exc, "message", None) or str(exc)
        logger.warning("Decisions: LEX.UZ feed failed: %s", message)
        async with services.db.sessionmaker() as db:
            for watch_id in due:
                watch = await db.get(DecisionWatch, watch_id)
                if watch is not None:
                    watch.last_error = message[:500]
            await db.commit()
        return {"watches": len(due), "error": message[:200]}
    new = important = 0
    for watch_id in due:
        async with services.db.sessionmaker() as db:
            watch = await db.get(DecisionWatch, watch_id)
            if watch is None:
                continue
            try:
                result = await check(services, db, watch, items)
                await db.commit()
            except IntegrityError:  # another tick stored the same act first
                await db.rollback()
                continue
            new += result.new
            important += result.important
    return {"watches": len(due), "new": new, "important": important}


async def document_content(services: Any, decision: Decision) -> PdfContent:
    """The act's text from LEX.UZ, or — for an act published only as a (scanned) PDF —
    the PDF's text layer or its first pages as images."""
    if decision.source == "manual":
        return PdfContent(text=decision.body)
    connector = CONNECTORS["lexuz"]
    ref = DocumentRef(source_doc_id=decision.source_id, language="uz")
    client = services.official.client(connector, max_requests=4)
    try:
        page = await client.get(connector.document_url(ref))
        html = decode_text(page.data)
        try:
            text = connector.parse(page, ref).text
        except DocumentParseError:
            text = ""
        pdf = pdf_path(html)
        if pdf is None or len(text) >= HTML_TEXT_ENOUGH:
            if not text:
                raise DecisionError("source", "LEX.UZ shows no text for this act yet.")
            return PdfContent(text=text)
        file = await client.get(f"https://lex.uz{pdf}", max_bytes=MAX_PDF_BYTES)
    except OfficialSourceError as exc:
        raise DecisionError("source", exc.message) from exc
    try:
        return await asyncio.to_thread(read_pdf, file.data)
    except ParseError as exc:
        raise DecisionError("source", f"The act's PDF could not be read ({exc}).") from exc


async def analyse(
    services: Any, db: AsyncSession, decision: Decision, watch: DecisionWatch
) -> Decision:
    content = await document_content(services, decision)
    try:
        result = await extract(
            services.router,
            title=decision.title,
            text=content.text,
            images=content.images,
            pages=content.pages,
            region=watch.region,
            keywords=watch.keywords,
        )
    except ExtractError as exc:
        raise DecisionError(exc.code, exc.message) from exc
    note = ""
    if content.images:
        note = (
            f"\n\n(Hujjat skanerlangan PDF: {len(content.images)}"
            + (f"/{content.pages}" if content.pages else "")
            + " sahifa AI orqali o‘qildi.)"
        )
    elif result.truncated:
        note = "\n\n(Hujjat juda uzun: faqat boshlang‘ich qismi o‘qildi.)"
    decision.summary = result.summary + note
    decision.assignments = result.assignments
    decision.status = "analysed"
    decision.analysed_at = utcnow()
    await db.flush()
    return decision


async def add_manual(
    db: AsyncSession, watch: DecisionWatch, *, title: str, text: str, kind: str = ""
) -> Decision:
    decision = Decision(
        user_id=watch.user_id,
        source="manual",
        source_id=uuid.uuid4().hex,
        title=" ".join(title.split())[:2000],
        issuer="",
        doc_type=kind[:80] or "Yig‘ilish",
        number="",
        body=text.strip()[:200_000],
        status="new",
        reasons=["Qo‘lda qo‘shilgan"],
        assignments=[],
        score=10,
    )
    db.add(decision)
    await db.flush()
    return decision


async def to_tasks(
    db: AsyncSession, decision: Decision, picks: list[tuple[int, str]]
) -> list[GovTask]:
    """Devonxona tasks for the chosen assignments (index, assignee). Each becomes a task once."""
    items = [dict(a) for a in decision.assignments]
    created: list[GovTask] = []
    ref = " ".join(p for p in (decision.doc_type, decision.number) if p) or decision.title[:80]
    for index, assignee in picks:
        if not 0 <= index < len(items):
            raise DecisionError("bad_index", f"There is no assignment number {index + 1}.")
        item = items[index]
        if item.get("task_id"):
            continue
        due = item.get("due_on")
        task = await create_task(
            db,
            decision.user_id,
            TaskInput(
                title=f"{item['title']} — {ref}"[:2000],
                assignee=assignee.strip()[:160],
                due_on=date.fromisoformat(due) if due else None,
            ),
        )
        item["task_id"] = str(task.id)
        item["task_number"] = task.number
        created.append(task)
    decision.assignments = items
    await db.flush()
    return created
