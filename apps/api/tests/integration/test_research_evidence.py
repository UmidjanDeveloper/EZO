"""Claim-level research evidence end to end (fake model, fake search, scripted sites).

- office holders, prices and figures are not searched in the news index only;
- a page that could not be opened is not tried again in the next round;
- a country-wide figure is never the district's answer, and the answer says what was not
  found;
- publication date, the date a figure refers to and Optimus's read time stay separate.
"""

from __future__ import annotations

from collections import Counter

import httpx
from fastapi import FastAPI

from ezo_api.knowledge.fetch import SafeFetcher
from ezo_api.main import create_app
from ezo_api.tools.web_search import WebResult
from tests.conftest import make_settings
from tests.fakes import FakeProvider, FakeWebSearch
from tests.integration.test_research_grounding import _html, _run


def _fetcher(pages: dict[str, str], hits: Counter[str]) -> SafeFetcher:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        host = request.url.host.removeprefix("www.")
        hits[host] += 1
        body = pages.get(host)
        if body is None:
            return httpx.Response(404)
        return httpx.Response(200, headers={"content-type": "text/html"}, text=body)

    async def resolve(host: str, port: int) -> list[str]:
        return ["93.184.216.34"]

    return SafeFetcher(transport=httpx.MockTransport(handler), resolver=resolve)


def _app(
    database_url: str,
    provider: FakeProvider,
    search: FakeWebSearch,
    pages: dict[str, str],
    hits: Counter[str] | None = None,
) -> FastAPI:
    return create_app(
        make_settings(database_url, EZO_WEATHER_PLACE="Xatirchi"),
        providers={"anthropic": provider},
        web_search=search,
        fetcher=_fetcher(pages, hits if hits is not None else Counter()),
    )


def _result(title: str, url: str, published: str | None = None) -> WebResult:
    return WebResult(title, url, "snippet", published, "fake")


HOKIM = _html(
    "Xatirchi tumani hokimligi",
    "Xatirchi tumani hokimligining rasmiy sayti. Xatirchi tumani hokimi Aliyev Valijon "
    "Karimovich 2025-yil 3-martda tayinlangan. " * 4,
)


async def test_current_office_holder_is_not_a_news_only_search(database_url: str) -> None:
    provider = FakeProvider(
        name="anthropic", replies=['{"queries": ["Xatirchi hokimi"], "recent": true}', "J [1]."]
    )
    search = FakeWebSearch(
        results=[_result("Hokimlik", "https://xatirchi.navoiy.gov.uz/hokim", "2025-03-03")]
    )
    pages = {"xatirchi.navoiy.gov.uz": HOKIM}
    events, run = await _run(
        _app(database_url, provider, search, pages), "Xatirchi tumani hozirgi hokimi kim?"
    )
    assert events[0][1]["agent"] == "research"
    # Even with the planner saying "recent", the news index (last days) is not used: the
    # official page from March 2025 is the evidence for who holds the office now.
    assert search.recent_flags and not any(search.recent_flags)
    planned = next(c for c in run["tool_calls"] if c["tool"] == "plan_queries")
    assert "news_only=False" in planned["summary"] and "newest_first=True" in planned["summary"]
    system = provider.requests[-1].system or ""
    assert "Search stopped: enough evidence" in system
    assert "1/1 parts of the question answered" in system


async def test_news_question_still_searches_the_news_index(database_url: str) -> None:
    provider = FakeProvider(name="anthropic", replies=['{"queries": ["world news"]}', "J."])
    search = FakeWebSearch(results=[])
    await _run(_app(database_url, provider, search, {}), "Bugun dunyoda nima bo'ldi?")
    assert search.recent_flags and all(search.recent_flags)


async def test_a_page_that_failed_to_open_is_not_fetched_again(database_url: str) -> None:
    provider = FakeProvider(name="anthropic", replies=['{"queries": ["Xatirchi maktab"]}', "J."])
    search = FakeWebSearch(
        results=[
            _result("Broken", "https://broken.example/xatirchi"),
            _result("Kun", "https://kun.uz/xatirchi"),
        ]
    )
    pages = {"kun.uz": _html("Xatirchi", "Xatirchi tumanida maktablar bor. " * 10)}
    hits: Counter[str] = Counter()
    _, run = await _run(
        _app(database_url, provider, search, pages, hits), "Xatirchi tumanida nechta maktab bor?"
    )
    assessed = next(c for c in run["tool_calls"] if c["tool"] == "assess_evidence")
    assert "2 rounds" in assessed["summary"] or "3 rounds" in assessed["summary"]
    assert hits["broken.example"] == 1


COUNTRY = _html(
    "Aholi statistikasi",
    "O'zbekiston aholisi 2025-yil 1-yanvar holatiga ko'ra 37,5 million kishini tashkil "
    "etdi. Statistika agentligi viloyatlar bo'yicha ma'lumot berdi. Xatirchi tumani "
    "haqida alohida ma'lumot keltirilmagan. " * 3,
)


async def test_a_country_figure_is_not_the_districts_answer(database_url: str) -> None:
    provider = FakeProvider(
        name="anthropic", replies=['{"queries": ["Xatirchi aholisi"]}', "Javob."]
    )
    search = FakeWebSearch(results=[_result("Stat", "https://stat.uz/aholi", "2025-01-15")])
    await _run(
        _app(database_url, provider, search, {"stat.uz": COUNTRY}), "Xatirchi aholisi qancha?"
    )
    system = provider.requests[-1].system or ""
    assert "only figures for the whole country or region were found" in system
    assert "The evidence is NOT sufficient" in system
    assert "Topilmadi" in system and "do not answer those parts from memory" in system
    assert "figures for Uzbekistan or the whole region are not this place's figures" in system
    # The search tried again for the missing part, inside the budget.
    assert len(search.queries) > 1


async def test_publication_figure_and_read_dates_are_separate(database_url: str) -> None:
    provider = FakeProvider(name="anthropic", replies=['{"queries": ["Xatirchi hokimi"]}', "J."])
    search = FakeWebSearch(
        results=[_result("Hokimlik", "https://xatirchi.navoiy.gov.uz/hokim", "2025-03-04")]
    )
    pages = {"xatirchi.navoiy.gov.uz": HOKIM}
    await _run(_app(database_url, provider, search, pages), "Xatirchi tumani hokimi kim?")
    system = provider.requests[-1].system or ""
    assert "published 2025-03-04" in system
    assert "refers to 2025" in system
    assert "read by Optimus" in system


async def test_forum_posts_are_labelled_opinion(database_url: str) -> None:
    provider = FakeProvider(name="anthropic", replies=['{"queries": ["Xatirchi"]}', "J."])
    search = FakeWebSearch(results=[_result("Reddit", "https://reddit.com/r/uz/xatirchi")])
    pages = {"reddit.com": _html("Xatirchi", "Menimcha Xatirchi tumani juda chiroyli. " * 10)}
    await _run(_app(database_url, provider, search, pages), "Xatirchi haqida ma'lumot ber")
    system = provider.requests[-1].system or ""
    assert "user-generated or opinion: not a verified fact" in system
