"""Telegram dispatches end to end: draft and read-back in chat, "ha" sends text + one voice note,
buttons and decline reasons through the webhook, the answers summary and the Telegram report.

Telegram and the voice provider are fakes (no real messages, no paid calls)."""

from __future__ import annotations

import io
import json
import uuid
from collections.abc import AsyncIterator
from typing import Any

import httpx
import pytest
from docx import Document
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from ezo_api.db.models import (
    Dispatch,
    DispatchDelivery,
    TelegramInboxMessage,
    TelegramRecipient,
    User,
)
from ezo_api.dispatch.service import report_docx, voice_text
from ezo_api.jarvis.telegram import TelegramClient
from ezo_api.main import create_app
from ezo_api.providers.base import ModelProvider
from ezo_api.voice.service import VoiceService
from tests.conftest import make_settings
from tests.fakes import FakeProvider, FakeVoice
from tests.integration.helpers import stream_chat

SECRET = "test-webhook-secret-0123456789"
MADAMIN, BOTIR, OWNER = "111", "222", "999"


class FakeBot:
    """Telegram Bot API: records every call; confirms sends for the chat they were sent to."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, dict[str, str], bytes]] = []
        self.next_id = 500

    def of(self, method: str, chat: str | None = None) -> list[dict[str, str]]:
        return [
            form for m, form, _ in self.calls
            if m == method and (chat is None or form.get("chat_id") == chat)
        ]  # fmt: skip

    def raw(self, method: str) -> list[bytes]:
        return [body for m, _, body in self.calls if m == method]

    def handler(self, request: httpx.Request) -> httpx.Response:
        method = request.url.path.rsplit("/", 1)[1]
        body = request.content
        if request.headers.get("content-type", "").startswith("multipart/"):
            form = _multipart_fields(request)
        else:
            form = dict(httpx.QueryParams(body.decode()))
        self.calls.append((method, form, body))
        self.next_id += 1
        chat = {"id": int(form["chat_id"])} if "chat_id" in form else {}
        if method == "sendMessage":
            return _ok({"message_id": self.next_id, "chat": chat, "date": 1})
        if method == "sendVoice":
            return _ok({"message_id": self.next_id, "chat": chat, "voice": {"file_id": "VOICE-1"}})
        if method == "sendDocument":
            return _ok({"message_id": self.next_id, "chat": chat, "document": {"file_id": "D"}})
        if method in ("answerCallbackQuery", "editMessageReplyMarkup", "setWebhook"):
            return _ok(True)
        if method == "getMe":
            return _ok({"id": 1, "is_bot": True, "username": "ezo_test_bot"})
        if method == "getWebhookInfo":
            return _ok({"url": "https://x", "pending_update_count": 0})
        return httpx.Response(404, json={"ok": False, "description": "unknown"})


def _ok(result: Any) -> httpx.Response:
    return httpx.Response(200, json={"ok": True, "result": result})


def _multipart_fields(request: httpx.Request) -> dict[str, str]:
    boundary = request.headers["content-type"].split("boundary=")[1].encode()
    fields: dict[str, str] = {}
    for part in request.content.split(b"--" + boundary):
        head, _, value = part.partition(b"\r\n\r\n")
        if b'name="' not in head:
            continue
        name = head.split(b'name="')[1].split(b'"')[0].decode()
        if b"filename=" in head:
            fields[name] = "<file " + head.split(b'filename="')[1].split(b'"')[0].decode() + ">"
        else:
            fields[name] = value.rstrip(b"\r\n").decode()
    return fields


@pytest.fixture
def bot() -> FakeBot:
    return FakeBot()


@pytest.fixture
def tts() -> FakeVoice:
    return FakeVoice("elevenlabs")


@pytest.fixture
def dispatch_app(
    database_url: str, providers: dict[str, ModelProvider], bot: FakeBot, tts: FakeVoice
) -> FastAPI:
    settings = make_settings(
        database_url, EZO_TELEGRAM_BOT_TOKEN="123:test", EZO_TELEGRAM_WEBHOOK_SECRET=SECRET
    )
    app = create_app(settings, providers=providers)
    app.state.services.district_telegram = TelegramClient(
        "123:test", transport=httpx.MockTransport(bot.handler)
    )
    app.state.services.voice = VoiceService(tts=[tts])
    return app


@pytest.fixture
async def api(dispatch_app: FastAPI) -> AsyncIterator[AsyncClient]:
    async with AsyncClient(transport=ASGITransport(app=dispatch_app), base_url="http://test") as ac:
        yield ac
    await dispatch_app.state.services.db.dispose()


async def link_people(app: FastAPI, *, owner_reports: bool = True) -> None:
    await (
        await AsyncClient(transport=ASGITransport(app=app), base_url="http://test").get("/api/me")
    ).aread()  # creates the local user
    async with app.state.services.db.sessionmaker() as session:
        user = await session.scalar(select(User).limit(1))
        assert user is not None
        for label, chat in (("Madamin", MADAMIN), ("Botir", BOTIR)):
            session.add(
                TelegramRecipient(user_id=user.id, label=label, status="verified", chat_id=chat)
            )
        session.add(
            TelegramRecipient(
                user_id=user.id, label="Men (hokim)", status="verified", chat_id=OWNER,
                receives_reports=owner_reports,
            )
        )  # fmt: skip
        session.add(TelegramRecipient(user_id=user.id, label="Kutilmoqda", status="pending"))
        await session.commit()


def meeting_json(**extra: Any) -> str:
    data = {
        "kind": "meeting", "everyone": True, "recipients": [],
        "title": "Ertangi yig'ilish",
        "message": "Ertaga soat 10:00 da hokimlikda yig'ilish bo'ladi.",
        "when": "ertaga soat 10:00", "place": "Hokimiyatda",
    }  # fmt: skip
    data.update(extra)
    return json.dumps(data, ensure_ascii=False)


async def webhook(api: AsyncClient, update: dict[str, Any], secret: str = SECRET) -> int:
    response = await api.post(
        "/api/telegram/webhook",
        json=update,
        headers={"X-Telegram-Bot-Api-Secret-Token": secret},
    )
    return response.status_code


def press(update_id: int, chat: str, data: str) -> dict[str, Any]:
    return {
        "update_id": update_id,
        "callback_query": {
            "id": f"cb{update_id}", "data": data, "from": {"first_name": "X"},
            "message": {"message_id": 1, "date": 1_800_000_000,
                        "chat": {"id": int(chat), "type": "private"}},
        },
    }  # fmt: skip


def text_update(update_id: int, chat: str, text: str) -> dict[str, Any]:
    return {
        "update_id": update_id,
        "message": {"message_id": update_id, "date": 1_800_000_000, "text": text,
                    "chat": {"id": int(chat), "type": "private"}, "from": {"first_name": "Y"}},
    }  # fmt: skip


async def deliveries(app: FastAPI) -> dict[str, DispatchDelivery]:
    async with app.state.services.db.sessionmaker() as session:
        rows = (await session.scalars(select(DispatchDelivery))).all()
        return {d.label: d for d in rows}


async def test_meeting_draft_read_back_then_ha_sends_text_and_one_voice(
    api: AsyncClient,
    dispatch_app: FastAPI,
    bot: FakeBot,
    tts: FakeVoice,
    fake_anthropic: FakeProvider,
) -> None:
    await link_people(dispatch_app)
    fake_anthropic.replies = [meeting_json(), "Yuboraymi?"]
    events = await stream_chat(api, message="Ertaga soat 10 da yig'ilish haqida barchaga xabar ber")
    assert events[0][1]["agent"] == "chancery"
    [card] = events[-1][1]["message"]["metadata"]["dispatches"]
    assert card["status"] == "draft" and card["kind"] == "meeting"
    # Everyone linked, except the owner's own report chat and people not yet linked.
    assert sorted(r["label"] for r in card["recipients"]) == ["Botir", "Madamin"]
    system = fake_anthropic.requests[-1].system or ""
    # Only a short question: the card already shows the full text.
    assert (
        "“Barcha ulangan xodimlarga (2 kishi) yig'ilish xabarini yuboraymi — ertaga soat 10:00, "
        "Hokimiyatda? Telegramga ulanmagan, ularga bormaydi: Kutilmoqda.”" in system
    )
    assert "Ertaga soat 10:00 da hokimlikda" not in system and "tugma" not in system
    assert "NOTHING is sent yet" in system
    assert bot.calls == [] and tts.calls == []  # a draft sends nothing and synthesizes nothing

    fake_anthropic.replies = ["Yuborildi."]
    events = await stream_chat(
        api, message="Ha, yubor", conversation_id=events[0][1]["conversation_id"]
    )
    assert events[0][1]["agent"] == "chancery"
    [card] = events[-1][1]["message"]["metadata"]["dispatches"]
    assert card["status"] == "sent" and card["voice"] == "sent"
    assert card["counts"] == {
        "total": 2, "attending": 0, "declined": 0, "accepted": 0, "answered": 0, "waiting": 2,
        "failed": 0,
    }  # fmt: skip
    texts = bot.of("sendMessage")
    assert sorted(t["chat_id"] for t in texts) == sorted([MADAMIN, BOTIR])
    for message in texts:
        assert message["text"].startswith(
            "📅 Xatirchi tumani hokimining yig'ilish haqidagi xabari: Ertangi yig'ilish"
        )
        assert (
            "— Xatirchi tumani hokimi nomidan, Hamroh yordamchisi orqali yuborildi"
            in message["text"]
        )
        assert "🕒 Vaqti: ertaga soat 10:00" in message["text"]
        keyboard = json.loads(message["reply_markup"])["inline_keyboard"][0]
        assert [b["text"] for b in keyboard] == ["✅ Qatnashaman", "❌ Kela olmayman"]
        assert all(len(b["callback_data"].encode()) <= 64 for b in keyboard)
    voices = bot.of("sendVoice")
    assert len(voices) == 2 and len(tts.calls) == 1  # synthesized once
    assert voices[0]["voice"] == "<file ezo.mp3>" and voices[1]["voice"] == "VOICE-1"
    assert all(v["caption"] == "🔊 Hamroh yordamchisi ovozi (sun'iy)" for v in voices)
    assert "delivered to 2 of 2" in (fake_anthropic.requests[-1].system or "")

    # The card's button cannot send it a second time.
    again = await api.post(f"/api/dispatches/{card['id']}/send")
    assert again.status_code == 409 and again.json()["error"]["code"] == "already_handled"
    assert len(bot.of("sendMessage")) == 2


async def test_live_voice_order_that_repeats_the_draft_sends_it(
    api: AsyncClient, dispatch_app: FastAPI, bot: FakeBot, fake_anthropic: FakeProvider
) -> None:
    """Live Talk passes "ha" on as "...ga xabar yuborilsin: <the same text>": that sends."""
    await link_people(dispatch_app)
    fake_anthropic.replies = [meeting_json(), "Yuboraymi?"]
    events = await stream_chat(api, message="Ertaga soat 10 da yig'ilish haqida barchaga xabar ber")
    conversation = events[0][1]["conversation_id"]
    [draft] = events[-1][1]["message"]["metadata"]["dispatches"]

    fake_anthropic.replies = ["Yuborildi."]
    events = await stream_chat(
        api,
        message="Barchaga xabar yuborilsin: ertaga soat 10:00 da Hokimiyatda yig'ilish.",
        conversation_id=conversation,
    )
    assert events[0][1]["agent"] == "chancery"
    [card] = events[-1][1]["message"]["metadata"]["dispatches"]
    assert card["id"] == draft["id"] and card["status"] == "sent"
    assert len(bot.of("sendMessage")) == 2
    assert len(fake_anthropic.requests) == 3  # no second extraction: nothing new was drafted


async def test_a_new_request_replaces_the_unsent_draft(
    api: AsyncClient, dispatch_app: FastAPI, bot: FakeBot, fake_anthropic: FakeProvider
) -> None:
    await link_people(dispatch_app)
    fake_anthropic.replies = [meeting_json(), "Yuboraymi?"]
    events = await stream_chat(api, message="Ertaga soat 10 da yig'ilish haqida barchaga xabar ber")
    conversation = events[0][1]["conversation_id"]
    [first] = events[-1][1]["message"]["metadata"]["dispatches"]

    later = meeting_json(message="Ertaga soat 15:00 da hokimlikda yig'ilish bo'ladi.", when="15:00")
    fake_anthropic.replies = [later, "Yuboraymi?"]
    events = await stream_chat(
        api,
        message="Yo'q, barchaga ayt: yig'ilish ertaga soat 15 da bo'ladi",
        conversation_id=conversation,
    )
    [second] = events[-1][1]["message"]["metadata"]["dispatches"]
    assert second["id"] != first["id"] and second["status"] == "draft"
    # The old card's "Yuborish" no longer works: one unsent draft per chat.
    assert (await api.get(f"/api/dispatches/{first['id']}")).json()["status"] == "cancelled"
    assert bot.of("sendMessage") == []


async def test_buttons_reason_note_status_and_report(
    api: AsyncClient, dispatch_app: FastAPI, bot: FakeBot, fake_anthropic: FakeProvider
) -> None:
    await link_people(dispatch_app)
    fake_anthropic.replies = [meeting_json(), "Yuboraymi?"]
    events = await stream_chat(api, message="Ertaga yig'ilish haqida barchaga xabar ber")
    [card] = events[-1][1]["message"]["metadata"]["dispatches"]
    sent = await api.post(f"/api/dispatches/{card['id']}/send")
    assert sent.status_code == 200 and sent.json()["status"] == "sent"
    rows = await deliveries(dispatch_app)
    madamin, botir = rows["Madamin"], rows["Botir"]

    # The webhook refuses anyone without Telegram's secret.
    assert await webhook(api, press(1, MADAMIN, f"d:{madamin.id.hex}:y"), secret="wrong") == 401
    assert (await deliveries(dispatch_app))["Madamin"].response is None

    # A button pressed from another chat does not count for that person.
    assert await webhook(api, press(2, "333", f"d:{madamin.id.hex}:n")) == 200
    assert (await deliveries(dispatch_app))["Madamin"].response is None

    assert await webhook(api, press(3, MADAMIN, f"d:{madamin.id.hex}:y")) == 200
    assert (await deliveries(dispatch_app))["Madamin"].response == "attending"
    assert bot.of("answerCallbackQuery")[-1]["callback_query_id"] == "cb3"
    # The message itself now shows the answer, without its buttons.
    [edited] = bot.of("editMessageText", MADAMIN)
    assert edited["text"].endswith(
        "📍 Joyi: Hokimiyatda\n\nIltimos, qatnashishingizni quyidagi "
        "tugma orqali bildiring.\n\n— Xatirchi tumani hokimi nomidan, "
        "Hamroh yordamchisi orqali yuborildi\n\n✅ Javobingiz: qatnashaman"
    )
    assert json.loads(edited["reply_markup"]) == {"inline_keyboard": []}
    assert "Qatnashishingiz qayd etildi" in bot.of("sendMessage", MADAMIN)[-1]["text"]

    assert await webhook(api, press(4, BOTIR, f"d:{botir.id.hex}:n")) == 200
    assert bot.of("sendMessage", BOTIR)[-1]["text"] == "Iltimos, sababini yozib qoldiring."
    assert await webhook(api, text_update(5, BOTIR, "Viloyatda kengashdaman.")) == 200
    botir = (await deliveries(dispatch_app))["Botir"]
    assert botir.response == "declined" and botir.reason == "Viloyatda kengashdaman."
    assert not botir.awaiting_reason
    # The owner's Telegram gets the decline note at once.
    [note] = bot.of("sendMessage", OWNER)
    assert note["text"].startswith("❌ Botir «Ertangi yig'ilish» (ertaga soat 10:00)")
    assert "Sababi: Viloyatda kengashdaman." in note["text"]
    # A later message from Botir is not taken as another reason.
    assert await webhook(api, text_update(6, BOTIR, "Rahmat")) == 200
    assert (await deliveries(dispatch_app))["Botir"].reason == "Viloyatda kengashdaman."

    fake_anthropic.replies = ["1 kishi keladi."]
    await stream_chat(api, message="Yig'ilishga kim keladi?")
    system = fake_anthropic.requests[-1].system or ""
    assert "✅ Keladi (1): Madamin" in system
    assert "• Botir — Viloyatda kengashdaman." in system

    fake_anthropic.replies = ["Hisobot yuborildi."]
    events = await stream_chat(api, message="Yig'ilish hisobotini telegramimga yubor")
    assert events[0][1]["agent"] == "chancery"
    to_owner = [m for m, form, _ in bot.calls if form.get("chat_id") == OWNER]
    assert to_owner[-3:] == ["sendMessage", "sendVoice", "sendDocument"]
    [document] = bot.of("sendDocument", OWNER)
    assert document["document"] == "<file hisobot.docx>"
    assert "report was sent to Telegram (text, voice and Word) for: Men (hokim)" in (
        fake_anthropic.requests[-1].system or ""
    )


async def test_cancel_unknown_person_and_no_report_chat(
    api: AsyncClient, dispatch_app: FastAPI, bot: FakeBot, fake_anthropic: FakeProvider
) -> None:
    await link_people(dispatch_app, owner_reports=False)
    task = json.dumps({
        "kind": "task", "everyone": False, "recipients": ["Madam"], "title": "Hisobot",
        "message": "Bugun kun oxirigacha xatlov hisobotini topshiring.", "when": "bugun",
    })  # fmt: skip
    fake_anthropic.replies = [task, "Yuboraymi?"]
    events = await stream_chat(api, message="Madamga ayt, xatlov hisobotini bugunoq topshirsin")
    [card] = events[-1][1]["message"]["metadata"]["dispatches"]
    assert [r["label"] for r in card["recipients"]] == ["Madamin"]  # "Madam" → Madamin
    system = fake_anthropic.requests[-1].system or ""
    assert "“Madaminga topshiriqni yuboraymi — bugun?”" in system

    fake_anthropic.replies = ["Bekor qilindi."]
    await stream_chat(api, message="Yo'q", conversation_id=events[0][1]["conversation_id"])
    assert (await api.get(f"/api/dispatches/{card['id']}")).json()["status"] == "cancelled"
    assert bot.calls == []

    fake_anthropic.replies = [
        json.dumps({"kind": "task", "everyone": False, "recipients": ["Shahzod"], "title": "x",
                    "message": "Ertaga keling.", "when": ""}),
        "Shahzod ulanmagan.",
    ]  # fmt: skip
    events = await stream_chat(api, message="Shahzodga ayt, ertaga kelsin")
    assert "dispatches" not in events[-1][1]["message"]["metadata"]
    system = fake_anthropic.requests[-1].system or ""
    assert (
        "“Shahzod”: nobody on the list fits" in system and "Nothing was prepared or sent" in system
    )

    # A task gets a single "accepted" button; the report needs the owner's chat marked first.
    fake_anthropic.replies = [task, "Yuboraymi?"]
    events = await stream_chat(api, message="Madamga ayt, xatlov hisobotini bugunoq topshirsin")
    [card] = events[-1][1]["message"]["metadata"]["dispatches"]
    assert (await api.post(f"/api/dispatches/{card['id']}/send")).status_code == 200
    [message] = bot.of("sendMessage", MADAMIN)
    assert (
        message["text"].startswith("📌 Xatirchi tumani hokimining topshirig'i: Hisobot")
        and "⏰ Muddat: bugun" in message["text"]
    )
    assert [b["text"] for b in json.loads(message["reply_markup"])["inline_keyboard"][0]] == [
        "✅ Qabul qildim"
    ]
    refused = await api.post(f"/api/dispatches/{card['id']}/report")
    assert refused.status_code == 409 and refused.json()["error"]["code"] == "no_report_chat"


async def test_voice_failure_still_sends_the_text(
    api: AsyncClient, dispatch_app: FastAPI, bot: FakeBot, fake_anthropic: FakeProvider
) -> None:
    await link_people(dispatch_app)
    dispatch_app.state.services.voice = VoiceService(
        tts=[FakeVoice("elevenlabs", fail_kind="quota")]
    )
    fake_anthropic.replies = [meeting_json(), "Yuboraymi?"]
    events = await stream_chat(api, message="Ertaga yig'ilish haqida barchaga xabar ber")
    [card] = events[-1][1]["message"]["metadata"]["dispatches"]
    out = (await api.post(f"/api/dispatches/{card['id']}/send")).json()
    assert out["status"] == "sent" and out["voice"] == "failed"
    assert "quota" in out["voice_error"]
    assert len(bot.of("sendMessage")) == 2 and bot.of("sendVoice") == []


async def test_recipient_report_flag_and_webhook_admin(
    api: AsyncClient, dispatch_app: FastAPI, bot: FakeBot
) -> None:
    await link_people(dispatch_app, owner_reports=False)
    listed = (await api.get("/api/jarvis/telegram/recipients")).json()
    by_label = {r["label"]: r for r in listed}
    assert by_label["Botir"]["receives_reports"] is False
    ok = await api.patch(
        f"/api/jarvis/telegram/recipients/{by_label['Men (hokim)']['id']}",
        json={"receives_reports": True},
    )
    assert ok.status_code == 200 and ok.json()["receives_reports"] is True
    refused = await api.patch(
        f"/api/jarvis/telegram/recipients/{by_label['Kutilmoqda']['id']}",
        json={"receives_reports": True},
    )
    assert refused.status_code == 409

    status = (await api.get("/api/telegram/webhook/status")).json()
    assert status["mode"] == "webhook" and status["token_set"] and status["secret_set"]
    registered = await api.post("/api/telegram/webhook/register")
    assert registered.status_code == 200
    [call] = bot.of("setWebhook")
    assert call["url"] == "https://test/api/telegram/webhook"
    assert call["secret_token"] == SECRET
    assert json.loads(call["allowed_updates"]) == ["message", "callback_query"]
    assert SECRET not in json.dumps(status)


async def test_webhook_absent_without_secret_and_cron_skips_polling_in_webhook_mode(
    database_url: str, providers: dict[str, ModelProvider], api: AsyncClient, bot: FakeBot
) -> None:
    plain = create_app(
        make_settings(database_url, EZO_TELEGRAM_BOT_TOKEN="123:test"), providers=providers
    )
    async with AsyncClient(transport=ASGITransport(app=plain), base_url="http://test") as other:
        assert (await other.post("/api/telegram/webhook", json={})).status_code == 404
    await plain.state.services.db.dispose()

    from ezo_api.api.routes.telegram import webhook_mode

    assert webhook_mode(make_settings(database_url, EZO_TELEGRAM_BOT_TOKEN="1:x",
                                      EZO_TELEGRAM_WEBHOOK_SECRET=SECRET))  # fmt: skip
    assert not webhook_mode(make_settings(database_url, EZO_TELEGRAM_BOT_TOKEN="1:x"))


async def test_webhook_works_when_the_api_requires_a_token(
    database_url: str, providers: dict[str, ModelProvider], bot: FakeBot
) -> None:
    """Production runs in token mode; Telegram cannot send Hamroh's API token, only its secret."""
    settings = make_settings(
        database_url, EZO_AUTH_MODE="token", EZO_API_TOKEN="o" * 40,
        EZO_TELEGRAM_BOT_TOKEN="123:test", EZO_TELEGRAM_WEBHOOK_SECRET=SECRET,
    )  # fmt: skip
    app = create_app(settings, providers=providers)
    app.state.services.district_telegram = TelegramClient(
        "123:test", transport=httpx.MockTransport(bot.handler)
    )
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as tg:
        update = text_update(1, "555", "Salom")
        assert await webhook(tg, update, secret="wrong") == 401
        assert await webhook(tg, update) == 200
        huge = await tg.post(
            "/api/telegram/webhook",
            content=b"x" * (300 * 1024),
            headers={"X-Telegram-Bot-Api-Secret-Token": SECRET},
        )
        assert huge.status_code == 200
        # Every other route still needs the token.
        assert (await tg.get("/api/telegram/webhook/status")).status_code == 401
    async with app.state.services.db.sessionmaker() as db:
        stored = list(await db.scalars(select(TelegramInboxMessage)))
    assert [m.text for m in stored] == ["Salom"]
    await app.state.services.db.dispose()


def test_report_docx_lists_everyone_with_state_and_reason() -> None:
    dispatch = Dispatch(
        id=uuid.uuid4(), user_id=uuid.uuid4(), kind="meeting", title="Kengash",
        text="Juma kuni kengash.", when_text="juma 15:00", status="sent",
    )  # fmt: skip
    rows = [
        DispatchDelivery(label="A", chat_id="1", status="sent", response="attending", error=""),
        DispatchDelivery(label="B", chat_id="2", status="sent", response="declined",
                         reason="Kasal", error=""),
        DispatchDelivery(label="C", chat_id="3", status="sent", response=None, error=""),
        DispatchDelivery(label="D", chat_id="4", status="failed", error="blocked the bot"),
    ]  # fmt: skip
    doc = Document(io.BytesIO(report_docx(dispatch, rows)))
    table = [[c.text for c in row.cells] for row in doc.tables[0].rows]
    assert table == [
        ["№", "F.I.Sh.", "Holati", "Sabab / izoh"],
        ["1", "A", "Keladi", ""],
        ["2", "B", "Kela olmaydi", "Kasal"],
        ["3", "C", "Javob bermagan", ""],
        ["4", "D", "Yetkazilmadi", "blocked the bot"],
    ]
    text = "\n".join(p.text for p in doc.paragraphs)
    assert "Keladi: 1   Kela olmaydi: 1   Javob bermagan: 1   Yetkazilmadi: 1" in text


async def test_question_is_formal_and_the_written_answer_goes_to_the_hokim(
    api: AsyncClient,
    dispatch_app: FastAPI,
    bot: FakeBot,
    tts: FakeVoice,
    fake_anthropic: FakeProvider,
) -> None:
    """ "Botirdan so'ra, nimaga topshirig'imni qimagan, davay tez": a formal question with
    a "Javob yozish" button; the next message is the answer, forwarded to the hokim."""
    await link_people(dispatch_app)
    question = {
        "kind": "question", "everyone": False, "people": [1], "groups": [], "unclear": [],
        "title": "Topshiriq bajarilmagani sababi",
        "message": "Hurmatli Botir, sizga berilgan topshiriq nima sababdan bajarilmaganini "
        "zudlik bilan ma'lum qilishingizni so'rayman.",
        "when": "bugun",
    }  # fmt: skip
    fake_anthropic.replies = [json.dumps(question, ensure_ascii=False), "Yuboraymi?"]
    events = await stream_chat(
        api, message="Botirdan so'ra, nimaga topshirig'imni qimagan, davay tez"
    )
    assert events[0][1]["agent"] == "chancery"
    extract = fake_anthropic.requests[0].system or ""
    assert "qimagan = qilmagan" in extract and "Xatirchi tumani hokimi" in extract
    [card] = events[-1][1]["message"]["metadata"]["dispatches"]
    assert card["kind"] == "question" and [r["label"] for r in card["recipients"]] == ["Botir"]
    assert "“Botirga so'rovni yuboraymi" in (fake_anthropic.requests[-1].system or "")

    sent = await api.post(f"/api/dispatches/{card['id']}/send")
    assert sent.status_code == 200 and sent.json()["status"] == "sent"
    [message] = bot.of("sendMessage", BOTIR)
    assert message["text"].startswith(
        "❓ Xatirchi tumani hokimining so'rovi: Topshiriq bajarilmagani sababi"
    )
    assert "Hurmatli Botir" in message["text"] and "⏰ Javob muddati: bugun" in message["text"]
    keyboard = json.loads(message["reply_markup"])["inline_keyboard"][0]
    assert [b["text"] for b in keyboard] == ["✍️ Javob yozish"]
    assert len(tts.calls) == 1 and len(bot.of("sendVoice", BOTIR)) == 1

    botir = (await deliveries(dispatch_app))["Botir"]
    # Before pressing the button an ordinary message is not taken as the answer.
    assert await webhook(api, text_update(20, BOTIR, "Salom")) == 200
    assert (await deliveries(dispatch_app))["Botir"].response is None
    assert await webhook(api, press(21, BOTIR, f"d:{botir.id.hex}:r")) == 200
    assert "javobingizni shu yerga yozib yuboring" in bot.of("sendMessage", BOTIR)[-1]["text"]
    assert await webhook(api, text_update(22, BOTIR, "Material kechikdi, ertaga tugataman.")) == 200
    botir = (await deliveries(dispatch_app))["Botir"]
    assert botir.response == "answered" and botir.reason == "Material kechikdi, ertaga tugataman."
    assert "javobingiz qayd etildi" in bot.of("sendMessage", BOTIR)[-1]["text"]
    [note] = bot.of("sendMessage", OWNER)
    assert note["text"].startswith("💬 Botir «Topshiriq bajarilmagani sababi» (bugun)")
    assert note["text"].endswith("Material kechikdi, ertaga tugataman.")

    out = (await api.get(f"/api/dispatches/{card['id']}")).json()
    assert out["counts"]["answered"] == 1 and out["counts"]["waiting"] == 0


def test_voice_note_says_on_whose_behalf_and_what_to_do() -> None:
    question = Dispatch(kind="question", title="Sabab", text="Hurmatli Botir, sababini ayting.",
                        when_text="bugun")  # fmt: skip
    spoken = voice_text(question)
    assert spoken.startswith("Assalomu alaykum. Sizga Xatirchi tumani hokimi nomidan murojaat.")
    assert spoken.endswith("Javob muddati: bugun. Iltimos, javobingizni yozma ravishda yuboring.")


async def test_meeting_without_a_place_asks_where_then_reads_back(
    api: AsyncClient, dispatch_app: FastAPI, bot: FakeBot, fake_anthropic: FakeProvider
) -> None:
    await link_people(dispatch_app)
    fake_anthropic.replies = [meeting_json(place=""), "Yig'ilish qayerda bo'ladi?"]
    events = await stream_chat(api, message="Ertaga soat 10 da yig'ilish haqida barchaga xabar ber")
    conversation = events[0][1]["conversation_id"]
    [card] = events[-1][1]["message"]["metadata"]["dispatches"]
    assert card["status"] == "draft" and card["place"] == ""
    system = fake_anthropic.requests[-1].system or ""
    assert "did not say WHERE the meeting is" in system and "NOTHING is sent yet" not in system

    # "Ha" or the card's button cannot send a meeting with no place.
    refused = await api.post(f"/api/dispatches/{card['id']}/send")
    assert refused.status_code == 409 and refused.json()["error"]["code"] == "no_place"
    assert bot.of("sendMessage") == []

    fake_anthropic.replies = ['{"place": "Uyshun mahallasida"}', "Yuboraymi?"]
    events = await stream_chat(api, message="Uyshun mahallasida", conversation_id=conversation)
    assert events[0][1]["agent"] == "chancery"
    [card] = events[-1][1]["message"]["metadata"]["dispatches"]
    assert (
        card["place"] == "Uyshun mahallasida" and "📍 Joyi: Uyshun mahallasida" in card["preview"]
    )
    system = fake_anthropic.requests[-1].system or ""
    assert (
        "“Botir, Madaminga yig'ilish xabarini yuboraymi — ertaga soat 10:00, Uyshun mahallasida?”"
        in system
    )

    fake_anthropic.replies = ["Yuborildi."]
    await stream_chat(api, message="ha", conversation_id=conversation)
    assert len(bot.of("sendMessage")) == 2


async def _chat_as(api: AsyncClient, token: str, message: str, **body: Any) -> Any:
    from tests.integration.helpers import parse_sse

    reply = await api.post(
        "/api/chat/stream",
        json={"message": message, **body},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert reply.status_code == 200, reply.text
    return parse_sse(reply.text)


async def test_the_hokim_sends_to_the_admins_staff_list_and_employees_cannot(
    database_url: str,
    providers: dict[str, ModelProvider],
    bot: FakeBot,
    tts: FakeVoice,
    fake_anthropic: FakeProvider,
) -> None:
    from tests.integration.test_roles_signup import ADMIN_PASS, STAFF_PASS

    setup_key = "o" * 40
    settings = make_settings(
        database_url, EZO_AUTH_MODE="token", EZO_API_TOKEN=setup_key,
        EZO_TELEGRAM_BOT_TOKEN="123:test", EZO_TELEGRAM_WEBHOOK_SECRET=SECRET,
    )  # fmt: skip
    app = create_app(settings, providers=providers)
    app.state.services.district_telegram = TelegramClient(
        "123:test", transport=httpx.MockTransport(bot.handler)
    )
    app.state.services.voice = VoiceService(tts=[tts])
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as api:
        admin = await api.post(
            "/api/auth/owner-setup", json={"setup_key": setup_key, "password": ADMIN_PASS}
        )
        admin_headers = {"Authorization": f"Bearer {admin.json()['token']}"}
        tokens: dict[str, str] = {}
        for email, name in (("hokim@x.uz", "Hokim Aka"), ("xodim@x.uz", "Oddiy Xodim")):
            signed = await api.post(
                "/api/auth/signup",
                json={"email": email, "display_name": name, "password": STAFF_PASS},
            )
            assert signed.status_code == 202, signed.text
            users = (await api.get("/api/admin/users", headers=admin_headers)).json()
            user_id = next(u["id"] for u in users if u["email"] == email)
            change: dict[str, str] = {"status": "active"}
            if email.startswith("hokim"):
                change["role"] = "hokim"
            made = await api.patch(
                f"/api/admin/users/{user_id}", json=change, headers=admin_headers
            )
            assert made.status_code == 200, made.text
            login = await api.post("/api/auth/login", json={"email": email, "password": STAFF_PASS})
            tokens[email] = login.json()["token"]
        # The administrator's staff list (linked people and the hokim's own report chat).
        async with app.state.services.db.sessionmaker() as session:
            owner = await session.scalar(select(User).where(User.role == "super_admin"))
            assert owner is not None
            for label, chat in (("Madamin", MADAMIN), ("Botir", BOTIR)):
                session.add(
                    TelegramRecipient(
                        user_id=owner.id, label=label, status="verified", chat_id=chat
                    )
                )
            session.add(
                TelegramRecipient(
                    user_id=owner.id, label="Hokim (o'zi)", status="verified", chat_id=OWNER,
                    receives_reports=True,
                )
            )  # fmt: skip
            await session.commit()

        # An employee cannot write in the hokimiyat's name: nothing is drafted or sent.
        events = await _chat_as(
            api, tokens["xodim@x.uz"], "Ertaga soat 10 da yig'ilish haqida barchaga xabar ber"
        )
        assert "only the administrator or the hokim" in (fake_anthropic.requests[-1].system or "")
        assert not events[-1][1]["message"]["metadata"].get("dispatches")

        # The hokim drafts to the administrator's list and sends with "ha".
        fake_anthropic.replies = [meeting_json(), "Yuboraymi?"]
        events = await _chat_as(
            api, tokens["hokim@x.uz"], "Ertaga soat 10 da yig'ilish haqida barchaga xabar ber"
        )
        [card] = events[-1][1]["message"]["metadata"]["dispatches"]
        assert sorted(r["label"] for r in card["recipients"]) == ["Botir", "Madamin"]
        fake_anthropic.replies = ["Yuborildi."]
        events = await _chat_as(
            api, tokens["hokim@x.uz"], "Ha, yubor",
            conversation_id=events[0][1]["conversation_id"],
        )  # fmt: skip
        [card] = events[-1][1]["message"]["metadata"]["dispatches"]
        assert card["status"] == "sent"
        assert sorted(t["chat_id"] for t in bot.of("sendMessage")) == sorted([MADAMIN, BOTIR])

        # The report goes to the report chat on the shared list; employees see no dispatches.
        hokim = {"Authorization": f"Bearer {tokens['hokim@x.uz']}"}
        mine = await api.get("/api/dispatches", headers=hokim)
        assert [d["id"] for d in mine.json()] == [card["id"]]
        employee = {"Authorization": f"Bearer {tokens['xodim@x.uz']}"}
        assert (await api.get("/api/dispatches", headers=employee)).json() == []
        report = await api.post(f"/api/dispatches/{card['id']}/report", headers=hokim)
        assert report.status_code == 200, report.text
        assert bot.of("sendDocument", OWNER) or bot.of("sendMessage", OWNER)
    await app.state.services.db.dispose()
