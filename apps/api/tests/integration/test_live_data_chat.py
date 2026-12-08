"""Questions answered from the public data APIs: Optimus picks the source, the numbers reach the
model with source, date and units, the call is recorded, and ordinary chat sends nothing."""

from __future__ import annotations

from collections.abc import AsyncIterator

import httpx
import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from ezo_api.apis.tool import LIVE_RULES, build_hub
from ezo_api.db.models import ToolCall
from ezo_api.main import create_app
from ezo_api.providers.base import ModelProvider
from tests.apis_fake import FakeApis
from tests.conftest import make_settings
from tests.fakes import FakeProvider
from tests.integration.helpers import stream_chat


@pytest.fixture
def fake() -> FakeApis:
    return FakeApis()


@pytest.fixture
def live_app(database_url: str, providers: dict[str, ModelProvider], fake: FakeApis) -> FastAPI:
    settings = make_settings(database_url)  # the defaults: commercial mode, no contact, no keys
    app = create_app(settings, providers=providers)
    app.state.services.apis = build_hub(settings, fake.transport())
    return app


@pytest.fixture
async def api(live_app: FastAPI) -> AsyncIterator[AsyncClient]:
    async with AsyncClient(transport=ASGITransport(app=live_app), base_url="http://test") as ac:
        yield ac
    await live_app.state.services.db.dispose()


async def test_currency_question_reads_the_central_bank(
    api: AsyncClient, live_app: FastAPI, fake: FakeApis, fake_anthropic: FakeProvider
) -> None:
    fake_anthropic.reply = "Markaziy bank kursi bo'yicha 100 USD = 1 275 042 so'm."

    events = await stream_chat(api, message="100 USD necha so'm?")

    assert events[0][1]["agent"] == "general"
    system = fake_anthropic.requests[-1].system or ""
    assert "LIVE DATA «currency» from cbu (tool cbu_rates)" in system
    assert '"in_sum":"1275042.00"' in system and "data_as_of 2026-12-05" in system
    assert LIVE_RULES in system
    assert fake.hosts_called() == {"cbu.uz"}
    async with live_app.state.services.db.sessionmaker() as session:
        calls = (await session.execute(select(ToolCall.tool_name, ToolCall.status))).all()
    assert ("cbu_rates", "ok") in [tuple(c) for c in calls]


async def test_population_question_reads_the_world_bank(
    api: AsyncClient, fake: FakeApis, fake_anthropic: FakeProvider
) -> None:
    fake_anthropic.reply = "Jahon banki ma'lumotiga ko'ra 2025-yilda 37 mln."

    await stream_chat(api, message="O'zbekiston aholisi qancha?")

    system = fake_anthropic.requests[-1].system or ""
    assert "from worldbank" in system and '"year":"2025"' in system
    assert "lag the national statistics agency" in system


@pytest.mark.parametrize(
    ("question", "host", "marker"),
    [
        ("arXiv dan transformer haqida preprint", "api.openalex.org", "from openalex"),
        ("Bugungi yangiliklar", "api.gdeltproject.org", "from gdelt"),
        ("Oxirgi zilzilalar haqida ma'lumot", "earthquake.usgs.gov", "from usgs"),
    ],
)
async def test_e2e_questions_reach_their_source(
    api: AsyncClient, fake: FakeApis, fake_anthropic: FakeProvider,
    question: str, host: str, marker: str,
) -> None:  # fmt: skip
    fake_anthropic.reply = "Javob."

    await stream_chat(api, message=question)

    system = fake_anthropic.requests[-1].system or ""
    assert marker in system and "<<external data>>" in system
    assert fake.hosts_called() == {host}


async def test_literature_requests_keep_the_academic_agent(
    api: AsyncClient, fake: FakeApis, fake_anthropic: FakeProvider
) -> None:
    # "Ilmiy maqolalar top" builds a reference list with files (existing academic flow).
    fake_anthropic.reply = "Manbalar."

    events = await stream_chat(api, message="Sun'iy intellekt haqida ilmiy maqolalar top")

    assert events[0][1]["agent"] == "document"
    assert fake.requests == []


async def test_time_zone_question_needs_no_network(
    api: AsyncClient, fake: FakeApis, fake_anthropic: FakeProvider
) -> None:
    fake_anthropic.reply = "Nyu-Yorkda hozir ..."

    await stream_chat(api, message="Nyu-Yorkda soat necha?")

    system = fake_anthropic.requests[-1].system or ""
    assert "from iana-tz" in system and "America/New_York" in system
    assert fake.requests == []


async def test_a_failed_source_is_reported_not_guessed(
    api: AsyncClient, fake: FakeApis, fake_anthropic: FakeProvider
) -> None:
    fake.fail("cbu.uz", lambda r: httpx.Response(503, content=b"busy"))
    fake_anthropic.reply = "Kursni hozir olib bo'lmadi."

    await stream_chat(api, message="Dollar kursi qancha?")

    system = fake_anthropic.requests[-1].system or ""
    assert "could not be read" in system and "do NOT guess" in system
    assert LIVE_RULES not in system


async def test_ordinary_chat_calls_no_data_api(
    api: AsyncClient, fake: FakeApis, fake_anthropic: FakeProvider
) -> None:
    fake_anthropic.reply = "Salom!"

    await stream_chat(api, message="Salom, qalaysan?")

    assert fake.requests == []
    assert "LIVE DATA" not in (fake_anthropic.requests[-1].system or "")


async def test_switched_off_sources_leave_the_normal_answer_alone(
    api: AsyncClient, fake: FakeApis, fake_anthropic: FakeProvider
) -> None:
    # Open Library needs EZO_API_CONTACT: without it the question is answered as before.
    fake_anthropic.reply = "Alisher Navoiyning asarlari: Xamsa, ..."

    await stream_chat(api, message="Alisher Navoiy haqida kitoblar tavsiya qil")

    assert fake.requests == []
    assert "LIVE DATA" not in (fake_anthropic.requests[-1].system or "")
