"""Hokimiyat center: the hokim sees the administrator's projects, asks Hamroh about them and
gets a Word report with charts; setting projects up stays with the administrator."""

from __future__ import annotations

import io
import time
from typing import Any
from urllib.parse import unquote_plus

import httpx
import pytest
from docx import Document
from httpx import ASGITransport, AsyncClient

from ezo_api.district import report
from ezo_api.main import create_app
from ezo_api.providers.base import ModelProvider
from tests.conftest import make_settings
from tests.fakes import FakeProvider
from tests.integration.helpers import parse_sse
from tests.integration.test_district import PLATFORM, PLATFORM_STATS
from tests.learning_web import FakeWeb

DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

SOURCE = {
    "url": PLATFORM,
    "format": "platform",
    "token_env": "EZO_DISTRICT_API_TOKEN_XATIRCHI",
    "auth_header": "X-EZO-Key",
    "auth_prefix": "",
}

DAILY = {
    "nomi": "Kunlik xatlov dinamikasi",
    "ustunlar": ["Sana", "Xonadonlar"],
    "qatorlar": [["2026-12-03", 4], ["2026-12-01", 2], ["2026-12-02", 7]],
}
SHARES = {
    "nomi": "Murojaatlar holati",
    "ustunlar": ["Holat", "Soni"],
    "qatorlar": [["Hal qilingan", 30], ["Jarayonda", 12], ["Rad etilgan", 3]],
}


def _stored(table: dict[str, Any]) -> dict[str, Any]:
    """A platform table the way the snapshot keeps it."""
    return {"name": table["nomi"], "columns": table["ustunlar"], "rows": table["qatorlar"]}


def test_each_table_gets_the_chart_that_fits_it() -> None:
    line = report.table_chart(_stored(DAILY))
    assert line is not None and line.kind == "line"
    assert line.categories == ["12-01", "12-02", "12-03"]
    assert line.values == [2, 7, 4]

    doughnut = report.table_chart(_stored(SHARES))
    assert doughnut is not None and doughnut.kind == "doughnut"

    bar = report.table_chart(_stored(PLATFORM_STATS["jadvallar"][0]))
    assert bar is not None and bar.kind == "bar"
    assert bar.categories[:2] == ["Uyshun", "Chechakota"]  # the platform's own order
    assert "Eng ko'p" in bar.caption

    assert report.table_chart({"name": "Bo'sh", "columns": ["A"], "rows": []}) is None


async def _accounts(api: AsyncClient, setup_key: str) -> tuple[dict[str, str], dict[str, str]]:
    """The administrator (owner setup) and an approved hokim, each with a bearer header."""
    from tests.integration.test_roles_signup import ADMIN_PASS, STAFF_PASS

    admin = await api.post(
        "/api/auth/owner-setup", json={"setup_key": setup_key, "password": ADMIN_PASS}
    )
    as_admin = {"Authorization": f"Bearer {admin.json()['token']}"}
    await api.post(
        "/api/auth/signup",
        json={"email": "hokim@x.uz", "display_name": "Hokim Aka", "password": STAFF_PASS},
    )
    users = (await api.get("/api/admin/users", headers=as_admin)).json()
    hokim_id = next(u["id"] for u in users if u["email"] == "hokim@x.uz")
    made = await api.patch(
        f"/api/admin/users/{hokim_id}", json={"status": "active", "role": "hokim"},
        headers=as_admin,
    )  # fmt: skip
    assert made.status_code == 200, made.text
    login = await api.post("/api/auth/login", json={"email": "hokim@x.uz", "password": STAFF_PASS})
    return as_admin, {"Authorization": f"Bearer {login.json()['token']}"}


async def _connect(api: AsyncClient, as_admin: dict[str, str]) -> dict[str, Any]:
    """The administrator connects the platform once and reads it."""
    created = await api.post(
        "/api/district/projects",
        json={"name": "Xatirchi bandlik", "aliases": ["bandlik"], "source_kind": "api",
              "source": SOURCE},
        headers=as_admin,
    )  # fmt: skip
    assert created.status_code == 201, created.text
    project: dict[str, Any] = created.json()
    synced = await api.post(f"/api/district/projects/{project['id']}/sync", headers=as_admin)
    assert synced.json()["ok"] is True
    return project


async def test_the_hokim_sees_asks_and_gets_a_word_report_but_cannot_set_up(
    database_url: str,
    providers: dict[str, ModelProvider],
    fake_anthropic: FakeProvider,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("EZO_DISTRICT_API_TOKEN_XATIRCHI", "platform-key-456")
    web = FakeWeb()
    stats = {**PLATFORM_STATS, "jadvallar": [*PLATFORM_STATS["jadvallar"], DAILY, SHARES]}
    web.add(PLATFORM, stats, content_type="application/json")
    setup_key = "h" * 40
    settings = make_settings(database_url, EZO_AUTH_MODE="token", EZO_API_TOKEN=setup_key)
    app = create_app(settings, providers=providers, fetcher=web.fetcher())
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as api:
        as_admin, as_hokim = await _accounts(api, setup_key)
        project = await _connect(api, as_admin)

        # The hokim sees the same project and its numbers ...
        listed = (await api.get("/api/district/projects", headers=as_hokim)).json()
        assert [p["id"] for p in listed] == [project["id"]]
        detail = await api.get(f"/api/district/projects/{project['id']}", headers=as_hokim)
        assert detail.status_code == 200 and detail.json()["snapshot"]["indicators"]
        channels = (await api.get("/api/district/channels", headers=as_hokim)).json()
        assert channels["can_manage"] is False and channels["can_send"] is True
        admin_channels = (await api.get("/api/district/channels", headers=as_admin)).json()
        assert admin_channels["can_manage"] is True

        # ... but setting projects and people up stays with the administrator.
        url = f"/api/district/projects/{project['id']}"
        for response in (
            await api.post("/api/district/projects", json={"name": "Yangi"}, headers=as_hokim),
            await api.patch(url, json={"name": "Boshqa"}, headers=as_hokim),
            await api.delete(url, headers=as_hokim),
            await api.post("/api/district/members", json={"full_name": "Kimdir"}, headers=as_hokim),
        ):
            assert response.status_code == 403, response.text
            assert response.json()["error"]["code"] == "admin_only"

        # The panel's report buttons: one project and every project.
        for path in (f"{url}/report", "/api/district/report"):
            file = await api.get(path, headers=as_hokim)
            assert file.status_code == 200, file.text
            assert file.headers["content-type"] == DOCX_MIME
            assert "hisobot.docx" in file.headers["content-disposition"]
            assert file.content[:2] == b"PK"
        document = Document(io.BytesIO(file.content))
        text = "\n".join(p.text for p in document.paragraphs)
        assert "«Xatirchi bandlik» loyihasi bo'yicha hisobot" in text
        assert len(document.inline_shapes) >= 3  # bar, line and doughnut charts
        tables = "\n".join(c.text for t in document.tables for r in t.rows for c in r.cells)
        assert "Xatlov qamrovi" in tables and "Uyshun" in tables

        # In chat: general information first, then the Word report with charts.
        fake_anthropic.reply = "Xatlov qamrovi 7,5%."
        reply = await api.post(
            "/api/chat/stream",
            json={"message": "Xatirchi bandlik bo'yicha umumiy ma'lumot ber"},
            headers=as_hokim,
        )
        events = parse_sse(reply.text)
        assert events[0][1]["agent"] == "district"
        assert "Xatlov qamrovi: 7,5%" in (fake_anthropic.requests[-1].system or "")
        assert not events[-1][1]["message"]["metadata"].get("artifacts")

        fake_anthropic.reply = "Hisobot tayyor."
        reply = await api.post(
            "/api/chat/stream",
            json={"message": "Xatirchi bandlik bo'yicha Word hisobot chartlar bilan tayyorla",
                  "conversation_id": events[0][1]["conversation_id"]},
            headers=as_hokim,
        )  # fmt: skip
        events = parse_sse(reply.text)
        assert events[0][1]["agent"] == "district"
        [artifact] = events[-1][1]["message"]["metadata"]["artifacts"]
        stored: dict[str, Any] = (
            await api.get(f"/api/artifacts/{artifact['id']}", headers=as_hokim)
        ).json()
        assert stored["type"] == "report"
        data = (
            await api.get(f"/api/artifacts/{artifact['id']}/versions/1/download", headers=as_hokim)
        ).content
        assert data[:2] == b"PK"
        assert "Qisqacha tahlil" in "\n".join(p.text for p in Document(io.BytesIO(data)).paragraphs)
    await app.state.services.db.dispose()


def test_a_morning_brief_is_asked_for_in_plain_words() -> None:
    from ezo_api.schedule.requests import parse, wants_schedule

    asked = parse("Har kuni ertalab soat 8 da loyihalar bo'yicha xulosa yubor")
    assert (asked.kind, asked.weekdays, asked.at_time) == ("morning_brief", "", "08:00")
    assert parse("Ish kunlari ertalabki xulosani telegramga yubor").kind == "morning_brief"
    assert wants_schedule("Har kuni ertalab loyihalar bo'yicha xulosa yubor")


async def test_the_morning_brief_reaches_the_hokims_chat_with_what_changed(
    database_url: str,
    providers: dict[str, ModelProvider],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from sqlalchemy import select

    from ezo_api.db.models import TelegramRecipient, User
    from ezo_api.jarvis.telegram import TelegramClient

    monkeypatch.setenv("EZO_DISTRICT_API_TOKEN_XATIRCHI", "platform-key-456")
    web = FakeWeb()
    web.add(PLATFORM, PLATFORM_STATS, content_type="application/json")
    setup_key = "b" * 40
    settings = make_settings(
        database_url, EZO_AUTH_MODE="token", EZO_API_TOKEN=setup_key,
        EZO_TELEGRAM_BOT_TOKEN="123:test",
    )  # fmt: skip
    app = create_app(settings, providers=providers, fetcher=web.fetcher())
    sent: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(unquote_plus(request.content.decode()))
        return httpx.Response(200, json={"ok": True, "result": {
            "message_id": 7, "date": int(time.time()), "chat": {"id": 777, "type": "private"},
        }})  # fmt: skip

    app.state.services.district_telegram = TelegramClient(
        "123:test", transport=httpx.MockTransport(handler)
    )
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as api:
        as_admin, as_hokim = await _accounts(api, setup_key)
        await _connect(api, as_admin)
        # The hokim's own report chat sits on the administrator's staff list.
        async with app.state.services.db.sessionmaker() as session:
            owner = await session.scalar(select(User).where(User.role == "super_admin"))
            assert owner is not None
            session.add(
                TelegramRecipient(
                    user_id=owner.id, label="Hokim (o'zi)", status="verified", chat_id="777",
                    receives_reports=True,
                )
            )  # fmt: skip
            await session.commit()

        made = await api.post(
            "/api/schedule", json={"kind": "morning_brief", "at_time": "08:00"}, headers=as_hokim
        )
        assert made.status_code == 201, made.text
        url = f"/api/schedule/{made.json()['id']}/run"
        first = (await api.post(url, headers=as_hokim)).json()
        assert first["status"] == "completed" and first["notified"] is True, first
        summary = first["summary"]
        assert "▪ Xatirchi bandlik" in summary
        assert "Xatlovdan o'tgan xonadonlar: 38 ta" in summary
        assert "Xatlov qamrovi: 7,5%" in summary
        assert len(sent) == 1 and "777" in sent[0] and "Ertalabki xulosa" in sent[0]

        # The next morning: what changed since the last brief, and a failed connection.
        indicators = [dict(i) for i in PLATFORM_STATS["korsatkichlar"]]
        indicators[3]["qiymat"] = 41
        web.add(PLATFORM, {**PLATFORM_STATS, "korsatkichlar": indicators})
        second = (await api.post(url, headers=as_hokim)).json()
        assert "Xatlovdan o'tgan xonadonlar: 41 ta (+3)" in second["summary"]
        assert "Mahallalar (MFY) soni: 70 ta\n" in second["summary"]  # unchanged: no mark
        web.add(PLATFORM, "down", status=503)
        third = (await api.post(url, headers=as_hokim)).json()
        assert "Ulanishda muammo:" in third["summary"]
    await app.state.services.db.dispose()


async def test_why_a_mahalla_lags_goes_to_its_hokim_yordamchisi_after_the_hokims_yes(
    database_url: str,
    providers: dict[str, ModelProvider],
    fake_anthropic: FakeProvider,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from sqlalchemy import select

    from ezo_api.db.models import TelegramRecipient, User
    from ezo_api.jarvis.telegram import TelegramClient

    monkeypatch.setenv("EZO_DISTRICT_API_TOKEN_XATIRCHI", "platform-key-456")
    web = FakeWeb()
    web.add(PLATFORM, PLATFORM_STATS, content_type="application/json")
    setup_key = "m" * 40
    settings = make_settings(
        database_url, EZO_AUTH_MODE="token", EZO_API_TOKEN=setup_key,
        EZO_TELEGRAM_BOT_TOKEN="123:test",
    )  # fmt: skip
    app = create_app(settings, providers=providers, fetcher=web.fetcher())
    sent: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(unquote_plus(request.content.decode(errors="replace")))
        return httpx.Response(200, json={"ok": True, "result": {
            "message_id": 9, "date": int(time.time()), "chat": {"id": 501, "type": "private"},
        }})  # fmt: skip

    app.state.services.district_telegram = TelegramClient(
        "123:test", transport=httpx.MockTransport(handler)
    )
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as api:
        as_admin, as_hokim = await _accounts(api, setup_key)
        await _connect(api, as_admin)
        async with app.state.services.db.sessionmaker() as session:
            owner = await session.scalar(select(User).where(User.role == "super_admin"))
            assert owner is not None
            session.add_all([
                TelegramRecipient(
                    user_id=owner.id, label="Karimov Jasur", status="verified", chat_id="501",
                    position="Uyshun MFY hokim yordamchisi", groups=["Hokim yordamchilari"],
                ),
                TelegramRecipient(
                    user_id=owner.id, label="Aliyev Botir", status="verified", chat_id="502",
                    position="Uyshun MFY yoshlar yetakchisi",
                ),
                TelegramRecipient(
                    user_id=owner.id, label="Sobirov Anvar", status="verified", chat_id="503",
                    position="Navbahor MFY hokim yordamchisi",
                ),
            ])  # fmt: skip
            await session.commit()

        async def chat(message: str, **body: Any) -> list[tuple[str, dict[str, Any]]]:
            reply = await api.post(
                "/api/chat/stream", json={"message": message, **body}, headers=as_hokim
            )
            assert reply.status_code == 200, reply.text
            return parse_sse(reply.text)

        # No project word: the mahalla alone brings the question to the District Center.
        fake_anthropic.reply = "Uyshunda xatlov qamrovi 0%. Karimov Jasurdan so'raymi?"
        events = await chat("Uyshun mahallasi nega ishlamayapti?")
        assert events[0][1]["agent"] == "district"
        system = fake_anthropic.requests[-1].system or ""
        assert "Xatlov qamrovi (foiz): 0" in system
        [card] = events[-1][1]["message"]["metadata"]["dispatches"]
        assert card["kind"] == "question" and card["status"] == "draft"
        assert [d["label"] for d in card["recipients"]] == ["Karimov Jasur"]  # the yordamchi
        assert (
            "Uyshun mahallasida" in card["text"] and "Xonadonlar (svod jadvali): 40" in card["text"]
        )
        assert not sent  # nothing goes before the hokim's "ha"

        fake_anthropic.reply = "Yuborildi."
        events = await chat("ha", conversation_id=events[0][1]["conversation_id"])
        assert events[0][1]["agent"] == "chancery"
        assert len(sent) == 1 and "chat_id=501" in sent[0] and "Uyshun" in sent[0]

        # A mahalla nobody on the list is marked for: said plainly, nothing drafted.
        fake_anthropic.reply = "Ro'yxatda Chechakota uchun hech kim yo'q."
        events = await chat("Chechakota mahallasida nega xatlov ketmayapti?")
        assert "Nobody on the Telegram staff list is marked for Chechakota" in (
            fake_anthropic.requests[-1].system or ""
        )
        assert not events[-1][1]["message"]["metadata"].get("dispatches")
    await app.state.services.db.dispose()
