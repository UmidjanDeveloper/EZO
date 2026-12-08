"""Live weather: which questions are about the weather, which place and days they mean, and
how the provider's answer (MET Norway, Open-Meteo) or its failure reaches the model."""

from __future__ import annotations

from dataclasses import replace
from datetime import date, datetime
from typing import Any
from zoneinfo import ZoneInfo

import httpx
import pytest

from ezo_api import weather
from ezo_api.apis.core import ApiConfig, ApiHub, ApiResult
from tests.apis_fake import FULL_CONFIG, FakeApis, forecast_body, make_hub

SATURDAY = date(2026, 12, 5)
NOW = datetime(2026, 12, 5, 12, 15, tzinfo=ZoneInfo("Asia/Tashkent"))


@pytest.mark.parametrize(
    "text",
    [
        "Bugun ob-havo qanday?",
        "obi havo qanaqa bo'ladi ertaga",
        "Ertaga Samarqandda yomg'ir yog'adimi?",
        "Toshkentda havo necha gradus?",
        "Hafta davomida ob havo",
        "What's the weather in Navoiy?",
        "Какая погода завтра?",
        "Бугун об-ҳаво қандай?",
    ],
)
def test_weather_questions_are_recognised(text: str) -> None:
    assert weather.wants_weather(text)


@pytest.mark.parametrize(
    "text",
    [
        "Nega bandlikda xatlov ketmayapti?",
        "Havoladagi hujjatni o'qi",
        "Prezident qarorini topib ber",
        "Qor tozalash bo'yicha topshiriq yoz",
    ],
)
def test_other_questions_are_not_weather(text: str) -> None:
    assert not weather.wants_weather(text)


def test_places_are_found_with_uzbek_and_russian_endings() -> None:
    assert [p.name for p in weather.places_in("Ertaga Samarqandda yomg'ir yog'adimi?")] == [
        "Samarqand"
    ]
    assert [p.name for p in weather.places_in("Navoiy viloyati Xatirchi tumanida havo")] == [
        "Navoiy",
        "Xatirchi",
    ]
    assert [p.name for p in weather.places_in("Погода в Навои")] == ["Navoiy"]
    assert [p.name for p in weather.places_in("Toshkentning ob-havosi")] == ["Toshkent"]
    assert weather.places_in("Bugun ob-havo qanday?") == []


def test_unknown_places_become_geocoding_candidates() -> None:
    assert weather.place_candidates("Moskvada ob-havo qanday?")[0] == "Moskva"
    assert weather.place_candidates("Salom Optimus, bugun ob-havo qanday?") == []


@pytest.mark.parametrize(
    ("text", "days"),
    [
        ("Ob-havo qanday?", [0, 1]),
        ("Ertaga ob-havo qanday?", [0, 1]),
        ("Indinga qor yog'adimi?", [0, 2]),
        ("Dushanba kuni ob-havo", [0, 2]),  # 5 December 2026 is a Saturday
        ("Haftalik ob-havo", [0, 1, 2, 3, 4, 5, 6]),
        ("Погода на завтра", [0, 1]),
    ],
)
def test_requested_days(text: str, days: list[int]) -> None:
    assert weather.requested_days(text, SATURDAY) == days


def test_default_place_setting() -> None:
    assert weather.default_place("Xatirchi").name == "Xatirchi"
    custom = weather.default_place("40.1, 65.4, Hokimiyat")
    assert (custom.name, custom.latitude, custom.longitude) == ("Hokimiyat", 40.1, 65.4)
    assert weather.default_place("").name == "Toshkent"
    assert weather.default_place("nowhere at all").name == "Toshkent"


def chain_for(hub: ApiHub) -> weather.Chain:
    async def chain(calls: list[tuple[str, dict[str, Any]]]) -> ApiResult:
        found = await hub.first(calls)
        return found or ApiResult(False, "", calls[0][0], "", error_code="POLICY_DISABLED",
                                  error_message="Set EZO_API_CONTACT.")  # fmt: skip

    return chain


async def ask(hub: ApiHub, text: str) -> weather.WeatherReport:
    return await weather.report(
        chain_for(hub),
        text,
        default=weather.default_place("Toshkent"),
        timezone="Asia/Tashkent",
        now=NOW,
    )


def test_description_has_the_numbers_and_uzbek_conditions() -> None:
    place = weather.places_in("Toshkent")[0]
    text = weather.describe(place, forecast_body(), [0, 1])
    assert "LIVE WEATHER from Open-Meteo for Toshkent, O'zbekiston" in text
    assert "Now: 0.2°C (feels like -3.1°C), qor, wind 2.5 km/h, humidity 88%" in text
    assert "2026-12-05 (bugun, shanba): -2°C … 3.1°C, qor, chance of precipitation 80%" in text
    assert "2026-12-06 (ertaga, yakshanba): 0°C … 5°C, bulutli" in text  # no "-0"
    assert "2026-12-07" not in text


def test_met_symbols_are_described_in_uzbek_and_missing_values_left_out() -> None:
    body = {
        "timezone": "Asia/Tashkent",
        "source": "MET Norway",
        "current": {"time": "2026-12-05T12:00", "temperature_2m": -1.4,
                    "weather_code": "lightsnowshowersandthunder_day"},
        "daily": {"time": ["2026-12-05"], "weather_code": ["partlycloudy_day"],
                  "temperature_2m_max": [1.6], "temperature_2m_min": [-1.4],
                  "precipitation_probability_max": [None]},
    }  # fmt: skip
    text = weather.describe(weather.places_in("Navoiy")[0], body, [0])
    assert "LIVE WEATHER from MET Norway for Navoiy" in text
    assert "Now: -1.4°C, kuchsiz qor yog'ishi, momaqaldiroq." in text
    assert "qisman bulutli" in text and "chance of precipitation" not in text and "?" not in text


async def test_report_reads_the_named_place_from_met_norway() -> None:
    fake = FakeApis()
    found = await ask(make_hub(fake), "Ertaga Samarqandda ob-havo qanday?")
    assert [p.name for p in found.places] == ["Samarqand"] and found.failed == []
    assert "LIVE WEATHER from MET Norway for Samarqand" in found.notes[0]
    assert "(ertaga, yakshanba)" in found.notes[0]
    assert found.notes[-1] == weather.ANSWER_RULES
    assert found.source_name == "MET Norway" and found.source_url == "https://api.met.no/"
    assert fake.hosts_called() == {"api.met.no"}
    assert fake.requests[0].url.params["lat"] == "39.6542"


async def test_open_meteo_answers_when_met_norway_is_off() -> None:
    fake = FakeApis()
    hub = make_hub(fake, replace(FULL_CONFIG, contact=""))
    found = await ask(hub, "Ertaga Samarqandda ob-havo qanday?")
    assert "LIVE WEATHER from Open-Meteo for Samarqand" in found.notes[0]
    assert fake.hosts_called() == {"api.open-meteo.com"}
    assert fake.requests[0].url.params["latitude"] == "39.6542"


async def test_a_failed_read_says_so_and_never_guesses() -> None:
    fake = FakeApis()
    for host in ("api.met.no", "api.open-meteo.com"):
        fake.fail(host, lambda r: httpx.Response(503, content=b"busy"))
    found = await ask(make_hub(fake), "Ob-havo qanday?")
    assert found.failed == ["Toshkent"] and found.source_name == ""
    assert "do NOT guess" in found.notes[0] and "503" in found.notes[0]
    assert weather.ANSWER_RULES not in found.notes


async def test_no_enabled_source_is_said_plainly() -> None:
    fake = FakeApis()
    hub = make_hub(fake, ApiConfig())  # the defaults: commercial mode, no contact
    found = await ask(hub, "Ob-havo qanday?")
    assert "No live weather source is switched on" in found.notes[0]
    assert "do NOT guess" in found.notes[0] and fake.requests == []


async def test_an_unknown_place_is_geocoded() -> None:
    fake = FakeApis()
    fake.routes[("nominatim.example.org", "/search")] = [
        {"display_name": "Moskva", "lat": "55.75", "lon": "37.62", "type": "city"}
    ]
    found = await ask(make_hub(fake), "Moskvada ob-havo qanday?")
    assert [p.name for p in found.places] == ["Moskva"]
    assert "for Moskva" in found.notes[0] and "Now: -1.4°C" in found.notes[0]
    assert fake.requests[0].url.host == "nominatim.example.org"


async def test_a_past_day_reads_the_archive() -> None:
    fake = FakeApis()
    found = await ask(make_hub(fake), "2025-01-10 kuni Toshkentda ob-havo qanday edi?")
    assert "PAST WEATHER (Open-Meteo archive, modelled) for Toshkent" in found.notes[0]
    assert "2025-01-10: -3.5°C … 4°C" in found.notes[0]
    assert fake.hosts_called() == {"archive-api.open-meteo.com"}


def test_past_day_only_for_past_dates() -> None:
    assert weather.past_day("10.01.2025 da havo", SATURDAY) == date(2025, 1, 10)
    assert weather.past_day("2027-01-10 da havo", SATURDAY) is None
    assert weather.past_day("ertaga havo", SATURDAY) is None


def test_question_words_are_not_places_and_stems_keep_their_ta() -> None:
    from datetime import date

    from ezo_api.apis.router import plan
    from ezo_api.weather import default_place, place_candidates

    assert place_candidates("Where is Bukhara located?") == ["Bukhara"]
    assert place_candidates("Где находится город Навои?") == ["Навои"]
    assert place_candidates("Qayerda joylashgan Nurota?") == ["Nurota"]
    assert place_candidates("Toshkentta nima gap?")[0] == "Toshkent"
    assert place_candidates("Moskvada ob-havo")[0] == "Moskva"
    geocode = [
        n
        for n in plan(
            "Where is Bukhara located?", default=default_place("Xatirchi"), today=date(2026, 12, 6)
        )
        if n.topic == "geocode"
    ]
    assert geocode and geocode[0].calls[0] == ("geocode", {"q": "Bukhara", "limit": 3})
