"""Web search providers.

- TavilySearch: needs TAVILY_API_KEY (search API made for AI assistants).
- AnthropicWebSearch: uses Claude's built-in web search tool, so the
  Anthropic key alone is enough (web search must be enabled for the
  organisation in the Anthropic Console).
- GeminiWebSearch: Grounding with Google Search through the Gemini API, so the
  Gemini key alone is enough. It returns the pages Google Search found; the
  research agent then opens those pages itself (the search model's own wording
  is never treated as a source).

- WikipediaSearch: the MediaWiki search API of uz/ru/en Wikipedia, no key. An
  encyclopedia: the last link of the chain, never used for current news.

`ChainWebSearch` tries the configured providers in order (Tavily, Claude, Gemini, then
Wikipedia) and moves on when one fails OR finds nothing, with one bounded rewrite of the
query when every provider came back empty. What happened to each attempt is returned
with the results (`SearchReport`) for that request only: there is no shared "last error".

Every failure carries a `kind` so Optimus can tell "not configured", "key rejected",
"quota used up", "network down", "timed out", "unreadable answer", "blocked",
"unsupported query" and "provider error" apart. "No results" is not an exception: a
provider returns an empty list and the chain records `no_results` for it.
"""

from __future__ import annotations

import html
import logging
import re
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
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


ErrorKind = Literal[
    "not_configured",
    "auth",
    "quota",
    "network",
    "timeout",
    "invalid_response",
    "blocked",
    "unsupported_query",
    "provider",
]
# Outcome of one provider attempt: an error kind, "ok", "no_results", or "skipped"
# (cooling down after a rejected key / used-up quota, or not suited to the query).
AttemptOutcome = str


class WebSearchError(Exception):
    def __init__(
        self, message: str, kind: ErrorKind = "provider", retry_after: float | None = None
    ) -> None:
        self.message = message
        self.kind: ErrorKind = kind
        self.retry_after = retry_after
        """Seconds the provider asked to wait (HTTP Retry-After), when it said."""
        super().__init__(message)


def _retry_after(response: httpx.Response) -> float | None:
    try:
        value = float(response.headers.get("retry-after", ""))
    except ValueError:
        return None
    return value if 0 < value <= 3600 else None


def _status_kind(status: int) -> ErrorKind:
    if status in (401, 403):
        return "auth"
    if status in (402, 429, 432, 433):  # Tavily uses 432/433 for plan and pay-as-you-go limits
        return "quota"
    return "provider"


def _transport_error(exc: httpx.HTTPError, what: str) -> WebSearchError:
    if isinstance(exc, httpx.TimeoutException):
        return WebSearchError(f"{what} did not answer in time.", "timeout")
    return WebSearchError(f"{what} is unreachable ({type(exc).__name__}).", "network")


@dataclass(frozen=True, slots=True)
class WebResult:
    title: str
    url: str
    snippet: str
    published: str | None
    provider: str
    encyclopedic: bool = False
    """From an encyclopedia (Wikipedia): background, never proof of current news or law."""


class WebSearchProvider(ABC):
    name: str
    encyclopedic: bool = False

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
            raise _transport_error(exc, "Tavily search") from exc
        kind = _status_kind(response.status_code)
        if kind == "auth":
            raise WebSearchError("The web search key (TAVILY_API_KEY) was rejected.", kind)
        if response.status_code == 429:
            # A rate limit (requests per minute), not a used-up plan: wait as told.
            raise WebSearchError(
                "Tavily asked Optimus to slow down (429).", kind, _retry_after(response) or 60.0
            )
        if kind == "quota":
            raise WebSearchError("The Tavily search quota is used up.", kind)
        if response.status_code == 400:
            raise WebSearchError("Tavily did not accept this query (400).", "unsupported_query")
        if response.status_code >= 400:
            raise WebSearchError(f"Web search failed with status {response.status_code}.")
        try:
            payload = response.json()
            items = payload.get("results", [])
            if not isinstance(items, list):
                raise ValueError("results is not a list")
        except (ValueError, AttributeError) as exc:
            raise WebSearchError("Tavily sent an unreadable answer.", "invalid_response") from exc
        return [
            WebResult(
                title=str(item.get("title") or item.get("url")),
                url=str(item["url"]),
                snippet=str(item.get("content") or "")[:1500],
                published=item.get("published_date"),
                provider=self.name,
            )
            for item in items
            if isinstance(item, dict) and item.get("url")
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
        except anthropic.APITimeoutError as exc:
            raise WebSearchError("Claude web search did not answer in time.", "timeout") from exc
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
            raise _transport_error(exc, "Google Search (Gemini)") from exc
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
            raise WebSearchError(
                "Google Search (Gemini) sent an unreadable answer.", "invalid_response"
            ) from exc
        results = grounding_results(payload, max_results, self.name)
        if not results and _finish_reason(payload) == "LANGUAGE":
            raise WebSearchError(
                "Google Search (Gemini) does not support this query's language.",
                "unsupported_query",
            )
        if not results and (reason := _blocked_reason(payload)):
            raise WebSearchError(
                f"Google Search (Gemini) refused this query ({reason}).", "blocked"
            )
        return results


_BLOCK_FINISH = frozenset({"SAFETY", "BLOCKLIST", "PROHIBITED_CONTENT", "SPII", "RECITATION"})


def _finish_reason(payload: Any) -> str:
    candidates = payload.get("candidates") if isinstance(payload, dict) else None
    if candidates and isinstance(candidates[0], dict):
        return str(candidates[0].get("finishReason") or "")
    return ""


def _blocked_reason(payload: Any) -> str:
    """Why Gemini refused the prompt, if it did (prompt or answer blocked)."""
    if not isinstance(payload, dict):
        return ""
    feedback = payload.get("promptFeedback") or {}
    if isinstance(feedback, dict) and feedback.get("blockReason"):
        return str(feedback["blockReason"])[:40]
    candidates = payload.get("candidates") or []
    if candidates and isinstance(candidates[0], dict):
        finish = str(candidates[0].get("finishReason") or "")
        if finish in _BLOCK_FINISH:
            return finish
    return ""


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
    apply). Requests carry Optimus's contact (EZO_API_CONTACT) when the owner set one.
    """

    name = "wikipedia"
    encyclopedic = True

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
            raise _transport_error(exc, "Wikipedia search") from exc
        if response.status_code == 429:
            raise WebSearchError("Wikipedia asked Optimus to slow down (429).", "quota")
        if response.status_code >= 400:
            raise WebSearchError(f"Wikipedia search failed with status {response.status_code}.")
        try:
            hits = (response.json().get("query") or {}).get("search") or []
        except (ValueError, AttributeError) as exc:
            raise WebSearchError(
                "Wikipedia search sent an unreadable answer.", "invalid_response"
            ) from exc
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
                    encyclopedic=True,
                )
            )
        return results


@dataclass(frozen=True, slots=True)
class SearchAttempt:
    provider: str
    query: str
    outcome: AttemptOutcome
    results: int = 0
    message: str = ""
    seconds: float = 0.0

    def as_dict(self) -> dict[str, Any]:
        return {
            "provider": self.provider,
            "outcome": self.outcome,
            "results": self.results,
            "rewritten": False,
            "message": self.message[:200],
            "seconds": round(self.seconds, 2),
        }


@dataclass(slots=True)
class SearchReport:
    """What one search request did: its results and every provider attempt (request-scoped)."""

    query: str
    results: list[WebResult] = field(default_factory=list)
    attempts: list[SearchAttempt] = field(default_factory=list)
    used: str | None = None
    """The provider whose results these are (None: nothing found)."""
    rewritten_query: str | None = None

    @property
    def encyclopedic(self) -> bool:
        return bool(self.results) and all(r.encyclopedic for r in self.results)

    @property
    def failed_before(self) -> list[SearchAttempt]:
        """Attempts that came before the provider that answered (errors, empty, skipped)."""
        return [a for a in self.attempts if a.outcome != "ok"]

    def error(self) -> WebSearchError | None:
        """The error to report when nothing was found and no provider even answered."""
        if self.results or any(a.outcome == "no_results" for a in self.attempts):
            return None
        tried = [a for a in self.attempts if a.outcome not in ("ok", "no_results")]
        if not tried:
            return WebSearchError("No web search provider is configured.", "not_configured")
        # Name the first real failure; "skipped" carries the reason it was skipped for.
        first = next((a for a in tried if a.outcome != "skipped"), tried[0])
        kind = first.outcome if first.outcome != "skipped" else _skip_kind(first.message)
        message = "; ".join(f"{a.provider}: {a.message or a.outcome}" for a in tried)
        return WebSearchError(message[:400], kind)  # type: ignore[arg-type]

    def diagnostics(self) -> dict[str, Any]:
        rows = []
        for attempt in self.attempts:
            row = attempt.as_dict()
            row["rewritten"] = attempt.query != self.query
            rows.append(row)
        return {
            "provider": self.used,
            "encyclopedic": self.encyclopedic,
            "rewritten_query": self.rewritten_query,
            "attempts": rows,
        }


def _skip_kind(message: str) -> ErrorKind:
    for kind in ("auth", "quota"):
        if message.startswith(f"{kind}:"):
            return kind
    return "unsupported_query"


_REWRITE_FILLER = re.compile(
    r"\b(iltimos|menga|aytib ber(ing)?|ayt(ing)?|bilasanmi|bilasizmi|please|tell me|"
    r"do you know|can you|пожалуйста|скажи(те)?|подскажи(те)?)\b|-?chi\b|[?!,;:«»\"]|\.(?=\s|$)",
    re.IGNORECASE,
)


def rewrite_query(query: str) -> str:
    """A plainer form of a question for one more try (fillers and punctuation removed)."""
    text = _OPERATORS.sub(" ", query)
    text = _REWRITE_FILLER.sub(" ", text)
    return " ".join(text.split()[:12])


@dataclass(slots=True)
class _Health:
    """Per-provider health of this process (not per request): cooldown and counters."""

    skip_until: float = 0.0
    skip_reason: str = ""
    outcomes: dict[str, int] = field(default_factory=dict)
    last_outcome: str | None = None


class ChainWebSearch(WebSearchProvider):
    """Configured providers in order; the next one answers when one fails or finds nothing.

    - A rejected key or used-up quota skips that provider for `cooldown` seconds.
    - Encyclopedic providers (Wikipedia) are not asked for recent news.
    - When every provider answered with nothing, the query is rewritten once (fillers and
      punctuation removed) and the first provider that answered is asked again.
    At most len(providers) + 1 calls per search, and no new call once `budget_seconds`
    have passed (the research turn has its own time limit).
    """

    def __init__(
        self,
        providers: list[WebSearchProvider],
        cooldown: float = 600.0,
        budget_seconds: float = 45.0,
    ) -> None:
        if not providers:
            raise ValueError("ChainWebSearch needs at least one provider")
        self.providers = providers
        self.name = "+".join(p.name for p in providers)
        self._cooldown = cooldown
        self._budget = budget_seconds
        self._health = {id(p): _Health() for p in providers}

    async def search(
        self, query: str, max_results: int = 5, recent: bool = False
    ) -> list[WebResult]:
        report = await self.search_report(query, max_results, recent)
        error = report.error()
        if error is not None:
            raise error
        return report.results

    async def search_report(
        self, query: str, max_results: int = 5, recent: bool = False
    ) -> SearchReport:
        report = SearchReport(query=query)
        answered: list[WebSearchProvider] = []
        deadline = time.monotonic() + self._budget
        for provider in self.providers:
            if time.monotonic() >= deadline:
                report.attempts.append(
                    SearchAttempt(provider.name, query, "skipped", message="time budget used")
                )
                continue
            if await self._attempt(provider, query, max_results, recent, report, answered):
                return report
        rewritten = rewrite_query(query)
        if (
            answered
            and rewritten
            and rewritten.lower() != query.strip().lower()
            and time.monotonic() < deadline
        ):
            report.rewritten_query = rewritten
            await self._attempt(answered[0], rewritten, max_results, recent, report, [])
        return report

    async def _attempt(
        self,
        provider: WebSearchProvider,
        query: str,
        max_results: int,
        recent: bool,
        report: SearchReport,
        answered: list[WebSearchProvider],
    ) -> bool:
        health = self._health[id(provider)]
        if recent and provider.encyclopedic:
            report.attempts.append(
                SearchAttempt(provider.name, query, "skipped", message="encyclopedia: not news")
            )
            return False
        if time.monotonic() < health.skip_until:
            report.attempts.append(
                SearchAttempt(provider.name, query, "skipped", message=health.skip_reason)
            )
            return False
        started = time.monotonic()
        try:
            results = await provider.search(query, max_results, recent)
        except WebSearchError as exc:
            elapsed = time.monotonic() - started
            report.attempts.append(
                SearchAttempt(provider.name, query, exc.kind, message=exc.message, seconds=elapsed)
            )
            self._count(health, exc.kind)
            if exc.kind in ("auth", "quota"):
                wait = exc.retry_after if exc.retry_after is not None else self._cooldown
                health.skip_until = time.monotonic() + wait
                health.skip_reason = f"{exc.kind}: {exc.message}"
            return False
        elapsed = time.monotonic() - started
        if not results:
            report.attempts.append(
                SearchAttempt(provider.name, query, "no_results", seconds=elapsed)
            )
            self._count(health, "no_results")
            answered.append(provider)
            return False
        report.attempts.append(
            SearchAttempt(provider.name, query, "ok", len(results), seconds=elapsed)
        )
        self._count(health, "ok")
        report.results = results
        report.used = provider.name
        return True

    @staticmethod
    def _count(health: _Health, outcome: str) -> None:
        health.outcomes[outcome] = health.outcomes.get(outcome, 0) + 1
        health.last_outcome = outcome

    def describe(self) -> list[dict[str, Any]]:
        """Configured providers in order with this process's health; never a key."""
        now = time.monotonic()
        rows = []
        for provider in self.providers:
            health = self._health[id(provider)]
            cooling = health.skip_until > now
            rows.append(
                {
                    "name": provider.name,
                    "encyclopedic": provider.encyclopedic,
                    "cooling_down": cooling,
                    "cooldown_seconds": round(health.skip_until - now) if cooling else 0,
                    "cooldown_kind": health.skip_reason.split(":", 1)[0] if cooling else None,
                    "last_outcome": health.last_outcome,
                    "outcomes": dict(health.outcomes),
                }
            )
        return rows


def search_providers(provider: WebSearchProvider | None) -> list[WebSearchProvider]:
    if provider is None:
        return []
    if isinstance(provider, ChainWebSearch):
        return list(provider.providers)
    return [provider]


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
    """ "auto": every configured provider in the order Tavily, Claude, Gemini; a named
    provider: only that one. Wikipedia goes last when `fallback="wikipedia"`. "none": no
    web search at all (not even Wikipedia)."""
    if preference == "none":
        return None
    providers: list[WebSearchProvider] = []
    if preference in ("auto", "tavily") and tavily_key:
        providers.append(TavilySearch(tavily_key))
    if preference in ("auto", "anthropic") and anthropic_key:
        providers.append(AnthropicWebSearch(anthropic_key, anthropic_model))
    if preference in ("auto", "gemini") and gemini_key and gemini_model:
        providers.append(GeminiWebSearch(gemini_key, gemini_model))
    if fallback == "wikipedia":
        providers.append(WikipediaSearch(contact))
    if not providers:
        return None
    return providers[0] if len(providers) == 1 else ChainWebSearch(providers)
