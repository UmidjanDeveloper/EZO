"""Asking EZO about the weather: the live Open-Meteo numbers reach the model, the answer cites
them, and a failed read is said plainly instead of guessed."""

from __future__ import annotations

from collections.abc import AsyncIterator

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from ezo_api import weather
from ezo_api.main import create_app
from ezo_api.providers.base import ModelProvider
from tests.conftest import make_settings
from tests.fakes import FakeProvider
from tests.integration.helpers import stream_chat
from tests.learning_web import FakeWeb
from tests.unit.test_weather import forecast_body


@pytest.fixture
def web() -> FakeWeb:
    return FakeWeb()


@pytest.fixture
def weather_app(database_url: str, providers: dict[str, ModelProvider], web: FakeWeb) -> FastAPI:
    settings = make_settings(database_url, EZO_WEATHER_PLACE="Xatirchi")
    return create_app(settings, providers=providers, fetcher=web.fetcher())


@pytest.fixture
async def api(weather_app: FastAPI) -> AsyncIterator[AsyncClient]:
    async with AsyncClient(transport=ASGITransport(app=weather_app), base_url="http://test") as ac:
        yield ac
    await weather_app.state.services.db.dispose()


async def test_weather_question_gets_live_numbers_for_the_default_place(
    api: AsyncClient, web: FakeWeb, fake_anthropic: FakeProvider
) -> None:
    xatirchi = weather.default_place("Xatirchi")
    web.add(weather.forecast_url(xatirchi, "Asia/Tashkent"), forecast_body(temp=-1.4))
    fake_anthropic.reply = "Xatirchida hozir -1,4°C, qor yog'yapti."

    events = await stream_chat(api, message="Bugun ob-havo qanday?")

    assert events[0][1]["agent"] == "general"
    system = fake_anthropic.requests[-1].system or ""
    assert "LIVE WEATHER from Open-Meteo for Xatirchi" in system
    assert "Now: -1.4°C" in system and weather.ANSWER_RULES in system
    assert len(web.requests) == 1 and "latitude=40.0700" in web.requests[0]


async def test_weather_service_failure_is_not_guessed(
    api: AsyncClient, web: FakeWeb, fake_anthropic: FakeProvider
) -> None:
    samarqand = weather.places_in("Samarqand")[0]
    web.add(weather.forecast_url(samarqand, "Asia/Tashkent"), "down", status=500)
    fake_anthropic.reply = "Hozir ob-havo ma'lumotini olib bo'lmadi."

    await stream_chat(api, message="Ertaga Samarqandda yomg'ir yog'adimi?")

    system = fake_anthropic.requests[-1].system or ""
    assert "failed" in system and "do NOT guess" in system
    assert "LIVE WEATHER" not in system
