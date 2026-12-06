"""Claim-level evidence: a page supports an answer only when one sentence holds both the
subject and an answer of the right kind; a country-wide figure is not a district's."""

import asyncio
import time
from types import SimpleNamespace

import pytest

from ezo_api.agents.evidence import (
    answer_kind,
    assess,
    cover,
    kind_of,
    sub_questions,
    supporting_passage,
)
from ezo_api.agents.research import Budget, ResearchAgent, follow_up_queries
from ezo_api.core.grounding import freshness, understand
from ezo_api.knowledge.retrieval.sources import SourceRef

XATIR = {"xatir"}


def page(url: str, text: str, **kw) -> SourceRef:  # type: ignore[no-untyped-def]
    return SourceRef(kind="web_page", title=url, excerpt=text, source_name="t", url=url, **kw)


def test_answer_kind() -> None:
    assert answer_kind("iPhone 16 qachon chiqarilgan?") == "date"
    assert answer_kind("Xatirchi hokimi kim?") == "person"
    assert answer_kind("Xatirchi aholisi qancha?") == "number"
    assert answer_kind("Кто сейчас президент Франции?") == "person"
    assert answer_kind("Xatirchi haqida ma'lumot ber") == "any"


def test_sub_questions_split_only_real_parts() -> None:
    assert sub_questions("Xatirchi aholisi va maydoni qancha?") == [
        "Xatirchi aholisi",
        "maydoni qancha",
    ]
    assert sub_questions("Navoiy viloyati hokimi kim?") == ["Navoiy viloyati hokimi kim?"]
    assert len(sub_questions("Who won in 2022 and who won in 2018?")) == 2


def test_keyword_alone_does_not_support_a_figure() -> None:
    text = "Xatirchi tumanining aholisi mehnatkash. Aholi bog'dorchilik bilan shug'ullanadi."
    assert supporting_passage(text, {"aholi"}, "number", XATIR) == (None, False)


def test_district_figure_after_the_place_is_named() -> None:
    text = (
        "Xatirchi tumani Navoiy viloyatida joylashgan. Tuman markazi Yangirabod shahri. "
        "2024-yil 1-yanvar holatiga ko'ra tuman aholisi 213 ming kishini tashkil etadi."
    )
    passage, wider = supporting_passage(text, {"aholi"}, "number", XATIR)
    assert passage is not None and "213 ming" in passage and not wider


def test_country_figure_is_flagged_not_accepted() -> None:
    text = (
        "O'zbekiston aholisi 2025 yilda 37 million kishiga yetdi. "
        "Xatirchi haqida bu maqolada ma'lumot yo'q."
    )
    assert supporting_passage(text, {"aholi"}, "number", XATIR) == (None, True)
    result = assess(
        [page("https://stat.uz/a", " ".join([text] * 3), primary=True)],
        freshness="volatile",
        terms={"aholi"},
        required=XATIR,
        question="Xatirchi aholisi qancha?",
    )
    assert not result.sufficient
    assert result.not_found == ["Xatirchi aholisi qancha?"]
    assert any("whole country or region" in gap for gap in result.gaps)


def test_person_needs_a_name_in_the_sentence() -> None:
    weak = "Xatirchi tumani hokimi aholi bilan uchrashdi. Uchrashuv samarali o'tdi."
    strong = "Xatirchi tumani hokimi etib Aliyev Valijon tayinlandi."
    assert supporting_passage(weak, {"hokim"}, "person", XATIR)[0] is None
    assert supporting_passage(strong, {"hokim"}, "person", XATIR)[0] is not None


def test_cover_marks_each_part_and_the_date_it_refers_to() -> None:
    source = page(
        "https://xatirchi.navoiy.gov.uz/a",
        "Xatirchi tumani aholisi 2024-yilda 213 ming kishi. Xatirchi tumani maydoni 3730 km².",
        primary=True,
    )
    result = cover([source], "Xatirchi aholisi va maydoni qancha?", XATIR)
    assert [c.covered for c in result] == [True, True]
    assert source.extra["supports"] == [0, 1]
    assert source.extra["refers_to"] == "2024"


def test_kinds_of_sources() -> None:
    read = page("https://kun.uz/a", "Matn.")
    snippet = SourceRef(kind="web", title="t", excerpt="s", source_name="t", url="https://a.uz")
    snippet.extra["snippet_only"] = True
    copy = page("https://b.uz/a", "Matn.")
    copy.extra["duplicate_of"] = "https://kun.uz/a"
    forum = page("https://reddit.com/r/a", "Matn.", reliability=0.35)
    opinion = page("https://blog.uz/a", "Menimcha bu yaxshi.")
    assert [kind_of(s) for s in (read, snippet, copy, forum, opinion)] == [
        "read",
        "snippet",
        "duplicate",
        "opinion",
        "opinion",
    ]


def test_opinion_pages_do_not_answer() -> None:
    forum = page(
        "https://reddit.com/r/uz",
        "Xatirchi tumani hokimi Aliyev Valijon deb eshitdim. " * 3,
        reliability=0.35,
    )
    result = assess(
        [forum],
        freshness="volatile",
        terms={"hokim"},
        required=XATIR,
        question="Xatirchi hokimi kim?",
    )
    assert result.not_found and not result.sufficient


def test_office_price_and_figures_are_not_news_only() -> None:
    assert freshness("Xatirchi tumani hozirgi hokimi kim?") == "volatile"
    assert freshness("Bugun dollar kursi qancha?") == "volatile"
    assert freshness("Hozir oltin narxi qancha?") == "volatile"
    assert freshness("Bugun dunyoda nima bo'ldi?") == "news"
    assert freshness("Xatirchining bugungi yangiliklari") == "news"
    assert freshness("Bugun Navoiyda nima gap?") == "news"


def test_follow_up_searches_the_part_that_was_not_answered() -> None:
    context = understand("Xatirchi aholisi qancha?")
    text = "O'zbekiston aholisi 37 million. Xatirchi bu yerda yo'q."
    result = assess(
        [page("https://stat.uz/a", " ".join([text] * 3)), page("https://kun.uz/b", text)],
        freshness="volatile",
        terms={"aholi"},
        required=XATIR,
        question="Xatirchi aholisi qancha?",
    )
    from datetime import UTC, datetime

    queries = follow_up_queries("Xatirchi aholisi qancha?", context, result, datetime.now(UTC))
    assert any("aholisi" in q and "Xatirchi tumani" in q for q in queries)


async def test_a_slow_planner_cannot_eat_the_research_budget() -> None:
    agent = ResearchAgent()

    async def slow(*_args: object) -> object:
        await asyncio.sleep(5)
        raise AssertionError("not reached")

    agent._ask_planner = slow  # type: ignore[method-assign]
    tools = SimpleNamespace(services=SimpleNamespace(router=SimpleNamespace(is_offline=False)))
    budget = Budget(
        deadline=time.monotonic() + 2.0, max_queries=6, max_pages=5, max_rounds=2, pages_per_round=3
    )
    started = time.monotonic()
    plan = await agent._plan_queries(tools, "Xatirchi hokimi kim?", "", budget)  # type: ignore[arg-type]
    assert time.monotonic() - started < 1.5  # 25% of the 2 s budget, not 5 s
    assert plan.planned_by_model is False and plan.queries == ["Xatirchi hokimi kim?"]


@pytest.mark.parametrize("question", ["Salom", "2+2 nechchi?"])
def test_questions_without_a_subject_do_not_crash(question: str) -> None:
    assert assess([page("https://a.uz", "Matn.")], freshness=None, terms=set(), question=question)
