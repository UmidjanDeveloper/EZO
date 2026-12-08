"""Reading an act's official number, article and quoted title from a question."""

from __future__ import annotations

import pytest

from ezo_api.official.lookup import act_number, article_heading, article_number, named_act


@pytest.mark.parametrize(
    ("text", "number"),
    [
        ("O'RQ-682 qonunining 3-moddasi", "ЎРҚ-682"),
        ("O‘RQ-682-son qonun", "ЎРҚ-682"),
        ("ЎРҚ 682", "ЎРҚ-682"),
        ("ЗРУ-682", "ЎРҚ-682"),
        ("LRU-682", "ЎРҚ-682"),
        ("PF-60 farmoni", "ПФ-60"),
        ("ПҚ–5", "ПҚ-5"),
        ("ЗРУ-568-II", "ЎРҚ-568-II"),
        ("2021-04-20 da qabul qilingan", None),
        ("XPF-60", None),
    ],
)
def test_official_numbers(text: str, number: str | None) -> None:
    assert act_number(text) == number


@pytest.mark.parametrize(
    ("text", "article"),
    [
        ("3-moddasida nima deyilgan", 3),
        ("3 - моддаси", 3),
        ("статья 15 закона", 15),
        ("ст. 7", 7),
        ("2021-04-20", None),
        ("qonun nima deydi", None),
    ],
)
def test_article_numbers(text: str, article: int | None) -> None:
    assert article_number(text) == article


def test_article_heading_matches_only_that_article() -> None:
    assert article_heading("3-модда. Норматив-ҳуқуқий ҳужжат тушунчаси", 3)
    assert article_heading("Статья 3. Понятие", 3)
    assert article_heading("3-modda. Tushuncha", 3)
    assert not article_heading("13-модда. Бошқа", 3)
    assert not article_heading("30-модда", 3)
    assert not article_heading("3-боб. Умумий қоидалар", 3)


@pytest.mark.parametrize(
    "text",
    [
        "\"Normativ-huquqiy hujjatlar to'g'risida\"gi qonunning 3-moddasi",
        "«Норматив-ҳуқуқий ҳужжатлар тўғрисида»ги қонуннинг 3-моддаси",
        "Normativ-huquqiy hujjatlar to'g'risidagi qonunning 3-moddasi",
    ],
)
def test_a_quoted_title_names_the_act(text: str) -> None:
    act = named_act(text)
    assert act is not None and act.kind == "law"
    assert act.words[-2:] in (
        ("normativ-huquqiy", "hujjatlar"),
        ("норматив-ҳуқуқий", "ҳужжатлар"),
    )
