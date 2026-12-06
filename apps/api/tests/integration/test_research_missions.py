"""Durable research → report → presentation missions (fake model, search and website).

Acceptance case 9 (a presentation from research) and 20 (mission restart): idempotent
create, stage errors named, resume from the first unfinished stage without repeating
finished ones, a dead runner's mission taken over, cancel, no report without sources.
"""

from __future__ import annotations

import uuid
from collections import Counter
from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select

from ezo_api.db.base import utcnow
from ezo_api.db.models import Artifact, ResearchMission
from ezo_api.main import create_app
from ezo_api.missions import research_report
from tests.conftest import make_settings
from tests.fakes import FakeProvider, FakeWebSearch
from tests.integration.test_research_evidence import HOKIM, _fetcher, _result

QUESTION = "Xatirchi tumani hokimi kim?"
REPORT = (
    "# Xatirchi tumani hokimi\n\n## Qisqacha\n\nXatirchi tumani hokimi Aliyev Valijon "
    "Karimovich [1]. U 2025-yil 3-martda tayinlangan [1].\n\n## Manba haqida\n\n"
    "Ma'lumot tuman hokimligining rasmiy saytidan olindi [1]. Noto'g'ri raqam [7]."
)


@dataclass
class Env:
    app: FastAPI
    client: AsyncClient
    provider: FakeProvider
    search: FakeWebSearch


@pytest.fixture
async def env(database_url: str) -> AsyncIterator[Env]:
    provider = FakeProvider(name="anthropic", replies=['{"queries": ["Xatirchi hokimi"]}', REPORT])
    search = FakeWebSearch(
        results=[_result("Hokimlik", "https://xatirchi.navoiy.gov.uz/hokim", "2025-03-04")]
    )
    app = create_app(
        make_settings(database_url, EZO_WEATHER_PLACE="Xatirchi"),
        providers={"anthropic": provider},
        web_search=search,
        fetcher=_fetcher({"xatirchi.navoiy.gov.uz": HOKIM}, Counter()),
    )
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as client:
        yield Env(app, client, provider, search)
    await app.state.services.db.dispose()


async def _start(env: Env, key: str = "k1", run: str = "inline") -> dict[str, Any]:
    response = await env.client.post(
        f"/api/missions?run={run}", json={"question": QUESTION}, headers={"Idempotency-Key": key}
    )
    assert response.status_code == 201, response.text
    return response.json()  # type: ignore[no-any-return]


async def _artifacts(env: Env) -> int:
    async with env.app.state.services.db.sessionmaker() as session:
        return int(await session.scalar(select(func.count()).select_from(Artifact)) or 0)


async def test_research_becomes_a_sourced_report_and_a_deck(env: Env) -> None:
    mission = await _start(env)
    assert mission["status"] == "completed" and mission["stage"] == "done", mission
    assert mission["sources"][0]["url"] == "https://xatirchi.navoiy.gov.uz/hokim"
    report = (await env.client.get(f"/api/artifacts/{mission['report_artifact_id']}")).json()
    deck = (await env.client.get(f"/api/artifacts/{mission['presentation_artifact_id']}")).json()
    assert report["type"] == "report" and deck["type"] == "presentation"
    assert report["source_references"][0]["url"] == "https://xatirchi.navoiy.gov.uz/hokim"
    async with env.app.state.services.db.sessionmaker() as session:
        row = await session.get(ResearchMission, uuid.UUID(mission["id"]))
        assert row is not None
        state = row.state
    assert "[7]" not in state["report_markdown"] and state["removed_citations"] == [7]

    # The same Idempotency-Key returns the same mission; nothing runs twice.
    queries = len(env.search.queries)
    again = await _start(env)
    assert again["id"] == mission["id"] and again["created"] is False
    assert len(env.search.queries) == queries and await _artifacts(env) == 2


async def test_a_failed_stage_is_named_and_resume_keeps_finished_stages(
    env: Env, monkeypatch: pytest.MonkeyPatch
) -> None:
    real = research_report.RUNNERS["presentation"]

    async def broken(ctx: research_report.StageContext) -> dict[str, Any]:
        raise research_report.StageError("slide renderer unavailable")

    monkeypatch.setitem(research_report.RUNNERS, "presentation", broken)
    failed = await _start(env)
    assert failed["status"] == "failed" and failed["stage"] == "presentation"
    assert failed["error"] == "presentation: slide renderer unavailable"
    assert failed["stage_errors"][0]["stage"] == "presentation"
    assert failed["report_artifact_id"] and failed["presentation_artifact_id"] is None

    monkeypatch.setitem(research_report.RUNNERS, "presentation", real)
    queries, artifacts = len(env.search.queries), await _artifacts(env)
    resumed = (await env.client.post(f"/api/missions/{failed['id']}/resume?run=inline")).json()
    assert resumed["status"] == "completed" and resumed["presentation_artifact_id"]
    assert resumed["report_artifact_id"] == failed["report_artifact_id"]
    assert len(env.search.queries) == queries  # research was not repeated
    assert await _artifacts(env) == artifacts + 1  # only the deck is new
    assert resumed["attempts"] == 2


async def test_a_dead_runners_mission_is_taken_over_without_duplicate_files(env: Env) -> None:
    mission = await _start(env)
    # Simulate a crash: the report file was made, but the runner died before saving the
    # stage, with the lease still set from the dead runner.
    async with env.app.state.services.db.sessionmaker() as session:
        row = await session.get(ResearchMission, uuid.UUID(mission["id"]))
        assert row is not None
        row.status, row.stage, row.finished_at = "running", "report", None
        row.lease_until = utcnow() - timedelta(seconds=5)
        row.state = {k: v for k, v in row.state.items() if not k.endswith("artifact_id")}
        await session.commit()
    stalled = (await env.client.get(f"/api/missions/{mission['id']}")).json()
    assert stalled["stalled"] is True and stalled["status"] == "running"

    artifacts = await _artifacts(env)
    resumed = (await env.client.post(f"/api/missions/{mission['id']}/resume?run=inline")).json()
    assert resumed["status"] == "completed"
    assert resumed["report_artifact_id"] == mission["report_artifact_id"]  # found, not remade
    assert resumed["presentation_artifact_id"] == mission["presentation_artifact_id"]
    assert await _artifacts(env) == artifacts


async def test_a_live_runner_is_not_doubled(env: Env) -> None:
    mission = await _start(env)
    async with env.app.state.services.db.sessionmaker() as session:
        row = await session.get(ResearchMission, uuid.UUID(mission["id"]))
        assert row is not None
        row.status, row.stage = "running", "presentation"
        row.lease_until = utcnow() + timedelta(seconds=120)
        await session.commit()
    response = await env.client.post(f"/api/missions/{mission['id']}/resume?run=inline")
    assert response.status_code == 409


async def test_cancel_and_other_users(env: Env) -> None:
    queued = await _start(env, key="later", run="background")
    # (the background run may already have finished in the test client; cancel is safe
    # either way and a cancelled or completed mission is never resumed)
    cancelled = (await env.client.post(f"/api/missions/{queued['id']}/cancel")).json()
    assert cancelled["status"] in ("cancelled", "completed")
    if cancelled["status"] == "cancelled":
        assert (await env.client.post(f"/api/missions/{queued['id']}/resume")).status_code == 409
    assert (await env.client.get(f"/api/missions/{uuid.uuid4()}")).status_code == 404


async def test_no_sources_no_report(database_url: str) -> None:
    provider = FakeProvider(name="anthropic", replies=['{"queries": ["x"]}', REPORT])
    app = create_app(
        make_settings(database_url),
        providers={"anthropic": provider},
        web_search=FakeWebSearch(results=[]),
    )
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as client:
        response = await client.post("/api/missions?run=inline", json={"question": QUESTION})
        mission = response.json()
    await app.state.services.db.dispose()
    assert mission["status"] == "failed" and mission["stage"] == "research"
    assert "No sources were found" in mission["error"]
    assert mission["report_artifact_id"] is None
