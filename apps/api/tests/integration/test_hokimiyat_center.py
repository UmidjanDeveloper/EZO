"""Hokimiyat center: the hokim sees the administrator's projects, asks Hamroh about them and
gets a Word report with charts; setting projects up stays with the administrator."""

from __future__ import annotations

import io
from typing import Any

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


async def test_the_hokim_sees_asks_and_gets_a_word_report_but_cannot_set_up(
    database_url: str,
    providers: dict[str, ModelProvider],
    fake_anthropic: FakeProvider,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from tests.integration.test_roles_signup import ADMIN_PASS, STAFF_PASS

    monkeypatch.setenv("EZO_DISTRICT_API_TOKEN_XATIRCHI", "platform-key-456")
    web = FakeWeb()
    stats = {**PLATFORM_STATS, "jadvallar": [*PLATFORM_STATS["jadvallar"], DAILY, SHARES]}
    web.add(PLATFORM, stats, content_type="application/json")
    setup_key = "h" * 40
    settings = make_settings(database_url, EZO_AUTH_MODE="token", EZO_API_TOKEN=setup_key)
    app = create_app(settings, providers=providers, fetcher=web.fetcher())
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as api:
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
            f"/api/admin/users/{hokim_id}",
            json={"status": "active", "role": "hokim"},
            headers=as_admin,
        )
        assert made.status_code == 200, made.text
        login = await api.post(
            "/api/auth/login", json={"email": "hokim@x.uz", "password": STAFF_PASS}
        )
        as_hokim = {"Authorization": f"Bearer {login.json()['token']}"}

        # The administrator connects the platform once.
        created = await api.post(
            "/api/district/projects",
            json={"name": "Xatirchi bandlik", "aliases": ["bandlik"], "source_kind": "api",
                  "source": SOURCE},
            headers=as_admin,
        )  # fmt: skip
        assert created.status_code == 201, created.text
        project = created.json()
        synced = await api.post(f"/api/district/projects/{project['id']}/sync", headers=as_admin)
        assert synced.json()["ok"] is True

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
