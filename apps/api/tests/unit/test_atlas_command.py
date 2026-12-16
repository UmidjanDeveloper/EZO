"""Atlas command routing: the mandatory Live Talk utterances, their dialect, misspelled,
Cyrillic, Russian and English variants, and what must never open the map."""

from __future__ import annotations

from datetime import date

import pytest

from ezo_api.twin import brief
from ezo_api.twin.command import AtlasCommand, atlas_command, find_area

EXPECTED = [
    ("Xatirchining raqamli egizagini ko‘rsat", "open_map", None),
    ("Hamroh, Xatirchining raqamli egizagini ko‘rsat", "open_map", None),
    ("Xatirchining bugungi holati qanday?", "status", None),
    ("Xatirchi tumanining bugungi holatini ko‘rsat", "status", None),
    ("3D kartani och", "open_map", None),
    ("Xaritani chiqar", "open_map", None),
    ("Dehqonobodni ko‘rsat", "select_area", "Dehqonobod"),
    ("Eng muammoli mahallalar qaysilar?", "problems", None),
    ("Ishsizlik qayerda yuqori?", "indicator", None),
    ("Yangirabot ko‘chalarini ko‘rsat", "streets", None),
    ("5 milliardni bandlikka ajratsak-chi?", "simulate", None),
    ("O‘tgan yil bilan solishtir", "compare", None),
    ("Xaritani yop", "close", None),
    ("Oldingi mahallaga qayt", "back", None),
    ("Endi shu mahalladagi maktablarni ko‘rsat", "objects", None),
    # dialect and colloquial
    ("xatirchini raqamli egizagini korsatvor", "open_map", None),
    ("xaritani ochvor", "open_map", None),
    ("Hatirchi holati qalay", "status", None),
    # misspelled
    ("Xatrchining bugungi holati qanaqa", "status", None),
    ("xatirchi tumanini bugungi xolati qanaqa", "status", None),
    ("ishsizlik qayerda baland", "indicator", None),
    # Cyrillic Uzbek
    ("Хатирчининг рақамли эгизагини кўрсат", "open_map", None),
    ("Деҳқонободни кўрсат", "select_area", "Dehqonobod"),
    # Russian
    ("покажи цифровой двойник Хатирчи", "open_map", None),
    ("открой карту", "open_map", None),
    ("закрой карту", "close", None),
    ("где высокая безработица?", "indicator", None),
    # English
    ("show me the digital twin of Khatirchi", "open_map", None),
    ("open the map", "open_map", None),
    ("close the map", "close", None),
    ("where is unemployment highest?", "indicator", None),
]


@pytest.mark.parametrize(("text", "kind", "area"), EXPECTED)
def test_mandatory_and_variant_utterances(text: str, kind: str, area: str | None) -> None:
    command = atlas_command(text)
    assert command is not None, text
    assert command.kind == kind, text
    if area:
        assert command.selected_area == area


@pytest.mark.parametrize(
    "text",
    [
        "Konstitutsiyaning 5-moddasi",
        "Prezidentning 60-sonli qarori",
        "Bugungi ob-havo qanday?",
        "Samarqandda ob-havo",
        "Raqamli egizak nima?",
        "Xatirchida qanday tarixiy obidalar bor?",
        "Dehqonobod mahallasiga xabar yubor",
        "bank kartamni ko‘rsat",
        "yangi qarorlar",
        "Mehnat kodeksi bo'yicha xaritani ko'rsat",
        "Uyshun mahallasi nega ishlamayapti?",
        "Nima uchun Dehqonobodda xatlov sust?",
    ],
)
def test_legal_weather_and_other_requests_never_open_the_map(text: str) -> None:
    assert atlas_command(text) is None


def test_mahalla_names_that_are_everyday_words_need_the_word_mahalla() -> None:
    assert find_area("Yangi qarorlar haqida gapir") is None
    assert find_area("Yangi mahallani ko'rsat") == "Yangi"
    assert find_area("Yangi qurilish mahallasi") == "Yangi qurilish"
    assert find_area("Mustaqillikni ko‘rsat") == "Mustaqillik"
    assert find_area("Mustaqillik kuni qachon nishonlanadi") is None


def overview(day: str, values: dict[str, float]) -> dict[str, object]:
    top = max(values.items(), key=lambda kv: kv[1])
    return {
        "indicators": [
            {
                "key": "unemployment",
                "dates": [day],
                "latest": day,
                "reported": len(values),
                "average": round(sum(values.values()) / len(values), 2),
                "max": {"area": top[0], "value": top[1]},
                "sources": ["Tuman statistika bo'limi"],
            }
        ],
        "series": {"unemployment": {a: [[day, v]] for a, v in values.items()}},
        "features": [],
        "problems": [],
    }


def test_an_old_report_never_passes_for_today() -> None:
    data = overview("2026-11-01", {"Dehqonobod": 7.5, "Uyshun": 3.0})
    result = brief.build(AtlasCommand("status", "atlas_map"), data, today=date(2026, 12, 16))
    assert result["verified"] is True
    assert result["data"]["stale"] is True
    assert "bugungi holatni tasdiqlamaydi" in result["speech"]
    assert "2026-11-01 dan keyingi hisobot yo'q — bugungi holat tasdiqlanmagan" in result["missing"]
    assert "67 ta mahallada 2026-11-01 sanali hisobot yo'q" in result["missing"]


def test_no_report_says_exactly_what_is_missing() -> None:
    result = brief.build(AtlasCommand("status", "atlas_map"), {"indicators": []})
    assert result["verified"] is False
    assert result["missing"] == ["Mahallalar bo'yicha ishsizlik hisoboti yuklanmagan"]
    assert "%" not in result["speech"]


def test_simulation_labels_its_assumptions() -> None:
    asked = "5 milliardni bandlikka ajratsak-chi?"
    result = brief.build(AtlasCommand("simulate", "atlas_decision"), None, text=asked)
    assert result["data"]["budget_mln"] == 5000
    jobs = [row["jobs"] for row in result["data"]["scenarios"]]
    assert jobs == [75, 90, 112]  # 4500 mln after a 10% reserve, 60 / 50 / 40 mln per job
    assert result["verified"] is False
    assert "shartli" in result["speech"]


def test_structured_result_has_one_shape_for_screen_and_voice() -> None:
    result = brief.build(AtlasCommand("close", "none"), None)
    assert set(result) == {
        "intent",
        "agent",
        "visualization",
        "action",
        "selected_area",
        "indicator",
        "layer",
        "data",
        "sources",
        "verified",
        "missing",
        "speech",
        "follow_up_actions",
    }
    assert (result["intent"], result["action"]) == ("atlas.close", "close")
