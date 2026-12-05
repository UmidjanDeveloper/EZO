"""The shared HTTP client of the data adapters: allowlisted HTTPS only, redirects checked,
keys never leave their host, answers cached, 401 not retried, Retry-After honoured."""

from __future__ import annotations

import json
from dataclasses import replace

import httpx

from ezo_api.apis import core
from ezo_api.apis.catalog import ADAPTERS
from tests.apis_fake import FULL_CONFIG, SAMPLE_ARGS, FakeApis, make_hub

GITHUB = ("api.github.com", "/search/repositories")


def _json(body: object, status: int = 200, **headers: str) -> httpx.Response:
    return httpx.Response(
        status,
        headers={"content-type": "application/json", **headers},
        content=json.dumps(body).encode(),
    )


async def test_redirect_off_the_allowlist_is_not_followed() -> None:
    fake = FakeApis()
    fake.fail(
        "api.github.com",
        lambda r: httpx.Response(302, headers={"location": "https://evil.example.com/x"}),
    )
    hub = make_hub(fake)

    result = await hub.call("github_search", SAMPLE_ARGS["github_search"])

    assert result.error_code == "POLICY_DISABLED" and "not an allowed host" in result.error_message
    assert fake.hosts_called() == {"api.github.com"}


async def test_redirect_to_http_is_refused() -> None:
    fake = FakeApis()
    fake.fail("cbu.uz", lambda r: httpx.Response(301, headers={"location": "http://cbu.uz/x"}))
    hub = make_hub(fake)

    result = await hub.call("cbu_rates", {})

    assert result.error_code == "POLICY_DISABLED" and "HTTPS" in result.error_message


async def test_key_header_stays_with_its_host_across_redirects() -> None:
    fake = FakeApis()
    seen: list[httpx.Request] = []

    def first(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(302, headers={"location": "https://comtradeapi.un.org/moved"})

    def moved(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return _json({"data": [{"reporterDesc": "Uzbekistan", "primaryValue": 5, "period": 2025}]})

    def route(request: httpx.Request) -> httpx.Response:
        return moved(request) if request.url.path == "/moved" else first(request)

    fake.fail("comtradeapi.un.org", route)
    hub = make_hub(fake)

    result = await hub.call("trade", SAMPLE_ARGS["trade"])

    assert result.ok
    assert seen[0].headers["ocp-apim-subscription-key"] == "test-comtrade"
    assert seen[1].headers["ocp-apim-subscription-key"] == "test-comtrade"  # same host


async def test_key_header_is_dropped_when_a_redirect_changes_host() -> None:
    fake = FakeApis()
    fake.fail(
        "api.openaq.org",
        lambda r: httpx.Response(302, headers={"location": "https://api.openalex.org/works"}),
    )
    adapters = {**ADAPTERS, "air_quality_openaq": replace(ADAPTERS["air_quality_openaq"],
                hosts=("api.openaq.org", "api.openalex.org"))}  # fmt: skip
    hub = core.ApiHub(FULL_CONFIG, adapters, transport=fake.transport())

    await hub.call("air_quality_openaq", SAMPLE_ARGS["air_quality_openaq"])

    second = next(r for r in fake.requests if r.url.host == "api.openalex.org")
    assert "x-api-key" not in second.headers


async def test_answers_are_cached_for_the_adapter_ttl() -> None:
    fake = FakeApis()
    hub = make_hub(fake)

    first = await hub.call("cbu_rates", {"codes": ["USD"]})
    second = await hub.call("cbu_rates", {"codes": ["USD"], "amount": "5"})

    assert first.ok and not first.cached
    assert second.ok and second.cached
    assert len(fake.requests) == 1


async def test_a_past_expires_header_disables_the_cache() -> None:
    fake = FakeApis()
    body = fake.routes[("cbu.uz", "/uz/arkhiv-kursov-valyut/json/")]
    fake.fail("cbu.uz", lambda r: _json(body, expires="Thu, 01 Jan 2015 00:00:00 GMT"))
    hub = make_hub(fake)

    await hub.call("cbu_rates", {})
    await hub.call("cbu_rates", {})

    assert len(fake.requests) == 2


async def test_unauthorised_is_not_retried() -> None:
    fake = FakeApis()
    fake.fail("api.github.com", lambda r: _json({"message": "Bad credentials"}, status=401))
    slept: list[float] = []
    hub = make_hub(fake, slept=slept)

    result = await hub.call("github_search", SAMPLE_ARGS["github_search"])

    assert result.error_code == "AUTH_REQUIRED" and not result.retryable
    assert len(fake.requests) == 1 and slept == []
    assert hub.status("github_search")[0] == "failed"


async def test_github_secondary_rate_limit_is_recognised() -> None:
    fake = FakeApis()
    fake.fail("api.github.com", lambda r: _json({}, status=403, **{"x-ratelimit-remaining": "0"}))
    hub = make_hub(fake)

    result = await hub.call("github_search", SAMPLE_ARGS["github_search"])

    assert result.error_code == "RATE_LIMITED"


async def test_not_found_is_no_data() -> None:
    fake = FakeApis()
    fake.fail("cbu.uz", lambda r: _json({}, status=404))
    hub = make_hub(fake)

    result = await hub.call("cbu_rates", {})

    assert result.error_code == "NO_DATA" and len(fake.requests) == 1


async def test_short_retry_after_is_waited_out_once() -> None:
    fake = FakeApis()
    answers = [_json({}, status=429, **{"retry-after": "2"})]
    body = fake.routes[GITHUB]

    def route(request: httpx.Request) -> httpx.Response:
        return answers.pop(0) if answers else _json(body)

    fake.fail("api.github.com", route)
    slept: list[float] = []
    hub = make_hub(fake, slept=slept)

    result = await hub.call("github_search", SAMPLE_ARGS["github_search"])

    assert result.ok and 2.0 in slept and len(fake.requests) == 2


async def test_server_errors_back_off_then_recover() -> None:
    fake = FakeApis()
    answers = [_json({}, status=503)]
    body = fake.routes[GITHUB]

    def route(request: httpx.Request) -> httpx.Response:
        return answers.pop(0) if answers else _json(body)

    fake.fail("api.github.com", route)
    slept: list[float] = []
    hub = make_hub(fake, slept=slept)

    result = await hub.call("github_search", SAMPLE_ARGS["github_search"])

    assert result.ok and slept == [0.5]
    assert hub.status("github_search")[0] == "enabled"


async def test_oversized_answers_are_refused() -> None:
    fake = FakeApis()
    fake.fail(
        "cbu.uz", lambda r: httpx.Response(200, content=b"[" + b" " * (core.MAX_BYTES + 10) + b"]")
    )
    hub = make_hub(fake)

    result = await hub.call("cbu_rates", {})

    assert result.error_code == "UNAVAILABLE" and "too large" in result.error_message


async def test_providers_are_paced() -> None:
    fake = FakeApis()
    slept: list[float] = []
    hub = make_hub(fake, slept=slept)

    await hub.call("news_search", {"q": "Uzbekistan water"})
    await hub.call("news_search", {"q": "Navoiy region"})

    assert any(4.0 < s <= 5.0 for s in slept)  # GDELT asks for one request per 5 s


async def test_unknown_tool_is_invalid_input() -> None:
    result = await make_hub(FakeApis()).call("nope", {})
    assert result.error_code == "INVALID_INPUT"


async def test_first_skips_disabled_adapters_and_falls_back() -> None:
    fake = FakeApis()
    fake.fail("api.openalex.org", lambda r: _json({}, status=500))
    hub = make_hub(fake, replace(FULL_CONFIG, contact="ops@example.org"))
    query = {"q": "irrigation", "limit": 2}

    result = await hub.first([("papers_openalex", query), ("papers_crossref", query)])

    assert result is not None and result.ok and result.provider == "crossref"


async def test_first_returns_none_when_nothing_is_enabled() -> None:
    hub = make_hub(FakeApis(), replace(FULL_CONFIG, commercial_mode=True, base_urls={}))
    assert await hub.first([("weather_open_meteo", SAMPLE_ARGS["weather_open_meteo"])]) is None


def test_user_agent_never_invents_a_contact() -> None:
    assert core.ApiConfig().user_agent == "EZO/1.0"
    assert core.ApiConfig(contact="https://ezo.example.uz").contact_email == ""
