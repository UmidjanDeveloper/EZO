"""The twin's forecast is back-tested on its own past reports and says how sure it is."""

from __future__ import annotations

from datetime import date, timedelta

from ezo_api.twin import brief
from ezo_api.twin.command import AtlasCommand
from ezo_api.twin.forecast import project


def monthly(values: list[float], start: date = date(2026, 1, 1)) -> list[list[object]]:
    return [[(start + timedelta(days=30 * i)).isoformat(), v] for i, v in enumerate(values)]


def test_a_steady_trend_is_checked_on_its_past_and_trusted() -> None:
    found = project(monthly([5.0, 5.5, 6.0, 6.5, 7.0, 7.5, 8.0, 8.5, 9.0]))
    assert found is not None
    assert (found.latest, found.value, found.day) == (9.0, 9.5, "2026-09-28")
    # Every past report was predicted exactly; "nothing changes" was 0.5 off each time.
    assert (found.checks, found.mae, found.naive_mae) == (6, 0.0, 0.5)
    assert (found.low, found.high) == (9.5, 9.5)
    assert found.confidence == "high"


def test_fewer_past_checks_mean_medium_at_best() -> None:
    found = project(monthly([5.0, 5.5, 6.0, 6.5, 7.0, 7.5]))
    assert found is not None and found.checks == 3
    assert found.confidence == "medium"


def test_a_method_no_better_than_no_change_is_low_confidence() -> None:
    found = project(monthly([6.0, 7.0, 6.0, 7.0, 6.0, 7.0, 6.0]))
    assert found is not None
    assert found.mae is not None and found.naive_mae is not None
    assert found.mae >= found.naive_mae
    assert found.confidence == "low" and "o'zgarmaydi" in found.reason
    assert found.mixed
    assert found.low is not None and found.high is not None and found.low < found.high


def test_too_little_history_gives_no_range() -> None:
    found = project(monthly([5.0, 5.2, 5.1, 5.6]))
    assert found is not None and found.checks == 1
    assert (found.low, found.high, found.confidence) == (None, None, "low")
    # Under 4 reports, or within 30 days, there is no forecast at all.
    assert project(monthly([5.0, 5.2, 5.1])) is None
    short = [["2026-01-01", 5], ["2026-01-05", 6], ["2026-01-09", 7], ["2026-01-13", 8]]
    assert project(short) is None


def test_percentages_stay_within_0_and_100_and_counts_are_not_cut() -> None:
    found = project(monthly([90.0, 94.0, 98.0, 99.0, 99.5]))
    assert found is not None and found.value <= 100 and (found.high or 0) <= 100
    people = project(monthly([12_000, 12_100, 12_200, 12_300, 12_400]), percent=False)
    assert people is not None and people.value == 12_500


def overview(rows: list[list[object]]) -> dict[str, object]:
    return {
        "indicators": [
            {
                "key": "unemployment",
                "dates": [r[0] for r in rows],
                "latest": rows[-1][0],
                "reported": 1,
                "average": rows[-1][1],
                "max": {"area": "Uyshun", "value": rows[-1][1]},
                "sources": ["Tuman bandlik bo'limi"],
            }
        ],
        "series": {"unemployment": {"Uyshun": rows}},
        "features": [],
        "problems": [],
    }


def test_the_spoken_forecast_gives_range_backtest_and_confidence() -> None:
    rows = monthly([5.0, 5.5, 6.0, 6.5, 7.0, 7.5])
    command = AtlasCommand("forecast", "atlas_trend", selected_area="Uyshun")
    result = brief.build(command, overview(rows), today=date(2026, 6, 30))
    speech = result["speech"]
    assert speech.startswith("Uyshun: ishsizlik 7.5% (2026-05-31). 2026-06-30 uchun taxmin — 8%")
    assert "taxmin — 8%; o'tgan hisobotlardagi sinovda xato bo'lmagan." in speech
    assert "Orqaga sinov: 3 ta o'tgan hisobotda o'rtacha xato 0 punkt" in speech
    assert "Ishonch: o'rta" in speech and speech.endswith("Bu prognoz, rasmiy raqam emas.")
    # The reports are confirmed; the forecast is not a fact.
    assert result["verified"] is False
    assert result["data"]["forecast"]["method"] == "theil_sen_30d"
    assert result["sources"]


def test_a_noisy_history_is_spoken_with_its_range_and_low_confidence() -> None:
    rows = monthly([6.0, 7.0, 6.0, 7.0, 6.0, 7.0, 6.0])
    command = AtlasCommand("forecast", "atlas_trend", selected_area="Uyshun")
    speech = brief.build(command, overview(rows), today=date(2026, 8, 1))["speech"]
    assert "80% oraliq " in speech and "Ishonch: past" in speech
    assert "Yo'nalish o'zgarib turgan." in speech


def test_a_forecast_without_enough_reports_says_what_is_missing() -> None:
    command = AtlasCommand("forecast", "atlas_trend", selected_area="Uyshun")
    result = brief.build(command, overview(monthly([5.0, 5.5])), today=date(2026, 6, 30))
    assert result["speech"].startswith("Prognoz qilib bo'lmaydi: Prognoz uchun kamida 4 ta")
    assert "Uyshun uchun 2 ta bor" in result["missing"][0]
