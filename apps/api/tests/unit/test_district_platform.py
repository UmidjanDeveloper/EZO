"""A connected platform's platform statistics: parsing bounds, number style, topics, letters."""

from __future__ import annotations

import pytest

from ezo_api.db.models import DistrictMember
from ezo_api.district import platform
from ezo_api.district.service import match_people


def test_parse_keeps_numbers_and_drops_what_is_not_data() -> None:
    snapshot = platform.parse_snapshot(
        {
            "manba": "x.uz",
            "nomi": "Bandlik\n\x00platformasi",
            "vaqt": "2026-12-04T09:00:00Z",
            "korsatkichlar": [
                {"kalit": "ok_key", "nomi": "Bir", "qiymat": 3, "birlik": "kishi"},
                {"kalit": "text_value", "nomi": "Matn", "qiymat": "12", "birlik": "ta"},
                {"kalit": "bool_value", "nomi": "Mantiq", "qiymat": True, "birlik": "ta"},
                {"kalit": "Bad-Key", "nomi": "Kalit", "qiymat": 1, "birlik": "ta"},
                {"kalit": "odd_unit", "nomi": "Birlik", "qiymat": 2.5, "birlik": "kg"},
            ],
            "jadvallar": [{"nomi": "J", "ustunlar": ["A", "B"], "qatorlar": [["x", 1]] * 50}],
            "havolalar": {"sahifalar": {"xatlov": "/xatlov", "tashqi": "https://evil.example"}},
        }
    )
    assert snapshot["title"] == "Bandlik platformasi"
    assert [i["key"] for i in snapshot["indicators"]] == ["ok_key", "odd_unit"]
    assert snapshot["indicators"][1]["unit"] == ""
    assert len(snapshot["tables"][0]["rows"]) == platform.MAX_ROWS
    assert snapshot["pages"] == {"xatlov": "/xatlov"}


def test_parse_refuses_another_shape() -> None:
    with pytest.raises(platform.PlatformError):
        platform.parse_snapshot({"items": []})


def test_numbers_in_uzbek_style() -> None:
    assert platform.fmt(3345) == "3 345"
    assert platform.fmt(7.5) == "7,5"
    assert platform.fmt(12.0) == "12"


@pytest.mark.parametrize(
    ("question", "topic"),
    [
        ("Nega bandlikda xatlov ketmayapti?", "xatlov"),
        ("Ishga joylashtirish qalay?", "joylashtirish"),
        ("Anketalar nega to'ldirilmayapti", "anketa"),
        ("Muddati o'tgan topshiriqlar bormi", "topshiriq"),
        ("Bandlik qalay", "xatlov"),
    ],
)
def test_topic_of_the_question(question: str, topic: str) -> None:
    assert platform.topic_of(question) == topic


def test_letter_without_numbers_still_asks_for_the_reason() -> None:
    text = platform.letter_text(
        None, project_name="Bandlik", person_name="Aliyev Botir", question="", sender="Hokim"
    )
    assert text == (
        "Hurmatli Aliyev Botir! «Bandlik» bo‘yicha xonadonlarni xatlovdan o‘tkazish sust "
        "ketmoqda. Ish nega ketmayotganini, sababini va ko‘rilayotgan choralarni bugun yozma "
        "ravishda ma’lum qiling. — Hokim"
    )


def test_people_are_found_by_surname_first_then_by_first_name() -> None:
    aliyev = DistrictMember(full_name="Aliyev Madamin")
    qodirov = DistrictMember(full_name="Qodirov Madamin Ergashevich")
    karimova = DistrictMember(full_name="Karimova Dilnoza")
    people = [aliyev, qodirov, karimova]
    assert match_people("Aliyevga yubor", people) == [aliyev]
    assert match_people("Madaminga yubor", people) == [aliyev, qodirov]
    assert match_people("Dilnozaga xat yoz", people) == [karimova]
    assert match_people("Hammaga yubor", people) == []


KELAJAK = platform.parse_snapshot(
    {
        "manba": "kelajakegasi.uz",
        "nomi": "Kelajak Egasi — Xatirchi Tuman Kasb Platformasi",
        "vaqt": "2026-12-04T09:00:00Z",
        "korsatkichlar": [
            {"kalit": "jami_oquvchilar", "nomi": "Jami", "qiymat": 1250, "birlik": "kishi"},
            {"kalit": "anketa_yubormagan_maktablar", "nomi": "M", "qiymat": 9, "birlik": "ta"},
            {"kalit": "maktablar_qamrovi", "nomi": "Q", "qiymat": 71.4, "birlik": "foiz"},
            {"kalit": "anketa_kelmagan_mahallalar", "nomi": "K", "qiymat": 0, "birlik": "ta"},
            {"kalit": "songgi_7_kun_anketalar", "nomi": "H", "qiymat": 14, "birlik": "ta"},
            {"kalit": "yordam_kutmoqda", "nomi": "Y", "qiymat": 23, "birlik": "kishi"},
        ],
        "jadvallar": [],
    }
)


@pytest.mark.parametrize(
    ("question", "topic"),
    [
        ("Nega maktablarda anketa ketmayapti?", "maktab"),
        ("Anketalar qalay?", "maktab"),
        ("Yordam kutayotgan o'quvchilar nega ko'p", "yordam"),
        ("Kelajak egasi qalay", "maktab"),
    ],
)
def test_topics_follow_what_the_platform_tracks(question: str, topic: str) -> None:
    assert platform.topic_of(question, KELAJAK) == topic


def test_kelajak_letter_cites_the_schools_numbers() -> None:
    text = platform.letter_text(
        KELAJAK,
        project_name="Kelajak egasi",
        person_name="Aliyev Botir",
        question="Nega maktablarda anketa ketmayapti? Aliyevga yubor",
        sender="Hokim",
    )
    assert "maktablarda o‘quvchilar so‘rovnomasini to‘ldirish sust ketmoqda" in text
    assert "9 ta maktab umuman anketa yubormagan; maktablar qamrovi 71,4%" in text
    assert "so‘nggi 7 kunda 14 ta anketa" in text
    assert "mahalladan" not in text  # zero is not a problem worth citing


def test_area_tables_keep_all_xatirchi_rows_and_signal_incomplete_imports() -> None:
    rows = [[f"MFY {i}", i] for i in range(70)]
    table = {"ustunlar": ["Mahalla", "Ishsizlik %"], "qatorlar": rows}
    snapshot = platform.parse_snapshot({"korsatkichlar": [], "jadvallar": [table]})
    assert snapshot["tables"][0]["rows"] == rows
    rows.extend(rows * 3)
    snapshot = platform.parse_snapshot({"korsatkichlar": [], "jadvallar": [table]})
    assert snapshot["tables"][0]["incomplete"] is True


def test_repeated_sync_keeps_only_prior_date_from_same_source() -> None:
    data = {"manba": "source", "korsatkichlar": []}
    one = platform.dated_snapshot(data, None, "2026-12-09")
    two = platform.dated_snapshot(data, one, "2026-12-10")
    again = platform.dated_snapshot(data, two, "2026-12-10")
    assert again["previous"]["observed_on"] == "2026-12-09"
    third = platform.dated_snapshot(data, again, "2026-12-11")
    assert "previous" not in third["previous"]
    data["manba"] = "another"
    assert "previous" not in platform.dated_snapshot(data, third, "2026-12-12")
