"""Web search providers: Gemini grounding parsing and error kinds (mock HTTP, no keys)."""

import json

import httpx
import pytest

from ezo_api.tools.web_search import (
    GeminiWebSearch,
    TavilySearch,
    WebSearchError,
    build_web_search,
    grounding_results,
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
    tavily = build_web_search("auto", "t", None, "", gemini_key="g", gemini_model="m")
    assert tavily is not None and tavily.name == "tavily"
    assert build_web_search("none", "t", None, "", gemini_key="g", gemini_model="m") is None
    assert build_web_search("auto", None, None, "") is None
