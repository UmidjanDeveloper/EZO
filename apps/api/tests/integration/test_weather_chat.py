"""Asking Optimus about the weather: the live numbers (MET Norway first, Open-Meteo as fallback)
reach the model, the answer cites them, and a failed or switched-off source is said plainly
instead of guessed."""

from __future__ import annotations

from collections.abc import AsyncIterator

import httpx
import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from ezo_api import weather
from ezo_api.apis.tool import build_hub
from ezo_api.main import create_app
from ezo_api.providers.base import ModelProvider
from tests.apis_fake import FakeApis
from tests.conftest import make_settings
from tests.fakes import FakeProvider
from tests.integration.helpers import stream_chat


@pytest.fixture
def fake() -> FakeApis:
    return FakeApis()


def _app(database_url: str, providers: dict[str, ModelProvider], fake: FakeApis,
         **env: str) -> FastAPI:  # fmt: skip
    settings = make_settings(database_url, EZO_WEATHER_PLACE="Xatirchi", **env)
    app = create_app(settings, providers=providers)
    app.state.services.apis = build_hub(settings, fake.transport())
    return app


@pytest.fixture
def weather_app(database_url: str, providers: dict[str, ModelProvider], fake: FakeApis) -> FastAPI:
    return _app(database_url, providers, fake, EZO_API_CONTACT="ops@example.org")


@pytest.fixture
async def api(weather_app: FastAPI) -> AsyncIterator[AsyncClient]:
    async with AsyncClient(transport=ASGITransport(app=weather_app), base_url="http://test") as ac:
        yield ac
    await weather_app.state.services.db.dispose()


async def test_weather_question_gets_live_numbers_for_the_default_place(
    api: AsyncClient, fake: FakeApis, fake_anthropic: FakeProvider
) -> None:
    fake_anthropic.reply = "Xatirchida hozir -1,4°C, qor yog'yapti."

    events = await stream_chat(api, message="Bugun ob-havo qanday?")

    assert events[0][1]["agent"] == "general"
    system = fake_anthropic.requests[-1].system or ""
    assert "LIVE WEATHER from MET Norway for Xatirchi" in system
    assert "Now: -1.4°C" in system and weather.ANSWER_RULES in system
    assert fake.hosts_called() == {"api.met.no"}
    assert fake.requests[0].url.params["lat"] == "40.0700"
    assert fake.requests[0].headers["user-agent"] == "EZO/1.0 (+ops@example.org)"


async def test_a_bare_place_after_a_weather_question_reads_that_place(
    api: AsyncClient, fake: FakeApis, fake_anthropic: FakeProvider
) -> None:
    """Optimus asked "which place?" and the user answered only "Samarqand"."""
    fake_anthropic.reply = "Qaysi shahar ob-havosini bilmoqchisiz?"
    first = await stream_chat(api, message="Ob havo haqida malumot bera olasanmi?")
    conversation_id = first[0][1]["conversation_id"]
    fake.requests.clear()
    fake_anthropic.reply = "Samarqandda hozir ..."

    events = await stream_chat(api, message="Samarqand", conversation_id=conversation_id)

    assert events[0][1]["agent"] == "general"
    system = fake_anthropic.requests[-1].system or ""
    assert "LIVE WEATHER from MET Norway for Samarqand" in system
    assert fake.requests and fake.requests[0].url.params["lat"] == "39.6542"


async def test_weather_service_failure_is_not_guessed(
    api: AsyncClient, fake: FakeApis, fake_anthropic: FakeProvider
) -> None:
    fake.fail("api.met.no", lambda r: httpx.Response(500, content=b"down"))
    fake_anthropic.reply = "Hozir ob-havo ma'lumotini olib bo'lmadi."

    await stream_chat(api, message="Ertaga Samarqandda yomg'ir yog'adimi?")

    system = fake_anthropic.requests[-1].system or ""
    assert "failed" in system and "do NOT guess" in system
    assert "LIVE WEATHER" not in system


async def test_without_a_contact_or_licence_the_weather_is_not_invented(
    database_url: str,
    providers: dict[str, ModelProvider],
    fake: FakeApis,
    fake_anthropic: FakeProvider,
) -> None:
    app = _app(database_url, providers, fake)  # defaults: commercial mode, no contact
    fake_anthropic.reply = "Ob-havo manbasi hali ulanmagan."
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        await stream_chat(ac, message="Bugun ob-havo qanday?")
    await app.state.services.db.dispose()

    system = fake_anthropic.requests[-1].system or ""
    assert "No live weather source is switched on" in system and "do NOT guess" in system
    assert fake.requests == []


async def test_non_commercial_installations_use_open_meteo(
    database_url: str,
    providers: dict[str, ModelProvider],
    fake: FakeApis,
    fake_anthropic: FakeProvider,
) -> None:
    app = _app(database_url, providers, fake, EZO_COMMERCIAL_MODE="false")
    fake_anthropic.reply = "Xatirchida 0,2°C."
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        await stream_chat(ac, message="Bugun ob-havo qanday?")
    await app.state.services.db.dispose()

    system = fake_anthropic.requests[-1].system or ""
    assert "LIVE WEATHER from Open-Meteo for Xatirchi" in system
    assert fake.hosts_called() == {"api.open-meteo.com"}
