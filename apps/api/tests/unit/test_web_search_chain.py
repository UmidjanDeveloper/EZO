"""Ordered failover across web search providers (mock HTTP only, no keys, no network).

These are fixture tests: they prove the chain's logic, not that any live provider works.
"""

import httpx
import pytest

from ezo_api.tools.web_search import (
    ChainWebSearch,
    GeminiWebSearch,
    TavilySearch,
    WebResult,
    WebSearchError,
    WebSearchProvider,
    WikipediaSearch,
    rewrite_query,
)

WIKI = {"query": {"search": [{"title": "Xatirchi tumani", "snippet": "tuman", "timestamp": ""}]}}
TAVILY_HIT = {"results": [{"title": "Kun.uz", "url": "https://kun.uz/a", "content": "matn"}]}
GEMINI_HIT = {
    "candidates": [
        {
            "groundingMetadata": {
                "groundingChunks": [
                    {"web": {"uri": "https://vertexaisearch.cloud.google.com/r/1", "title": "a.uz"}}
                ]
            }
        }
    ]
}


def tavily(handler) -> TavilySearch:  # type: ignore[no-untyped-def]
    return TavilySearch("k", transport=httpx.MockTransport(handler))


def gemini(handler) -> GeminiWebSearch:  # type: ignore[no-untyped-def]
    return GeminiWebSearch("k", "m", transport=httpx.MockTransport(handler))


def wiki(calls: list[str] | None = None) -> WikipediaSearch:
    def handler(request: httpx.Request) -> httpx.Response:
        if calls is not None:
            calls.append("wiki")
        return httpx.Response(200, json=WIKI)

    return WikipediaSearch(transport=httpx.MockTransport(handler))


async def test_empty_results_move_on_to_the_next_provider() -> None:
    """Regression: an empty Tavily answer used to end the search with nothing."""
    chain = ChainWebSearch(
        [
            tavily(lambda r: httpx.Response(200, json={"results": []})),
            gemini(lambda r: httpx.Response(200, json=GEMINI_HIT)),
            wiki(),
        ]
    )
    report = await chain.search_report("Python 3.14 qachon chiqdi?")
    assert report.used == "gemini" and len(report.results) == 1
    assert [a.outcome for a in report.attempts] == ["no_results", "ok"]
    assert not report.encyclopedic


@pytest.mark.parametrize(
    ("make_error", "kind"),
    [
        (lambda r: httpx.Response(401), "auth"),
        (lambda r: httpx.Response(432), "quota"),
        (lambda r: httpx.Response(429), "quota"),
        (lambda r: httpx.Response(400), "unsupported_query"),
        (lambda r: httpx.Response(500), "provider"),
        (lambda r: httpx.Response(200, content=b"<html>"), "invalid_response"),
    ],
)
async def test_each_error_kind_is_recorded_and_the_next_provider_answers(
    make_error, kind: str
) -> None:  # type: ignore[no-untyped-def]
    chain = ChainWebSearch(
        [tavily(make_error), gemini(lambda r: httpx.Response(200, json=GEMINI_HIT))]
    )
    report = await chain.search_report("x")
    assert report.attempts[0].outcome == kind
    assert report.used == "gemini"


async def test_timeout_and_network_are_told_apart() -> None:
    def slow(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow")

    def down(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("down")

    chain = ChainWebSearch([tavily(slow), gemini(down), wiki()])
    report = await chain.search_report("Xatirchi tumani")
    assert [a.outcome for a in report.attempts] == ["timeout", "network", "ok"]
    assert report.encyclopedic


async def test_gemini_refusal_is_blocked_not_empty() -> None:
    refused = {"promptFeedback": {"blockReason": "SAFETY"}, "candidates": []}
    with pytest.raises(WebSearchError) as error:
        await gemini(lambda r: httpx.Response(200, json=refused)).search("x")
    assert error.value.kind == "blocked"


async def test_wikipedia_is_never_asked_for_recent_news() -> None:
    calls: list[str] = []
    chain = ChainWebSearch(
        [tavily(lambda r: httpx.Response(200, json={"results": []})), wiki(calls)]
    )
    report = await chain.search_report("Bugungi yangiliklar", recent=True)
    assert calls == [] and report.results == []
    assert report.attempts[-1].outcome == "skipped"
    # Nothing found is not an error: the caller says "nothing reliable was found".
    assert report.error() is None


async def test_all_providers_failing_raises_the_first_real_error() -> None:
    chain = ChainWebSearch(
        [
            tavily(lambda r: httpx.Response(401)),
            gemini(lambda r: httpx.Response(429, json={"error": {"status": "RESOURCE_EXHAUSTED"}})),
        ]
    )
    with pytest.raises(WebSearchError) as error:
        await chain.search("x")
    assert error.value.kind == "auth"
    assert "tavily" in error.value.message and "gemini" in error.value.message


async def test_one_bounded_rewrite_when_everything_was_empty() -> None:
    queries: list[str] = []

    class Recorder(WebSearchProvider):
        name = "rec"

        async def search(
            self, query: str, max_results: int = 5, recent: bool = False
        ) -> list[WebResult]:
            queries.append(query)
            if "?" in query:
                return []
            return [WebResult("t", "https://a.uz", "s", None, self.name)]

    report = await ChainWebSearch([Recorder()]).search_report("Menga ayt, Tesla narxi?")
    assert queries == ["Menga ayt, Tesla narxi?", "Tesla narxi"]
    assert report.rewritten_query == "Tesla narxi" and report.used == "rec"
    assert report.diagnostics()["attempts"][1]["rewritten"] is True


async def test_concurrent_requests_keep_their_own_diagnostics() -> None:
    """Two requests at once: each report names only its own attempts."""
    import asyncio

    class Picky(WebSearchProvider):
        name = "picky"

        async def search(
            self, query: str, max_results: int = 5, recent: bool = False
        ) -> list[WebResult]:
            await asyncio.sleep(0.01 if query == "a" else 0)
            if query == "a":
                raise WebSearchError("down", "network")
            return [WebResult("t", "https://b.uz", "", None, self.name)]

    chain = ChainWebSearch([Picky(), wiki()])
    first, second = await asyncio.gather(chain.search_report("a"), chain.search_report("b"))
    assert first.attempts[0].outcome == "network" and first.used == "wikipedia"
    assert [a.outcome for a in second.attempts] == ["ok"] and second.used == "picky"


async def test_time_budget_stops_new_calls() -> None:
    chain = ChainWebSearch(
        [tavily(lambda r: httpx.Response(200, json={"results": []})), wiki()], budget_seconds=0
    )
    report = await chain.search_report("x")
    assert all(a.outcome == "skipped" for a in report.attempts)


def test_rewrite_keeps_versions_and_drops_fillers() -> None:
    assert rewrite_query("Python 3.14 qachon chiqdi?") == "Python 3.14 qachon chiqdi"
    assert rewrite_query("Samarqandda-chi?") == "Samarqandda"
    assert rewrite_query("Скажи, пожалуйста, кто президент Франции?") == "кто президент Франции"


async def test_tavily_hit_is_kept_and_wikipedia_untouched() -> None:
    calls: list[str] = []
    chain = ChainWebSearch([tavily(lambda r: httpx.Response(200, json=TAVILY_HIT)), wiki(calls)])
    results = await chain.search("Kun.uz")
    assert results[0].url == "https://kun.uz/a" and calls == []


async def test_a_rate_limit_waits_as_long_as_the_provider_asked() -> None:
    limited = tavily(lambda r: httpx.Response(429, headers={"Retry-After": "7"}))
    chain = ChainWebSearch([limited, wiki()])
    report = await chain.search_report("Xatirchi tumani")
    assert report.attempts[0].outcome == "quota" and report.used == "wikipedia"
    row = chain.describe()[0]
    assert row["cooling_down"] and 0 < row["cooldown_seconds"] <= 7  # not the 10-minute default


async def test_gemini_unsupported_language_is_its_own_kind() -> None:
    body = {"candidates": [{"finishReason": "LANGUAGE"}]}
    with pytest.raises(WebSearchError) as error:
        await gemini(lambda r: httpx.Response(200, json=body)).search("x")
    assert error.value.kind == "unsupported_query"
