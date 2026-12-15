"""Spoken Uzbek counts and the unemployment comparison behind the morning brief."""

from __future__ import annotations

from ezo_api.briefing.morning import rising_unemployment, uz_count


def test_uzbek_counts_read_naturally() -> None:
    assert [uz_count(n) for n in (1, 3, 7, 10, 12, 25, 40)] == [
        "bitta",
        "uchta",
        "yettita",
        "o‘nta",
        "o‘n ikkita",
        "yigirma beshta",
        "qirqta",
    ]
    assert uz_count(140) == "140 ta"


def test_only_comparable_reports_count_and_largest_rise_comes_first() -> None:
    table = {"name": "Ishsizlik", "columns": ["Mahalla", "Ishsizlik %"]}
    snapshot = {
        "observed_on": "2026-12-14",
        "tables": [{**table, "rows": [["A", 5.0], ["B", 9.0], ["C", 2.0], ["D", 1.0]]}],
        "previous": {
            "observed_on": "2026-12-13",
            "tables": [{**table, "rows": [["A", 4.0], ["B", 6.0], ["C", 3.0]]}],
        },
    }
    rises, since, until = rising_unemployment(snapshot)
    assert rises == [("B", 6.0, 9.0), ("A", 4.0, 5.0)]  # D has no earlier report
    assert (since, until) == ("2026-12-13", "2026-12-14")
    assert rising_unemployment({"tables": snapshot["tables"]})[0] == []
    assert rising_unemployment(None)[0] == []
