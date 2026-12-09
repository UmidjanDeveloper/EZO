"""Dispatch drafts, sending (text + one synthesized voice note), answers and reports.

Rules:
- nothing is sent from a draft until the owner confirms it; a dispatch is claimed with a
  conditional update, so a chat "ha" and a card click cannot send it twice;
- a delivery is "sent" only when Telegram confirms the text message for exactly that chat;
- the voice note is synthesized once per dispatch and re-sent by Telegram's file id;
- a button press is accepted only from the chat the message was delivered to.
"""

from __future__ import annotations

import io
import logging
import re
import uuid
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ezo_api.core.text import normalize
from ezo_api.db.base import utcnow
from ezo_api.db.models import (
    Dispatch,
    DispatchDelivery,
    DistrictMember,
    TelegramInboxMessage,
    TelegramRecipient,
    User,
)
from ezo_api.jarvis.telegram import (
    Buttons,
    TelegramClient,
    TelegramError,
    edit_text,
    send_file,
    send_text,
    send_voice,
)
from ezo_api.security.audit import audit

logger = logging.getLogger(__name__)

VOICE_LABEL = "🔊 Hamroh yordamchisi ovozi (sun'iy)"
ASK_REASON = "Iltimos, sababini yozib qoldiring."
ASK_ANSWER = "Iltimos, javobingizni shu yerga yozib yuboring."
REASON_WINDOW = timedelta(days=3)
MAX_RECIPIENTS = 150
DIRECTORY_LIMIT = 400
DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
_CALLBACK = re.compile(r"^/cb d:([0-9a-f]{32}):([ynar])$")
KIND_NAMES = {"task": "Topshiriq", "meeting": "Yig'ilish", "question": "So'rov"}


def sender() -> str:
    """On whose behalf the staff are written to ("Xatirchi tumani hokimi")."""
    from ezo_api.settings import get_settings

    return get_settings().dispatch_sender.strip() or "Hokim"


def signature() -> str:
    return f"— {sender()} nomidan, Hamroh yordamchisi orqali yuborildi"


class DispatchError(Exception):
    def __init__(self, code: str, message: str, status: int = 409) -> None:
        self.code, self.message, self.status = code, message, status
        super().__init__(message)


# --- recipients ---------------------------------------------------------------------------


@dataclass(slots=True)
class Contact:
    """One numbered entry of the owner's contact list, as the model sees it."""

    number: int
    person: TelegramRecipient
    names: list[str]

    @property
    def linked(self) -> bool:
        return self.person.status == "verified" and bool(self.person.chat_id)

    def line(self) -> str:
        role = f" — {self.person.position}" if self.person.position else ""
        groups = f" [{', '.join(self.person.groups)}]" if self.person.groups else ""
        tg = "" if self.linked else " (Telegram: not linked)"
        return f"{self.number}. {self.person.label}{role}{groups}{tg}"


@dataclass(slots=True)
class Selection:
    recipients: list[TelegramRecipient] = field(default_factory=list)
    """Chosen and linked: these receive the message."""
    unlinked: list[TelegramRecipient] = field(default_factory=list)
    """Chosen but not on Telegram yet: named in the read-back, never sent to."""
    groups: dict[str, int] = field(default_factory=dict)
    """Group name -> how many people of it are chosen."""
    unclear: list[tuple[str, list[Contact]]] = field(default_factory=list)
    """What the owner said that fits nobody or several people: asked, never guessed."""


def can_send(user: User | None, owner_email: str) -> bool:
    """Who may write to the staff in the hokimiyat's name: the administrator (installation
    owner) and the hokim. Employees never can."""
    from ezo_api.account.entitlements import unlimited

    return user is not None and (unlimited(user, owner_email) or user.role == "hokim")


async def book_owner(db: AsyncSession, user_id: uuid.UUID) -> uuid.UUID:
    """Whose contact list a sender uses. There is one staff list, kept by the administrator;
    the hokim sends to the same people. Everyone else keeps their own."""
    user = await db.get(User, user_id)
    if user is None or user.role != "hokim":
        return user_id
    admin = await db.scalar(
        select(User.id)
        .where(User.role == "super_admin", User.status == "active")
        .order_by(User.created_at)
        .limit(1)
    )
    return admin or user_id


def _tokens(text: str) -> list[str]:
    return [t for t in re.split(r"[^\w']+", normalize(text)) if len(t) >= 3]


async def directory(db: AsyncSession, user_id: uuid.UUID) -> list[Contact]:
    """The owner's contacts (linked or not; people still asking to join left out), numbered,
    with every name each one is known by. The owner's own report chat is listed too, so
    "menga ham yubor" / a test to oneself works; "everyone" leaves it out."""
    rows = list(
        await db.scalars(
            select(TelegramRecipient)
            .where(
                TelegramRecipient.user_id == user_id,
                TelegramRecipient.status.in_(("pending", "verified")),
            )
            .order_by(TelegramRecipient.label)
        )
    )
    members = list(
        await db.execute(
            select(DistrictMember.telegram_recipient_id, DistrictMember.full_name).where(
                DistrictMember.user_id == user_id, DistrictMember.telegram_recipient_id.is_not(None)
            )
        )
    )
    names: dict[uuid.UUID, list[str]] = {
        r.id: [r.label, *([r.telegram_name] if r.telegram_name else [])] for r in rows
    }
    for recipient_id, full_name in members:
        if recipient_id in names and full_name not in names[recipient_id]:
            names[recipient_id].append(full_name)
    return [Contact(i, r, names[r.id]) for i, r in enumerate(rows, start=1)]


async def linked(db: AsyncSession, user_id: uuid.UUID) -> list[Contact]:
    return [c for c in await directory(db, user_id) if c.linked]


def _word_match(w: str, h: str) -> bool:
    return h == w or (len(w) >= 4 and h.startswith(w)) or (len(h) >= 4 and w.startswith(h))


def _matches(name: str, known: list[str]) -> bool:
    wanted = _tokens(name)
    have = [t for k in known for t in _tokens(k)]
    # "Madam" finds "Madamin aka"; every word of the asked name must match some known word.
    return bool(wanted) and all(any(_word_match(w, h) for h in have) for w in wanted)


def group_names(contacts: list[Contact]) -> list[str]:
    seen: dict[str, str] = {}
    for c in contacts:
        for g in c.person.groups or []:
            seen.setdefault(normalize(g), g)
    return sorted(seen.values(), key=normalize)


def directory_text(contacts: list[Contact], request: str, limit: int = DIRECTORY_LIMIT) -> str:
    """The numbered list for the model. A long list is narrowed to the entries that share a
    word with the request (names, positions, groups), so every relevant person still fits."""
    shown = contacts
    if len(contacts) > limit:
        asked = _tokens(request)
        shown = [
            c
            for c in contacts
            if any(
                _word_match(w, h)
                for h in _tokens(" ".join([*c.names, c.person.position, *c.person.groups]))
                for w in asked
                if len(w) >= 4
            )
        ][:limit]
    return "\n".join(c.line() for c in shown) or "(no entry matches the request words)"


def _number(value: Any) -> int | None:
    try:
        return int(str(value).strip().rstrip("."))
    except ValueError:
        return None


def select_people(
    contacts: list[Contact],
    *,
    numbers: Sequence[Any],
    groups: Sequence[Any],
    everyone: bool,
    names: Sequence[Any] = (),
    unclear: Sequence[Any] = (),
) -> Selection:
    """Turns the model's choice into people, checked against the list: only numbers and
    group names that exist count; anything else becomes a question for the owner."""
    by_number = {c.number: c for c in contacts}
    known_groups = {normalize(g): g for g in group_names(contacts)}
    chosen: dict[int, Contact] = {}
    out = Selection()
    if everyone:
        chosen = {c.number: c for c in contacts if not c.person.receives_reports}
    for value in numbers:
        n = _number(value)
        if n is not None and n in by_number:
            chosen[n] = by_number[n]
    for value in groups:
        key = normalize(str(value)).strip()
        group = known_groups.get(key)
        if group is None:
            out.unclear.append((f"«{value}» guruhi", []))
            continue
        members = [c for c in contacts if key in {normalize(g) for g in c.person.groups}]
        out.groups[group] = len(members)
        chosen.update({c.number: c for c in members})
    for value in names:
        name = str(value).strip()
        hits = [c for c in contacts if _matches(name, c.names)]
        if len(hits) == 1:
            chosen[hits[0].number] = hits[0]
        elif name:
            out.unclear.append((name, hits[:8]))
    for item in unclear:
        said = str(item.get("said") if isinstance(item, dict) else item).strip()
        options = item.get("options") if isinstance(item, dict) else []
        picks = [by_number[n] for v in options or [] if (n := _number(v)) in by_number]
        if said:
            out.unclear.append((said, picks[:8]))
    for c in sorted(chosen.values(), key=lambda c: c.number):
        (out.recipients if c.linked else out.unlinked).append(c.person)
    return out


def audience(chosen: Selection, *, everyone: bool) -> str:
    """Who gets it, for the read-back: groups with counts, then each person by position."""
    total = len(chosen.recipients)
    if everyone:
        return f"Barcha ulangan xodimlarga ({total} kishi)"
    in_groups = {
        p.id
        for p in chosen.recipients
        if {normalize(g) for g in p.groups or []} & {normalize(g) for g in chosen.groups}
    }
    parts = [f"«{g}» guruhiga ({n} kishi)" for g, n in chosen.groups.items()]
    singles = [p for p in chosen.recipients if p.id not in in_groups]
    for p in singles[:8]:
        parts.append(f"{p.label}" + (f" ({p.position})" if p.position else "") + "ga")
    if len(singles) > 8:
        parts.append(f"yana {len(singles) - 8} kishiga")
    text = ", ".join(parts)
    return text if not chosen.groups or not singles else f"{text} — jami {total} kishi"


# --- drafts --------------------------------------------------------------------------------


async def create_draft(
    db: AsyncSession,
    user_id: uuid.UUID,
    *,
    conversation_id: uuid.UUID | None,
    kind: str,
    title: str,
    text: str,
    when_text: str,
    recipients: list[TelegramRecipient],
    place: str = "",
) -> Dispatch:
    if kind not in KIND_NAMES:
        raise DispatchError("bad_kind", "Unknown dispatch kind.", 422)
    if not text.strip() or not recipients:
        raise DispatchError("empty", "A dispatch needs a message and at least one person.", 422)
    dispatch = Dispatch(
        user_id=user_id,
        conversation_id=conversation_id,
        kind=kind,
        title=title.strip()[:200],
        text=text.strip()[:3000],
        when_text=when_text.strip()[:120],
        place=place.strip()[:200],
        status="draft",
    )
    db.add(dispatch)
    await db.flush()
    for recipient in recipients[:MAX_RECIPIENTS]:
        db.add(
            DispatchDelivery(
                dispatch_id=dispatch.id,
                recipient_id=recipient.id,
                label=recipient.label,
                chat_id=recipient.chat_id or "",
                status="pending",
            )
        )
    await db.flush()
    return dispatch


async def deliveries(db: AsyncSession, dispatch_id: uuid.UUID) -> list[DispatchDelivery]:
    return list(
        await db.scalars(
            select(DispatchDelivery)
            .where(DispatchDelivery.dispatch_id == dispatch_id)
            .order_by(DispatchDelivery.label)
        )
    )


def names_line(labels: Sequence[str], shown: int = 6) -> str:
    """ "Umidjon, Botir ga" / "A, B, … va yana 64 kishiga" for a read-back."""
    head = ", ".join(labels[:shown])
    more = f" va yana {len(labels) - shown} kishi" if len(labels) > shown else ""
    return f"{head}{more}ga"


def draft_words(dispatch: Dispatch) -> str:
    """Everything a draft says, to tell a repeated order ("yuborilsin: ...") from a new one."""
    return " ".join((dispatch.title, dispatch.text, dispatch.when_text, dispatch.place))


def needs_place(dispatch: Dispatch) -> bool:
    return dispatch.kind == "meeting" and not dispatch.place.strip()


async def set_place(db: AsyncSession, dispatch: Dispatch, place: str) -> None:
    if dispatch.status != "draft":
        raise DispatchError("already_handled", f"This message is already {dispatch.status}.")
    dispatch.place = place.strip()[:200]
    await db.flush()


async def latest_draft(
    db: AsyncSession, user_id: uuid.UUID, conversation_id: uuid.UUID
) -> Dispatch | None:
    return await db.scalar(
        select(Dispatch)
        .where(
            Dispatch.user_id == user_id,
            Dispatch.conversation_id == conversation_id,
            Dispatch.status == "draft",
            Dispatch.created_at > utcnow() - timedelta(hours=6),
        )
        .order_by(Dispatch.created_at.desc())
        .limit(1)
    )


async def latest_sent(
    db: AsyncSession, user_id: uuid.UUID, *, meeting_first: bool = True
) -> Dispatch | None:
    query = select(Dispatch).where(
        Dispatch.user_id == user_id, Dispatch.status.in_(("sent", "partly_sent"))
    )
    if meeting_first:
        meeting = await db.scalar(
            query.where(Dispatch.kind == "meeting").order_by(Dispatch.sent_at.desc()).limit(1)
        )
        if meeting is not None:
            return meeting
    return await db.scalar(query.order_by(Dispatch.sent_at.desc()).limit(1))


def message_text(dispatch: Dispatch) -> str:
    title = f": {dispatch.title}" if dispatch.title else ""
    who = sender()
    if dispatch.kind == "meeting":
        lines = [f"📅 {who}ning yig'ilish haqidagi xabari{title}", "", dispatch.text]
        if dispatch.when_text:
            lines.append(f"🕒 Vaqti: {dispatch.when_text}")
        if dispatch.place:
            lines.append(f"📍 Joyi: {dispatch.place}")
        lines += ["", "Iltimos, qatnashishingizni quyidagi tugma orqali bildiring."]
    elif dispatch.kind == "question":
        lines = [f"❓ {who}ning so'rovi{title}", "", dispatch.text]
        if dispatch.when_text:
            lines.append(f"⏰ Javob muddati: {dispatch.when_text}")
        lines += ["", "Iltimos, «✍️ Javob yozish» tugmasini bosib, javobingizni yuboring."]
    else:
        lines = [f"📌 {who}ning topshirig'i{title}", "", dispatch.text]
        if dispatch.when_text:
            lines.append(f"⏰ Muddat: {dispatch.when_text}")
        lines += ["", "Iltimos, topshiriqni qabul qilganingizni tugma orqali bildiring."]
    lines += ["", signature()]
    return "\n".join(lines)


def voice_text(dispatch: Dispatch) -> str:
    """Spoken once for everyone: who is writing, the message, then what to do."""
    when = dispatch.when_text
    spoken = f"Assalomu alaykum. Sizga {sender()} nomidan murojaat. {dispatch.text}"
    if dispatch.kind == "meeting":
        if when:
            spoken += f" Yig'ilish vaqti: {when}."
        if dispatch.place:
            spoken += f" Joyi: {dispatch.place}."
        spoken += " Iltimos, qatnashishingizni tugma orqali bildiring."
    elif dispatch.kind == "question":
        if when:
            spoken += f" Javob muddati: {when}."
        spoken += " Iltimos, javobingizni yozma ravishda yuboring."
    else:
        if when:
            spoken += f" Muddat: {when}."
        spoken += " Iltimos, topshiriqni qabul qilganingizni tugma orqali bildiring."
    return spoken[:1500]


def _buttons(dispatch: Dispatch, delivery: DispatchDelivery) -> Buttons:
    key = f"d:{delivery.id.hex}:"
    if dispatch.kind == "meeting":
        return [[("✅ Qatnashaman", key + "y"), ("❌ Kela olmayman", key + "n")]]
    if dispatch.kind == "question":
        return [[("✍️ Javob yozish", key + "r")]]
    return [[("✅ Qabul qildim", key + "a")]]


# --- sending -------------------------------------------------------------------------------


async def _synthesize(voice: Any, text: str) -> tuple[bytes | None, str, str]:
    """(audio, mime, error). One synthesis per dispatch; a failure leaves the text-only send."""
    if voice is None:
        return None, "", "voice is not configured"
    from ezo_api.voice.service import AllVoiceProvidersFailedError

    try:
        result = await voice.synthesize(text, "uz")
    except AllVoiceProvidersFailedError as exc:
        kinds = ",".join(sorted({a.kind or "failed" for a in exc.attempts}))
        return None, "", f"voice failed ({kinds})"
    return result.value.data, result.value.mime_type, ""


async def send(
    db: AsyncSession, dispatch: Dispatch, *, telegram: TelegramClient, voice: Any
) -> Dispatch:
    if needs_place(dispatch):
        raise DispatchError(
            "no_place", "Yig'ilish joyi aytilmagan: qayerda bo'lishini ayting, keyin yuboraman."
        )
    claimed = await db.execute(
        update(Dispatch)
        .where(Dispatch.id == dispatch.id, Dispatch.status == "draft")
        .values(status="sending", updated_at=utcnow())
        .execution_options(synchronize_session=False)
    )
    if claimed.rowcount != 1:  # type: ignore[attr-defined]
        await db.refresh(dispatch)
        raise DispatchError("already_handled", f"This message is already {dispatch.status}.")
    await db.refresh(dispatch)
    rows = await deliveries(db, dispatch.id)
    audio, mime, voice_error = await _synthesize(voice, voice_text(dispatch))
    file_id = ""
    voice_sent = False
    text = message_text(dispatch)
    for delivery in rows:
        if not delivery.chat_id:
            delivery.status, delivery.error = "failed", "Telegram is not linked."
            continue
        try:
            receipt = await send_text(
                telegram, delivery.chat_id, text, buttons=_buttons(dispatch, delivery)
            )
        except TelegramError as exc:
            delivery.status = "failed"
            unsure = " (Telegram did not confirm; check before resending.)"
            delivery.error = exc.message[:300] + (unsure if exc.outcome_unknown else "")
            continue
        delivery.status, delivery.text_message_id = "sent", receipt.message_id
        if audio is None and not file_id:
            continue
        try:
            voice_receipt = await send_voice(
                telegram,
                delivery.chat_id,
                caption=VOICE_LABEL,
                audio=None if file_id else audio,
                mime_type=mime or "audio/mpeg",
                file_name="ezo.ogg" if "ogg" in (mime or "") else "ezo.mp3",
                file_id=file_id or None,
            )
        except TelegramError as exc:
            delivery.error = f"voice: {exc.message}"[:300]
            continue
        delivery.voice_message_id = voice_receipt.message_id
        file_id = file_id or voice_receipt.file_id
        voice_sent = True
    sent = sum(1 for d in rows if d.status == "sent")
    dispatch.status = "sent" if sent == len(rows) else ("partly_sent" if sent else "failed")
    dispatch.voice = "sent" if voice_sent else "failed"
    dispatch.voice_error = voice_error[:200] if not voice_sent else ""
    if not voice_sent and not voice_error and sent:
        dispatch.voice_error = "Telegram refused the voice message"
    dispatch.sent_at = utcnow()
    audit(
        db, dispatch.user_id, "dispatch.send", "dispatch", dispatch.id,
        {"kind": dispatch.kind, "status": dispatch.status, "sent": sent, "total": len(rows),
         "voice": dispatch.voice},
    )  # fmt: skip
    await db.flush()
    return dispatch


async def cancel(db: AsyncSession, dispatch: Dispatch) -> Dispatch:
    if dispatch.status != "draft":
        raise DispatchError("already_handled", f"This message is already {dispatch.status}.")
    dispatch.status = "cancelled"
    await db.flush()
    return dispatch


# --- answers from Telegram -----------------------------------------------------------------


async def _report_chats(db: AsyncSession, user_id: uuid.UUID) -> list[TelegramRecipient]:
    """The chats marked "receives reports" on the staff list the sender uses."""
    book = await book_owner(db, user_id)
    return list(
        await db.scalars(
            select(TelegramRecipient).where(
                TelegramRecipient.user_id == book,
                TelegramRecipient.status == "verified",
                TelegramRecipient.receives_reports.is_(True),
            )
        )
    )


async def _reply(client: TelegramClient | None, chat_id: str, text: str) -> None:
    if client is None:
        return
    try:
        await send_text(client, chat_id, text)
    except TelegramError as exc:
        logger.warning("Dispatch reply failed: %s", exc.message)


async def handle(
    db: AsyncSession, client: TelegramClient | None, message: TelegramInboxMessage
) -> bool:
    """A button press on a dispatch, or the decline reason that follows one. True if handled."""
    match = _CALLBACK.match(message.text)
    if match:
        await _button(db, client, message, uuid.UUID(match.group(1)), match.group(2))
        return True
    if message.text.startswith("/") or not message.chat_id:
        return False
    delivery = await db.scalar(
        select(DispatchDelivery)
        .where(
            DispatchDelivery.chat_id == message.chat_id,
            DispatchDelivery.awaiting_reason.is_(True),
            DispatchDelivery.responded_at > utcnow() - REASON_WINDOW,
        )
        .order_by(DispatchDelivery.responded_at.desc())
        .limit(1)
    )
    if delivery is None:
        return False
    await _reason(db, client, message, delivery)
    return True


async def _button(
    db: AsyncSession,
    client: TelegramClient | None,
    message: TelegramInboxMessage,
    delivery_id: uuid.UUID,
    code: str,
) -> None:
    delivery = await db.get(DispatchDelivery, delivery_id)
    if delivery is None or delivery.chat_id != message.chat_id or delivery.status != "sent":
        message.processed_at, message.outcome = utcnow(), "dispatch_unknown"
        return
    dispatch = await db.get(Dispatch, delivery.dispatch_id)
    if dispatch is None:
        message.processed_at, message.outcome = utcnow(), "dispatch_unknown"
        return
    now = utcnow()
    if code == "y":
        delivery.response, delivery.reason, delivery.awaiting_reason = "attending", None, False
        reply = "✅ Rahmat! Qatnashishingiz qayd etildi."
        status = "✅ Javobingiz: qatnashaman"
    elif code == "n":
        delivery.response, delivery.awaiting_reason = "declined", True
        reply = ASK_REASON
        status = "❌ Javobingiz: kela olmayman — sababini shu chatga yozing"
    elif code == "r":
        # The answer itself arrives as the person's next message (see _reason).
        delivery.awaiting_reason = True
        reply = ASK_ANSWER
        status = "✍️ Javobingizni shu chatga yozing"
    else:
        delivery.response, delivery.awaiting_reason = "accepted", False
        reply = "✅ Rahmat! Topshiriqni qabul qilganingiz qayd etildi."
        status = "✅ Topshiriq qabul qilindi"
    delivery.responded_at = now
    message.processed_at, message.outcome = now, f"dispatch_{delivery.response or 'answering'}"
    audit(
        db, dispatch.user_id, "dispatch.answer", "dispatch_delivery", delivery.id,
        {"dispatch_id": str(dispatch.id), "label": delivery.label, "response": delivery.response},
    )  # fmt: skip
    await db.flush()
    # Two visible confirmations: the message itself shows the answer (its buttons go), and
    # a short reply follows; either one is enough if Telegram drops the other.
    if client is not None and delivery.text_message_id:
        try:
            await edit_text(
                client, delivery.chat_id, delivery.text_message_id,
                f"{message_text(dispatch)}\n\n{status}",
            )  # fmt: skip
        except TelegramError as exc:
            logger.warning("Could not mark the dispatch message answered: %s", exc.message)
    await _reply(client, delivery.chat_id, reply)


async def _reason(
    db: AsyncSession,
    client: TelegramClient | None,
    message: TelegramInboxMessage,
    delivery: DispatchDelivery,
) -> None:
    """A decline reason or the answer to a question: stored on the delivery (the owner's
    Audit & Note) and passed on to the owner's report chats."""
    dispatch = await db.get(Dispatch, delivery.dispatch_id)
    delivery.reason = message.text.strip()[:1000]
    delivery.awaiting_reason = False
    answer = dispatch is not None and dispatch.kind == "question"
    if answer:
        delivery.response = "answered"
    message.processed_at, message.outcome = (
        utcnow(),
        "dispatch_answer" if answer else "dispatch_reason",
    )
    if dispatch is None:
        await db.flush()
        return
    action = "dispatch.answer_text" if answer else "dispatch.decline_reason"
    audit(
        db, dispatch.user_id, action, "dispatch_delivery", delivery.id,
        {"dispatch_id": str(dispatch.id), "label": delivery.label},
    )  # fmt: skip
    await db.flush()
    about = _about(dispatch)
    if answer:
        await _reply(
            client, delivery.chat_id, "Rahmat, javobingiz qayd etildi va hokimga yetkaziladi."
        )
        note = f"💬 {delivery.label} {about} so'roviga javob berdi:\n{delivery.reason}"
    else:
        await _reply(
            client, delivery.chat_id, "Rahmat, sababingiz qayd etildi va hokimga yetkaziladi."
        )
        note = f"❌ {delivery.label} {about} ga kela olmaydi.\nSababi: {delivery.reason}"
    for chat in await _report_chats(db, dispatch.user_id):
        if chat.chat_id and chat.chat_id != delivery.chat_id:
            await _reply(client, chat.chat_id, note)


# --- summaries and reports -----------------------------------------------------------------


@dataclass(slots=True)
class Summary:
    total: int
    attending: list[str]
    declined: list[tuple[str, str]]
    accepted: list[str]
    answered: list[tuple[str, str]]
    waiting: list[str]
    failed: list[tuple[str, str]]


def summarize(rows: list[DispatchDelivery]) -> Summary:
    sent = [d for d in rows if d.status == "sent"]
    return Summary(
        total=len(rows),
        attending=[d.label for d in sent if d.response == "attending"],
        declined=[(d.label, d.reason or "") for d in sent if d.response == "declined"],
        accepted=[d.label for d in sent if d.response == "accepted"],
        answered=[(d.label, d.reason or "") for d in sent if d.response == "answered"],
        waiting=[d.label for d in sent if d.response is None],
        failed=[(d.label, d.error) for d in rows if d.status != "sent"],
    )


def _about(dispatch: Dispatch) -> str:
    name = dispatch.title or dispatch.text[:80]
    return f"«{name}»" + (f" ({dispatch.when_text})" if dispatch.when_text else "")


def report_text(dispatch: Dispatch, s: Summary) -> str:
    lines = [f"📊 Hisobot: {_about(dispatch)}", f"Yuborildi: {s.total - len(s.failed)} / {s.total}"]
    if dispatch.kind == "meeting":
        lines.append(f"✅ Keladi ({len(s.attending)}): " + (", ".join(s.attending) or "—"))
        lines.append(f"❌ Kela olmaydi ({len(s.declined)}):")
        lines += [f"  • {n} — {r or 'sabab yozilmagan'}" for n, r in s.declined] or ["  —"]
    elif dispatch.kind == "question":
        lines.append(f"💬 Javob berdi ({len(s.answered)}):")
        lines += [f"  • {n} — {r}" for n, r in s.answered] or ["  —"]
    else:
        lines.append(f"✅ Qabul qildi ({len(s.accepted)}): " + (", ".join(s.accepted) or "—"))
    lines.append(f"⏳ Javob bermagan ({len(s.waiting)}): " + (", ".join(s.waiting) or "—"))
    if s.failed:
        lines.append(f"⚠️ Yetkazilmadi ({len(s.failed)}): " + ", ".join(n for n, _ in s.failed))
    return "\n".join(lines)


def spoken_report(dispatch: Dispatch, s: Summary) -> str:
    parts = [f"{_about(dispatch)} bo'yicha hisobot."]
    if dispatch.kind == "meeting":
        parts.append(f"{len(s.attending)} kishi keladi.")
        if s.declined:
            reasons = "; ".join(f"{n}: {r or 'sabab yozilmagan'}" for n, r in s.declined)
            parts.append(f"{len(s.declined)} kishi kela olmaydi. {reasons}.")
    elif dispatch.kind == "question":
        parts.append(f"{len(s.answered)} kishi javob berdi.")
        parts += [f"{n}: {r}." for n, r in s.answered]
    else:
        parts.append(f"{len(s.accepted)} kishi topshiriqni qabul qildi.")
    if s.waiting:
        parts.append(f"{len(s.waiting)} kishi hali javob bermagan: {', '.join(s.waiting)}.")
    if s.failed:
        parts.append(f"{len(s.failed)} kishiga xabar yetkazilmadi.")
    return " ".join(parts)[:1500]


_RESPONSE_UZ = {
    "attending": "Keladi",
    "declined": "Kela olmaydi",
    "accepted": "Qabul qildi",
    "answered": "Javob berdi",
}


def report_docx(dispatch: Dispatch, rows: list[DispatchDelivery]) -> bytes:
    from docx import Document

    s = summarize(rows)
    doc = Document()
    doc.add_heading("Hisobot: " + (dispatch.title or "Telegram xabari"), level=1)
    kind = KIND_NAMES.get(dispatch.kind, "Topshiriq")
    doc.add_paragraph(f"{kind}: {dispatch.text}")
    if dispatch.when_text:
        doc.add_paragraph(f"Vaqti: {dispatch.when_text}")
    if dispatch.sent_at:
        doc.add_paragraph(f"Yuborilgan: {dispatch.sent_at:%Y-%m-%d %H:%M} (UTC)")
    summary = doc.add_paragraph()
    if dispatch.kind == "meeting":
        summary.add_run(
            f"Keladi: {len(s.attending)}   Kela olmaydi: {len(s.declined)}   "
            f"Javob bermagan: {len(s.waiting)}   Yetkazilmadi: {len(s.failed)}"
        ).bold = True
    elif dispatch.kind == "question":
        summary.add_run(
            f"Javob berdi: {len(s.answered)}   Javob bermagan: {len(s.waiting)}   "
            f"Yetkazilmadi: {len(s.failed)}"
        ).bold = True
    else:
        summary.add_run(
            f"Qabul qildi: {len(s.accepted)}   Javob bermagan: {len(s.waiting)}   "
            f"Yetkazilmadi: {len(s.failed)}"
        ).bold = True
    table = doc.add_table(rows=1, cols=4)
    table.style = "Table Grid"
    headers = ("№", "F.I.Sh.", "Holati", "Sabab / izoh")
    for cell, title in zip(table.rows[0].cells, headers, strict=True):
        cell.text = title
    for number, d in enumerate(rows, start=1):
        if d.status != "sent":
            state, note = "Yetkazilmadi", d.error
        else:
            state = _RESPONSE_UZ.get(d.response or "", "Javob bermagan")
            note = d.reason or ("sabab yozilmagan" if d.response == "declined" else "")
        for cell, value in zip(
            table.add_row().cells, (str(number), d.label, state, note), strict=True
        ):
            cell.text = value
    doc.add_paragraph()
    doc.add_paragraph("Tayyorladi: Hamroh, hokim yordamchisi (avtomatik hisobot).")
    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()


async def send_report(
    db: AsyncSession, dispatch: Dispatch, *, telegram: TelegramClient, voice: Any
) -> dict[str, Any]:
    """Text, voice and a Word file to every chat the owner marked for reports."""
    chats = [c for c in await _report_chats(db, dispatch.user_id) if c.chat_id]
    if not chats:
        raise DispatchError(
            "no_report_chat",
            "No Telegram chat is marked to receive reports. Mark the owner's own Telegram "
            'on the JARVIS page ("Hisobotlar shu yerga").',
        )
    rows = await deliveries(db, dispatch.id)
    s = summarize(rows)
    text = report_text(dispatch, s)
    document = report_docx(dispatch, rows)
    audio, mime, voice_error = await _synthesize(voice, spoken_report(dispatch, s))
    results: list[dict[str, Any]] = []
    for chat in chats:
        assert chat.chat_id is not None
        row: dict[str, Any] = {"label": chat.label, "text": False, "voice": False, "file": False}
        try:
            await send_text(telegram, chat.chat_id, text)
            row["text"] = True
            if audio is not None:
                await send_voice(
                    telegram, chat.chat_id, caption=VOICE_LABEL, audio=audio,
                    mime_type=mime or "audio/mpeg",
                    file_name="hisobot.ogg" if "ogg" in (mime or "") else "hisobot.mp3",
                )  # fmt: skip
                row["voice"] = True
            await send_file(
                telegram, chat.chat_id, document, "hisobot.docx", DOCX_MIME, "📄 Hisobot (Word)"
            )
            row["file"] = True
        except TelegramError as exc:
            row["error"] = exc.message[:200]
        results.append(row)
    audit(
        db, dispatch.user_id, "dispatch.report", "dispatch", dispatch.id,
        {"chats": len(chats), "ok": sum(1 for r in results if r["file"])},
    )  # fmt: skip
    await db.flush()
    return {"chats": results, "voice_error": voice_error, "summary": text}


def dispatch_out(dispatch: Dispatch, rows: list[DispatchDelivery]) -> dict[str, Any]:
    s = summarize(rows)
    return {
        "id": str(dispatch.id),
        "kind": dispatch.kind,
        "title": dispatch.title,
        "text": dispatch.text,
        "when_text": dispatch.when_text,
        "place": dispatch.place,
        "status": dispatch.status,
        "voice": dispatch.voice,
        "voice_error": dispatch.voice_error,
        "sent_at": dispatch.sent_at.isoformat() if dispatch.sent_at else None,
        "preview": message_text(dispatch),
        "recipients": [
            {
                "label": d.label,
                "status": d.status,
                "response": d.response,
                "reason": d.reason,
                "error": d.error or None,
            }
            for d in rows
        ],
        "counts": {
            "total": s.total,
            "attending": len(s.attending),
            "declined": len(s.declined),
            "accepted": len(s.accepted),
            "answered": len(s.answered),
            "waiting": len(s.waiting),
            "failed": len(s.failed),
        },
    }


def client_for(services: Any) -> TelegramClient | None:
    """The bot client (a test can put one on services.district_telegram), or None without
    a configured bot token."""
    if services.district_telegram is not None:
        return services.district_telegram  # type: ignore[no-any-return]
    token = services.settings.telegram_bot_token
    value = token.get_secret_value().strip() if token else ""
    return TelegramClient(value) if value else None
