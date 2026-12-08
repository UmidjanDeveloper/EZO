"""Adapter contract, the shared HTTP client and the hub that runs adapters.

Every adapter returns the same shape (see `ApiResult.as_dict`):
{"ok", "provider", "retrieved_at", "data_as_of", "source_url", "data", "units", "warnings",
 "cached"} or, on failure, {"ok": false, "error": {"code", "message"}, "retryable"}.

The HTTP client only talks HTTPS to the adapter's own allowlisted hosts, never follows a
redirect off that list, caps response size, keeps a per-provider pace, honours 429
Retry-After, retries a temporary 5xx a little and never retries 401/403.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from typing import Any, Literal
from urllib.parse import urlencode, urljoin, urlsplit

import httpx
from pydantic import BaseModel, ValidationError

logger = logging.getLogger(__name__)

Status = Literal["enabled", "needs_key", "policy_disabled", "needs_verification", "failed"]
ErrorCode = Literal[
    "AUTH_REQUIRED", "RATE_LIMITED", "UNAVAILABLE", "NO_DATA", "POLICY_DISABLED", "INVALID_INPUT"
]
AuthMode = Literal["none", "optional_key", "key", "contact", "oauth_optional", "local"]

TIMEOUT = httpx.Timeout(15.0, connect=8.0)
MAX_BYTES = 2_000_000
MAX_REDIRECTS = 3
RETRY_DELAYS = (0.5, 1.5)
MAX_RETRY_AFTER = 30.0
SHORT_RETRY_AFTER = 5.0
"""A 429 asking for at most this many seconds is waited out once; a longer one pauses the
provider (no request is sent until Retry-After has passed)."""
DEFAULT_COOLDOWN = 60.0


class ApiError(Exception):
    def __init__(
        self,
        code: ErrorCode,
        message: str,
        *,
        retryable: bool = False,
        status: int | None = None,
        retry_after: float | None = None,
    ) -> None:
        self.code: ErrorCode = code
        self.message = message
        self.retryable = retryable
        self.status = status
        self.retry_after = retry_after
        super().__init__(message)


@dataclass(slots=True)
class ApiConfig:
    """What the adapters may use. Keys come from the server environment only."""

    contact: str = ""
    """EZO_API_CONTACT: an email or URL providers can reach the operator at (User-Agent)."""
    commercial_mode: bool = True
    allow_paid: bool = False
    keys: dict[str, str] = field(default_factory=dict)
    """Env name → value (OPENAQ_API_KEY, EZO_GITHUB_TOKEN, ...); empty values are dropped."""
    base_urls: dict[str, str] = field(default_factory=dict)
    """nominatim / osrm / open_meteo → self-hosted or licensed base URL."""
    timezone: str = "Asia/Tashkent"

    def key(self, name: str) -> str:
        return self.keys.get(name, "").strip()

    @property
    def user_agent(self) -> str:
        return f"EZO/1.0 (+{self.contact})" if self.contact else "EZO/1.0"

    @property
    def contact_email(self) -> str:
        return self.contact if "@" in self.contact and " " not in self.contact else ""


@dataclass(slots=True)
class ApiResult:
    ok: bool
    provider: str
    tool: str
    retrieved_at: str
    source_url: str = ""
    data: Any = None
    units: dict[str, str] = field(default_factory=dict)
    data_as_of: str | None = None
    warnings: list[str] = field(default_factory=list)
    cached: bool = False
    error_code: ErrorCode | None = None
    error_message: str = ""
    retryable: bool = False

    def as_dict(self) -> dict[str, Any]:
        if not self.ok:
            return {
                "ok": False,
                "provider": self.provider,
                "tool": self.tool,
                "retrieved_at": self.retrieved_at,
                "error": {"code": self.error_code, "message": self.error_message},
                "retryable": self.retryable,
            }
        return {
            "ok": True,
            "provider": self.provider,
            "tool": self.tool,
            "retrieved_at": self.retrieved_at,
            "data_as_of": self.data_as_of,
            "source_url": self.source_url,
            "data": self.data,
            "units": self.units,
            "warnings": self.warnings,
            "cached": self.cached,
        }


@dataclass(slots=True)
class Payload:
    """What an adapter's `run` returns on success."""

    data: Any
    source_url: str
    units: dict[str, str] = field(default_factory=dict)
    data_as_of: str | None = None
    warnings: list[str] = field(default_factory=list)


@dataclass(slots=True)
class Response:
    status: int
    headers: httpx.Headers
    body: bytes
    url: str
    cached: bool = False

    def json(self) -> Any:
        try:
            return json.loads(self.body)
        except ValueError as exc:
            raise ApiError("UNAVAILABLE", "The provider sent an unreadable answer.") from exc

    def json_object(self) -> dict[str, Any]:
        body = self.json()
        if not isinstance(body, dict):
            raise ApiError("UNAVAILABLE", "The provider sent an unexpected answer.")
        return body

    def json_list(self) -> list[Any]:
        body = self.json()
        if not isinstance(body, list):
            raise ApiError("UNAVAILABLE", "The provider sent an unexpected answer.")
        return body


Run = Callable[["Http", Any, ApiConfig], Awaitable[Payload]]
StatusRule = Callable[[ApiConfig], tuple[Status, str]]


@dataclass(frozen=True, slots=True)
class Adapter:
    name: str
    provider: str
    description: str
    args_model: type[BaseModel]
    hosts: tuple[str, ...]
    run: Run | None
    auth: AuthMode = "none"
    env: tuple[str, ...] = ()
    """Environment names the adapter reads (shown in the report; values never are)."""
    ttl_seconds: int = 900
    min_interval: float = 0.0
    """Seconds between two requests to this provider (arXiv 3 s, Nominatim 1 s, GDELT 5 s)."""
    docs: str = ""
    license: str = ""
    status_rule: StatusRule | None = None
    paid: bool = False

    def status(self, config: ApiConfig) -> tuple[Status, str]:
        if self.paid and not config.allow_paid:
            return "policy_disabled", "Paid service: EZO_ALLOW_PAID=false."
        if self.status_rule is not None:
            return self.status_rule(config)
        if self.auth == "key" and not all(config.key(name) for name in self.env):
            return "needs_key", f"Set {', '.join(self.env)} in the server environment."
        if self.auth == "contact" and not config.contact:
            return "needs_key", "Set EZO_API_CONTACT (an email or URL) for the User-Agent."
        return "enabled", ""

    def schema(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "inputSchema": self.args_model.model_json_schema(),
            "provider": self.provider,
            "authMode": self.auth,
            "ttlSeconds": self.ttl_seconds,
        }


class _Pace:
    def __init__(self) -> None:
        self._last: dict[str, float] = {}
        self._locks: dict[str, asyncio.Lock] = {}

    async def wait(
        self, provider: str, interval: float, sleep: Callable[[float], Awaitable[None]]
    ) -> None:
        if interval <= 0:
            return
        lock = self._locks.setdefault(provider, asyncio.Lock())
        async with lock:
            gap = interval - (time.monotonic() - self._last.get(provider, 0.0))
            if gap > 0:
                await sleep(gap)
            self._last[provider] = time.monotonic()


class _Cache:
    def __init__(self, max_entries: int = 512) -> None:
        self._items: dict[str, tuple[float, Response]] = {}
        self._max = max_entries

    def get(self, key: str) -> Response | None:
        found = self._items.get(key)
        if found is None:
            return None
        expires, response = found
        if expires < time.time():
            self._items.pop(key, None)
            return None
        return Response(response.status, response.headers, response.body, response.url, cached=True)

    def put(self, key: str, response: Response, ttl: float) -> None:
        if ttl <= 0:
            return
        if len(self._items) >= self._max:
            self._items.pop(next(iter(self._items)))
        self._items[key] = (time.time() + ttl, response)


def _expires_in(headers: httpx.Headers) -> float | None:
    value = headers.get("expires")
    if not value:
        return None
    try:
        return parsedate_to_datetime(value).timestamp() - time.time()
    except (TypeError, ValueError):
        return None


def _retry_after(value: str | None) -> float | None:
    if not value:
        return None
    try:
        return max(0.0, float(value))
    except ValueError:
        try:
            return max(0.0, parsedate_to_datetime(value).timestamp() - time.time())
        except (TypeError, ValueError):
            return None


class Http:
    """The client one adapter call uses: its provider, hosts, pace and cache TTL."""

    def __init__(self, hub: ApiHub, adapter: Adapter, hosts: tuple[str, ...]) -> None:
        self._hub = hub
        self._adapter = adapter
        self._hosts = hosts
        self.cached = False

    def _check(self, url: str) -> None:
        parts = urlsplit(url)
        if parts.scheme != "https" or not parts.hostname or parts.username or parts.password:
            raise ApiError("POLICY_DISABLED", "Only HTTPS requests to the provider are allowed.")
        if parts.hostname not in self._hosts:
            raise ApiError("POLICY_DISABLED", f"{parts.hostname} is not an allowed host.")

    async def get(
        self, url: str, params: dict[str, Any] | None = None, headers: dict[str, str] | None = None
    ) -> Response:
        if params:
            url = f"{url}{'&' if '?' in url else '?'}{urlencode(params, doseq=True)}"
        return await self._request("GET", url, headers=headers)

    async def post_form(
        self, url: str, form: dict[str, str], headers: dict[str, str] | None = None
    ) -> Response:
        return await self._request("POST", url, headers=headers, form=form)

    async def _request(
        self,
        method: str,
        url: str,
        *,
        headers: dict[str, str] | None = None,
        form: dict[str, str] | None = None,
    ) -> Response:
        self._check(url)
        key = f"{method} {url} {json.dumps(form, sort_keys=True) if form else ''}"
        hit = self._hub.cache.get(key)
        if hit is not None:
            self.cached = True
            return hit
        provider = self._adapter.provider
        paused = self._hub.cooldown.get(provider, 0.0) - time.monotonic()
        if paused > 0:
            raise ApiError(
                "RATE_LIMITED",
                f"The provider asked Optimus to wait; try again in {paused:.0f} s.",
                retryable=True,
                retry_after=paused,
            )
        attempt = 0
        waited_rate_limit = False
        while True:
            try:
                response = await self._once(method, url, headers, form)
            except ApiError as exc:
                timed_out = isinstance(exc.__cause__, httpx.TimeoutException)
                if (
                    exc.retryable
                    and exc.code == "UNAVAILABLE"
                    and not timed_out  # a slow provider is not asked again (latency)
                    and attempt < len(RETRY_DELAYS)
                ):
                    await self._hub.sleep(RETRY_DELAYS[attempt])
                    attempt += 1
                    continue
                if exc.code == "RATE_LIMITED":
                    wait = exc.retry_after
                    if wait is not None and wait <= SHORT_RETRY_AFTER and not waited_rate_limit:
                        await self._hub.sleep(wait)  # Retry-After honoured once
                        waited_rate_limit = True
                        continue
                    pause = min(wait if wait is not None else DEFAULT_COOLDOWN, 3600.0)
                    self._hub.cooldown[provider] = time.monotonic() + pause
                raise
            ttl = float(self._adapter.ttl_seconds)
            expires = _expires_in(response.headers)
            if expires is not None:
                ttl = max(0.0, min(ttl * 4, expires))  # the provider's Expires wins
            self._hub.cache.put(key, response, ttl)
            return response

    async def _once(
        self, method: str, url: str, headers: dict[str, str] | None, form: dict[str, str] | None
    ) -> Response:
        current = url
        for _ in range(MAX_REDIRECTS + 1):
            self._check(current)
            await self._hub.pace.wait(
                self._adapter.provider, self._adapter.min_interval, self._hub.sleep
            )
            sent = {"User-Agent": self._hub.config.user_agent, "Accept": "application/json, */*"}
            # Extra headers (a key) only ever go to the first host.
            if headers and urlsplit(current).hostname == urlsplit(url).hostname:
                sent.update(headers)
            try:
                async with (
                    httpx.AsyncClient(
                        transport=self._hub.transport, timeout=TIMEOUT, follow_redirects=False
                    ) as client,
                    client.stream(method, current, headers=sent, data=form) as raw,
                ):
                    if raw.is_redirect:
                        location = raw.headers.get("location")
                        if not location:
                            raise ApiError("UNAVAILABLE", "The provider sent a broken redirect.")
                        current = urljoin(current, location)
                        continue
                    body = bytearray()
                    async for chunk in raw.aiter_bytes():
                        body.extend(chunk)
                        if len(body) > MAX_BYTES:
                            raise ApiError("UNAVAILABLE", "The provider's answer is too large.")
                    response = Response(raw.status_code, raw.headers, bytes(body), current)
            except httpx.TimeoutException as exc:
                raise ApiError(
                    "UNAVAILABLE", "The provider did not answer in time.", retryable=True
                ) from exc
            except httpx.HTTPError as exc:
                raise ApiError(
                    "UNAVAILABLE",
                    f"The provider could not be reached ({type(exc).__name__}).",
                    retryable=True,
                ) from exc
            return self._judge(response)
        raise ApiError("UNAVAILABLE", "Too many redirects.")

    def _judge(self, response: Response) -> Response:
        status = response.status
        if status == 429 or (
            status == 403 and response.headers.get("x-ratelimit-remaining") == "0"
        ):
            wait = _retry_after(response.headers.get("retry-after"))
            hint = f" Try again in {min(wait, MAX_RETRY_AFTER):.0f} s." if wait else ""
            raise ApiError(
                "RATE_LIMITED",
                f"The provider's rate limit was reached.{hint}",
                retryable=True,
                status=status,
                retry_after=wait,
            )
        if status in (401, 403):
            raise ApiError(
                "AUTH_REQUIRED",
                "The provider refused the request (key missing or not accepted).",
                status=status,
            )
        if status == 404:
            raise ApiError("NO_DATA", "The provider has no data for this request.", status=status)
        if 400 <= status < 500:
            raise ApiError(
                "INVALID_INPUT", f"The provider rejected the request ({status}).", status=status
            )
        if status >= 500:
            raise ApiError(
                "UNAVAILABLE",
                f"The provider is having trouble ({status}).",
                retryable=True,
                status=status,
            )
        return response


def _now() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


class ApiHub:
    """Runs adapters by name. One per process: the cache and the pace are shared."""

    def __init__(
        self,
        config: ApiConfig,
        adapters: dict[str, Adapter],
        transport: httpx.AsyncBaseTransport | None = None,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self.config = config
        self.adapters = adapters
        self.transport = transport
        self.sleep = sleep
        self.cache = _Cache()
        self.pace = _Pace()
        self.last_failure: dict[str, str] = {}
        self.cooldown: dict[str, float] = {}
        """Provider → monotonic time before which no request is sent (after a 429)."""

    def status(self, name: str) -> tuple[Status, str]:
        adapter = self.adapters[name]
        status, why = adapter.status(self.config)
        if status == "enabled" and name in self.last_failure:
            return "failed", self.last_failure[name]
        return status, why

    def enabled(self, name: str) -> bool:
        adapter = self.adapters.get(name)
        return adapter is not None and adapter.status(self.config)[0] == "enabled"

    async def call(self, name: str, arguments: dict[str, Any]) -> ApiResult:
        started = _now()
        adapter = self.adapters.get(name)
        if adapter is None:
            return ApiResult(
                False,
                "",
                name,
                started,
                error_code="INVALID_INPUT",
                error_message=f"Unknown tool {name}.",
            )
        status, why = adapter.status(self.config)
        if status != "enabled" or adapter.run is None:
            code: ErrorCode = "AUTH_REQUIRED" if status == "needs_key" else "POLICY_DISABLED"
            return ApiResult(
                False,
                adapter.provider,
                name,
                started,
                error_code=code,
                error_message=why or "This source is not enabled.",
            )
        try:
            args = adapter.args_model.model_validate(arguments)
        except ValidationError as exc:
            first = exc.errors()[0]
            where = ".".join(str(p) for p in first.get("loc", ()))
            return ApiResult(
                False,
                adapter.provider,
                name,
                started,
                error_code="INVALID_INPUT",
                error_message=f"Invalid {where}: {first.get('msg')}",
            )
        http = Http(self, adapter, self._hosts(adapter))
        try:
            payload = await adapter.run(http, args, self.config)
        except ApiError as exc:
            if exc.code in ("UNAVAILABLE", "AUTH_REQUIRED"):
                self.last_failure[name] = exc.message
            return ApiResult(
                False,
                adapter.provider,
                name,
                started,
                error_code=exc.code,
                error_message=exc.message,
                retryable=exc.retryable,
            )
        except (KeyError, TypeError, ValueError, IndexError) as exc:
            logger.warning("Adapter %s could not read the answer (%s)", name, type(exc).__name__)
            self.last_failure[name] = "unexpected answer shape"
            return ApiResult(
                False,
                adapter.provider,
                name,
                started,
                error_code="UNAVAILABLE",
                error_message="The provider's answer had an unexpected shape.",
            )
        self.last_failure.pop(name, None)
        return ApiResult(
            True,
            adapter.provider,
            name,
            started,
            source_url=payload.source_url,
            data=payload.data,
            units=payload.units,
            data_as_of=payload.data_as_of,
            warnings=payload.warnings,
            cached=http.cached,
        )

    def _hosts(self, adapter: Adapter) -> tuple[str, ...]:
        extra = []
        for key in ("nominatim", "osrm", "open_meteo"):
            base = self.config.base_urls.get(key, "")
            if base and urlsplit(base).hostname:
                extra.append(str(urlsplit(base).hostname))
        return adapter.hosts + tuple(extra)

    async def first(self, calls: list[tuple[str, dict[str, Any]]]) -> ApiResult | None:
        """A fallback chain: the first enabled adapter that answers (or the last failure);
        None when no adapter of the chain is enabled."""
        last: ApiResult | None = None
        for name, arguments in calls:
            if not self.enabled(name):
                continue
            result = await self.call(name, arguments)
            if result.ok:
                return result
            last = result
        return last
