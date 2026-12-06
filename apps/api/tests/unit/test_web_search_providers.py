"""Web search providers: Gemini grounding parsing and error kinds (mock HTTP, no keys)."""

import json

import httpx
import pytest

from ezo_api.tools.web_search import (
    ChainWebSearch,
    GeminiWebSearch,
    TavilySearch,
    WebSearchError,
    WikipediaSearch,
    build_web_search,
    grounding_results,
    wiki_language,
)

GROUNDED = {
    "candidates": [
        {
            "content": {"parts": [{"text": "Xatirchi tumanida ... maktab bor."}]},
            "groundingMetadata": {
                "webSearchQueries": ["Xatirchi tumani maktablar soni"],
                "groundingChunks": [
                    {
                        "web": {
                            "uri": "https://vertexaisearch.cloud.google.com/r/1",
                            "title": "navoiy.gov.uz",
                        }
                    },
                    {
                        "web": {
                            "uri": "https://vertexaisearch.cloud.google.com/r/2",
                            "title": "kun.uz",
                        }
                    },
                    {
                        "web": {
                            "uri": "https://vertexaisearch.cloud.google.com/r/1",
                            "title": "navoiy.gov.uz",
                        }
                    },
                ],
                "groundingSupports": [
                    {"segment": {"text": "Tumanda maktablar bor."}, "groundingChunkIndices": [0, 1]}
                ],
            },
        }
    ]
}


def gemini(handler) -> GeminiWebSearch:  # type: ignore[no-untyped-def]
    return GeminiWebSearch("test-key", "test-model", transport=httpx.MockTransport(handler))


def test_grounding_results_parse_pages_and_drop_duplicates() -> None:
    results = grounding_results(GROUNDED, 5, "gemini")
    assert [r.title for r in results] == ["navoiy.gov.uz", "kun.uz"]
    assert results[0].snippet == "Tumanda maktablar bor."
    assert grounding_results({"candidates": []}, 5, "gemini") == []
    assert grounding_results({}, 5, "gemini") == []


async def test_gemini_sends_google_search_tool_and_key_header() -> None:
    seen: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["key"] = request.headers.get("x-goog-api-key")
        seen["body"] = json.loads(request.content)
        seen["path"] = request.url.path
        return httpx.Response(200, json=GROUNDED)

    results = await gemini(handler).search("Xatirchi maktablar", 5, recent=True)
    assert len(results) == 2
    assert seen["key"] == "test-key"
    assert seen["path"] == "/v1beta/models/test-model:generateContent"
    assert seen["body"]["tools"] == [{"google_search": {}}]  # type: ignore[index]


@pytest.mark.parametrize(
    ("status", "body", "kind"),
    [
        (401, "{}", "auth"),
        (403, "{}", "auth"),
        (400, '{"error": {"details": [{"reason": "API_KEY_INVALID"}]}}', "auth"),
        (429, "{}", "quota"),
        (500, "{}", "provider"),
    ],
)
async def test_gemini_error_kinds(status: int, body: str, kind: str) -> None:
    provider = gemini(lambda request: httpx.Response(status, text=body))
    with pytest.raises(WebSearchError) as error:
        await provider.search("x")
    assert error.value.kind == kind
    assert "test-key" not in error.value.message


async def test_gemini_network_failure() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("down")

    with pytest.raises(WebSearchError) as error:
        await gemini(handler).search("x")
    assert error.value.kind == "network"


@pytest.mark.parametrize(("status", "kind"), [(401, "auth"), (432, "quota"), (429, "quota")])
async def test_tavily_error_kinds(status: int, kind: str) -> None:
    provider = TavilySearch("k", transport=httpx.MockTransport(lambda r: httpx.Response(status)))
    with pytest.raises(WebSearchError) as error:
        await provider.search("x")
    assert error.value.kind == kind


def test_auto_uses_gemini_when_it_is_the_only_key() -> None:
    provider = build_web_search("auto", None, None, "", gemini_key="g", gemini_model="m")
    assert provider is not None and provider.name == "gemini"
    both = build_web_search("auto", "t", None, "", gemini_key="g", gemini_model="m")
    assert both is not None and both.name == "tavily+gemini"
    assert build_web_search("none", "t", None, "", gemini_key="g", gemini_model="m") is None
    assert build_web_search("auto", None, None, "") is None


async def test_gemini_permission_and_quota_reasons_are_kept() -> None:
    denied = gemini(
        lambda r: httpx.Response(
            403,
            json={"error": {"status": "PERMISSION_DENIED", "message": "Grounding not allowed"}},
        )
    )
    with pytest.raises(WebSearchError) as error:
        await denied.search("x")
    assert error.value.kind == "auth" and "not allowed to use Google Search" in error.value.message

    exhausted = gemini(
        lambda r: httpx.Response(400, json={"error": {"status": "RESOURCE_EXHAUSTED"}})
    )
    with pytest.raises(WebSearchError) as error:
        await exhausted.search("x")
    assert error.value.kind == "quota"


WIKI = {
    "query": {
        "search": [
            {
                "title": "Xatirchi tumani",
                "snippet": '<span class="searchmatch">Xatirchi</span> tumani &mdash; '
                "Navoiy viloyatidagi tuman",
                "timestamp": "2026-10-01T10:00:00Z",
            }
        ]
    }
}


def test_wikipedia_language_follows_the_query() -> None:
    assert wiki_language("Xatirchi tumani maktablar") == "uz"
    assert wiki_language("Хатырчинский район") == "ru"
    assert wiki_language("Khatyrchi district, Navoi region") == "en"


async def test_wikipedia_search_returns_article_pages() -> None:
    seen: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["host"] = request.url.host
        seen["q"] = request.url.params["srsearch"]
        seen["ua"] = request.headers["user-agent"]
        return httpx.Response(200, json=WIKI)

    wiki = WikipediaSearch("ops@example.org", transport=httpx.MockTransport(handler))
    results = await wiki.search("Xatirchi tumani site:gov.uz", 5)
    assert seen["host"] == "uz.wikipedia.org" and seen["q"] == "Xatirchi tumani"
    assert "ops@example.org" in str(seen["ua"])
    assert results[0].url == "https://uz.wikipedia.org/wiki/Xatirchi_tumani"
    assert results[0].snippet == "Xatirchi tumani — Navoiy viloyatidagi tuman"
    assert results[0].published == "2026-10-01"


async def test_fallback_answers_when_the_main_key_is_rejected_and_skips_it_for_a_while() -> None:
    calls: list[str] = []

    def google(request: httpx.Request) -> httpx.Response:
        calls.append("google")
        return httpx.Response(403, json={"error": {"status": "PERMISSION_DENIED"}})

    def wikipedia(request: httpx.Request) -> httpx.Response:
        calls.append("wiki")
        return httpx.Response(200, json=WIKI)

    search = ChainWebSearch(
        [gemini(google), WikipediaSearch(transport=httpx.MockTransport(wikipedia))]
    )
    first = await search.search_report("Xatirchi tumani")
    assert first.results and first.results[0].provider == "wikipedia"
    assert first.used == "wikipedia" and first.encyclopedic
    assert first.attempts[0].outcome == "auth" and "PERMISSION_DENIED" in first.attempts[0].message
    second = await search.search_report("Xatirchi tumani tarixi")
    assert calls == ["google", "wiki", "wiki"]  # the rejected key is not retried at once
    assert second.attempts[0].outcome == "skipped"
    assert search.describe()[0]["cooling_down"] and search.describe()[0]["cooldown_kind"] == "auth"
    # Request-scoped: nothing about a request is kept on the shared provider object.
    assert not hasattr(search, "last_fallback_reason")


def test_build_chains_every_configured_provider_with_wikipedia_last() -> None:
    both = build_web_search("auto", None, None, "", "g", "m", fallback="wikipedia")
    assert isinstance(both, ChainWebSearch) and both.name == "gemini+wikipedia"
    # The production setting (Tavily and Gemini keys, default fallback): all three, in order.
    prod = build_web_search("auto", "t", None, "", "g", "m", fallback="wikipedia")
    assert isinstance(prod, ChainWebSearch) and prod.name == "tavily+gemini+wikipedia"
    alone = build_web_search("auto", None, None, "", fallback="wikipedia")
    assert isinstance(alone, WikipediaSearch)
    assert build_web_search("none", "t", None, "", "g", "m", fallback="wikipedia") is None
