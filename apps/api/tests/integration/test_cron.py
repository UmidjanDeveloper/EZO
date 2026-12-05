"""Serverless cron entry point: its own secret, no open surface, runs the due work."""

from __future__ import annotations

from collections.abc import AsyncIterator

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from ezo_api.main import create_app
from tests.conftest import make_settings
from tests.fakes import FakeProvider

SECRET = "x" * 40


@pytest.fixture
async def cron_app(database_url: str) -> AsyncIterator[FastAPI]:
    settings = make_settings(
        database_url,
        EZO_AUTH_MODE="token",
        EZO_API_TOKEN="o" * 40,
        EZO_CRON_SECRET=SECRET,
        EZO_DEPLOYMENT_PROFILE="serverless",
    )
    app = create_app(settings, providers={"anthropic": FakeProvider("anthropic")})
    yield app
    await app.state.services.db.dispose()


async def test_cron_needs_its_secret_and_runs_the_scheduler(cron_app: FastAPI) -> None:
    async with AsyncClient(transport=ASGITransport(app=cron_app), base_url="http://t") as api:
        assert (await api.get("/api/cron/tick")).status_code == 401
        wrong = await api.get("/api/cron/tick", headers={"Authorization": "Bearer " + "y" * 40})
        assert wrong.status_code == 401
        # The owner token is not the cron secret.
        owner = await api.get("/api/cron/tick", headers={"Authorization": "Bearer " + "o" * 40})
        assert owner.status_code == 401
        ok = await api.get("/api/cron/tick", headers={"Authorization": f"Bearer {SECRET}"})
        assert ok.status_code == 200, ok.text
        assert ok.json()["jobs"] == 0
        assert "telegram" not in ok.json()  # no bot token configured


async def test_without_a_secret_the_route_does_not_exist(client: AsyncClient) -> None:
    response = await client.get("/api/cron/tick", headers={"Authorization": "Bearer anything"})
    assert response.status_code == 404
