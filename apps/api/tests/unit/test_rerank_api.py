"""Model reranker adapter (Cohere/Jina request shape) with a safe fallback."""

import asyncio
import json

import httpx

from ezo_api.knowledge.retrieval.rerank import (
    ApiReranker,
    PassthroughReranker,
    build_reranker,
    describe_reranker,
)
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
    ordered, report = await reranker.rerank_report(
        "maktablar soni", ["a", "b", "c"], ["A", "B", "C"]
    )
    assert ordered == ["c", "a", "b"]  # b was left out by the provider: kept after the others
    assert seen["query"] == "maktablar soni" and seen["documents"] == ["A", "B", "C"]
    assert seen["model"] == "rerank-v3.5" and seen["auth"] == "Bearer k"
    assert report.diagnostics() == {"reranker": "cohere", "rerank_applied": True}


async def test_api_reranker_failure_keeps_fused_order() -> None:
    reranker = ApiReranker(
        "jina", "k", transport=httpx.MockTransport(lambda r: httpx.Response(429))
    )
    ordered, report = await reranker.rerank_report("q", ["a", "b"], ["A", "B"])
    assert ordered == ["a", "b"] and not report.applied
    assert report.error == "the rerank quota is used up"

    def down(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("down")

    offline = ApiReranker("cohere", "k", transport=httpx.MockTransport(down))
    ordered, report = await offline.rerank_report("q", ["a", "b"], ["A", "B"])
    assert ordered == ["a", "b"] and report.error == "ConnectError"


async def test_parallel_requests_keep_their_own_rerank_errors() -> None:
    """One request's failure is never reported on another request (no shared state)."""

    async def handler(request: httpx.Request) -> httpx.Response:
        query = json.loads(request.content)["query"]
        await asyncio.sleep(0.05 if query == "ok" else 0.0)
        if query == "fail":
            return httpx.Response(429)
        return httpx.Response(200, json={"results": [{"index": 1, "relevance_score": 1.0}]})

    reranker = ApiReranker("cohere", "k", transport=httpx.MockTransport(handler))
    (_, good), (_, bad) = await asyncio.gather(
        reranker.rerank_report("ok", ["a", "b"], ["A", "B"]),
        reranker.rerank_report("fail", ["a", "b"], ["A", "B"]),
    )
    assert good.applied and good.error is None
    assert not bad.applied and bad.error == "the rerank quota is used up"


async def test_passthrough_says_no_model_reranking() -> None:
    _, report = await PassthroughReranker().rerank_report("q", ["a", "b"], ["A", "B"])
    assert report.diagnostics() == {"reranker": "none", "rerank_applied": False}


def test_describe_reranker_never_returns_the_key() -> None:
    off = describe_reranker(make_settings("sqlite+aiosqlite://"))
    assert off["active"] is False and "(fused) order" in str(off["note"])
    half = describe_reranker(make_settings("sqlite+aiosqlite://", EZO_RERANK_PROVIDER="jina"))
    assert half["active"] is False and "EZO_RERANK_API_KEY is not" in str(half["note"])
    on = describe_reranker(
        make_settings("sqlite+aiosqlite://", EZO_RERANK_PROVIDER="jina", EZO_RERANK_API_KEY="sk-x")
    )
    assert on["active"] is True and on["key_set"] is True and "sk-x" not in str(on)


def test_build_reranker_needs_provider_and_key() -> None:
    assert isinstance(build_reranker(make_settings("sqlite+aiosqlite://")), PassthroughReranker)
    settings = make_settings(
        "sqlite+aiosqlite://", EZO_RERANK_PROVIDER="jina", EZO_RERANK_API_KEY="k"
    )
    reranker = build_reranker(settings)
    assert isinstance(reranker, ApiReranker) and reranker.name == "jina"


async def test_status_page_shows_reranker_state(client) -> None:  # type: ignore[no-untyped-def]
    status = (await client.get("/api/status")).json()
    assert status["reranker"]["active"] is False
    assert status["reranker"]["provider_setting"] == "none"
