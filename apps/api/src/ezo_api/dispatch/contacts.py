"""The owner's Telegram contacts: an imported list (name, position, groups, phone) and linking
by phone through one shared invite link.

Linking: the owner shares one bot link (`t.me/<bot>?start=j<code>`) with everyone on the list.
A person opens it and presses "share my number"; Telegram sends their own number (the bot is
told when it is someone else's), and it links them only if it matches a number on the
owner's list. Telegram names and usernames play no part. A number that is not on the list
becomes a "requested" contact that the owner approves or ignores.
"""

from __future__ import annotations

import logging
import re
import secrets
import uuid
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ezo_api.core.text import normalize
from ezo_api.db.base import utcnow
from ezo_api.db.models import TelegramInboxMessage, TelegramInvite, TelegramRecipient
from ezo_api.district.records import RecordsError, phone_of, table_rows
from ezo_api.jarvis.telegram import TelegramClient, TelegramError, send_text
from ezo_api.security.audit import audit

logger = logging.getLogger(__name__)

MAX_CONTACTS = 2_000
_JOIN = re.compile(r"^/start j([0-9a-f]{20})$")
_CONTACT = re.compile(r"^/contact (\d{9,16})$")
SHARE_BUTTON = "📱 Raqamimni yuborish"

_HEADERS: dict[str, tuple[str, ...]] = {
    "name": ("f.i.sh", "fish", "fio", "ф.и.ш", "ф.и.о", "фио", "ism", "ismi", "familiya", "xodim",
             "full name", "name", "имя", "ходим"),
    "position": ("lavozim", "lavozimi", "position", "должность", "лавозим", "vazifasi"),
    "area": ("soha", "sohasi", "yo'nalish", "yo'nalishi", "bo'lim", "mahalla", "mfy", "hudud",
             "сфера", "направление", "отдел", "махалла"),
    "groups": ("guruh", "guruhi", "guruhlar", "group", "groups", "группа", "toifa", "toifasi"),
    "phone": ("telefon", "tel", "phone", "телефон", "тел", "mobile", "raqam", "raqami"),
}  # fmt: skip


class ContactsError(Exception):
    def __init__(self, code: str, message: str, status: int = 422) -> None:
        self.code, self.message, self.status = code, message, status
        super().__init__(message)


@dataclass(frozen=True, slots=True)
class ContactRow:
    name: str
    position: str
    groups: list[str]
    phone: str | None


def _clean(value: Any, limit: int = 160) -> str:
    return " ".join(str(value or "").split())[:limit]


def _field(header: Any) -> str | None:
    norm = normalize(str(header or "")).strip(" :*.")
    if not norm:
        return None
    for name, words in _HEADERS.items():
        if norm in words:
            return name
    for name, words in _HEADERS.items():
        if any(len(w) > 3 and w in norm for w in words):
            return name
    return None


def _phone_cell(value: Any) -> Any:
    # Excel keeps 998901234567 as a number (998901234567.0): drop the ".0" before reading digits.
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return value


_SERIAL = re.compile(r"^\d{1,5}(\.0+)?$")


def _looks_like_person(value: Any) -> bool:
    """ "Eshmurodov Jo'rabek Rustamovich": two to six words of letters, no digits."""
    text = _clean(value)
    words = text.split()
    return (
        2 <= len(words) <= 6
        and not any(ch.isdigit() for ch in text)
        and all(any(ch.isalpha() for ch in word) for word in words)
    )


def _looks_like_phone(value: Any) -> bool:
    return phone_of(_phone_cell(value)) is not None


def _plain_text(value: Any) -> bool:
    text = _clean(value)
    return bool(text) and not any(ch.isdigit() for ch in text)


def _share(rows: list[list[Any]], column: int, test: Any) -> float:
    cells = [row[column] for row in rows if column < len(row) and _clean(row[column])]
    return sum(1 for cell in cells if test(cell)) / len(cells) if cells else 0.0


def _by_content(rows: list[list[Any]], mapping: dict[int, str]) -> dict[int, str]:
    """Header cells sometimes stand over the wrong columns (a list where every title is shifted
    by one: "F.I.Sh." over the row numbers, "Telefon" over the names). The values decide: the
    column of phone numbers is the phone, the column of full names is the name."""
    sample = rows[:200]
    width = max((len(row) for row in sample), default=0)
    fixed = dict(mapping)
    phones = {i: _share(sample, i, _looks_like_phone) for i in range(width)}
    phone_at = next((i for i, f in fixed.items() if f == "phone"), None)
    if width and (phone_at is None or phones[phone_at] < 0.5):
        best = max(range(width), key=lambda i: phones[i])
        if phones[best] >= 0.5:
            fixed = {i: f for i, f in fixed.items() if f != "phone" and i != best}
            fixed[best] = "phone"
    people = {i: _share(sample, i, _looks_like_person) for i in range(width)}
    name_at = next((i for i, f in fixed.items() if f == "name"), None)
    if width and (name_at is None or people[name_at] < 0.5):
        others = [i for i in range(width) if fixed.get(i) != "phone"]
        person = max(others, key=lambda i: people[i]) if others else None
        if person is not None and people[person] >= 0.5:
            fixed = {i: f for i, f in fixed.items() if f != "name" and i != person}
            fixed[person] = "name"
    # A titled-wrong column of words ("Avoqli", "Bog'chakalon": the mahalla) is kept as the
    # person's area when nothing else says what they do.
    if not {"position", "area"} & set(fixed.values()):
        for i in range(width):
            if i not in fixed and _share(sample, i, _plain_text) >= 0.8:
                fixed[i] = "area"
                break
    return dict(sorted(fixed.items()))


def split_groups(value: Any) -> list[str]:
    out: list[str] = []
    for part in re.split(r"[,;/\n]+", str(value or "")):
        group = _clean(part, 60)
        if group and normalize(group) not in {normalize(g) for g in out}:
            out.append(group)
    return out[:10]


def parse_contacts(data: bytes, filename: str) -> list[ContactRow]:
    try:
        rows = table_rows(data, filename)
    except RecordsError as exc:
        raise ContactsError(exc.code, exc.message) from exc
    header_at, mapping = -1, {}
    for index, row in enumerate(rows[:10]):
        found = {i: f for i, cell in enumerate(row) if (f := _field(cell))}
        if "name" in found.values() and len(set(found.values())) >= 2:
            header_at, mapping = index, found
            break
    if header_at < 0:
        # No header at all: a plain list of names and numbers still reads by its values.
        mapping = _by_content(rows, {})
        if not {"name", "phone"} <= set(mapping.values()):
            raise ContactsError(
                "no_header",
                "The table needs a header row: F.I.Sh. and at least one of Lavozim, Guruh, "
                "Telefon.",
            )
    else:
        mapping = _by_content(rows[header_at + 1 :], mapping)
    out: list[ContactRow] = []
    for row in rows[header_at + 1 : header_at + 1 + MAX_CONTACTS]:
        values: dict[str, Any] = {}
        for i, name in mapping.items():
            if i < len(row) and name not in values:
                values[name] = row[i]
        full_name = _clean(values.get("name"))
        if not full_name:
            continue
        position, area = _clean(values.get("position")), _clean(values.get("area"))
        if area and normalize(area) not in normalize(position):
            position = f"{position} ({area})" if position else area
        out.append(
            ContactRow(
                name=full_name,
                position=position[:160],
                groups=split_groups(values.get("groups")),
                phone=phone_of(_phone_cell(values.get("phone"))),
            )
        )
    if out and sum(1 for row in out if _SERIAL.match(row.name)) * 2 > len(out):
        # Row numbers are never names: refuse rather than fill the list with "1.0", "2.0"...
        raise ContactsError(
            "bad_columns",
            "The F.I.Sh. column holds row numbers, not names. Check the column titles.",
        )
    return out


async def import_contacts(
    db: AsyncSession, user_id: uuid.UUID, rows: list[ContactRow]
) -> dict[str, int]:
    """Adds or updates contacts: matched by phone, else by name. Never unlinks anyone."""
    existing = list(
        await db.scalars(select(TelegramRecipient).where(TelegramRecipient.user_id == user_id))
    )
    by_phone = {r.phone: r for r in existing if r.phone}
    by_name = {normalize(r.label): r for r in existing}
    created = updated = 0
    touched: set[int] = set()
    for row in rows:
        person = by_phone.get(row.phone) if row.phone else None
        if person is None:
            # The same name is the same person unless the numbers differ, or the name already
            # appeared earlier in this file (two namesakes).
            namesake = by_name.get(normalize(row.name))
            if (
                namesake is not None
                and id(namesake) not in touched
                and not (row.phone and namesake.phone and namesake.phone != row.phone)
            ):
                person = namesake
        if person is None:
            label, n = row.name, 2
            while normalize(label) in by_name:  # two people with the same name
                label, n = f"{row.name} ({n})", n + 1
            person = TelegramRecipient(
                user_id=user_id, label=label[:160], status="pending", groups=[], position=""
            )
            db.add(person)
            by_name[normalize(label)] = person
            created += 1
        else:
            updated += 1
        touched.add(id(person))
        if row.position:
            person.position = row.position
        if row.groups:
            person.groups = sorted(
                {*(person.groups or []), *row.groups}, key=lambda g: normalize(g)
            )
        if row.phone:
            person.phone = row.phone
            by_phone[row.phone] = person
    await db.flush()
    audit(db, user_id, "telegram.contacts_import", "telegram", None,
          {"rows": len(rows), "created": created, "updated": updated})  # fmt: skip
    with_phone = sum(1 for row in rows if row.phone)
    return {
        "rows": len(rows),
        "created": created,
        "updated": updated,
        "with_phone": with_phone,
        "without_phone": len(rows) - with_phone,
    }


async def invite_code(
    db: AsyncSession, user_id: uuid.UUID, *, create: bool = False, renew: bool = False
) -> str | None:
    """The owner's invite code; `create` makes one when there is none, `renew` replaces it
    (the old link then stops working)."""
    invite = await db.scalar(select(TelegramInvite).where(TelegramInvite.user_id == user_id))
    if invite is not None and not renew:
        return invite.code
    if invite is None and not (create or renew):
        return None
    code = secrets.token_hex(10)
    if invite is None:
        db.add(TelegramInvite(user_id=user_id, code=code))
    else:
        invite.code = code
    await db.flush()
    audit(db, user_id, "telegram.invite_renew" if renew else "telegram.invite_create",
          "telegram", None, {})  # fmt: skip
    return code


async def _invite(db: AsyncSession, code: str) -> TelegramInvite | None:
    return await db.scalar(select(TelegramInvite).where(TelegramInvite.code == code))


async def _reply(client: TelegramClient | None, chat_id: str, text: str, **kw: Any) -> None:
    if client is None:
        return
    try:
        await send_text(client, chat_id, text, **kw)
    except TelegramError as exc:
        logger.warning("Contacts reply failed: %s", exc.message)


async def handle(
    db: AsyncSession, client: TelegramClient | None, message: TelegramInboxMessage
) -> bool:
    """`/start j<code>`, a shared phone number, or someone else's number. True if handled."""
    text = message.text
    join = _JOIN.match(text)
    if join:
        invite = await _invite(db, join.group(1))
        message.processed_at = utcnow()
        if invite is None:
            message.outcome = "join_unknown"
            await _reply(client, message.chat_id, "Bu havola eskirgan. Yangi havolani so‘rang.")
            return True
        message.outcome = "join_start"
        await _reply(
            client, message.chat_id,
            "Assalomu alaykum! Bu hokimlikning Hamroh yordamchisi boti. Topshiriq va yig‘ilish "
            "xabarlarini olish uchun pastdagi tugma orqali telefon raqamingizni yuboring.",
            ask_contact=SHARE_BUTTON,
        )  # fmt: skip
        return True
    if text == "/contact-other":
        message.processed_at, message.outcome = utcnow(), "contact_other"
        await _reply(
            client, message.chat_id,
            "Iltimos, o‘zingizning raqamingizni pastdagi tugma orqali yuboring.",
            ask_contact=SHARE_BUTTON,
        )  # fmt: skip
        return True
    shared = _CONTACT.match(text)
    if not shared:
        return False
    message.processed_at = utcnow()
    started = await db.scalar(
        select(TelegramInboxMessage.text)
        .where(
            TelegramInboxMessage.chat_id == message.chat_id,
            TelegramInboxMessage.text.like("/start j%"),
            TelegramInboxMessage.received_at > utcnow() - timedelta(days=7),
        )
        .order_by(TelegramInboxMessage.update_id.desc())
        .limit(1)
    )
    code = _JOIN.match(started or "")
    invite = await _invite(db, code.group(1)) if code else None
    if invite is None:
        message.outcome = "contact_no_invite"
        await _reply(client, message.chat_id, "Avval hokimlik bergan havolani oching.")
        return True
    await _link(db, client, message, invite.user_id, phone_of(shared.group(1)))
    return True


async def _link(
    db: AsyncSession,
    client: TelegramClient | None,
    message: TelegramInboxMessage,
    user_id: uuid.UUID,
    phone: str | None,
) -> None:
    person = (
        await db.scalar(
            select(TelegramRecipient).where(
                TelegramRecipient.user_id == user_id,
                TelegramRecipient.phone == phone,
                TelegramRecipient.status != "revoked",
            )
        )
        if phone
        else None
    )
    if person is not None and person.status != "requested":
        person.status, person.chat_id = "verified", message.chat_id
        person.telegram_name, person.verified_at = message.sender_name or None, utcnow()
        person.link_code_sha256 = person.link_expires_at = None
        message.outcome = "contact_linked"
        audit(db, user_id, "telegram.contact_linked", "telegram_recipient", person.id,
              {"label": person.label})  # fmt: skip
        await db.flush()
        role = f" — {person.position}" if person.position else ""
        await _reply(
            client, message.chat_id,
            f"✅ Ulandingiz: {person.label}{role}.\nEndi topshiriq va yig‘ilish xabarlari shu "
            "yerga keladi.",
            remove_keyboard=True,
        )  # fmt: skip
        return
    # Not on the list: the owner decides. Nothing is sent to this chat until then.
    if person is None:
        label = f"{message.sender_name or 'Telegram'} (+{phone or '?'})"[:160]
        taken = await db.scalar(
            select(TelegramRecipient.id).where(
                TelegramRecipient.user_id == user_id, TelegramRecipient.label == label
            )
        )
        if taken is None:
            db.add(
                TelegramRecipient(
                    user_id=user_id, label=label, status="requested", chat_id=message.chat_id,
                    telegram_name=message.sender_name or None, phone=phone, groups=[],
                    position="",
                )
            )  # fmt: skip
    message.outcome = "contact_requested"
    await db.flush()
    await _reply(
        client, message.chat_id,
        "Raqamingiz hokimlik ro‘yxatida topilmadi. So‘rovingiz yuborildi; tasdiqlangach xabar "
        "olasiz.",
        remove_keyboard=True,
    )  # fmt: skip
