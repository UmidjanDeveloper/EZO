"""Which messages the District Center takes (agents.district.wants_district)."""

from __future__ import annotations

import pytest

from ezo_api.agents.district import wants_district

PROJECTS = ["Xatirchi bandlik", "Kelajak egasi"]


@pytest.mark.parametrize(
    "text",
    [
        "Xatirchi bandlik qalay ketyapti?",
        "Bandlikda xatlov qanday?",
        "Kelajak egasi bo'yicha hisobot ber",
        "Tuman loyihalari holati qanday?",
    ],
)
def test_project_questions_go_to_the_district_center(text: str) -> None:
    assert wants_district(text, PROJECTS)


@pytest.mark.parametrize(
    "text",
    [
        # The district's name is part of a project's name, but these are about the district.
        "Xatirchi tumanida nechta maktab bor?",
        "Xatirchi tumanidagi maktablar sonini aniqlab ber.",
        "Xatirchi",
        "Xatirchida ob-havo qanday?",
        "Xatirchi haqida ma'lumot ber",
    ],
)
def test_the_place_name_alone_is_not_a_project(text: str) -> None:
    assert not wants_district(text, PROJECTS)


def test_a_project_named_only_after_a_place_needs_a_status_word() -> None:
    assert wants_district("Xatirchi holati qanday?", ["Xatirchi"])
    assert not wants_district("Xatirchida nechta maktab bor?", ["Xatirchi"])
