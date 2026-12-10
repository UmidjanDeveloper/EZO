"""Telegram contacts: the imported staff list, joining by one's own phone number through the
owner's invite link, and choosing people by name, position or group in chat.

All phone numbers here are made up (998 90 000 00 0X).
"""

from __future__ import annotations

import io
import json
from typing import Any

from fastapi import FastAPI
from httpx import AsyncClient
from openpyxl import Workbook
from sqlalchemy import select

from ezo_api.db.models import TelegramRecipient
from ezo_api.dispatch.contacts import parse_contacts
from tests.fakes import FakeProvider
from tests.integration import test_dispatch as base
from tests.integration.helpers import stream_chat
from tests.integration.test_dispatch import FakeBot, webhook

# The dispatch tests' fixtures: the app with a fake Telegram bot and voice.
api, bot, dispatch_app, tts = base.api, base.bot, base.dispatch_app, base.tts

ALIYEV, KARIMOVA, TOSHEV, NAZAROV = "201", "202", "203", "204"


def staff_xlsx() -> bytes:
    book = Workbook()
    sheet = book.active
    assert sheet is not None
    sheet.append(["Xatirchi tuman hokimligi xodimlari"])
    sheet.append(["F.I.Sh.", "Lavozimi", "Sohasi", "Guruh", "Telefon"])
    sheet.append(["Aliyev Madamin", "Hokim o'rinbosari", "Bandlik", "Rahbariyat", 998900000001])
    sheet.append(["Karimova Dilnoza", "Hokim yordamchisi", "Yangiobod MFY",
                  "Hokim yordamchilari", "+998 90 000 00 02"])  # fmt: skip
    sheet.append(["Toshev Botir", "Hokim yordamchisi", "Navbahor MFY",
                  "Hokim yordamchilari, Yoshlar", "90 000 00 03"])  # fmt: skip
    sheet.append(["Nazarov Sardor", "Hokim yordamchisi", "Bog'ishamol MFY",
                  "Hokim yordamchilari", "998900000004"])  # fmt: skip
    sheet.append(["Aliyev Madamin", "Hokim o'rinbosari", "Qurilish", "Rahbariyat",
                  "998900000005"])  # fmt: skip
    sheet.append([None, None, None, None, None])
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def test_parse_contacts_reads_uzbek_headers_area_groups_and_phones() -> None:
    rows = parse_contacts(staff_xlsx(), "xodimlar.xlsx")
    assert [r.name for r in rows][:2] == ["Aliyev Madamin", "Karimova Dilnoza"]
    assert rows[0].position == "Hokim o'rinbosari (Bandlik)"
    assert rows[0].phone == "998900000001"  # an Excel number cell
    assert rows[2].groups == ["Hokim yordamchilari", "Yoshlar"]
    assert [r.phone for r in rows[1:4]] == ["998900000002", "998900000003", "998900000004"]
    assert len(rows) == 5  # the blank row is skipped


def contact(update_id: int, chat: str, phone: str, *, own: bool = True) -> dict[str, Any]:
    sender = {"id": int(chat), "first_name": "T" + chat}
    return {
        "update_id": update_id,
        "message": {
            "message_id": update_id, "date": 1_800_000_000, "from": sender,
            "chat": {"id": int(chat), "type": "private"},
            "contact": {"phone_number": phone, "first_name": "X",
                        "user_id": int(chat) if own else 999},
        },
    }  # fmt: skip


def start(update_id: int, chat: str, payload: str) -> dict[str, Any]:
    return {
        "update_id": update_id,
        "message": {"message_id": update_id, "date": 1_800_000_000, "text": f"/start {payload}",
                    "chat": {"id": int(chat), "type": "private"},
                    "from": {"id": int(chat), "first_name": "T" + chat}},
    }  # fmt: skip


async def people(app: FastAPI) -> dict[str, TelegramRecipient]:
    async with app.state.services.db.sessionmaker() as session:
        rows = (await session.scalars(select(TelegramRecipient))).all()
    return {r.label: r for r in rows}


async def import_and_join(api: AsyncClient, bot: FakeBot) -> None:
    await api.get("/api/me")
    imported = await api.post(
        "/api/jarvis/telegram/contacts/import",
        files={"file": ("xodimlar.xlsx", staff_xlsx(), "application/octet-stream")},
    )
    assert imported.status_code == 200, imported.text
    assert imported.json() == {
        "rows": 5,
        "created": 5,
        "updated": 0,
        "with_phone": 5,
        "without_phone": 0,
    }
    assert (await api.get("/api/jarvis/telegram/invite")).json() == {"link": None}
    link = (await api.post("/api/jarvis/telegram/invite", json={})).json()["link"]
    assert link.startswith("https://t.me/ezo_test_bot?start=j")
    assert (await api.get("/api/jarvis/telegram/invite")).json()["link"] == link
    payload = link.split("start=")[1]
    update = 10
    for chat, phone in ((ALIYEV, "998900000001"), (KARIMOVA, "+998900000002"),
                        (TOSHEV, "998900000003")):  # fmt: skip
        update += 2
        assert await webhook(api, start(update, chat, payload)) == 200
        assert await webhook(api, contact(update + 1, chat, phone)) == 200


async def test_import_invite_and_join_by_own_phone_number(
    api: AsyncClient, dispatch_app: FastAPI, bot: FakeBot
) -> None:
    await import_and_join(api, bot)
    # The invite asks for the number with Telegram's "share my number" button.
    ask = bot.of("sendMessage", ALIYEV)[0]
    keyboard = json.loads(ask["reply_markup"])["keyboard"][0][0]
    assert keyboard == {"text": "📱 Raqamimni yuborish", "request_contact": True}
    linked = bot.of("sendMessage", ALIYEV)[1]["text"]
    assert linked.startswith("✅ Ulandingiz: Aliyev Madamin — Hokim o'rinbosari (Bandlik)")

    found = await people(dispatch_app)
    assert found["Aliyev Madamin"].status == "verified"
    assert found["Aliyev Madamin"].chat_id == ALIYEV
    assert found["Aliyev Madamin (2)"].status == "pending"  # same name, another number
    assert found["Nazarov Sardor"].status == "pending"  # has not joined yet

    # Someone else's contact card links nobody; it only asks for one's own number.
    assert await webhook(api, contact(30, NAZAROV, "998900000004", own=False)) == 200
    assert "o‘zingizning raqamingizni" in bot.of("sendMessage", NAZAROV)[-1]["text"]
    assert (await people(dispatch_app))["Nazarov Sardor"].status == "pending"
    # A number without the invite link first is not accepted either.
    assert await webhook(api, contact(31, "205", "998900000004")) == 200
    assert "havolani oching" in bot.of("sendMessage", "205")[-1]["text"]
    # A number not on the list waits for the owner, who approves it.
    assert await webhook(api, start(32, "206", (await invite_payload(api)))) == 200
    assert await webhook(api, contact(33, "206", "998900000099")) == 200
    assert "ro‘yxatida topilmadi" in bot.of("sendMessage", "206")[-1]["text"]
    listed = (await api.get("/api/jarvis/telegram/recipients")).json()
    [stranger] = [r for r in listed if r["status"] == "requested"]
    assert stranger["phone"] == "998900000099"
    approved = await api.patch(
        f"/api/jarvis/telegram/recipients/{stranger['id']}",
        json={"approve": True, "position": "Ma'naviyat bo'limi", "groups": ["Yoshlar"]},
    )
    assert approved.status_code == 200
    assert approved.json()["status"] == "verified"
    assert approved.json()["groups"] == ["Yoshlar"]

    # Re-importing updates people by phone instead of adding them again.
    again = await api.post(
        "/api/jarvis/telegram/contacts/import",
        files={"file": ("xodimlar.xlsx", staff_xlsx(), "application/octet-stream")},
    )
    assert again.json() == {
        "rows": 5,
        "created": 0,
        "updated": 5,
        "with_phone": 5,
        "without_phone": 0,
    }

    # A renewed link replaces the old one.
    old = await invite_payload(api)
    renewed = (await api.post("/api/jarvis/telegram/invite", json={"renew": True})).json()
    assert old not in renewed["link"]
    assert await webhook(api, start(40, "207", old)) == 200
    assert "eskirgan" in bot.of("sendMessage", "207")[-1]["text"]


async def invite_payload(api: AsyncClient) -> str:
    link = (await api.get("/api/jarvis/telegram/invite")).json()["link"]
    return str(link.split("start=")[1])


def draft_json(**choice: Any) -> str:
    data = {
        "kind": "meeting", "everyone": False, "people": [], "groups": [], "unclear": [],
        "title": "Majlis", "message": "Ertaga soat 9:00 da majlis bo'ladi.", "when": "ertaga 9:00",
        "place": "Hokimiyatda",
    }  # fmt: skip
    data.update(choice)
    return json.dumps(data, ensure_ascii=False)


async def test_chat_chooses_people_by_role_and_group(
    api: AsyncClient, dispatch_app: FastAPI, bot: FakeBot, fake_anthropic: FakeProvider
) -> None:
    await import_and_join(api, bot)

    # By role: the model gets the numbered list and picks the deputy for employment.
    fake_anthropic.replies = [draft_json(kind="task", people=[1]), "Yuboraymi?"]
    events = await stream_chat(api, message="Bandlik bo'yicha o'rinbosarimga ayt, hisobot bersin")
    extract = fake_anthropic.requests[0].system or ""
    assert "1. Aliyev Madamin — Hokim o'rinbosari (Bandlik) [Rahbariyat]" in extract
    assert (
        "2. Aliyev Madamin (2) — Hokim o'rinbosari (Qurilish) [Rahbariyat] (Telegram: not linked)"
        in extract
    )
    assert "Groups: Hokim yordamchilari, Rahbariyat, Yoshlar" in extract
    [card] = events[-1][1]["message"]["metadata"]["dispatches"]
    assert [r["label"] for r in card["recipients"]] == ["Aliyev Madamin"]
    readback = fake_anthropic.requests[-1].system or ""
    assert "Aliyev Madamin (Hokim o'rinbosari (Bandlik))ga topshiriqni yuboraymi" in readback

    # By group: everyone in it who is linked; who is not linked is named, not sent to.
    fake_anthropic.replies = [draft_json(groups=["hokim yordamchilari"]), "Yuboraymi?"]
    events = await stream_chat(api, message="Hokim yordamchilariga ertaga majlis bo'lishini ayt")
    [card] = events[-1][1]["message"]["metadata"]["dispatches"]
    assert sorted(r["label"] for r in card["recipients"]) == ["Karimova Dilnoza", "Toshev Botir"]
    readback = fake_anthropic.requests[-1].system or ""
    assert "«Hokim yordamchilari» guruhiga (3 kishi) yig'ilish xabarini yuboraymi" in readback
    assert "Telegramga ulanmagan, ularga bormaydi: Nazarov Sardor" in readback

    # Two people fit: Hamroh asks instead of guessing, and prepares nothing.
    fake_anthropic.replies = [
        draft_json(unclear=[{"said": "Madaminga", "options": [1, 2]}]),
        "Qaysi Madamin?",
    ]
    events = await stream_chat(api, message="Madaminga ayt ertaga kelsin")
    assert "dispatches" not in events[-1][1]["message"]["metadata"]
    question = fake_anthropic.requests[-1].system or ""
    assert "“Madaminga”: could be Aliyev Madamin — Hokim o'rinbosari (Bandlik)" in question
    assert "never guess" in question

    # Numbers or groups that are not on the list never reach anyone.
    fake_anthropic.replies = [draft_json(people=[77], groups=["Sportchilar"]), "?"]
    events = await stream_chat(api, message="Sportchilarga ayt ertaga kelsin")
    assert "dispatches" not in events[-1][1]["message"]["metadata"]
    assert "«Sportchilar» guruhi" in (fake_anthropic.requests[-1].system or "")
    assert bot.of("sendVoice") == []


def test_selection_keeps_the_owners_chat_out_of_everyone_but_not_out_of_names() -> None:
    from ezo_api.dispatch.service import Contact, select_people

    def person(label: str, reports: bool = False) -> TelegramRecipient:
        return TelegramRecipient(
            label=label, status="verified", chat_id="1", receives_reports=reports,
            position="", groups=[],
        )  # fmt: skip

    contacts = [Contact(1, person("Umidjon", reports=True), ["Umidjon"]),
                Contact(2, person("Botir"), ["Botir"])]  # fmt: skip
    everyone = select_people(contacts, numbers=[], groups=[], everyone=True)
    assert [p.label for p in everyone.recipients] == ["Botir"]
    named = select_people(contacts, numbers=[1], groups=[], everyone=False)
    assert [p.label for p in named.recipients] == ["Umidjon"]
