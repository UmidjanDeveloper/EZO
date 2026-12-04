"""LEX.UZ feed parsing and the district relevance score (no network, no model)."""

from __future__ import annotations

from datetime import date

import pytest

from ezo_api.decisions.extract import ExtractError, clean
from ezo_api.decisions.feed import FeedError, describe, parse_feed
from ezo_api.decisions.relevance import place_words, score, terms
from tests.decisions_fixtures import CABINET, OTHER_COUNCIL, PRESIDENT, feed


def test_feed_items_carry_issuer_type_number_and_date() -> None:
    items = parse_feed(feed(PRESIDENT, CABINET, PRESIDENT, OTHER_COUNCIL).encode())
    assert [i.source_id for i in items] == ["9000001", "9000002", "9000003"]  # no duplicates
    president = items[0]
    assert president.issuer == "Oʻzbekiston Respublikasi Prezidentining"
    assert (president.doc_type, president.number) == ("Qaror", "PQ-500")
    assert president.adopted_on == date(2026, 12, 3)
    assert president.url == "https://lex.uz/docs/9000001"
    assert items[2].number == "VII-34-97-2-35-K/26"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Oʻzbekiston Respublikasi Prezidentining Farmoni №PF-247. Qabul qilingan sana "
         "16.11.2026.", ("Oʻzbekiston Respublikasi Prezidentining", "Farmon", "PF-247")),
        ("Oʻzbekiston Respublikasining Qonuni №O‘RQ-1190. Qabul qilingan sana 01.12.2026.",
         ("Oʻzbekiston Respublikasining", "Qonun", "O‘RQ-1190")),
        ("Oʻzbekiston Respublikasi madaniyat vazirining buyrugʻi рег. №3712. Qabul qilingan "
         "sana 01.12.2026.", ("Oʻzbekiston Respublikasi madaniyat vazirining", "Buyruq", "3712")),
    ],
)  # fmt: skip
def test_descriptions(text: str, expected: tuple[str, str, str]) -> None:
    assert describe(text)[:3] == expected


def test_a_feed_with_a_doctype_or_broken_xml_is_refused() -> None:
    evil = b'<?xml version="1.0"?><!DOCTYPE r [<!ENTITY x "y">]><rss><channel/></rss>'
    with pytest.raises(FeedError):
        parse_feed(evil)
    with pytest.raises(FeedError):
        parse_feed(b"<rss><channel>")


def test_score_explains_itself() -> None:
    assert place_words("Navoiy viloyati, Xatirchi tumani") == ["navoiy", "xatirchi"]
    assert terms("bandlik, suv;\n maktab ,x") == ["bandlik", "suv", "maktab"]
    result = score(
        title="Xatirchi tumanida aholi bandligini oshirish toʻgʻrisida",
        issuer="Oʻzbekiston Respublikasi Vazirlar Mahkamasining",
        doc_type="Qaror",
        region="Navoiy viloyati, Xatirchi tumani",
        keywords="bandlik",
    )
    assert result.points == 10  # capped
    assert result.reasons[0] == "Vazirlar Mahkamasi qarori"
    assert "Hududingiz tilga olingan: xatirchi" in result.reasons
    assert "Mavzularingiz: bandlik" in result.reasons
    council = score(
        title="Sport maydonchasi toʻgʻrisida",
        issuer="Xalq deputatlari Jondor tumani Kengashining",
        doc_type="Qaror",
    )
    assert council.points == 0
    agency = score(
        title="Yoʻriqnoma",
        issuer="Oʻzbekiston Respublikasi Prezidenti huzuridagi Ijtimoiy himoya milliy agentligi",
        doc_type="Buyruq",
    )
    assert agency.points == 1  # an agency "under the President" is not the President


def test_extraction_keeps_only_what_the_text_supports() -> None:
    summary, items = clean(
        {
            "summary": "Qisqa.",
            "assignments": [
                {"title": "Yo‘l qurish", "due_on": "2027-02-30", "for_us": "yes"},
                {"title": "ok"},
                "not a dict",
            ],
        }
    )
    assert summary == "Qisqa."
    assert items == [
        {
            "title": "Yo‘l qurish",
            "responsible": "",
            "due_on": None,
            "deadline_text": "",
            "for_us": False,
            "task_id": None,
        }
    ]
    with pytest.raises(ExtractError):
        clean(None)
