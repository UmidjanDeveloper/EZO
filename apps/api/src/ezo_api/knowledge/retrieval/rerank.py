"""Reranking: reorder the fused keyword+vector candidates by relevance to the query.

- `PassthroughReranker` keeps the fused order (the default; nothing leaves the server).
- `ApiReranker` asks a rerank API (Cohere `/v2/rerank`, or Jina `/v1/rerank`, which takes
  the same request and returns the same `results[].index/relevance_score` shape). The
  passages go to that provider, so it is used only when the owner configures it.

A reranker never drops passages and never fails retrieval: on any error the fused order is
kept and the error is recorded for diagnostics.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any, Protocol, TypeVar

import httpx

if TYPE_CHECKING:
    from ezo_api.settings import Settings

logger = logging.getLogger(__name__)
T = TypeVar("T")

RERANK_ENDPOINTS = {
    "cohere": ("https://api.cohere.com/v2/rerank", "rerank-v3.5"),
    "jina": ("https://api.jina.ai/v1/rerank", "jina-reranker-v2-base-multilingual"),
}
MAX_DOCUMENT_CHARS = 4_000
MAX_CANDIDATES = 50


class Reranker(Protocol):
    async def rerank(self, query: str, candidates: list[T], texts: list[str]) -> list[T]: ...


class PassthroughReranker:
    name = "none"
    last_error: str | None = None

    async def rerank(self, query: str, candidates: list[T], texts: list[str]) -> list[T]:
        return candidates


class ApiReranker:
    def __init__(
        self,
        provider: str,
        api_key: str,
        model: str = "",
        transport: httpx.AsyncBaseTransport | None = None,
        timeout: float = 15.0,
    ) -> None:
        url, default_model = RERANK_ENDPOINTS[provider]
        self.name = provider
        self.url = url
        self.model = model or default_model
        self._api_key = api_key
        self._transport = transport
        self._timeout = timeout
        self.last_error: str | None = None

    async def rerank(self, query: str, candidates: list[T], texts: list[str]) -> list[T]:
        self.last_error = None
        if len(candidates) < 2:
            return candidates
        head, tail = candidates[:MAX_CANDIDATES], candidates[MAX_CANDIDATES:]
        body: dict[str, Any] = {
            "model": self.model,
            "query": query[:2_000],
            "documents": [text[:MAX_DOCUMENT_CHARS] for text in texts[: len(head)]],
            "top_n": len(head),
        }
        try:
            async with httpx.AsyncClient(transport=self._transport, timeout=self._timeout) as c:
                response = await c.post(
                    self.url, json=body, headers={"Authorization": f"Bearer {self._api_key}"}
                )
            if response.status_code in (401, 403):
                raise RuntimeError("the rerank key was rejected")
            if response.status_code == 429:
                raise RuntimeError("the rerank quota is used up")
            if response.status_code >= 400:
                raise RuntimeError(f"rerank failed with status {response.status_code}")
            results = response.json().get("results") or []
            order: list[int] = []
            for item in sorted(
                results, key=lambda r: float(r.get("relevance_score", 0.0)), reverse=True
            ):
                index = item.get("index")
                if isinstance(index, int) and 0 <= index < len(head) and index not in order:
                    order.append(index)
        except (httpx.HTTPError, RuntimeError, ValueError) as exc:
            self.last_error = str(exc) if isinstance(exc, RuntimeError) else type(exc).__name__
            logger.warning("Reranker %s failed; keeping the fused order: %s", self.name, exc)
            return candidates
        # Anything the provider left out keeps its fused position after the reranked ones.
        order += [i for i in range(len(head)) if i not in order]
        return [head[i] for i in order] + tail


def build_reranker(settings: Settings) -> PassthroughReranker | ApiReranker:
    provider = settings.rerank_provider
    key = settings.rerank_api_key.get_secret_value() if settings.rerank_api_key else ""
    if provider == "none" or not key:
        return PassthroughReranker()
    return ApiReranker(provider, key, settings.rerank_model)
