"""LegalResearchAgent and the official-source API end to end (fake model, scripted website)."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass

import httpx
import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from ezo_api.main import create_app
from ezo_api.official.local_clauses import DEFAULT_REGION
from ezo_api.providers.base import ModelProvider
from ezo_api.services import Services
from tests.conftest import make_settings
from tests.fakes import FakeProvider
from tests.integration.helpers import stream_chat
from tests.official_fixtures import (
    LRU_682,
    UZ_LATIN,
    FakeSite,
    Sleeps,
    amended,
    html,
    with_status,
)


@dataclass
class Legal:
    client: AsyncClient
    site: FakeSite
    services: Services


@pytest.fixture
async def legal(database_url: str, providers: dict[str, ModelProvider]) -> AsyncIterator[Legal]:
    settings = make_settings(database_url, EZO_OFFICIAL_SOURCES="lexuz")
    app: FastAPI = create_app(settings, providers=providers)
    services: Services = app.state.services
    site = FakeSite()
    site.routes[f"/docs/{LRU_682}"] = html(UZ_LATIN)
    services.official.fetcher = site.fetcher()
    sleeps = Sleeps()
    services.official._sleep = sleeps
    services.official._clock = sleeps.clock
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as client:
            yield Legal(client, site, services)
    finally:
        await services.db.dispose()


def system_of(fake: FakeProvider) -> str:
    return fake.requests[-1].system or ""


async def sync(legal: Legal, *ids: str, language: str = "uz") -> dict[str, object]:
    response = await legal.client.post(
        "/api/official/sources/lexuz/sync",
        json={"document_ids": list(ids), "language": language},
    )
    assert response.status_code == 201, response.text
    return response.json()  # type: ignore[no-any-return]


async def test_without_official_documents_ezo_says_so(
    legal: Legal, fake_anthropic: FakeProvider
) -> None:
    events = await stream_chat(legal.client, message="Mehnat kodeksida taʼtil necha kun?")
    meta = events[0][1]
    assert meta["agent"] == "legal_research" and meta["requested_agent_available"] is True
    # LEX.UZ is on here: Hamroh must not claim it is unavailable, only that no act was read.
    assert "LEX.UZ is connected" in system_of(fake_anthropic)
    assert "No synchronized official legal documents" not in system_of(fake_anthropic)
    # The question names a code, so Hamroh looked for it on LEX.UZ (found nothing here) —
    # one search, never a crawl.
    assert legal.site.log == ["/robots.txt", "/search/nat"]
    assert "Hamroh tried to find the act on LEX.UZ but could not" in system_of(fake_anthropic)


async def test_answer_uses_official_text_with_metadata_and_live_check(
    legal: Legal, fake_anthropic: FakeProvider
) -> None:
    run = await sync(legal, LRU_682)
    assert run["status"] == "completed" and run["counts"]["new"] == 1  # type: ignore[index]

    fake_anthropic.reply = "Qonunga koʻra hujjatlar milliy bazada eʼlon qilinadi [1]."
    events = await stream_chat(
        legal.client,
        message="Normativ-huquqiy hujjatlar toʻgʻrisidagi qonunda rasmiy eʼlon qilish haqida "
        "nima deyilgan?",
    )
    assert events[0][1]["agent"] == "legal_research"
    request = fake_anthropic.requests[-1]
    assert request.model == "claude-opus-5-5"  # legal answers use the reasoning route
    system = request.system or ""
    assert "Official document: Normativ-huquqiy hujjatlar toʻgʻrisida" in system
    assert "Number: O‘RQ-682" in system and "Adopted: 2021-04-20" in system
    assert "Status: not confirmed" in system and "NEVER say the act is currently in force" in system
    assert f"Official URL: https://lex.uz/docs/{LRU_682}" in system
    assert "re-checked live" in system
    assert legal.site.log.count(f"/docs/{LRU_682}") == 2  # sync + live check

    citations = events[-1][1]["message"]["metadata"]["citations"]
    assert citations[0]["url"] == f"https://lex.uz/docs/{LRU_682}"
    assert citations[0]["extra"]["legal"]["document_number"] == "O‘RQ-682"


async def test_failed_live_check_discloses_the_last_verified_time(
    legal: Legal, fake_anthropic: FakeProvider
) -> None:
    await sync(legal, LRU_682)

    def down() -> httpx.Response:
        raise httpx.ConnectError("unreachable")

    legal.site.routes[f"/docs/{LRU_682}"] = down
    legal.services.official.fetcher = legal.site.fetcher()
    await stream_chat(legal.client, message="Normativ-huquqiy hujjatlar qonuni hozir amaldami?")
    system = system_of(fake_anthropic)
    assert "live verification FAILED" in system and "Last verified retrieval: 20" in system
    assert "do not claim the act is currently in force" in system


async def test_cyrillic_question_finds_latin_text(
    legal: Legal, fake_anthropic: FakeProvider
) -> None:
    await sync(legal, LRU_682)
    await stream_chat(
        legal.client, message="Норматив-ҳуқуқий ҳужжатлар тўғрисидаги қонунда расмий эълон қилиш"
    )
    assert "Official document: Normativ-huquqiy hujjatlar toʻgʻrisida" in system_of(fake_anthropic)


async def test_revision_comparison_and_outdated_acts(
    legal: Legal, fake_anthropic: FakeProvider
) -> None:
    await sync(legal, LRU_682)
    legal.site.routes[f"/docs/{LRU_682}"] = html(amended(UZ_LATIN))
    second = await sync(legal, LRU_682)
    assert second["counts"]["amended"] == 1  # type: ignore[index]
    events = await stream_chat(
        legal.client,
        message="Normativ-huquqiy hujjatlar qonunining eski va yangi tahririni solishtir",
    )
    system = system_of(fake_anthropic)
    assert "Revision comparison of O‘RQ-682" in system and "1 added" in system
    assert "not official amendment dates" in system
    info = events[-1][1]["message"]["metadata"]["verification"]["legal"]
    changes = info["acts"][0]["comparison"]
    assert (changes["before"], changes["after"]) == (1, 2)
    assert any(not row["old"] and row["new"] for row in changes["rows"])

    # A repealed act is left out of current-law answers, but found for history questions.
    legal.site.routes["/docs/900"] = html(
        with_status(UZ_LATIN.replace("Normativ-huquqiy", "Davlat xaridlari"), "Kuchini yoʻqotgan")
    )
    await sync(legal, "900")
    await stream_chat(legal.client, message="Davlat xaridlari hujjatlar qonuni nima deydi?")
    assert "REPEALED" not in system_of(fake_anthropic)
    await stream_chat(legal.client, message="Davlat xaridlari hujjatlar qonunining oldingi tahriri")
    assert "Status: REPEALED (no longer in force)" in system_of(fake_anthropic)


async def test_official_api_lists_reviews_documents_and_revisions(legal: Legal) -> None:
    sources = (await legal.client.get("/api/official/sources")).json()
    by_key = {s["key"]: s for s in sources}
    assert by_key["lexuz"]["enabled"] is True and by_key["lexuz"]["access"] == "public_web_pages"
    assert "Checked 2026-11-19" in by_key["lexuz"]["review"]["robots_txt"]
    for key in ("govuz", "presidentuz", "eqaror", "ministries"):
        assert by_key[key]["can_be_enabled"] is False and by_key[key]["enabled"] is False

    refused = await legal.client.post(
        "/api/official/sources/govuz/sync", json={"document_ids": ["1"]}
    )
    assert refused.status_code == 400
    bad = await legal.client.post(
        "/api/official/sources/lexuz/sync", json={"document_ids": ["../x"]}
    )
    assert bad.status_code == 400

    await sync(legal, LRU_682)
    documents = (await legal.client.get("/api/official/documents")).json()
    assert len(documents) == 1 and documents[0]["document_number"] == "O‘RQ-682"
    detail = (await legal.client.get(f"/api/official/documents/{documents[0]['id']}")).json()
    assert [r["revision_number"] for r in detail["revisions"]] == [1]
    assert detail["provenance"]["connector"] == "lexuz"
    check = await legal.client.post(f"/api/official/documents/{documents[0]['id']}/verify")
    assert check.json()["state"] == "verified"
    runs = (await legal.client.get("/api/official/runs")).json()
    assert runs[0]["status"] == "completed"
    missing = await legal.client.get(f"/api/official/documents/{uuid.uuid4()}")
    assert missing.status_code == 404


async def test_sources_are_off_by_default(client: AsyncClient) -> None:
    response = await client.post(
        "/api/official/sources/lexuz/sync", json={"document_ids": [LRU_682]}
    )
    assert response.status_code == 409
    assert "EZO_OFFICIAL_SOURCES=lexuz" in response.json()["error"]["message"]
    sources = (await client.get("/api/official/sources")).json()
    assert not any(s["enabled"] for s in sources)


def listing(rows: list[tuple[str, str, str]]) -> httpx.Response:
    """LEX.UZ's search list, as its markup was checked live on 2026-11-19."""
    body = "".join(
        f'<tr class="dd-table__main-item"><td><i class="fa status_code_{state}"></i>'
        f'<a class="lx_link " href="/docs/{doc_id}" target="_blank">{title}</a>'
        '<span class="badge badge-pill badge-nine">Қонун</span></td></tr>'
        for state, doc_id, title in rows
    )
    return httpx.Response(200, headers={"content-type": "text/html; charset=utf-8"}, text=body)


async def test_an_act_named_in_a_question_is_fetched_from_lexuz_once(
    legal: Legal, fake_anthropic: FakeProvider
) -> None:
    legal.site.routes["/search/nat"] = listing(
        [
            (
                "y",
                "999",
                "«Норматив-ҳуқуқий ҳужжатлар тўғрисида»ги Қонунга ўзгартириш киритиш тўғрисида",
            ),
            ("y", LRU_682, "Норматив-ҳуқуқий ҳужжатлар тўғрисида"),
        ]
    )
    fake_anthropic.reply = "Javob [1]."
    question = "Normativ-huquqiy hujjatlar to'g'risidagi qonunning 1-moddasi nima deydi?"
    events = await stream_chat(legal.client, message=question)
    assert events[0][1]["agent"] == "legal_research"
    assert f"/docs/{LRU_682}" in legal.site.log and "/docs/999" not in legal.site.log
    system = system_of(fake_anthropic)
    assert f"Hamroh just read «Норматив-ҳуқуқий ҳужжатлар тўғрисида» (LEX.UZ {LRU_682})" in system
    assert "in force (as marked in the official source's list" in system

    # Asked again: the act is already read, so it is not searched for again; only the usual
    # live re-check of the act (its page and its status in the list) happens.
    before = len(legal.site.log)
    await stream_chat(legal.client, message=question)
    new = [p for p in legal.site.log[before:] if p != "/robots.txt"]
    assert new == [f"/docs/{LRU_682}", "/search/nat"]


async def test_core_acts_collection_is_read_in_the_background(
    legal: Legal, fake_anthropic: FakeProvider
) -> None:
    import asyncio

    from ezo_api.official.collections import COLLECTIONS

    for item in COLLECTIONS["hokimiyat"].items:
        legal.site.routes[f"/docs/{item.source_doc_id}"] = html(
            UZ_LATIN.replace("Normativ-huquqiy hujjatlar", item.title)
        )
    fake_anthropic.reply = "Boshladim."
    events = await stream_chat(legal.client, message="Hokimiyat uchun asosiy qonunlarni o'rgan")
    assert events[0][1]["agent"] == "legal_research"
    assert "Hamroh STARTED reading 12 core acts from LEX.UZ" in system_of(fake_anthropic)
    await asyncio.gather(*list(legal.services.official._tasks))
    listed = (await legal.client.get("/api/official/collections")).json()
    [hokimiyat] = listed
    assert all(item["read"] for item in hokimiyat["items"])
    [run] = (await legal.client.get("/api/official/runs")).json()
    assert run["status"] in ("completed", "partial") and run["counts"]["new"] == 12


async def test_the_exact_article_stays_in_the_citation(
    legal: Legal, fake_anthropic: FakeProvider
) -> None:
    """Acceptance case 10: the answer cites the article (section) it comes from, with the
    document number and the stored revision, not only the act's URL."""
    await sync(legal, LRU_682)
    fake_anthropic.reply = "Hujjatlar milliy bazada eʼlon qilinadi [1]."
    events = await stream_chat(
        legal.client,
        message="Normativ-huquqiy hujjatlar qonunida rasmiy eʼlon qilish qaysi moddada?",
    )
    system = system_of(fake_anthropic)
    assert "2-modda" in system
    citation = events[-1][1]["message"]["metadata"]["citations"][0]
    assert "2-modda" in (citation.get("heading") or "") + (citation.get("location") or "")
    assert citation["revision_number"] == 1
    assert citation["extra"]["legal"]["document_number"] == "O‘RQ-682"


async def test_lexuz_link_imports_only_the_linked_act(
    legal: Legal, fake_anthropic: FakeProvider
) -> None:
    fake_anthropic.reply = "Rasmiy e’lon qilish [1]."
    events = await stream_chat(
        legal.client,
        message=(
            f"https://lex.uz/docs/{LRU_682} hujjatida rasmiy eʼlon qilish haqida nima deyilgan?"
        ),
    )
    assert events[0][1]["agent"] == "legal_research"
    assert f"/docs/{LRU_682}" in legal.site.log
    citations = events[-1][1]["message"]["metadata"]["citations"]
    assert [citation["url"] for citation in citations] == [f"https://lex.uz/docs/{LRU_682}"]


async def test_an_official_number_scopes_the_search_and_its_article_comes_first(
    legal: Legal, fake_anthropic: FakeProvider
) -> None:
    """ "O'RQ-682 … 1-moddasi": the act is found by its number among the acts Hamroh has read
    and the named article is the first source, not whatever ranks first by keywords."""
    await sync(legal, LRU_682)
    fake_anthropic.reply = "Qonunning maqsadi [1]."
    events = await stream_chat(
        legal.client, message="O'RQ-682 qonunining 1-moddasini iqtibos bilan ayt."
    )
    citation = events[-1][1]["message"]["metadata"]["citations"][0]
    assert (citation.get("heading") or "").startswith("1-modda")
    assert citation["extra"]["legal"]["document_number"] == "O‘RQ-682"
    system = system_of(fake_anthropic)
    assert system.index("1-modda. Ushbu Qonunning maqsadi") < system.index("2-modda.")


async def test_an_unknown_official_number_is_not_guessed(
    legal: Legal, fake_anthropic: FakeProvider
) -> None:
    legal.site.routes["/search/nat"] = numbered_listing([])
    await stream_chat(legal.client, message="O'RQ-999 qonunining 2-moddasi nima deydi?")
    system = system_of(fake_anthropic)
    assert "official number ЎРҚ-999" in system and "its LEX.UZ link" in system
    # One search by number on LEX.UZ; nothing matched, so no act page was fetched.
    assert legal.site.log == ["/robots.txt", "/search/nat"]

    await sync(legal, LRU_682)
    await stream_chat(legal.client, message="O'RQ-999 qonunining 2-moddasi nima deydi?")
    assert "official number ЎРҚ-999" in system_of(fake_anthropic)


async def test_an_act_read_for_this_question_is_not_fetched_twice(
    legal: Legal, fake_anthropic: FakeProvider
) -> None:
    fake_anthropic.reply = "Rasmiy e’lon qilish [1]."
    await stream_chat(
        legal.client,
        message=f"https://lex.uz/docs/{LRU_682} hujjatining 2-moddasida nima deyilgan?",
    )
    assert legal.site.log.count(f"/docs/{LRU_682}") == 1
    system = system_of(fake_anthropic)
    assert "read live from LEX.UZ for this question" in system
    assert "live verification FAILED" not in system


def numbered_listing(rows: list[tuple[str, str, str]]) -> httpx.Response:
    """LEX.UZ's list for a search by number: each act's badge names its kind, date and number
    ("…, 28.01.2022 йилдаги ПФ-60-сон"), as checked live on 2026-12-09."""
    body = "".join(
        f'<tr class="dd-table__main-item"><td><i class="fa status_code_y"></i>'
        f'<a class="lx_link " href="/docs/{doc_id}" target="_blank">{title}</a>'
        f'<span class="badge badge-pill badge-nine">{details}</span></td></tr>'
        for doc_id, title, details in rows
    )
    return httpx.Response(200, headers={"content-type": "text/html; charset=utf-8"}, text=body)


DECREE = """<!doctype html><html lang="uz"><head><meta charset="utf-8">
<title>PF-60-son 28.01.2022. Sinov farmoni</title></head>
<body><main><article>
<h1>Sinov farmoni</h1>
<p>1. Birinchi band matni (illustrative text).</p>
<p>2. Quyidagilar belgilansin:</p>
<p>a) hokimliklar, vazirliklar va idoralar — 1-ilovaga muvofiq;</p>
<p>b) “Raqamli hokimlik” tizimi 2022-yil 1-martgacha joriy etilsin.</p>
<p>3. Uchinchi band (illustrative text).</p>
</article></main></body></html>"""


async def test_an_act_is_found_by_its_number_and_its_article_is_shown_verbatim(
    legal: Legal, fake_anthropic: FakeProvider
) -> None:
    """ "O'RQ-682 ning 1-moddasini nuqta-vergulgacha ayt": LEX.UZ's search by number finds the
    act (other acts with the same digits are skipped), Hamroh reads it, and the article's
    official text is appended under the answer exactly as stored — the model only explains."""
    legal.site.routes["/search/nat"] = numbered_listing(
        [
            ("777", "Бошқа қарор", "Президент қарори, 01.02.2025 йилдаги ПҚ-682-сон"),
            (
                LRU_682,
                "Норматив-ҳуқуқий ҳужжатлар тўғрисида",
                "Ўзбекистон Республикасининг Қонуни, 20.04.2021 йилдаги ЎРҚ-682-сон",
            ),
        ]
    )
    fake_anthropic.reply = "1-modda qonunning maqsadini belgilaydi [1]."
    events = await stream_chat(
        legal.client,
        message="O'RQ-682 qonunining 1-moddasini nuqta vergulgacha aytib ber",
    )
    assert f"/docs/{LRU_682}" in legal.site.log and "/docs/777" not in legal.site.log
    system = system_of(fake_anthropic)
    assert "appended automatically below your answer" in system
    message = events[-1][1]["message"]
    content = message["content"]
    assert content.startswith("1-modda qonunning maqsadini belgilaydi [1].")
    official = content.split("```lexuz\n", 1)[1].split("\n```", 1)[0]
    assert official == (
        "1-modda. Ushbu Qonunning maqsadi\n"
        "Ushbu Qonunning maqsadi normativ-huquqiy hujjatlarni ishlab chiqish, qabul qilish va "
        "eʼlon qilish sohasidagi munosabatlarni tartibga solishdan iborat (illustrative text)."
    )
    assert f"https://lex.uz/docs/{LRU_682}" in content.split("```")[-1]
    streamed = "".join(e[1]["text"] for e in events if e[0] == "delta")
    assert streamed == content


async def test_a_decree_clause_is_shown_verbatim_and_the_year_picks_the_act(
    legal: Legal, fake_anthropic: FakeProvider
) -> None:
    """Numbers restart every year (ПФ-60 of 2022 and of 2024 both exist): the year in the
    question picks the act, and the clause comes with its sub-items, every comma kept."""
    legal.site.routes["/search/nat"] = numbered_listing(
        [
            ("8001", "Бошқа фармон", "Президент Фармони, 05.03.2024 йилдаги ПФ-60-сон"),
            ("8000", "Синов фармони", "Президент Фармони, 28.01.2022 йилдаги ПФ-60-сон"),
        ]
    )
    legal.site.routes["/docs/8000"] = html(DECREE)
    legal.site.routes["/docs/8001"] = html(
        DECREE.replace("28.01.2022", "05.03.2024")
        .replace("Sinov", "Boshqa sinov")
        .replace("Birinchi band", "Boshqa birinchi band")
    )

    # Without a year the newest act is read and the other one is named.
    await stream_chat(legal.client, message="PF-60 farmonining 3-bandi nima?")
    assert "/docs/8001" in legal.site.log and "/docs/8000" not in legal.site.log
    assert "LEX.UZ lists other acts numbered ПФ-60" in system_of(fake_anthropic)

    fake_anthropic.reply = "2-band muddatlarni belgilaydi [1]."
    events = await stream_chat(
        legal.client, message="2022 yildagi PF-60 farmonining 2-bandini so'zma-so'z ayt"
    )
    assert "/docs/8000" in legal.site.log
    content = events[-1][1]["message"]["content"]
    assert "28.01.2022" in content.split("```lexuz", 1)[0]
    official = content.split("```lexuz\n", 1)[1].split("\n```", 1)[0]
    card = events[-1][1]["message"]["metadata"]["citations"][-1]
    assert card["official_part"] and card["heading"] == "2-band"
    assert card["excerpt"] == official and card["url"].endswith("/8000")
    assert official == (
        "2. Quyidagilar belgilansin:\n"
        "a) hokimliklar, vazirliklar va idoralar — 1-ilovaga muvofiq;\n"
        "b) “Raqamli hokimlik” tizimi 2022-yil 1-martgacha joriy etilsin."
    )

    # Asked again without a year: the act already read is used, and its date is stated.
    await stream_chat(legal.client, message="PF-60 farmonining 1-bandi nima?")
    assert "Official numbers like ПФ-60 restart each year" in system_of(fake_anthropic)


async def test_a_number_from_another_year_is_not_substituted(
    legal: Legal, fake_anthropic: FakeProvider
) -> None:
    legal.site.routes["/search/nat"] = numbered_listing(
        [("8001", "Бошқа фармон", "Президент Фармони, 05.03.2024 йилдаги ПФ-60-сон")]
    )
    await stream_chat(legal.client, message="2019 yildagi PF-60 farmoni nima haqida?")
    assert "/docs/8001" not in legal.site.log
    assert "LEX.UZ has no act ПФ-60 adopted in 2019" in system_of(fake_anthropic)


DISTRICT_DECREE = (
    '<!doctype html><html lang="uz"><head><meta charset="utf-8">\n'
    "<title>PF-77-son 02.02.2026. Bandlik farmoni</title></head>\n"
    "<body><main><article>\n"
    "<h1>Bandlikni oshirish to'g'risida (illustrative text)</h1>\n"
    "<p>1. Farmonning maqsadi aholi bandligini oshirish.</p>\n"
    "<p>2. Qoraqalpog‘iston Respublikasi Vazirlar Kengashi, viloyatlar va"
    " Toshkent shahar hokimliklari 2027-yil 1-martgacha mahallalarda"
    " ishsizlar ro‘yxatini yangilashni ta’minlasin.</p>\n"
    "<p>3. Navoiy viloyati Xatirchi tumanida kasb-hunar markazi tashkil"
    " etilsin. Mas’ul: Bandlik vazirligi.</p>\n"
    "<p>4. Moliya vazirligi har chorakda mablag‘ ajratsin.</p>\n"
    "</article></main></body></html>"
)


def decree_listing() -> object:
    return numbered_listing(
        [("9100", "Бандлик фармони", "Президент Фармони, 02.02.2026 йилдаги ПФ-77-сон")]
    )


async def test_district_clauses_are_cited_and_saved_as_task_drafts(
    legal: Legal, fake_anthropic: FakeProvider
) -> None:
    legal.site.routes["/search/nat"] = decree_listing()  # type: ignore[assignment]
    legal.site.routes["/docs/9100"] = html(DISTRICT_DECREE)
    fake_anthropic.reply = (
        "PF-77 farmonida tumanimizga tegishli ikki band bor [1]. 3-band Xatirchida markaz "
        "tashkil etishni belgilaydi [2]. 2-band ro‘yxatni 2027-yil 1-martgacha yangilashni "
        "talab qiladi [3]. Ko‘rsatishimni xohlaysizmi?"
    )
    events = await stream_chat(
        legal.client,
        message="PF-77 farmonining tumanimizga tegishli bandlari bo'yicha topshiriq "
        "loyihalarini tayyorla",
    )
    assert events[0][1]["agent"] == "legal_research"
    system = system_of(fake_anthropic)
    assert "found 2 that concern the owner's district" in system
    assert DEFAULT_REGION in system  # the owner has not set a region yet
    assert "task drafts from these clauses (NOT created yet)" in system
    assert "Mas’ul: Bandlik vazirligi" in system or "Mas'ul: Bandlik vazirligi" in system

    meta = events[-1][1]["message"]["metadata"]
    legal_meta = meta["verification"]["legal"]
    clauses = legal_meta["clauses"]
    assert [c["label"] for c in clauses] == ["3-band", "2-band"]
    assert clauses[0]["responsible"] == "Bandlik vazirligi"
    assert clauses[1]["deadline"] == "2027-yil 1-martgacha"
    assert clauses[1]["responsible"].startswith("Qoraqalpog'iston Respublikasi Vazirlar Kengashi")
    assert legal_meta["clauses_total"] == 4
    assert [c["n"] for c in clauses] == [2, 3]
    act = legal_meta["acts"][0]
    assert act["number"] and "77" in act["number"] and act["n"] == 1 and act["editions"] == 1
    assert act["check"] == "fresh"  # read from LEX.UZ for this very question
    assert legal_meta["coverage"] == {"claims": 3, "cited": 3, "uncited": []}
    assert legal_meta["drafts"]["count"] == 2

    # The drafts wait on «Yangi qarorlar»; nothing became a task on its own.
    listed = (await legal.client.get("/api/decisions")).json()["items"]
    draft = next(d for d in listed if d["id"] == legal_meta["drafts"]["decision_id"])
    assert [a["task_id"] for a in draft["assignments"]] == [None, None]
    assert draft["assignments"][1]["deadline_text"] == "2027-yil 1-martgacha"

    # The owner confirms one with an assignee; asking again keeps that task, adds no copy.
    made = await legal.client.post(
        f"/api/decisions/{draft['id']}/tasks",
        json={"picks": [{"index": 0, "assignee": "Tuman bandlik markazi"}]},
    )
    assert made.status_code == 201, made.text
    await stream_chat(
        legal.client,
        message="PF-77 farmonining tumanimizga tegishli bandlari bo'yicha topshiriq "
        "loyihalarini tayyorla",
    )
    again = (await legal.client.get("/api/decisions")).json()["items"]
    draft = next(d for d in again if d["id"] == draft["id"])
    assert len(draft["assignments"]) == 2
    assert draft["assignments"][0]["task_id"] is not None


async def test_a_repealed_act_is_flagged_first_with_lexuz_notice(
    legal: Legal, fake_anthropic: FakeProvider
) -> None:
    legal.site.routes["/search/nat"] = decree_listing()  # type: ignore[assignment]
    page = with_status(DISTRICT_DECREE, "Kuchini yo'qotgan").replace(
        "<h1>",
        "<p>Hujjat 2026-yil 9-iyundagi PF-120-sonli farmon bilan kuchini yo‘qotgan.</p><h1>",
        1,
    )
    legal.site.routes["/docs/9100"] = html(page)
    fake_anthropic.reply = "Farmon kuchini yo‘qotgan [1]. Farmonga ko‘ra jarima belgilanadi."
    events = await stream_chat(legal.client, message="PF-77 farmonining 4-bandi nima?")
    system = system_of(fake_anthropic)
    assert "has LOST FORCE" in system and "FIRST sentence" in system
    assert "PF-120-sonli farmon bilan kuchini yo'qotgan" in system
    legal_meta = events[-1][1]["message"]["metadata"]["verification"]["legal"]
    assert legal_meta["acts"][0]["status"] == "repealed"
    assert "PF-120" in legal_meta["acts"][0]["repeal_notice"]
    # A legal statement without a source number is counted and shown.
    assert legal_meta["coverage"] == {
        "claims": 2,
        "cited": 1,
        "uncited": ["Farmonga ko‘ra jarima belgilanadi."],
    }
    assert "clauses" not in legal_meta  # no district question, no district scan


async def test_constitution_by_name_exposes_the_exact_part_for_voice(
    legal: Legal, fake_anthropic: FakeProvider
) -> None:
    title = "Ўзбекистон Республикаси Конституцияси"
    legal.site.routes["/docs/6445145"] = html(
        f"<title>30.04.2023. {title}</title>"
        + "".join(
            f'<div class="{kind} lx_elem"><div name="-{i}" id="-{i}">{line}</div></div>'
            for i, (kind, line) in enumerate(
                [
                    ("CLAUSE_DEFAULT", "5-модда."),
                    ("ACT_TEXT", "Давлат рамзлари давлат ҳимоясидадир."),
                    ("CLAUSE_DEFAULT", "6-модда."),
                    ("ACT_TEXT", "Ўзбекистон Республикасининг пойтахти — Тошкент шаҳри."),
                ],
                1,
            )
        )
    )
    legal.site.routes["/search/nat"] = listing([("y", "6445145", title)])
    fake_anthropic.reply = "Davlat ramzlari [1]."
    events = await stream_chat(legal.client, message="Konstitutsiyamizning 5-moddasini ko‘rsat")
    citations = events[-1][1]["message"]["metadata"]["citations"]
    part = next(c for c in citations if c.get("official_part"))
    assert part["url"] == "https://lex.uz/docs/6445145"
    assert part["heading"] == "5-modda"
    assert "рамзлари" in part["excerpt"] and "Тошкент" not in part["excerpt"]
