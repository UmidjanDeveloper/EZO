"""Model reranker adapter (Cohere/Jina request shape) with a safe fallback."""

import json

import httpx

from ezo_api.knowledge.retrieval.rerank import ApiReranker, PassthroughReranker, build_reranker
from tests.conftest import make_settings


async def test_api_reranker_orders_by_relevance() -> None:
    seen: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen.update(json.loads(request.content))
        seen["auth"] = request.headers["authorization"]
        return httpx.Response(
            200,
            json={
                "results": [
                    {"index": 2, "relevance_score": 0.9},
                    {"index": 0, "relevance_score": 0.4},
                ]
            },
        )

    reranker = ApiReranker("cohere", "k", transport=httpx.MockTransport(handler))
    ordered = await reranker.rerank("maktablar soni", ["a", "b", "c"], ["A", "B", "C"])
    assert ordered == ["c", "a", "b"]  # b was left out by the provider: kept after the others
    assert seen["query"] == "maktablar soni" and seen["documents"] == ["A", "B", "C"]
    assert seen["model"] == "rerank-v3.5" and seen["auth"] == "Bearer k"
    assert reranker.last_error is None


async def test_api_reranker_failure_keeps_fused_order() -> None:
    reranker = ApiReranker(
        "jina", "k", transport=httpx.MockTransport(lambda r: httpx.Response(429))
    )
    assert await reranker.rerank("q", ["a", "b"], ["A", "B"]) == ["a", "b"]
    assert reranker.last_error == "the rerank quota is used up"

    def down(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("down")

    offline = ApiReranker("cohere", "k", transport=httpx.MockTransport(down))
    assert await offline.rerank("q", ["a", "b"], ["A", "B"]) == ["a", "b"]
    assert offline.last_error == "ConnectError"


def test_build_reranker_needs_provider_and_key() -> None:
    assert isinstance(build_reranker(make_settings("sqlite+aiosqlite://")), PassthroughReranker)
    settings = make_settings(
        "sqlite+aiosqlite://", EZO_RERANK_PROVIDER="jina", EZO_RERANK_API_KEY="k"
    )
    reranker = build_reranker(settings)
    assert isinstance(reranker, ApiReranker) and reranker.name == "jina"
