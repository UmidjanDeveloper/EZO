"""District clauses, responsible bodies, deadlines, repeal notices and legal citation coverage."""

from __future__ import annotations

from ezo_api.official.local_clauses import (
    clauses,
    deadline,
    local_clauses,
    place_words,
    repeal_notice,
    responsible,
)
from ezo_api.reasoning.verify import legal_coverage

ACT = """1. Umumiy qoidalar (illustrative text).
2. Navoiy viloyati Xatirchi tumanida 300 o‘rinli maktab qurilsin.
Mas’ul: Maktabgacha va maktab ta’limi vazirligi.
3. Tuman (shahar) hokimliklari bir oy muddatda mahallalar ro‘yxatini tasdiqlasin.
4. Moliya vazirligi har chorakda hisobot bersin.
5. Mazkur qarorning ijrosini nazorat qilish Bosh vazir o‘rinbosari zimmasiga yuklansin."""


def test_place_names_match_both_scripts() -> None:
    assert place_words("Navoiy viloyati, Xatirchi tumani") == [
        "navoi",
        "навои",
        "xatirchi",
        "хатирчи",
    ]


def test_clauses_named_place_first_then_local_bodies() -> None:
    found = local_clauses(ACT, "Navoiy viloyati, Xatirchi tumani")
    assert [c.label for c in found] == ["2-band", "3-band"]
    assert found[0].responsible == "Maktabgacha va maktab ta'limi vazirligi"
    assert found[1].deadline == "bir oy muddatda"
    assert found[1].reasons == ["tuman (shahar) hokimliklariga"]
    assert len(clauses(ACT)) == 5


def test_a_text_without_local_clauses_gives_none() -> None:
    assert local_clauses("1. Moliya vazirligi hisobot bersin.\n2. Boshqa band.") == []


def test_articles_and_cyrillic_and_russian() -> None:
    text = "12-модда. Хатирчи туманида иш ўринлари.\n13-модда. Бошқа."
    assert [c.label for c in local_clauses(text)] == ["12-modda"]
    russian = "1. Хокимиятам районов и городов до 1 марта 2027 года обеспечить учёт."
    found = local_clauses(russian)
    assert found and found[0].deadline == "до 1 марта 2027 года"


def test_responsible_after_control_clause() -> None:
    assert responsible(ACT.splitlines()[-1]) == "Bosh vazir o'rinbosari"
    assert deadline("Moliya vazirligi har chorakda hisobot bersin") == "har chorakda"
    assert deadline("Hech qanday muddat yo‘q") == ""


def test_repeal_notice_is_the_acts_own_not_one_it_declares() -> None:
    own = "Hujjat 2026-yil 9-iyundagi PF-120-sonli farmon bilan kuchini yo‘qotgan.\nMatn"
    assert "PF-120" in (repeal_notice(own) or "")
    assert repeal_notice("Matn\n3. PQ-5-sonli qaror kuchini yo'qotgan deb hisoblansin.") is None
    assert repeal_notice("Holati: Kuchini yo'qotgan\nMatn") is None


def test_legal_coverage_counts_uncited_statements() -> None:
    reply = (
        "Mehnat kodeksining 4-moddasi mehnat huquqini kafolatlaydi. [1]\n"
        "- Ish beruvchi shartnomani yozma tuzishi majburdir.\n"
        "Sizga yana nima kerak?\n"
        "Bu huquqiy maslahat emas, lex.uz saytida tekshirib ko‘ring."
    )
    coverage = legal_coverage(reply)
    assert coverage is not None
    assert (coverage.claims, coverage.cited) == (2, 1)
    assert coverage.uncited == ["- Ish beruvchi shartnomani yozma tuzishi majburdir."]
    assert legal_coverage("Salom! Qanday yordam bera olaman?") is None
