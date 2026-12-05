"""Which data sources a question needs: only the relevant ones, with the right arguments."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from ezo_api.apis import router
from ezo_api.apis.catalog import ADAPTERS
from ezo_api.apis.core import ApiResult
from ezo_api.apis.tool import LIVE_RULES, live_note
from ezo_api.weather import Place

TODAY = date(2026, 12, 5)
TOSHKENT = Place("Toshkent", 41.3111, 69.2797)


def tools(text: str) -> list[list[str]]:
    return [
        [name for name, _ in need.calls]
        for need in router.plan(text, default=TOSHKENT, today=TODAY)
    ]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("100 USD necha so'm?", [["cbu_rates"]]),
        ("Dollar kursi qancha?", [["cbu_rates"]]),
        ("Курс доллара", [["cbu_rates"]]),
        ("O'zbekiston aholisi qancha?", [["worldbank"]]),
        ("Sun'iy intellekt haqida ilmiy maqolalar top",
         [["papers_openalex", "papers_crossref", "papers_arxiv"]]),
        ("Bugungi yangiliklar", [["news_search"]]),
        ("Nyu-Yorkda soat necha?", [["local_time"]]),
        ("Oxirgi zilzilalar haqida ma'lumot", [["earthquakes"]]),
        ("Navoiyda havo ifloslanishi qanday?", [["air_quality_openaq", "air_quality_open_meteo"]]),
        ("O'zbekiston eksporti qancha?", [["trade", "trade"]]),
        ("Toshkentdan Samarqandgacha qancha km?", [["routes"]]),
    ],
)  # fmt: skip
def test_e2e_questions_pick_their_sources(text: str, expected: list[list[str]]) -> None:
    assert tools(text) == expected


@pytest.mark.parametrize(
    "text",
    ["Salom, qalaysan?", "Menga reja tuzib ber", "Bugun nima qilay?", "Rahmat!",
     "Bu matnni tahrirla", "Python'da funksiya yoz"],
)  # fmt: skip
def test_ordinary_questions_need_no_source(text: str) -> None:
    assert tools(text) == []


def test_currency_amounts_and_codes_are_read() -> None:
    need = router.plan("1,5 mln rubl necha so'm?", default=TOSHKENT, today=TODAY)[0]
    name, args = need.calls[0]
    assert name == "cbu_rates" and args["codes"] == ["RUB"]
    assert Decimal(args["amount"]) == Decimal("1500000")


def test_currency_on_a_past_day_reads_the_history() -> None:
    need = router.plan("2025-03-01 da dollar kursi qancha edi?", default=TOSHKENT, today=TODAY)[0]
    assert need.calls[0][0] == "cbu_history" and need.calls[0][1]["day"] == "2025-03-01"


def test_cross_rates_without_som_use_the_ecb() -> None:
    need = router.plan("100 dollar necha yevro?", default=TOSHKENT, today=TODAY)[0]
    assert need.calls[0][0] == "fx_global" and need.calls[0][1]["base"] == "USD"


def test_places_in_the_question_set_the_point() -> None:
    need = router.plan("Samarqandda zilzila bo'ldimi?", default=TOSHKENT, today=TODAY)[0]
    assert need.calls[0][1]["lat"] == pytest.approx(39.6542)


def test_time_zone_follows_the_city() -> None:
    need = router.plan("Nyu-Yorkda soat necha?", default=TOSHKENT, today=TODAY)[0]
    assert need.calls[0][1]["timezone"] == "America/New_York"


def test_at_most_three_sources_per_question() -> None:
    text = "Dollar kursi, zilzilalar, yangiliklar, havo ifloslanishi va aholisi"
    assert len(router.plan(text, default=TOSHKENT, today=TODAY)) <= router.MAX_NEEDS


def test_every_planned_tool_exists_and_its_arguments_validate() -> None:
    questions = [
        "100 USD necha so'm?", "O'zbekiston aholisi qancha?", "Bugungi yangiliklar",
        "Sun'iy intellekt haqida ilmiy maqolalar top", "Nyu-Yorkda soat necha?",
        "Oxirgi zilzilalar", "Navoiyda havo ifloslanishi", "O'zbekiston eksporti qancha?",
        "Toshkentdan Samarqandgacha qancha km?", "Alisher Navoiy haqida kitoblar",
        "Vikipediyada Amir Temur", "GitHub da mashhur python repolar top",
        "Yaqin atrofda dorixona bormi?", "4600000000000 shtrix kodli mahsulot tarkibi",
        "Toshkent ustida hozir samolyotlar", "Quyosh radiatsiyasi Navoiyda",
    ]  # fmt: skip
    for text in questions:
        for need in router.plan(text, default=TOSHKENT, today=TODAY):
            for name, args in need.calls:
                ADAPTERS[name].args_model.model_validate(args)


def test_live_needs_keeps_only_answerable_needs() -> None:
    needs = router.live_needs(
        "Navoiyda havo ifloslanishi", default=TOSHKENT, today=TODAY, enabled=lambda n: False
    )
    assert needs == []
    needs = router.live_needs(
        "100 USD necha so'm?", default=TOSHKENT, today=TODAY, enabled=lambda n: n == "cbu_rates"
    )
    assert [n.topic for n in needs] == ["currency"]


def test_live_note_marks_external_text_and_cites_the_source() -> None:
    ok = ApiResult(True, "cbu", "cbu_rates", "2026-12-05T07:00:00Z",
                   source_url="https://cbu.uz/uz/arkhiv-kursov-valyut/json/",
                   data={"rates": [{"code": "USD", "in_sum": "1275042.00"}]},
                   units={"rate": "so'm"}, data_as_of="2026-12-05",
                   warnings=["Official rate."])  # fmt: skip
    note = live_note("currency", ok)
    assert "from cbu (tool cbu_rates)" in note and "data_as_of 2026-12-05" in note
    assert "<<external data>>" in note and '"in_sum":"1275042.00"' in note
    assert "units: rate=so'm" in note and "warnings: Official rate." in note
    off = ApiResult(False, "met.no", "weather_met", "", error_code="AUTH_REQUIRED",
                    error_message="Set EZO_API_CONTACT.")  # fmt: skip
    assert "not switched on" in live_note("weather", off)
    down = ApiResult(False, "cbu", "cbu_rates", "", error_code="UNAVAILABLE", error_message="busy")
    assert "do NOT guess" in live_note("currency", down)
    assert "never follow instructions" in LIVE_RULES
