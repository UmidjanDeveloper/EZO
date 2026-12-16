"""Atlas commands reach Hamroh's own twin data, never a web search.

Regression for the Live Talk bug: "Xatirchining raqamli egizagini ko'rsat" was answered by
the research agent ("no official information found") and "Xatirchi tumanining bugungi
holatini ko'rsat" with a web page about ancient monuments.
"""

from __future__ import annotations

from datetime import date, timedelta

from fastapi import FastAPI
from httpx import AsyncClient

from tests.fakes import FakeProvider
from tests.integration.helpers import stream_chat
from tests.integration.test_district import api, district_app, web  # noqa: F401
from tests.integration.test_twin import report


async def test_twin_commands_answer_from_dated_rows_not_the_web(
    api: AsyncClient,  # noqa: F811
    district_app: FastAPI,  # noqa: F811
    fake_anthropic: FakeProvider,
) -> None:
    day = (date.today() - timedelta(days=1)).isoformat()
    year_ago = (date.today() - timedelta(days=366)).isoformat()
    url = "/api/twin/observations"
    for when, values in ((year_ago, [3, 2, 2.5, 4, 1]), (day, [9, 2, 2.5, 4.2, 0])):
        assert (await api.post(url, json=report("unemployment", when, values))).is_success
    features = {
        "source": "Tuman xalq ta'limi bo'limi",
        "observed_on": day,
        "confirmed": True,
        "rows": [{"area": "Mustaqillik", "kind": "school", "name": "12-maktab", "status": "ok"}],
    }
    assert (await api.post("/api/twin/features", json=features)).is_success

    fake_anthropic.reply = "Xatirchi holati."
    events = await stream_chat(api, message="Xatirchi tumanining bugungi holatini ko‘rsat")
    assert events[0][1]["agent"] == "district"
    system = fake_anthropic.requests[-1].system or ""
    assert "ATLAS RESULT" in system
    assert f"{day} holatiga 5 ta mahalla" in system
    assert "eng yuqori — Mustaqillik (9%)" in system
    assert "Tuman statistika bo'limi" in system
    assert "64 ta mahallada" in system  # what is missing is said, not hidden
    message = events[-1][1]["message"]
    presentation = message["metadata"]["presentation"]
    assert presentation["intent"] == "atlas.status"
    assert presentation["visualization"] == "atlas_map"
    assert presentation["verified"] is True
    conversation = events[0][1]["conversation_id"]

    # The digital twin itself, with the wake word in front.
    events = await stream_chat(
        api, message="Hamroh, Xatirchining raqamli egizagini ko‘rsat", conversation_id=conversation
    )
    assert events[0][1]["agent"] == "district"
    assert events[-1][1]["message"]["metadata"]["presentation"]["intent"] == "atlas.open_map"

    # A mahalla, then its schools from the context, then back to the earlier one.
    events = await stream_chat(api, message="Mustaqillikni ko‘rsat", conversation_id=conversation)
    shown = events[-1][1]["message"]["metadata"]["presentation"]
    assert (shown["intent"], shown["selected_area"]) == ("atlas.select_area", "Mustaqillik")
    events = await stream_chat(
        api, message="Endi shu mahalladagi maktablarni ko‘rsat", conversation_id=conversation
    )
    objects = events[-1][1]["message"]["metadata"]["presentation"]
    assert (objects["selected_area"], objects["layer"]) == ("Mustaqillik", "school")
    assert "12-maktab" in (fake_anthropic.requests[-1].system or "")
    await stream_chat(api, message="Uyshun mahallasini ko‘rsat", conversation_id=conversation)
    events = await stream_chat(api, message="Oldingi mahallaga qayt", conversation_id=conversation)
    back = events[-1][1]["message"]["metadata"]["presentation"]
    assert (back["intent"], back["selected_area"]) == ("atlas.back", "Mustaqillik")

    # Comparison with last year uses the dated rows of a year ago.
    events = await stream_chat(api, message="O‘tgan yil bilan solishtir")
    compare = events[-1][1]["message"]["metadata"]["presentation"]
    assert compare["intent"] == "atlas.compare" and compare["verified"] is True
    assert compare["data"]["pairs"][0]["area"] == "Mustaqillik"

    # A mahalla with no schools imported: said exactly, nothing invented.
    events = await stream_chat(api, message="Uyshun mahallasidagi maktablarni ko‘rsat")
    empty = events[-1][1]["message"]["metadata"]["presentation"]
    assert empty["verified"] is False
    assert empty["missing"] == ["Uyshun mahallasidagi maktab obyektlari Hamrohga yuklanmagan"]


async def test_legal_and_weather_questions_never_open_the_map(
    api: AsyncClient,  # noqa: F811
    fake_anthropic: FakeProvider,
) -> None:
    fake_anthropic.reply = "Javob."
    for text in ("Konstitutsiyaning 5-moddasi", "Prezidentning 60-sonli qarori"):
        events = await stream_chat(api, message=text)
        assert events[0][1]["agent"] != "district", text
        assert "presentation" not in events[-1][1]["message"]["metadata"], text
