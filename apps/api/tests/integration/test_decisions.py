"""Yangi qarorlar end to end: the LEX.UZ feed is checked under its rules, acts are scored
for the owner's district, an act's assignments are read (fake model) and chosen ones
become Devonxona tasks."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from dataclasses import dataclass

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from ezo_api.decisions.service import watch_due
from ezo_api.main import create_app
from ezo_api.providers.base import ModelProvider
from ezo_api.services import Services
from tests.conftest import make_settings
from tests.decisions_fixtures import (
    ACT_PAGE,
    CABINET,
    LATER,
    OTHER_COUNCIL,
    PRESIDENT,
    SCAN_PAGE,
    feed,
    rss,
    scanned_pdf,
)
from tests.fakes import FakeProvider
from tests.official_fixtures import FakeSite, Sleeps, html


@dataclass
class Watch:
    client: AsyncClient
    site: FakeSite
    services: Services


@pytest.fixture
async def watch(database_url: str, providers: dict[str, ModelProvider]) -> AsyncIterator[Watch]:
    app: FastAPI = create_app(make_settings(database_url), providers=providers)
    services: Services = app.state.services
    site = FakeSite()
    site.routes["/uz/rss"] = rss(feed(PRESIDENT, CABINET, OTHER_COUNCIL))
    site.routes["/docs/9000001"] = html(ACT_PAGE)
    services.official.fetcher = site.fetcher()
    services.official._sleep = Sleeps()
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as client:
            yield Watch(client, site, services)
    finally:
        await services.db.dispose()


async def test_check_scores_new_acts_for_the_owners_district(watch: Watch) -> None:
    api = watch.client
    settings = await api.put(
        "/api/decisions/watch",
        json={"region": "Navoiy viloyati, Xatirchi tumani", "keywords": "bandlik, suv"},
    )
    assert settings.status_code == 200, settings.text

    checked = await api.post("/api/decisions/check")
    assert checked.status_code == 200, checked.text
    # The first check fills the list and sends no message.
    assert checked.json() == {"new": 3, "important": 2, "notified": False}
    assert "/robots.txt" in watch.site.log and "/uz/rss" in watch.site.log

    listing = (await api.get("/api/decisions")).json()
    by_number = {d["number"]: d for d in listing["items"]}
    president = by_number["PQ-500"]
    assert president["doc_type"] == "Qaror" and president["adopted_on"] == "2026-12-03"
    assert president["url"] == "https://lex.uz/docs/9000001"
    assert president["score"] >= 4 and "Prezident hujjati (Qaror)" in president["reasons"]
    assert any("bandlik" in r for r in president["reasons"])
    assert by_number["700"]["score"] >= 4  # Cabinet + the owner's topic "suv"
    assert by_number["VII-34-97-2-35-K/26"]["score"] < 4  # another district's council
    assert listing["important_new"] == 2

    # A second check finds nothing new.
    again = await api.post("/api/decisions/check")
    assert again.json()["new"] == 0

    # The owner's own district in a new act's title counts.
    watch.site.routes["/uz/rss"] = rss(feed(LATER, PRESIDENT))
    later = (await api.post("/api/decisions/check")).json()
    assert later["new"] == 1 and later["important"] == 1
    items = (await api.get("/api/decisions", params={"important": True})).json()["items"]
    assert any(i["number"] == "701" and any("xatirchi" in r for r in i["reasons"]) for i in items)


async def test_assignments_are_read_and_become_chancery_tasks(
    watch: Watch, fake_anthropic: FakeProvider
) -> None:
    api = watch.client
    await api.post("/api/decisions/check")
    president = next(
        d for d in (await api.get("/api/decisions")).json()["items"] if d["number"] == "PQ-500"
    )
    fake_anthropic.replies = [
        json.dumps(
            {
                "summary": "Mahallalarda bandlik xaritasi tuziladi.",
                "assignments": [
                    {
                        "title": "Har bir mahallada bandlik xaritasini tuzish",
                        "responsible": "Tumanlar va shaharlar hokimlari",
                        "due_on": "2027-03-01",
                        "deadline_text": "2027-yil 1-martgacha",
                        "for_us": True,
                    },
                    {
                        "title": "Natijalarni Vazirlar Mahkamasiga kiritish",
                        "responsible": "Bandlik vazirligi",
                        "due_on": "not a date",
                        "for_us": False,
                    },
                    {"title": "x"},
                ],
            }
        )
    ]
    analysed = await api.post(f"/api/decisions/{president['id']}/analyse")
    assert analysed.status_code == 200, analysed.text
    body = analysed.json()
    assert body["status"] == "analysed"
    assert body["summary"] == "Mahallalarda bandlik xaritasi tuziladi."
    assert [a["for_us"] for a in body["assignments"]] == [True, False]
    assert body["assignments"][1]["due_on"] is None  # never a guessed date
    # The act's own text went to the model.
    sent = fake_anthropic.requests[-1].messages[-1].content
    assert "bandlik xaritasini tuzsin" in str(sent)

    made = await api.post(
        f"/api/decisions/{president['id']}/tasks",
        json={"picks": [{"index": 0, "assignee": "Aliyev Botir"}]},
    )
    assert made.status_code == 201, made.text
    created = made.json()["created"]
    assert len(created) == 1 and created[0]["number"].startswith("T-2027-")
    assert "Qaror PQ-500" in created[0]["title"]
    tasks = (await api.get("/api/chancery/tasks")).json()
    task = next(t for t in tasks if t["number"] == created[0]["number"])
    assert task["due_on"] == "2027-03-01" and task["assignee"] == "Aliyev Botir"

    # The same assignment never becomes a second task, and the reading is kept.
    twice = await api.post(
        f"/api/decisions/{president['id']}/tasks", json={"picks": [{"index": 0}]}
    )
    assert twice.json()["created"] == []
    assert (await api.post(f"/api/decisions/{president['id']}/analyse")).status_code == 409
    bad = await api.post(f"/api/decisions/{president['id']}/tasks", json={"picks": [{"index": 5}]})
    assert bad.status_code == 422


async def test_pasted_meeting_minutes_are_read_right_away(
    watch: Watch, fake_anthropic: FakeProvider
) -> None:
    fake_anthropic.replies = [
        '```json\n{"summary": "Yig‘ilish.", "assignments": [{"title": "Yo‘llarni '
        'taʼmirlash rejasini tayyorlash", "responsible": "Tuman hokimi", "due_on": null, '
        '"deadline_text": "bir oy ichida", "for_us": true}]}\n```'
    ]
    response = await watch.client.post(
        "/api/decisions/manual",
        json={
            "title": "Prezident videoselektori, 3-dekabr",
            "text": "Tuman hokimlari bir oy ichida yo‘llarni taʼmirlash rejasini tayyorlasin. " * 3,
        },
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["source"] == "manual" and body["status"] == "analysed"
    assert body["assignments"][0]["deadline_text"] == "bir oy ichida"
    assert body["text"].startswith("Tuman hokimlari")


async def test_cron_checks_each_watch_at_most_every_half_hour(watch: Watch) -> None:
    await watch.client.get("/api/decisions/watch")  # creates the owner's watch
    first = await watch_due(watch.services)
    # No region or topics set: only the President's act reaches the default threshold.
    assert first == {"watches": 1, "new": 3, "important": 1}
    assert await watch_due(watch.services) == {"watches": 0}


async def test_a_refused_feed_is_reported_not_worked_around(watch: Watch) -> None:
    import httpx

    watch.site.routes["/uz/rss"] = httpx.Response(403)
    response = await watch.client.post("/api/decisions/check")
    assert response.status_code == 502
    assert "refused access" in response.json()["error"]["message"]
    assert (await watch.client.get("/api/decisions/watch")).json()["last_error"]


async def test_an_act_published_as_a_scan_is_read_from_its_first_pages(
    watch: Watch, fake_anthropic: FakeProvider
) -> None:
    import httpx

    watch.site.routes["/docs/9000002"] = html(SCAN_PAGE)
    watch.site.routes["/pdffile/9000002"] = httpx.Response(
        200, content=scanned_pdf(12), headers={"content-type": "application/pdf"}
    )
    await watch.client.post("/api/decisions/check")
    cabinet = next(
        d
        for d in (await watch.client.get("/api/decisions")).json()["items"]
        if d["number"] == "700"
    )
    fake_anthropic.replies = ['{"summary": "Suv.", "assignments": []}']
    response = await watch.client.post(f"/api/decisions/{cabinet['id']}/analyse")
    assert response.status_code == 200, response.text
    assert "10/12 sahifa AI orqali o‘qildi" in response.json()["summary"]
    request = fake_anthropic.requests[-1]
    images = request.messages[-1].images
    assert len(images) == 10 and all(i.mime_type == "image/jpeg" for i in images)
    assert "pages 1-10 of the scanned document" in request.messages[-1].content


async def test_chat_lists_new_acts_and_reads_a_named_one(
    watch: Watch, fake_anthropic: FakeProvider
) -> None:
    from tests.integration.helpers import stream_chat

    fake_anthropic.replies = ["Mana yangi qarorlar [1]."]
    events = await stream_chat(watch.client, message="Yangi qarorlar bormi? Tekshir")
    assert events[0][1]["agent"] == "decisions"
    system = fake_anthropic.requests[-1].system or ""
    assert "Qaror PQ-500 (03.12.2026): Mahallalarda aholi bandligini" in system
    assert "https://lex.uz/docs/9000001" in system
    citation = events[-1][1]["message"]["metadata"]["citations"][0]
    assert citation["url"].startswith("https://lex.uz/docs/")
    assert not citation.get("official_part")

    fake_anthropic.replies = [
        '{"summary": "Bandlik.", "assignments": [{"title": "Bandlik xaritasini tuzish", '
        '"responsible": "Tuman hokimlari", "due_on": "2027-03-01", "for_us": true}]}',
        "PQ-500 bo'yicha topshiriqlar.",
    ]
    events = await stream_chat(
        watch.client, message="PQ-500 bo'yicha bizga qanday topshiriqlar bor?"
    )
    assert events[0][1]["agent"] == "decisions"
    system = fake_anthropic.requests[-1].system or ""
    assert "Assignments for local hokimiyats:" in system
    assert "• Bandlik xaritasini tuzish [Tuman hokimlari] — 2027-03-01" in system


async def test_asking_for_lexuz_news_reads_the_feed(
    watch: Watch, fake_anthropic: FakeProvider
) -> None:
    """The owner's words: "lex.uz dagi eng oxirgi yangiliklar" means the newest acts, read live."""
    from tests.integration.helpers import stream_chat

    fake_anthropic.replies = ["Mana LEX.UZ dagi yangi hujjatlar."]
    events = await stream_chat(watch.client, message="lex.uz dagi eng oxirgi yangiliklar")
    assert events[0][1]["agent"] == "decisions"
    system = fake_anthropic.requests[-1].system or ""
    assert "Qaror PQ-500 (03.12.2026): Mahallalarda aholi bandligini" in system
    assert "https://lex.uz/docs/9000001" in system


async def test_first_brief_and_decision_reads_preserve_concurrent_settings(watch: Watch) -> None:
    import asyncio

    api = watch.client
    assert (await api.get("/api/me")).status_code == 200
    responses = await asyncio.gather(
        api.get("/api/decisions?important=true&status=new"),
        api.get("/api/decisions?status=analysed"),
        api.put("/api/decisions/watch", json={"region": "Xatirchi", "keywords": "bandlik"}),
    )
    assert all(response.status_code == 200 for response in responses)
    assert (await api.get("/api/decisions")).json()["watch"]["region"] == "Xatirchi"
