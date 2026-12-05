"""Live weather: which questions are about the weather, which place and days they mean, and
how Open-Meteo's answer (or its failure) reaches the model."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any
from zoneinfo import ZoneInfo

import pytest

from ezo_api import weather
from tests.learning_web import FakeWeb

SATURDAY = date(2026, 12, 5)
NOW = datetime(2026, 12, 5, 12, 15, tzinfo=ZoneInfo("Asia/Tashkent"))


def forecast_body(temp: float = 0.2, code: int = 73) -> dict[str, Any]:
    days = [f"2026-12-{d:02d}" for d in range(5, 12)]
    return {
        "latitude": 41.3,
        "longitude": 69.28,
        "timezone": "Asia/Tashkent",
        "current": {
            "time": "2026-12-05T12:15",
            "temperature_2m": temp,
            "apparent_temperature": -3.06,
            "relative_humidity_2m": 88,
            "precipitation": 0.4,
            "weather_code": code,
            "wind_speed_10m": 2.5,
        },
        "daily": {
            "time": days,
            "weather_code": [73, 3, 0, 61, 2, 1, 0],
            "temperature_2m_max": [3.1, 5.0, 7.2, 6.0, 4.4, 3.3, 2.0],
            "temperature_2m_min": [-2.0, -0.04, 1.0, 2.0, -1.0, -3.0, -4.0],
            "precipitation_probability_max": [80, 10, 0, 65, 5, 0, 0],
            "precipitation_sum": [3.2, 0.0, 0.0, 4.1, 0.0, 0.0, 0.0],
            "wind_speed_10m_max": [12.0, 8.0, 6.5, 15.0, 9.0, 7.0, 5.0],
        },
    }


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
    assert weather.place_candidates("Salom EZO, bugun ob-havo qanday?") == []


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


def test_description_has_the_numbers_and_uzbek_conditions() -> None:
    place = weather.places_in("Toshkent")[0]
    text = weather.describe(place, forecast_body(), [0, 1])
    assert "LIVE WEATHER from Open-Meteo for Toshkent, O'zbekiston" in text
    assert "Now: 0.2°C (feels like -3.1°C), qor, wind 2.5 km/h, humidity 88%" in text
    assert "2026-12-05 (bugun, shanba): -2°C … 3.1°C, qor, chance of precipitation 80%" in text
    assert "2026-12-06 (ertaga, yakshanba): 0°C … 5°C, bulutli" in text  # no "-0"
    assert "2026-12-07" not in text


async def test_report_reads_the_named_place() -> None:
    web = FakeWeb()
    samarqand = weather.places_in("Samarqand")[0]
    web.add(weather.forecast_url(samarqand, "Asia/Tashkent"), forecast_body(temp=4.0))
    found = await weather.report(
        web.fetcher(),
        "Ertaga Samarqandda ob-havo qanday?",
        default=weather.default_place("Toshkent"),
        timezone="Asia/Tashkent",
        now=NOW,
    )
    assert [p.name for p in found.places] == ["Samarqand"] and found.failed == []
    assert "Now: 4°C" in found.notes[0] and "(ertaga, yakshanba)" in found.notes[0]
    assert found.notes[-1] == weather.ANSWER_RULES
    assert len(web.requests) == 1 and "latitude=39.6542" in web.requests[0]


async def test_a_failed_read_says_so_and_never_guesses() -> None:
    web = FakeWeb()
    toshkent = weather.default_place("Toshkent")
    web.add(weather.forecast_url(toshkent, "Asia/Tashkent"), "busy", status=503)
    found = await weather.report(
        web.fetcher(), "Ob-havo qanday?", default=toshkent, timezone="Asia/Tashkent", now=NOW
    )
    assert found.failed == ["Toshkent"]
    assert "do NOT guess" in found.notes[0] and "error 503" in found.notes[0]
    assert weather.ANSWER_RULES not in found.notes


async def test_an_unknown_place_is_geocoded() -> None:
    web = FakeWeb()
    web.add(
        f"{weather.GEOCODING_URL}?name=Moskva&count=1&language=uz&format=json",
        {"results": [{"name": "Moskva", "latitude": 55.75, "longitude": 37.62,
                      "country": "Rossiya"}]},
    )  # fmt: skip
    moscow = weather.Place("Moskva", 55.75, 37.62, "Rossiya")
    web.add(weather.forecast_url(moscow, "auto"), forecast_body(temp=-8.0))
    found = await weather.report(
        web.fetcher(),
        "Moskvada ob-havo qanday?",
        default=weather.default_place("Toshkent"),
        timezone="Asia/Tashkent",
        now=NOW,
    )
    assert [p.name for p in found.places] == ["Moskva"]
    assert "for Moskva, Rossiya" in found.notes[0] and "Now: -8°C" in found.notes[0]
