"""Which questions must be answered from sources, how fresh, and about which place."""

import pytest

from ezo_api.core.grounding import freshness, needs_grounding, place_context, understand


@pytest.mark.parametrize(
    "text",
    [
        "Xatirchi tumanida nechta maktab bor?",
        "Xatirchi haqida ma'lumot ber",
        "Navoiy viloyati hokimi kim?",
        "Xatirchining bugungi yangiliklari",
        "Сколько школ в Хатырчинском районе?",
        "Tell me about Khatyrchi district",
        "Хатирчи ҳақида маълумот беринг",
    ],
)
def test_factual_lookups_need_sources(text: str) -> None:
    assert needs_grounding(text)


@pytest.mark.parametrize(
    "text", ["Salom, qalaysan?", "Rahmat!", "Menga she'r yoz", "Bu matnni qisqartir: " + "a " * 400]
)
def test_chat_and_tasks_do_not(text: str) -> None:
    assert not needs_grounding(text)


def test_bare_xatirchi_means_the_navoiy_district_and_says_so() -> None:
    place = place_context("Xatirchi haqida ma'lumot ber")
    assert place is not None and place.name == "Xatirchi tumani"
    assert place.region == "Navoiy viloyati"
    assert "taxmin" in place.assumption and "Navoiy" in place.assumption
    for spelling in ("Хатырчи туман", "khatyrchi", "Hatirchi"):
        assert place_context(spelling) is place


def test_freshness_classes() -> None:
    assert freshness("Xatirchining bugungi yangiliklari") == "news"
    assert freshness("Xatirchi tumanida nechta maktab bor?") == "volatile"
    assert freshness("Navoiy viloyati hokimi kim?") == "volatile"
    assert freshness("Xatirchi tarixi haqida ma'lumot ber") == "stable"
    assert freshness("Salom") is None


def test_place_queries_cover_uzbek_russian_and_english_names() -> None:
    context = understand("Xatirchi tumanida nechta maktab bor?")
    assert context.needs_sources and context.freshness == "volatile"
    assert context.extra_queries[0].startswith("Xatirchi tumani Navoiy viloyati")
    assert "maktab" in context.extra_queries[0]
    assert any("Хатырчинский" in q for q in context.extra_queries)
    assert any("Khatyrchi" in q for q in context.extra_queries)

    news = understand("Xatirchining bugungi yangiliklari")
    assert news.freshness == "news"
    assert any("новости" in q for q in news.extra_queries)
