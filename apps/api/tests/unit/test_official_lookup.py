"""Reading an act's official number, article and quoted title from a question."""

from __future__ import annotations

import pytest

from ezo_api.official.lexuz import SearchHit
from ezo_api.official.lookup import (
    act_number,
    act_year,
    article_heading,
    article_number,
    article_text,
    clause_number,
    clause_text,
    listed_number_is,
    listed_year,
    named_act,
    whole_text,
)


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


@pytest.mark.parametrize(
    ("text", "query"),
    [
        ("Статья 131 Трудового кодекса", "меҳнат кодекси"),
        ("Что говорит статья 131 Трудового кодекса?", "меҳнат кодекси"),
        ("Трудовой кодекс, статья 5", "меҳнат кодекси"),
        ("Labour Code article 131", "меҳнат кодекси"),
        ("labor code art. 5", "меҳнат кодекси"),
        ("Семейный кодекс статья 10", "оила кодекси"),
        ("Налогового кодекса статья 1", "солиқ кодекси"),
        ("Уголовно-процессуальный кодекс", "жиноят-процессуал кодекси"),
        ("Уголовный кодекс", "жиноят кодекси"),
        ("Земельный кодекс", "ер кодекси"),
        (
            "Кодекс об административной ответственности, статья 47",
            "маъмурий жавобгарлик тўғрисидаги кодекси",
        ),
        ("Code of Administrative Liability", "маъмурий жавобгарлик тўғрисидаги кодекси"),
        # Uzbek names keep the user's own words (LEX.UZ's search reads Latin as Cyrillic).
        ("Mehnat kodeksining 131-moddasi", "mehnat кодекси"),
        ("Меҳнат кодексининг 131-моддаси", "меҳнат кодекси"),
    ],
)
def test_russian_and_english_code_names_search_the_uzbek_title(text: str, query: str) -> None:
    act = named_act(text)
    assert act is not None and act.kind == "code"
    assert act.queries()[0] == query


def test_a_word_code_alone_is_not_an_act() -> None:
    assert named_act("Promo code for the shop") is None
    assert named_act("Write Python code for a calculator") is None


def _hit(details: str) -> SearchHit:
    return SearchHit(source_doc_id="1", title="t", status="in_force", details=details)


def test_listed_numbers_match_their_series_and_year() -> None:
    decree = _hit("Ўзбекистон Республикаси Президентининг Фармони, 28.01.2022 йилдаги ПФ-60-сон")
    assert listed_number_is(decree, "ПФ-60") and listed_year(decree) == 2022
    assert not listed_number_is(decree, "ПҚ-60")
    assert not listed_number_is(decree, "ПФ-6")
    cabinet = _hit("Вазирлар Маҳкамасининг қарори, 16.02.2026 йилдаги 60-сон")
    assert listed_number_is(cabinet, "ВМҚ-60") and not listed_number_is(cabinet, "ВМҚ-600")
    assert not listed_number_is(cabinet, "ПФ-60")


def test_years_and_clauses_in_questions() -> None:
    assert act_year("2024 yil 5 martdagi PQ-60") == 2024
    assert act_year("ПҚ-2005 қарори") is None  # the number, not a year
    assert clause_number("PF-60 ning 3-bandini ayt") == 3
    assert clause_number("пункт 4 указа УП-60") == 4
    assert clause_number("PF-60 nima haqida") is None


STORED = """# Qonun

## 1-modda. Maqsad

Birinchi qism; ikkinchi, uchinchi.

## 2-modda. Tamoyillar

Quyidagilar:

1) qonuniylik;

2) ochiqlik.

## 1-bob. Yakuniy qoidalar
"""


def test_article_and_clause_text_are_cut_out_exactly() -> None:
    assert article_text(STORED, 1) == "1-modda. Maqsad\nBirinchi qism; ikkinchi, uchinchi."
    assert article_text(STORED, 2) == (
        "2-modda. Tamoyillar\nQuyidagilar:\n1) qonuniylik;\n2) ochiqlik."
    )
    assert article_text(STORED, 3) is None
    decree = "## FARMON\n\n1. Bir.\n\n2. Ikki:\n\na) uch, to'rt;\n\nb) besh.\n\n3. Olti."
    assert clause_text(decree, 2) == "2. Ikki:\na) uch, to'rt;\nb) besh."
    assert clause_text(decree, 3) == "3. Olti."
    assert clause_text(decree, 9) is None
    assert whole_text("x" * 20_000) is None
    assert whole_text(decree) == "FARMON\n1. Bir.\n2. Ikki:\na) uch, to'rt;\nb) besh.\n3. Olti."


def test_voice_legal_requests() -> None:
    from ezo_api.official.lookup import constitution_scope, lexuz_document_link

    assert lexuz_document_link("https://lex.uz/uz/docs/-6445145#-6445182") == ("6445145", "uz")
    assert lexuz_document_link("https://fakelex.uz/uz/docs/-6445145") is None
    assert constitution_scope("Konstitutsiyamizning 5-moddasi") == ("6445145", "uz")
    assert constitution_scope("AQSh Konstitutsiyasi") is None
    assert act_number("Prezidentning 2025-yildagi 60-sonli qarori") == "ПҚ-60"
    assert act_number("Prezidentning 60 sonli farmoni") == "ПФ-60"
    assert act_number("Vazirlar Mahkamasining 60-son qarori") == "ВМҚ-60"
    assert act_number("Hokimning 60-sonli qarori") is None
    assert article_number("Article 5") == 5


def test_signed_lexuz_element_ids_keep_article_boundaries() -> None:
    from ezo_api.official.lexuz import elements_text

    body = elements_text(
        "".join(
            f'<div class="CLAUSE_DEFAULT lx_elem"><div name="-{i}" id="-{i}">{line}</div></div>'
            for i, line in enumerate(["5-modda.", "Davlat ramzlari.", "6-modda.", "Toshkent."], 1)
        )
    )
    assert article_text(body, 5) == "5-modda.\nDavlat ramzlari."
