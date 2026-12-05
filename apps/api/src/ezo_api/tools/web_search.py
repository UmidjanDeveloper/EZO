"""Web search providers.

- TavilySearch: needs TAVILY_API_KEY (search API made for AI assistants).
- AnthropicWebSearch: uses Claude's built-in web search tool, so the
  Anthropic key alone is enough (web search must be enabled for the
  organisation in the Anthropic Console).
- GeminiWebSearch: Grounding with Google Search through the Gemini API, so the
  Gemini key alone is enough. It returns the pages Google Search found; the
  research agent then opens those pages itself (the search model's own wording
  is never treated as a source).

- WikipediaSearch: the MediaWiki search API of uz/ru/en Wikipedia, no key. Used as
  a fallback (`FallbackWebSearch`) when the main provider fails or is missing, so a
  rejected key or a used-up quota still leaves EZO real pages to read.

Every failure carries a `kind` so EZO can tell "not configured", "key rejected",
"quota used up", "network down" and "provider error" apart. "No results" is not
an error: it is an empty list.
"""

from __future__ import annotations

import html
import logging
import re
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Literal
from urllib.parse import quote

import anthropic
import httpx

logger = logging.getLogger(__name__)

TAVILY_URL = "https://api.tavily.com/search"
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
# Models that support the dynamic-filtering web search tool version.
_WEB_SEARCH_V2_MODELS = (
    "claude-opus-5-5",
    "claude-opus-5",
    "claude-opus-4-8",
    "claude-opus-4-7",
    "claude-opus-4-6",
    "claude-sonnet-5-5",
    "claude-sonnet-5",
    "claude-sonnet-4-6",
)
_SERVER_FALLBACK_MODELS = (
    "claude-fable-5-1",
    "claude-opus-5-5",
    "claude-opus-5",
    "claude-sonnet-5-5",
)


ErrorKind = Literal["not_configured", "auth", "quota", "network", "provider"]


class WebSearchError(Exception):
    def __init__(self, message: str, kind: ErrorKind = "provider") -> None:
        self.message = message
        self.kind: ErrorKind = kind
        super().__init__(message)


def _status_kind(status: int) -> ErrorKind:
    if status in (401, 403):
        return "auth"
    if status in (402, 429, 432, 433):  # Tavily uses 432/433 for plan and pay-as-you-go limits
        return "quota"
    return "provider"


@dataclass(frozen=True, slots=True)
class WebResult:
    title: str
    url: str
    snippet: str
    published: str | None
    provider: str


class WebSearchProvider(ABC):
    name: str

    @abstractmethod
    async def search(
        self, query: str, max_results: int = 5, recent: bool = False
    ) -> list[WebResult]: ...


class TavilySearch(WebSearchProvider):
    name = "tavily"

    def __init__(self, api_key: str, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self._api_key = api_key
        self._transport = transport

    async def search(
        self, query: str, max_results: int = 5, recent: bool = False
    ) -> list[WebResult]:
        body: dict[str, Any] = {
            "query": query,
            "max_results": max_results,
            "search_depth": "basic",
            "include_answer": False,
            "topic": "news" if recent else "general",
        }
        if recent:
            body["days"] = 30
        try:
            async with httpx.AsyncClient(transport=self._transport, timeout=20.0) as client:
                response = await client.post(
                    TAVILY_URL, json=body, headers={"Authorization": f"Bearer {self._api_key}"}
                )
        except httpx.HTTPError as exc:
            raise WebSearchError(
                f"Web search is unreachable ({type(exc).__name__}).", "network"
            ) from exc
        kind = _status_kind(response.status_code)
        if kind == "auth":
            raise WebSearchError("The web search key (TAVILY_API_KEY) was rejected.", kind)
        if kind == "quota":
            raise WebSearchError("The Tavily search quota is used up.", kind)
        if response.status_code >= 400:
            raise WebSearchError(f"Web search failed with status {response.status_code}.")
        payload = response.json()
        return [
            WebResult(
                title=str(item.get("title") or item.get("url")),
                url=str(item["url"]),
                snippet=str(item.get("content") or "")[:1500],
                published=item.get("published_date"),
                provider=self.name,
            )
            for item in payload.get("results", [])
            if item.get("url")
        ]


class AnthropicWebSearch(WebSearchProvider):
    name = "anthropic"

    def __init__(self, api_key: str, model: str, client: Any | None = None) -> None:
        self.model = model
        self._client: Any = client or anthropic.AsyncAnthropic(api_key=api_key, timeout=60.0)

    async def search(
        self, query: str, max_results: int = 5, recent: bool = False
    ) -> list[WebResult]:
        tool_type = (
            "web_search_20260209" if self.model in _WEB_SEARCH_V2_MODELS else "web_search_20250305"
        )
        prompt = (
            f"Search the web for: {query}\n"
            + ("Prefer the most recent sources. " if recent else "")
            + "Prefer official and primary sources. After searching, reply with one short sentence."
        )
        params: dict[str, Any] = {
            "model": self.model,
            "max_tokens": 2048,
            "tools": [{"type": tool_type, "name": "web_search", "max_uses": 2}],
            "messages": [{"role": "user", "content": prompt}],
        }
        try:
            if self.model in _SERVER_FALLBACK_MODELS:
                response = await self._client.beta.messages.create(
                    **params, betas=["server-side-fallback-2026-07-01"], fallbacks="default"
                )
            else:
                response = await self._client.messages.create(**params)
        except anthropic.APIStatusError as exc:
            raise WebSearchError(
                f"Claude web search failed ({exc.status_code}): {exc.message}",
                _status_kind(exc.status_code),
            ) from exc
        except anthropic.APIConnectionError as exc:
            raise WebSearchError("Claude web search is unreachable.", "network") from exc

        snippets: dict[str, str] = {}
        results: dict[str, WebResult] = {}
        for block in response.content:
            if block.type == "web_search_tool_result":
                content = block.content
                if not isinstance(content, list):  # an error object, e.g. max_uses_exceeded
                    code = getattr(content, "error_code", "unknown")
                    if not results:
                        raise WebSearchError(f"Claude web search returned an error: {code}")
                    continue
                for item in content:
                    if getattr(item, "type", "") == "web_search_result" and item.url not in results:
                        results[item.url] = WebResult(
                            title=item.title or item.url,
                            url=item.url,
                            snippet="",
                            published=getattr(item, "page_age", None),
                            provider=self.name,
                        )
            elif block.type == "text":
                for citation in getattr(block, "citations", None) or []:
                    if getattr(citation, "type", "") == "web_search_result_location":
                        snippets.setdefault(citation.url, citation.cited_text or "")
        ordered = [
            WebResult(r.title, r.url, snippets.get(r.url, ""), r.published, r.provider)
            for r in results.values()
        ]
        return ordered[:max_results]


class GeminiWebSearch(WebSearchProvider):
    """Grounding with Google Search: the pages Google found for the query.

    Only the grounding metadata is used (page URL and title, plus the passages of the
    search model's reply that each page supports, kept as a hint). The URLs are Google
    redirect links; opening one lands on the publisher's page, which the research agent
    reads itself before relying on it.
    """

    name = "gemini"

    def __init__(
        self, api_key: str, model: str, transport: httpx.AsyncBaseTransport | None = None
    ) -> None:
        self._api_key = api_key
        self.model = model
        self._transport = transport

    async def search(
        self, query: str, max_results: int = 5, recent: bool = False
    ) -> list[WebResult]:
        prompt = (
            f"Search the web for: {query}\n"
            + ("Prefer the most recent sources and say how recent they are. " if recent else "")
            + "Prefer official and primary sources. Summarise what the sources say in a few "
            "short sentences."
        )
        body = {
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "tools": [{"google_search": {}}],
            "generationConfig": {"maxOutputTokens": 1024, "temperature": 0},
        }
        try:
            async with httpx.AsyncClient(transport=self._transport, timeout=45.0) as client:
                response = await client.post(
                    GEMINI_URL.format(model=self.model),
                    json=body,
                    headers={"x-goog-api-key": self._api_key},
                )
        except httpx.HTTPError as exc:
            raise WebSearchError(
                f"Google Search (Gemini) is unreachable ({type(exc).__name__}).", "network"
            ) from exc
        if response.status_code >= 400:
            status, reason = google_error(response)
            # Google's error status and message say why (never the key): logged so the
            # owner can see "PERMISSION_DENIED" from "RESOURCE_EXHAUSTED" in the logs.
            logger.warning(
                "Gemini web search failed: http=%s status=%s message=%s",
                response.status_code,
                status,
                reason,
            )
            kind = _status_kind(response.status_code)
            if "API_KEY_INVALID" in response.text:
                kind = "auth"
            if status == "RESOURCE_EXHAUSTED":
                kind = "quota"
            if kind == "auth":
                why = (
                    "is not allowed to use Google Search"
                    if status == "PERMISSION_DENIED"
                    else "was rejected"
                )
                raise WebSearchError(f"The Gemini key (GEMINI_API_KEY) {why} ({status}).", kind)
            if kind == "quota":
                raise WebSearchError(
                    "The Gemini Google Search quota is used up (RESOURCE_EXHAUSTED).", kind
                )
            raise WebSearchError(
                f"Google Search (Gemini) failed with status {response.status_code}"
                + (f" ({status}: {reason})" if status else "")
                + "."
            )
        try:
            payload = response.json()
        except ValueError as exc:
            raise WebSearchError("Google Search (Gemini) sent an unreadable answer.") from exc
        return grounding_results(payload, max_results, self.name)


def grounding_results(payload: Any, max_results: int, provider: str) -> list[WebResult]:
    """Pages from a Gemini `groundingMetadata` (order kept, duplicates dropped)."""
    candidates = payload.get("candidates") if isinstance(payload, dict) else None
    if not candidates or not isinstance(candidates[0], dict):
        return []
    meta = candidates[0].get("groundingMetadata") or {}
    chunks = meta.get("groundingChunks") or []
    hints: dict[int, list[str]] = {}
    for support in meta.get("groundingSupports") or []:
        text = str((support.get("segment") or {}).get("text") or "").strip()
        for index in support.get("groundingChunkIndices") or []:
            if text and isinstance(index, int):
                hints.setdefault(index, []).append(text)
    results: list[WebResult] = []
    seen: set[str] = set()
    for index, chunk in enumerate(chunks):
        web = chunk.get("web") if isinstance(chunk, dict) else None
        url = str((web or {}).get("uri") or "")
        if not url.startswith(("https://", "http://")) or url in seen:
            continue
        seen.add(url)
        results.append(
            WebResult(
                title=str((web or {}).get("title") or url),
                url=url,
                # The search model's sentences, kept only as a hint until the page is read.
                snippet=" ".join(hints.get(index, []))[:1500],
                published=None,
                provider=provider,
            )
        )
        if len(results) >= max_results:
            break
    return results


def google_error(response: httpx.Response) -> tuple[str, str]:
    """Google API error `status` and a short message (they never contain the key)."""
    try:
        error = response.json().get("error") or {}
    except (ValueError, AttributeError):
        return "", ""
    if not isinstance(error, dict):
        return "", ""
    message = " ".join(str(error.get("message") or "").split())[:200]
    return str(error.get("status") or ""), message


_CYRILLIC = re.compile(r"[\u0400-\u04ff]")
_UZBEK_LATIN = re.compile(
    r"(o'|g'|o‘|g‘|\b(tumani|viloyati|haqida|nechta|qancha|hokimi|shahri|yangiliklari|"
    r"maktab|aholisi|tarixi)\b)",
    re.IGNORECASE,
)
_OPERATORS = re.compile(r"\b(site|inurl|intitle|filetype):\S+", re.IGNORECASE)
_TAGS = re.compile(r"<[^>]+>")


def wiki_language(query: str) -> str:
    if _CYRILLIC.search(query):
        return "ru"
    return "uz" if _UZBEK_LATIN.search(query) else "en"


class WikipediaSearch(WebSearchProvider):
    """Wikipedia's own search API (uz, ru or en by the query's language); no key needed.

    Wikipedia is an encyclopedia: fine for history, geography and administrative facts,
    not for today's news or current figures (the research agent's freshness checks still
    apply). Requests carry EZO's contact (EZO_API_CONTACT) when the owner set one.
    """

    name = "wikipedia"

    def __init__(
        self, contact: str = "", transport: httpx.AsyncBaseTransport | None = None
    ) -> None:
        agent = "EZO/0.2 (AI assistant; MediaWiki search API"
        self._user_agent = agent + (f"; {contact})" if contact else ")")
        self._transport = transport

    async def search(
        self, query: str, max_results: int = 5, recent: bool = False
    ) -> list[WebResult]:
        text = " ".join(_OPERATORS.sub(" ", query).split())[:250]
        if not text:
            return []
        lang = wiki_language(text)
        params = {
            "action": "query",
            "list": "search",
            "srsearch": text,
            "srlimit": str(max(1, min(max_results, 10))),
            "format": "json",
            "utf8": "1",
        }
        try:
            async with httpx.AsyncClient(
                transport=self._transport,
                timeout=15.0,
                headers={"User-Agent": self._user_agent},
            ) as client:
                response = await client.get(
                    f"https://{lang}.wikipedia.org/w/api.php", params=params
                )
        except httpx.HTTPError as exc:
            raise WebSearchError(
                f"Wikipedia search is unreachable ({type(exc).__name__}).", "network"
            ) from exc
        if response.status_code == 429:
            raise WebSearchError("Wikipedia asked EZO to slow down (429).", "quota")
        if response.status_code >= 400:
            raise WebSearchError(f"Wikipedia search failed with status {response.status_code}.")
        try:
            hits = (response.json().get("query") or {}).get("search") or []
        except (ValueError, AttributeError) as exc:
            raise WebSearchError("Wikipedia search sent an unreadable answer.") from exc
        results: list[WebResult] = []
        for hit in hits[:max_results]:
            title = str(hit.get("title") or "").strip()
            if not title:
                continue
            snippet = html.unescape(_TAGS.sub("", str(hit.get("snippet") or "")))
            results.append(
                WebResult(
                    title=f"{title} — Vikipediya ({lang})",
                    url=f"https://{lang}.wikipedia.org/wiki/{quote(title.replace(' ', '_'))}",
                    snippet=" ".join(snippet.split())[:500],
                    published=str(hit.get("timestamp") or "")[:10] or None,
                    provider=self.name,
                )
            )
        return results


class FallbackWebSearch(WebSearchProvider):
    """The main provider first; on any failure the fallback answers (and says why).

    After a key/quota failure the main provider is skipped for `cooldown` seconds, so one
    rejected key does not cost a failed round trip on every query.
    """

    def __init__(
        self, primary: WebSearchProvider, fallback: WebSearchProvider, cooldown: float = 600.0
    ) -> None:
        self.primary = primary
        self.fallback = fallback
        self.name = f"{primary.name}+{fallback.name}"
        self._cooldown = cooldown
        self._skip_until = 0.0
        self._skip_reason = ""
        self.last_fallback_reason: str | None = None

    async def search(
        self, query: str, max_results: int = 5, recent: bool = False
    ) -> list[WebResult]:
        self.last_fallback_reason = None
        if time.monotonic() >= self._skip_until:
            try:
                return await self.primary.search(query, max_results, recent)
            except WebSearchError as exc:
                self.last_fallback_reason = exc.message
                if exc.kind in ("auth", "quota"):
                    self._skip_until = time.monotonic() + self._cooldown
                    self._skip_reason = exc.message
        else:
            self.last_fallback_reason = self._skip_reason
        return await self.fallback.search(query, max_results, recent)


def build_web_search(
    preference: str,
    tavily_key: str | None,
    anthropic_key: str | None,
    anthropic_model: str,
    gemini_key: str | None = None,
    gemini_model: str = "",
    fallback: str = "none",
    contact: str = "",
) -> WebSearchProvider | None:
    if preference == "none":
        return None
    primary: WebSearchProvider | None = None
    if preference in ("auto", "tavily") and tavily_key:
        primary = TavilySearch(tavily_key)
    elif preference in ("auto", "anthropic") and anthropic_key:
        primary = AnthropicWebSearch(anthropic_key, anthropic_model)
    elif preference in ("auto", "gemini") and gemini_key and gemini_model:
        primary = GeminiWebSearch(gemini_key, gemini_model)
    if fallback != "wikipedia":
        return primary
    wiki = WikipediaSearch(contact)
    return wiki if primary is None else FallbackWebSearch(primary, wiki)
