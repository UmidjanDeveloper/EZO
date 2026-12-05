"""Every data adapter against a fake provider: a normal answer, a timeout, a rate limit, a
broken answer and a missing key all end in the uniform result shape, never an exception."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import httpx
import pytest

from ezo_api.apis.catalog import ADAPTERS
from ezo_api.apis.core import ApiConfig
from tests.apis_fake import FULL_CONFIG, NETWORKED, SAMPLE_ARGS, FakeApis, make_hub


def all_hosts(name: str) -> tuple[str, ...]:
    return (*ADAPTERS[name].hosts, "nominatim.example.org", "osrm.example.org")


RUNNABLE = sorted(n for n, a in ADAPTERS.items() if a.run is not None)
KEYED = sorted(n for n, a in ADAPTERS.items() if a.auth == "key")
OK_FIELDS = {"ok", "provider", "tool", "retrieved_at", "data_as_of", "source_url", "data",
             "units", "warnings", "cached"}  # fmt: skip


def test_every_runnable_adapter_has_a_sample() -> None:
    assert set(RUNNABLE) == set(SAMPLE_ARGS)


@pytest.mark.parametrize("name", RUNNABLE)
async def test_mocked_success_has_the_uniform_shape(name: str) -> None:
    fake = FakeApis()
    hub = make_hub(fake)

    result = await hub.call(name, SAMPLE_ARGS[name])

    assert result.ok, result.error_message
    shown = result.as_dict()
    assert set(shown) == OK_FIELDS
    assert shown["provider"] == ADAPTERS[name].provider and shown["tool"] == name
    assert shown["retrieved_at"].endswith("Z") and shown["source_url"].startswith("https://")
    assert shown["data"]
    assert fake.hosts_called() <= set(ADAPTERS[name].hosts) | {
        "nominatim.example.org",
        "osrm.example.org",
    }
    for request in fake.requests:
        assert request.url.scheme == "https"
        assert request.headers["user-agent"] == "EZO/1.0 (+ops@example.org)"


def _timeout(request: httpx.Request) -> httpx.Response:
    raise httpx.ReadTimeout("slow", request=request)


@pytest.mark.parametrize("name", NETWORKED)
async def test_timeout_is_unavailable_without_a_second_wait(name: str) -> None:
    fake = FakeApis()
    for host in all_hosts(name):
        fake.fail(host, _timeout)
    slept: list[float] = []
    hub = make_hub(fake, slept=slept)

    result = await hub.call(name, SAMPLE_ARGS[name])

    assert not result.ok and result.error_code == "UNAVAILABLE" and result.retryable
    assert result.as_dict()["error"]["code"] == "UNAVAILABLE"
    assert "in time" in result.error_message
    assert len(fake.requests) == 1  # a slow provider is not asked again in the same turn
    assert hub.status(name)[0] == "failed"


def _server_error(request: httpx.Request) -> httpx.Response:
    return httpx.Response(502, content=b"bad gateway")


@pytest.mark.parametrize("name", NETWORKED)
async def test_server_errors_are_retried_twice_with_backoff(name: str) -> None:
    fake = FakeApis()
    for host in all_hosts(name):
        fake.fail(host, _server_error)
    slept: list[float] = []
    hub = make_hub(fake, slept=slept)

    result = await hub.call(name, SAMPLE_ARGS[name])

    assert result.error_code == "UNAVAILABLE" and "502" in result.error_message
    assert len(fake.requests) == 3
    assert [s for s in slept if s in (0.5, 1.5)] == [0.5, 1.5]


@pytest.mark.parametrize("name", NETWORKED)
async def test_rate_limit_pauses_the_provider(name: str) -> None:
    fake = FakeApis()
    for host in all_hosts(name):
        fake.fail(host, lambda r: httpx.Response(429, headers={"retry-after": "120"}))
    hub = make_hub(fake)

    first = await hub.call(name, SAMPLE_ARGS[name])
    calls = len(fake.requests)
    again = await hub.call(name, {**SAMPLE_ARGS[name]})

    assert first.error_code == "RATE_LIMITED" and first.retryable
    assert "120 s" in first.error_message or "30 s" in first.error_message
    assert again.error_code == "RATE_LIMITED"
    assert len(fake.requests) == calls  # nothing sent while the provider asked to wait


@pytest.mark.parametrize("name", NETWORKED)
async def test_invalid_response_is_a_clean_failure(name: str) -> None:
    fake = FakeApis()
    garbage = httpx.Response(200, headers={"content-type": "application/json"}, content=b"{oops")
    for host in all_hosts(name):
        fake.fail(host, lambda r: garbage)
    hub = make_hub(fake)

    result = await hub.call(name, SAMPLE_ARGS[name])

    assert not result.ok
    assert result.error_code in ("UNAVAILABLE", "NO_DATA", "INVALID_INPUT")


@pytest.mark.parametrize("name", NETWORKED)
async def test_wrong_shape_is_a_clean_failure(name: str) -> None:
    fake = FakeApis()
    odd = httpx.Response(200, headers={"content-type": "application/json"}, content=b'"text"')
    for host in all_hosts(name):
        fake.fail(host, lambda r: odd)
    hub = make_hub(fake)

    result = await hub.call(name, SAMPLE_ARGS[name])

    assert not result.ok and result.error_code in ("UNAVAILABLE", "NO_DATA", "INVALID_INPUT")


@pytest.mark.parametrize("name", KEYED)
async def test_missing_key_is_auth_required_without_a_request(name: str) -> None:
    fake = FakeApis()
    keys = {k: v for k, v in FULL_CONFIG.keys.items() if k not in ADAPTERS[name].env}
    hub = make_hub(fake, replace(FULL_CONFIG, keys=keys))

    result = await hub.call(name, SAMPLE_ARGS[name])

    assert result.error_code == "AUTH_REQUIRED"
    assert hub.status(name)[0] == "needs_key"
    assert fake.requests == []


@pytest.mark.parametrize("name", sorted(n for n, a in ADAPTERS.items() if a.auth == "contact"))
async def test_contact_sources_wait_for_an_operator_contact(name: str) -> None:
    fake = FakeApis()
    hub = make_hub(fake, replace(FULL_CONFIG, contact="", base_urls={}))

    result = await hub.call(name, SAMPLE_ARGS[name])

    assert not result.ok and result.error_code in ("AUTH_REQUIRED", "POLICY_DISABLED")
    assert fake.requests == []


@pytest.mark.parametrize(
    "name",
    ["weather_open_meteo", "weather_archive", "air_quality_open_meteo", "geocode_open_meteo",
     "flights", "routes", "geocode"],
)  # fmt: skip
async def test_commercial_mode_keeps_non_commercial_sources_off(name: str) -> None:
    fake = FakeApis()
    hub = make_hub(fake, replace(FULL_CONFIG, commercial_mode=True, base_urls={}))

    result = await hub.call(name, SAMPLE_ARGS[name])

    assert result.error_code == "POLICY_DISABLED" and fake.requests == []


async def test_a_licensed_open_meteo_server_is_used_in_commercial_mode() -> None:
    fake = FakeApis()
    fake.routes[("meteo.example.org", "/v1/forecast")] = fake.routes[
        ("api.open-meteo.com", "/v1/forecast")
    ]
    config = replace(
        FULL_CONFIG, commercial_mode=True, base_urls={"open_meteo": "https://meteo.example.org"}
    )
    hub = make_hub(fake, config)

    result = await hub.call("weather_open_meteo", SAMPLE_ARGS["weather_open_meteo"])

    assert result.ok and fake.hosts_called() == {"meteo.example.org"}


async def test_paid_sources_need_explicit_permission() -> None:
    fake = FakeApis()
    adapters = {**ADAPTERS, "cbu_rates": replace(ADAPTERS["cbu_rates"], paid=True)}
    from ezo_api.apis.core import ApiHub

    hub = ApiHub(FULL_CONFIG, adapters, transport=fake.transport())
    result = await hub.call("cbu_rates", {})

    assert result.error_code == "POLICY_DISABLED" and fake.requests == []
    assert hub.status("cbu_rates") == ("policy_disabled", "Paid service: EZO_ALLOW_PAID=false.")


# --------------------------------------------------------------------- particular adapters


async def test_cbu_conversion_uses_exact_decimals() -> None:
    hub = make_hub(FakeApis())

    result = await hub.call("cbu_rates", {"codes": ["usd", "rub"], "amount": "100"})

    rates = {r["code"]: r for r in result.data["rates"]}
    assert rates["USD"]["in_sum"] == "1275042.00"
    assert rates["RUB"]["in_sum"] == "14050.00"
    assert result.data_as_of == "2026-12-05"
    assert "Central Bank" in result.warnings[0]


async def test_cbu_history_reads_the_requested_day() -> None:
    hub = make_hub(FakeApis())

    result = await hub.call("cbu_history", {"code": "USD", "day": "2026-11-01", "amount": "2"})

    assert result.ok and result.data["rate"]["in_sum"] == "25200.00"


async def test_met_norway_is_normalised_to_local_days() -> None:
    hub = make_hub(FakeApis())

    result = await hub.call("weather_met", SAMPLE_ARGS["weather_met"])

    assert result.data["source"] == "MET Norway"
    assert result.data["current"]["time"] == "2026-12-05T12:00"  # 07:00Z in Tashkent
    assert result.data["current"]["temperature_2m"] == -1.4
    assert result.data["current"]["wind_speed_10m"] == 7.2  # m/s → km/h
    assert result.data["daily"]["time"] == ["2026-12-05", "2026-12-06"]
    assert result.data["daily"]["temperature_2m_max"][0] == 1.6
    assert "not observations" in result.warnings[0]


async def test_arxiv_refuses_external_entities() -> None:
    from tests.apis_fake import ARXIV_XXE

    fake = FakeApis()
    fake.routes[("export.arxiv.org", "/api/query")] = ARXIV_XXE
    hub = make_hub(fake)

    result = await hub.call("papers_arxiv", SAMPLE_ARGS["papers_arxiv"])

    assert not result.ok and result.error_code == "UNAVAILABLE"


async def test_openalex_sends_the_key_as_documented() -> None:
    fake = FakeApis()
    hub = make_hub(fake)

    await hub.call("papers_openalex", SAMPLE_ARGS["papers_openalex"])

    assert fake.requests[0].url.params["api_key"] == "test-openalex"


async def test_openalex_without_key_uses_the_contact_email() -> None:
    fake = FakeApis()
    hub = make_hub(fake, replace(FULL_CONFIG, keys={}))

    result = await hub.call("papers_openalex", SAMPLE_ARGS["papers_openalex"])

    assert result.ok and fake.requests[0].url.params["mailto"] == "ops@example.org"


async def test_opensky_uses_oauth_when_configured() -> None:
    fake = FakeApis()
    hub = make_hub(fake)

    result = await hub.call("flights", SAMPLE_ARGS["flights"])

    assert result.data["airborne"] == 2 and result.data["on_ground"] == 1
    assert fake.requests[1].headers["authorization"] == "Bearer token-1"


async def test_local_time_needs_no_network() -> None:
    fake = FakeApis()
    hub = make_hub(fake)

    result = await hub.call("local_time", {"timezone": "America/New_York"})

    assert result.ok and result.data["utc_offset"] in ("UTC-5", "UTC-4")
    assert fake.requests == []
    bad = await hub.call("local_time", {"timezone": "Mars/Base"})
    assert bad.error_code == "INVALID_INPUT"


async def test_invalid_arguments_are_rejected_before_any_request() -> None:
    fake = FakeApis()
    hub = make_hub(fake)

    result = await hub.call("worldbank", {"country": "uzb; DROP", "indicator": "x"})

    assert result.error_code == "INVALID_INPUT" and fake.requests == []


def test_catalogue_schemas_are_exposed() -> None:
    schema = ADAPTERS["cbu_rates"].schema()
    assert schema["name"] == "cbu_rates" and schema["authMode"] == "none"
    assert "properties" in schema["inputSchema"]


def test_full_config_switches_every_runnable_adapter_on() -> None:
    hub = make_hub(FakeApis())
    assert [n for n in RUNNABLE if not hub.enabled(n)] == []


def test_default_config_statuses() -> None:
    hub = make_hub(FakeApis(), ApiConfig())
    statuses: dict[str, Any] = {n: hub.status(n)[0] for n in ADAPTERS}
    assert statuses["cbu_rates"] == "enabled"
    assert statuses["weather_met"] == "needs_key"
    assert statuses["weather_open_meteo"] == "policy_disabled"
    assert statuses["siat_indicator"] == "needs_verification"
    assert statuses["air_quality_openaq"] == "needs_key"
