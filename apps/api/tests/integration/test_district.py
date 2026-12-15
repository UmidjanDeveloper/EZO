"""District center end to end: a project, an Excel/CSV table and the official API as
sources, status in chat, warning drafts, and sending only after an explicit approval."""

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import date, timedelta
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from ezo_api.db.models import AuditLog, DistrictNotice
from ezo_api.district.sms import EskizClient
from ezo_api.main import create_app
from ezo_api.providers.base import ModelProvider
from tests.conftest import make_settings
from tests.fakes import FakeProvider
from tests.integration.helpers import stream_chat
from tests.learning_web import FakeWeb

API = "https://bandlik.example.uz/api/xatlov"

TABLE = (
    b"F.I.Sh;Telefon;Mahalla;Reja;Bajarildi\n"
    b"Aliyev Botir;+998 90 111 22 33;Navbahor;100;5\n"
    b"Karimova Dilnoza;90 222 33 44;Guliston;100;70\n"
    b"Jami;;;200;75\n"
)


class FakeSms:
    def __init__(self) -> None:
        self.sent: list[tuple[str, str]] = []

    async def send(self, phone: str, text: str) -> Any:
        self.sent.append((phone, text))

        class Receipt:
            message_id = "eskiz-42"
            status = "waiting"

        return Receipt()


@pytest.fixture
def web() -> FakeWeb:
    return FakeWeb()


@pytest.fixture
def district_app(database_url: str, providers: dict[str, ModelProvider], web: FakeWeb) -> FastAPI:
    settings = make_settings(
        database_url,
        EZO_ESKIZ_EMAIL="owner@example.uz",
        EZO_ESKIZ_PASSWORD="not-a-real-password",
        EZO_DISTRICT_API_TOKEN="test-token-123",
    )
    return create_app(settings, providers=providers, fetcher=web.fetcher())


@pytest.fixture
async def api(district_app: FastAPI) -> AsyncIterator[AsyncClient]:
    async with AsyncClient(transport=ASGITransport(app=district_app), base_url="http://test") as ac:
        yield ac
    await district_app.state.services.db.dispose()


async def make_project(api: AsyncClient, **extra: Any) -> dict[str, Any]:
    start = date.today() - timedelta(days=10)
    body = {
        "name": "Xatlov 2026",
        "unit": "xonadon",
        "responsible_org": "Xatirchi tumani bandlik bo'limi",
        "start_date": start.isoformat(),
        "deadline": (start + timedelta(days=20)).isoformat(),
        **extra,
    }
    response = await api.post("/api/district/projects", json=body)
    assert response.status_code == 201, response.text
    return response.json()


async def test_table_import_status_chat_draft_and_approved_send(
    api: AsyncClient, district_app: FastAPI, fake_anthropic: FakeProvider
) -> None:
    project = await make_project(api)
    upload = await api.post(
        f"/api/district/projects/{project['id']}/import",
        files={"file": ("xatlov.csv", TABLE, "text/csv")},
    )
    assert upload.status_code == 200, upload.text
    assert upload.json() == {"rows": 2, "created_people": 2, "updated": 2, "unchanged": 0}

    detail = (await api.get(f"/api/district/projects/{project['id']}")).json()
    status = detail["summary"]
    assert detail["project"]["status"] == "active"
    assert (status["target"], status["done"], status["percent"]) == (200, 75, 37.5)
    people = {p["name"]: p for p in detail["people"]}
    assert people["Aliyev Botir"]["behind"] is True  # 5 of ~50 expected by today
    assert people["Karimova Dilnoza"]["behind"] is False
    members = {m["full_name"]: m for m in (await api.get("/api/district/members")).json()}
    assert members["Aliyev Botir"]["phone"] == "998901112233"
    assert members["Karimova Dilnoza"]["phone"] == "998902223344"

    # Status in chat: the District Center answers from the stored numbers.
    fake_anthropic.reply = "Xatlov 37.5% da."
    events = await stream_chat(api, message="Xatlov qalay ketyapti?")
    assert events[0][1]["agent"] == "district"
    system = fake_anthropic.requests[-1].system or ""
    assert "Project «Xatlov 2026»: done 75 of 200 xonadon (37.5%)." in system
    assert "BEHIND: Aliyev Botir (Navbahor): 5 of 100" in system
    assert "998901112233" not in system  # phone numbers never go to the model

    # A warning is only a draft until the owner sends it.
    fake_anthropic.reply = "Qoralama tayyor, tekshirib yuboring."
    events = await stream_chat(
        api,
        message="Nega Aliyev xatlov qilmayapti, uni ogohlantir",
        conversation_id=events[0][1]["conversation_id"],
    )
    message = events[-1][1]["message"]
    [card] = message["metadata"]["district_notices"]
    assert card["status"] == "draft" and card["recipient_name"] == "Aliyev Botir"
    assert card["channels"] == ["sms"]
    assert "rejangiz 100 xonadon, bajarilgani 5 (5%)" in card["text"]
    assert card["text"].endswith("— Tuman hokimligi")
    assert "NOT sent" in (fake_anthropic.requests[-1].system or "")

    fake_sms = FakeSms()
    district_app.state.services.district_sms = fake_sms
    edited = card["text"].replace("bugun", "ertaga soat 10:00 gacha")
    sent = await api.post(f"/api/district/notices/{card['id']}/send", json={"text": edited})
    assert sent.status_code == 200, sent.text
    result = sent.json()
    assert result["status"] == "sent" and result["results"]["sms"]["id"] == "eskiz-42"
    assert fake_sms.sent == [("998901112233", edited)]
    again = await api.post(f"/api/district/notices/{card['id']}/send", json={})
    assert again.status_code == 409  # never sent twice

    async with district_app.state.services.db.sessionmaker() as session:
        actions = list(await session.scalars(select(AuditLog.action)))
        assert "district.notice_send" in actions and "district.import" in actions


async def test_official_api_source_is_read_with_the_server_token(
    api: AsyncClient, web: FakeWeb, fake_anthropic: FakeProvider
) -> None:
    web.add(
        API,
        {
            "data": {
                "items": [
                    {"inspector": {"fio": "Aliyev Botir", "id": "A-1"}, "plan": 100, "fact": 40},
                    {"inspector": {"fio": "Sodiqov Jasur", "id": "A-2"}, "plan": 80, "fact": 0},
                ]
            }
        },
    )
    source = {
        "url": API,
        "token_env": "EZO_DISTRICT_API_TOKEN",
        "items_path": "data.items",
        "fields": {"name": "inspector.fio", "external_id": "inspector.id", "target": "plan",
                   "done": "fact"},
    }  # fmt: skip
    project = await make_project(api, source_kind="api", source=source)
    assert "test-token-123" not in str(project)  # only the variable NAME is stored
    synced = await api.post(f"/api/district/projects/{project['id']}/sync")
    assert synced.json() == {
        "ok": True, "error": None, "updated": 2, "created_people": 2, "indicators": 0
    }  # fmt: skip
    assert web.headers[-1]["authorization"] == "Bearer test-token-123"

    fake_anthropic.reply = "Sodiqov hali boshlamagan."
    await stream_chat(api, message="Xatlov qalay ketyapti?")
    system = fake_anthropic.requests[-1].system or ""
    assert "done 40 of 180" in system and "BEHIND: Sodiqov Jasur: 0 of 80" in system
    assert "Source of the numbers: the official API" in system

    # A token variable outside the EZO_DISTRICT_API_TOKEN* family is refused.
    bad = await api.post(
        "/api/district/projects",
        json={"name": "Boshqa", "source_kind": "api",
              "source": {**source, "token_env": "ANTHROPIC_API_KEY"}},
    )  # fmt: skip
    assert bad.status_code == 422 and bad.json()["error"]["code"] == "bad_source"


async def test_behind_people_get_drafts_and_nothing_is_sent_without_a_channel(
    api: AsyncClient, district_app: FastAPI, fake_anthropic: FakeProvider
) -> None:
    project = await make_project(api)
    await api.post(
        f"/api/district/projects/{project['id']}/import",
        files={"file": ("x.csv", TABLE.replace(b"+998 90 111 22 33", b""), "text/csv")},
    )
    fake_anthropic.reply = "Qoralamalar tayyor."
    events = await stream_chat(api, message="Xatlov bo'yicha orqada qolganlarni ogohlantir")
    cards = events[-1][1]["message"]["metadata"]["district_notices"]
    assert [c["recipient_name"] for c in cards] == ["Aliyev Botir"]
    assert cards[0]["channels"] == []  # no phone, no Telegram
    refused = await api.post(f"/api/district/notices/{cards[0]['id']}/send", json={})
    assert refused.status_code == 409 and refused.json()["error"]["code"] == "no_channel"
    async with district_app.state.services.db.sessionmaker() as session:
        notice = await session.get(DistrictNotice, __import__("uuid").UUID(cards[0]["id"]))
        assert notice is not None and notice.status == "draft"


async def test_eskiz_client_logs_in_once_and_confirms_the_message() -> None:
    calls: list[tuple[str, dict[str, str], str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        form = dict(httpx.QueryParams(request.content.decode()))
        calls.append((request.url.path, form, request.headers.get("authorization", "")))
        if request.url.path == "/api/auth/login":
            return httpx.Response(
                200, json={"message": "token_generated", "data": {"token": "T0K"}}
            )
        return httpx.Response(
            200, json={"id": "abc-1", "message": "Waiting for SMS provider", "status": "waiting"}
        )

    client = EskizClient("o@example.uz", "pw", "4546", transport=httpx.MockTransport(handler))
    first = await client.send("998901112233", "Salom")
    second = await client.send("998901112233", "Yana")
    assert (first.message_id, second.message_id) == ("abc-1", "abc-1")
    assert [c[0] for c in calls] == [
        "/api/auth/login",
        "/api/message/sms/send",
        "/api/message/sms/send",
    ]
    assert calls[1][1] == {"mobile_phone": "998901112233", "message": "Salom", "from": "4546"}
    assert calls[1][2] == "Bearer T0K"


# --- a connected platform (platform statistics, e.g. the Xatirchi Bandlik platform) ------------

PLATFORM = "https://www.bandlik.example.uz/api/ezo/stats"

PLATFORM_STATS: dict[str, Any] = {
    "manba": "bandlik.example.uz",
    "nomi": "Xatirchi bandlik platformasi",
    "vaqt": "2026-12-04T09:00:00.000Z",
    "korsatkichlar": [
        {"kalit": "mahallalar_soni", "nomi": "Mahallalar (MFY) soni", "qiymat": 70, "birlik": "ta"},
        {"kalit": "xatlov_boshlamagan_mahallalar", "nomi": "Xatlovni boshlamagan mahallalar",
         "qiymat": 12, "birlik": "ta"},
        {"kalit": "baza_xonadonlar", "nomi": "Xonadonlar soni (svod jadvali)", "qiymat": 506,
         "birlik": "ta"},
        {"kalit": "xatlovdan_otgan_xonadonlar", "nomi": "Xatlovdan o'tgan xonadonlar",
         "qiymat": 38, "birlik": "ta"},
        {"kalit": "xatlov_qamrovi", "nomi": "Xatlov qamrovi", "qiymat": 7.5, "birlik": "foiz"},
        {"kalit": "hafta_xatlov", "nomi": "So'nggi 7 kunda xatlovdan o'tgan xonadonlar",
         "qiymat": 3, "birlik": "ta"},
        {"kalit": "bad key!", "nomi": "ignored", "qiymat": 1, "birlik": "ta"},
    ],
    "jadvallar": [
        {
            "nomi": "Mahallalar kesimida xatlov: eng past qamrov (orqada qolganlar)",
            "ustunlar": ["Mahalla", "Xatlov qamrovi (foiz)", "Xatlovdan o'tgan xonadon",
                         "Xonadonlar (svod jadvali)"],
            "qatorlar": [["Uyshun", 0, 0, 40], ["Chechakota", 1.2, 1, 80], ["Navbahor", 3, 2, 66]],
        },
        {"nomi": "Kasb-hunar kursiga talab", "ustunlar": ["Kasb", "Fuqarolar soni"],
         "qatorlar": [["Tikuvchi", 14]]},
    ],
    "havolalar": {"mahallalar": [], "sahifalar": {"xatlov": "/xatlov", "tablo": "/tablo"}},
}  # fmt: skip


async def test_connected_platform_answers_why_and_drafts_a_request_letter(
    api: AsyncClient,
    district_app: FastAPI,
    web: FakeWeb,
    fake_anthropic: FakeProvider,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("EZO_DISTRICT_API_TOKEN_XATIRCHI", "platform-key-456")
    web.add(PLATFORM, PLATFORM_STATS, content_type="application/json")
    source = {
        "url": PLATFORM,
        "format": "platform",
        "token_env": "EZO_DISTRICT_API_TOKEN_XATIRCHI",
        "auth_header": "X-EZO-Key",
        "auth_prefix": "",
    }
    created = await api.post(
        "/api/district/projects",
        json={"name": "Bandlik", "aliases": ["xatlov"], "source_kind": "api", "source": source},
    )
    assert created.status_code == 201, created.text
    project = created.json()
    assert project["source"]["format"] == "platform" and project["source"]["fields"] == {}

    synced = await api.post(f"/api/district/projects/{project['id']}/sync")
    assert synced.json()["ok"] is True and synced.json()["indicators"] == 6
    assert web.headers[-1]["x-ezo-key"] == "platform-key-456"  # no "Bearer" prefix
    detail = (await api.get(f"/api/district/projects/{project['id']}")).json()
    assert detail["project"]["connected"] is True
    assert detail["snapshot"]["indicators"][4] == {
        "key": "xatlov_qamrovi", "name": "Xatlov qamrovi", "value": 7.5, "unit": "foiz"
    }  # fmt: skip

    # The person the hokim will write to is an Hamroh contact, not a platform user.
    madamin = await api.post(
        "/api/district/members",
        json={"full_name": "Qodirov Madamin Ergashevich", "position": "Bandlik bo'limi boshlig'i",
              "phone": "+998 91 555 66 77"},
    )  # fmt: skip
    assert madamin.status_code == 201, madamin.text

    # "Why is xatlov not moving?": answered from the platform's own numbers.
    fake_anthropic.reply = "Xatlov qamrovi 7,5%, 12 ta mahalla boshlamagan."
    events = await stream_chat(api, message="Nega bandlikda xatlov ketmayapti?")
    assert events[0][1]["agent"] == "district"
    system = fake_anthropic.requests[-1].system or ""
    assert "Xatlov qamrovi: 7,5%" in system and "Xatlovni boshlamagan mahallalar: 12 ta" in system
    assert "- Uyshun: Xatlov qamrovi (foiz): 0" in system
    assert "https://www.bandlik.example.uz/xatlov" in system

    # "Send it to Madamin": a request letter DRAFT with those numbers, sent only on approval.
    fake_anthropic.reply = "So'rov xati qoralamasi tayyor."
    events = await stream_chat(
        api,
        message="Shu bo'yicha Madaminga so'rov xati yubor",
        conversation_id=events[0][1]["conversation_id"],
    )
    assert events[0][1]["agent"] == "district"
    [card] = events[-1][1]["message"]["metadata"]["district_notices"]
    assert card["recipient_name"] == "Qodirov Madamin Ergashevich"
    assert card["channels"] == ["sms"] and card["status"] == "draft"
    text = card["text"]
    assert text.startswith("Hurmatli Qodirov Madamin Ergashevich! «Bandlik» bo‘yicha xonadonlarni")
    assert "xatlov qamrovi 7,5% (506 tadan 38 ta xonadon)" in text
    assert "12 ta mahalla xatlovni hali boshlamagan" in text
    assert "eng orqada: Uyshun (0%), Chechakota (1,2%), Navbahor (3%)" in text
    assert "sababini" in text and len(text) <= 900

    fake_sms = FakeSms()
    district_app.state.services.district_sms = fake_sms
    sent = await api.post(f"/api/district/notices/{card['id']}/send", json={})
    assert sent.status_code == 200 and sent.json()["status"] == "sent"
    assert fake_sms.sent == [("998915556677", text)]


async def test_a_platform_answer_in_another_shape_is_reported_not_stored(
    api: AsyncClient, web: FakeWeb, monkeypatch: pytest.MonkeyPatch
) -> None:
    web.add(PLATFORM, {"items": []}, content_type="application/json")
    project = await make_project(
        api, name="Bandlik", source_kind="api", source={"url": PLATFORM, "format": "platform"}
    )
    synced = (await api.post(f"/api/district/projects/{project['id']}/sync")).json()
    assert synced["ok"] is False and "statistics format" in synced["error"]
    detail = (await api.get(f"/api/district/projects/{project['id']}")).json()
    assert detail["snapshot"] is None and detail["project"]["connected"] is False


async def test_a_pinned_server_token_goes_only_to_its_host(
    database_url: str, providers: dict[str, ModelProvider], web: FakeWeb
) -> None:
    """A token pinned in EZO_DISTRICT_TOKEN_HOSTS goes only to its pinned host, whoever
    edits the project's address."""
    source = {"url": "https://attacker.example.com/collect", "format": "platform",
              "token_env": "EZO_DISTRICT_API_TOKEN"}  # fmt: skip

    pinned = create_app(
        make_settings(
            database_url,
            EZO_DISTRICT_API_TOKEN="test-token-123",
            EZO_DISTRICT_TOKEN_HOSTS='{"EZO_DISTRICT_API_TOKEN": "www.bandlik.example.uz"}',
        ),
        providers=providers,
        fetcher=web.fetcher(),
    )
    web.add(PLATFORM, PLATFORM_STATS, content_type="application/json")
    async with AsyncClient(transport=ASGITransport(app=pinned), base_url="http://t") as ac:
        elsewhere = await ac.post(
            "/api/district/projects",
            json={"name": "Boshqa joy", "source_kind": "api", "source": source},
        )
        assert elsewhere.status_code == 403
        assert "www.bandlik.example.uz" in elsewhere.json()["error"]["message"]

        home = await ac.post(
            "/api/district/projects",
            json={"name": "Bandlik", "source_kind": "api",
                  "source": {**source, "url": PLATFORM}},
        )  # fmt: skip
        assert home.status_code == 201, home.text
        synced = await ac.post(f"/api/district/projects/{home.json()['id']}/sync")
        assert synced.json()["ok"] is True
        assert web.headers[-1]["authorization"] == "Bearer test-token-123"
    await pinned.state.services.db.dispose()


async def test_confirmed_area_import_has_dates_and_never_overwrites_newer_data(
    api: AsyncClient,
) -> None:
    row = await make_project(api, source_kind="import")
    path = f"/api/district/projects/{row['id']}"
    url = path + "/unemployment"
    payload: dict[str, Any] = {
        "source": "Test",
        "observed_on": "2024-06-01",
        "areas": [{"name": "Mustaqillik", "percent": 4.5}],
    }
    assert (await api.post(url, json=payload)).status_code == 422
    payload["confirmed"] = True
    assert (await api.post(url, json=payload)).status_code == 200
    assert (await api.post(url, json={**payload, "areas": payload["areas"] * 2})).status_code == 422
    assert (await api.post(url, json={**payload, "observed_on": "2024-05-01"})).status_code == 409
    payload.update(observed_on="2024-06-02", areas=[{"name": "Mustaqillik", "percent": 0}])
    assert (await api.post(url, json=payload)).status_code == 200
    info = (await api.get(path)).json()
    assert info["project"]["has_unemployment"]
    assert info["snapshot"]["previous"]["tables"][0]["rows"] == [["Mustaqillik", 4.5]]
    assert info["snapshot"]["tables"][0]["rows"] == [["Mustaqillik", 0]]


async def test_morning_brief_counts_real_rows_and_offers_the_drafts(
    api: AsyncClient, district_app: FastAPI
) -> None:
    """The spoken morning brief: every number is a count of real rows, and the drafts are only
    offered (they become tasks after the owner confirms them)."""
    from ezo_api.chancery.service import today
    from ezo_api.db.models import Decision, User

    services = district_app.state.services
    empty = (await api.get("/api/chancery/morning")).json()
    assert empty["items"] == [] and empty["offer"] is None
    assert "shoshilinch masala yo‘q" in empty["speech"]

    day = today(services.settings.timezone)
    yesterday = (day - timedelta(days=1)).isoformat()
    for title in ("Maktab tomini ta'mirlash", "Suv quvurini almashtirish"):
        await api.post("/api/chancery/tasks", json={"title": title, "due_on": yesterday})
    await api.post("/api/chancery/tasks", json={"title": "Eski hisobot", "due_on": "2024-01-10"})
    await api.post("/api/chancery/tasks", json={"title": "Muddatsiz ish"})

    row = await make_project(api, source_kind="import")
    url = f"/api/district/projects/{row['id']}/unemployment"
    areas = [("Mustaqillik", 4.0), ("Farovon", 3.0), ("Changir", 5.0)]
    for observed, bump in ((day - timedelta(days=2), 0.0), (day - timedelta(days=1), 1.0)):
        payload = {
            "source": "Bandlik bo'limi",
            "observed_on": observed.isoformat(),
            "confirmed": True,
            "areas": [
                {"name": n, "percent": p + (bump if n != "Changir" else -bump)} for n, p in areas
            ],
        }
        assert (await api.post(url, json=payload)).status_code == 200

    async with services.db.sessionmaker() as session:
        owner = (await session.scalars(select(User))).first()
        assert owner is not None
        decision = Decision(
            user_id=owner.id,
            source="manual",
            source_id="legal:lexuz:9100:uz",
            title="Bandlik farmoni",
            issuer="President of the Republic of Uzbekistan",
            doc_type="PF",
            number="PF-77",
            status="analysed",
            score=10,
            reasons=[],
            assignments=[
                {"title": f"{n}-band ijrosi", "for_us": True, "task_id": None} for n in range(4)
            ]
            + [{"title": "Boshqa idora", "for_us": False, "task_id": None}],
        )
        session.add(decision)
        await session.commit()
        decision_id = str(decision.id)

    brief = (await api.get("/api/chancery/morning")).json()
    kinds = {i["kind"]: i for i in brief["items"]}
    assert kinds["tasks_yesterday"]["count"] == 2
    assert kinds["tasks_overdue"]["count"] == 3
    assert kinds["employment"]["count"] == 2
    assert kinds["employment"]["details"][:2] == ["Farovon: 3% → 4%", "Mustaqillik: 4% → 5%"]
    assert kinds["decision"]["count"] == 4
    assert brief["offer"] == {
        "question": "Ko‘rsatishimni xohlaysizmi?",
        "link": f"/decisions?open={decision_id}",
        "decision_id": decision_id,
        "drafts": 4,
    }
    speech = brief["speech"]
    assert speech.startswith("Assalomu alaykum")
    assert "Kecha muddati tugagan topshiriqlardan ikkita bajarilmagan." in speech
    assert "Ikkita mahallada bandlik ko‘rsatkichi pasaygan" in speech
    assert "Prezidentning yangi qarorida tumanimizga tegishli to‘rtta band aniqlandi." in speech
    assert speech.endswith("Ko‘rsatishimni xohlaysizmi?")
    assert "yig‘ilish" not in speech  # no meeting today: nothing is said about meetings

    russian = (await api.get("/api/chancery/morning", params={"language": "ru"})).json()
    assert russian["speech"].startswith(("Доброе утро", "Здравствуйте"))
