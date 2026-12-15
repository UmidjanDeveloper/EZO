"""Hamroh doctor: diagnosis from traces, self-test gate, supervised runtime changes."""

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import timedelta

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from ezo_api.db.base import utcnow
from ezo_api.db.models import AgentRun, AuditLog, RuntimeChange, ToolCall, User
from ezo_api.improve import changes, diagnose, gate, tuning
from ezo_api.main import create_app
from ezo_api.providers.errors import ProviderErrorKind
from tests.conftest import make_settings
from tests.fakes import FakeProvider
from tests.integration.helpers import stream_chat
from tests.integration.test_accounts import OWNER_TOKEN

ADMIN_PASS = "-".join(("Doktor", "Xatirchi", "2026"))


def test_signature_groups_repeats_and_hides_keys() -> None:
    one = diagnose.signature("Timeout after 30 s for id 6f1c2b3a-1111-2222-3333-444455556666")
    two = diagnose.signature("Timeout after 45 s for id 0a1b2c3d-aaaa-bbbb-cccc-ddddeeeeffff")
    assert one == two == "Timeout after # s for id <id>"
    assert "sk-" not in diagnose.signature("bad key sk-abcdefghijklmnopqrstuv rejected")


def test_self_test_gate_passes_on_this_build() -> None:
    result = gate.run()
    by_key = {s["key"]: s for s in result["suites"]}
    assert result["passed"], [s for s in result["suites"] if not s["passed"]]
    assert by_key["agent_selection"]["accuracy"] >= 0.98
    assert by_key["dialect"]["accuracy"] >= 0.95
    assert by_key["recurring_jobs"]["total"] >= 8 and by_key["recall"]["total"] >= 10
    assert by_key["web_routing"]["skipped"] or by_key["web_routing"]["total"] > 100


def _run(agent: str, status: str, latency: int, attempts: list[dict[str, object]]) -> AgentRun:
    return AgentRun(
        user_id=None,  # replaced in the test
        status=status,
        agent=agent,
        latency_ms=latency,
        attempts=attempts,
        error=None if status == "completed" else "RuntimeError: kutilmagan holat 42",
    )


AUTH_FAIL = {
    "provider": "anthropic",
    "model": "m",
    "status": "failed",
    "latency_ms": 90,
    "error_kind": "auth",
    "error": "invalid x-api-key",
}
OK = {"provider": "openai", "model": "m", "status": "ok", "latency_ms": 900}


@pytest.fixture
async def two_providers(database_url: str) -> AsyncIterator[FastAPI]:
    app = create_app(
        make_settings(database_url),
        providers={
            "anthropic": FakeProvider("anthropic", fail_with=ProviderErrorKind.AUTH),
            "openai": FakeProvider("openai", reply="OpenAI javob berdi."),
        },
    )
    yield app
    await app.state.services.db.dispose()


async def _admin(api: AsyncClient, app: FastAPI) -> User:
    await api.get("/api/personal/profile")
    async with app.state.services.db.sessionmaker() as session:
        user = await session.scalar(select(User))
        assert user is not None
        user.role = "super_admin"
        await session.commit()
        return user


async def _seed(app: FastAPI, user: User) -> None:
    async with app.state.services.db.sessionmaker() as session:
        rows = [
            *[_run("general", "completed", 1200 + i * 10, [AUTH_FAIL, OK]) for i in range(6)],
            *[_run("research", "completed", 31000 + i * 100, [OK]) for i in range(5)],
            *[_run("document", "failed", 2000, []) for _ in range(3)],
            *[_run("document", "completed", 1800, [OK]) for _ in range(3)],
        ]
        for row in rows:
            row.user_id = user.id
        session.add_all(rows)
        session.add(
            ToolCall(
                user_id=user.id,
                tool_name="lex_search",
                status="error",
                error="HTTP 503 from lex.uz",
                duration_ms=40,
            )
        )
        await session.commit()


async def test_doctor_finds_causes_rates_agents_and_suggests_a_fix(two_providers: FastAPI) -> None:
    async with AsyncClient(transport=ASGITransport(app=two_providers), base_url="http://t") as api:
        assert (await api.get("/api/admin/doctor")).status_code == 403  # admins only
        user = await _admin(api, two_providers)
        await _seed(two_providers, user)

        report = (await api.get("/api/admin/doctor")).json()
        assert report["turns"]["turns"] == 17 and report["turns"]["failed"] == 3
        top = report["errors"][0]
        assert top["source"] == "provider:anthropic" and top["kind"] == "auth"
        assert top["count"] == 6 and top["recovered"] == 6 and top["remedy"] == "pause_provider"
        assert "rad etdi" in top["cause"]
        kinds = {(e["kind"], e["source"]) for e in report["errors"]}
        assert ("pipeline", "agent:document") in kinds and ("tool", "tool:lex_search") in kinds

        agents = {a["agent"]: a for a in report["agents"]}
        assert agents["research"]["status"] == "slow" and agents["research"]["p95_ms"] > 30000
        assert agents["document"]["status"] == "failing"
        assert agents["general"]["status"] == "ok" and agents["general"]["fallback_rate"] == 1.0
        assert report["agents"][0]["status"] != "ok"  # problems first

        assert report["knowledge"]["documents"] == 0
        [suggested] = report["suggestions"]
        assert suggested["kind"] == "pause_provider" and suggested["target"] == "anthropic"


async def test_an_approved_change_needs_a_passing_self_test_and_can_be_undone(
    two_providers: FastAPI,
) -> None:
    router = two_providers.state.services.router
    async with AsyncClient(transport=ASGITransport(app=two_providers), base_url="http://t") as api:
        await _admin(api, two_providers)
        assert next(c.provider.name for c in router.candidates("chat")) == "anthropic"

        bad = await api.post(
            "/api/admin/doctor/changes",
            json={"kind": "pause_provider", "target": "nope", "reason": "test"},
        )
        assert bad.status_code == 422 and bad.json()["error"]["code"] == "unknown_provider"

        made = await api.post(
            "/api/admin/doctor/changes",
            json={
                "kind": "pause_provider",
                "target": "anthropic",
                "reason": "Kalit rad etildi",
                "from_diagnosis": True,
            },
        )
        assert made.status_code == 201 and made.json()["status"] == "proposed"
        again = await api.post(
            "/api/admin/doctor/changes",
            json={"kind": "pause_provider", "target": "anthropic", "reason": "yana"},
        )
        assert again.status_code == 409
        change_id = made.json()["id"]

        applied = await api.post(f"/api/admin/doctor/changes/{change_id}/apply")
        assert applied.status_code == 200, applied.text
        body = applied.json()
        assert body["status"] == "applied" and body["gate"]["passed"] is True
        assert "failure_rate" in body["baseline"]
        assert [c.provider.name for c in router.candidates("chat")] == ["openai"]

        # A turn now goes straight to the working provider: no failed attempt first.
        events = await stream_chat(api, message="Salom, qalaysan?")
        assert "OpenAI javob berdi." in events[-1][1]["message"]["content"]

        # Pausing the last provider would leave nothing to answer.
        last = await api.post(
            "/api/admin/doctor/changes",
            json={"kind": "pause_provider", "target": "openai", "reason": "test"},
        )
        refused = await api.post(f"/api/admin/doctor/changes/{last.json()['id']}/apply")
        assert refused.status_code == 409 and refused.json()["error"]["code"] == "last_provider"
        rejected = await api.post(f"/api/admin/doctor/changes/{last.json()['id']}/reject")
        assert rejected.json()["status"] == "rejected"

        back = await api.post(f"/api/admin/doctor/changes/{change_id}/rollback")
        assert back.status_code == 200 and back.json()["status"] == "rolled_back"
        assert next(c.provider.name for c in router.candidates("chat")) == "anthropic"

    async with two_providers.state.services.db.sessionmaker() as session:
        actions = set((await session.scalars(select(AuditLog.action))).all())
    assert {
        "improve.change_proposed",
        "improve.change_applied",
        "improve.change_rejected",
        "improve.change_rolled_back",
    } <= actions


async def test_a_change_that_makes_things_worse_rolls_back_by_itself(
    two_providers: FastAPI,
) -> None:
    services = two_providers.state.services
    async with AsyncClient(transport=ASGITransport(app=two_providers), base_url="http://t") as api:
        user = await _admin(api, two_providers)
    async with services.db.sessionmaker() as session:
        change = await changes.propose(
            session,
            services.router,
            kind="prefer_provider",
            target="openai",
            reason="test",
            evidence=None,
            origin="admin",
            user_id=user.id,
        )
        await changes.apply(session, services.router, change, user.id)
        assert services.router.tuned_preferred == "openai"
        change.baseline = {"turns": 40, "failed": 1, "failure_rate": 0.025}
        change.applied_at = utcnow() - timedelta(hours=1)
        for _ in range(8):
            session.add(_run("general", "completed", 900, [OK]))
        for _ in range(4):
            session.add(_run("general", "failed", 900, []))
        for row in session.new:
            if isinstance(row, AgentRun):
                row.user_id = user.id
        await session.commit()

        [verdict] = await changes.watch(session, services.router)
        await session.commit()
        assert verdict["verdict"] == "worse"
        assert (await session.get(RuntimeChange, change.id)).status == "rolled_back"  # type: ignore[union-attr]
        assert services.router.tuned_preferred is None
        assert await session.scalar(
            select(AuditLog).where(AuditLog.action == "improve.auto_rollback")
        )


async def test_another_instance_picks_up_applied_changes(two_providers: FastAPI) -> None:
    services = two_providers.state.services
    router = services.router
    async with services.db.sessionmaker() as session:
        session.add(
            RuntimeChange(
                kind="pause_provider",
                target="anthropic",
                reason="x",
                status="applied",
                applied_at=utcnow(),
            )
        )
        await session.commit()
        clock = iter([100.0, 110.0, 140.0]).__next__
        router.tuning_checked_at = None
        await tuning.sync(router, session, clock=clock)
        assert router.paused == frozenset({"anthropic"})
        router.paused = frozenset()
        await tuning.sync(router, session, clock=clock)  # 10 s later: cached
        assert router.paused == frozenset()
        await tuning.sync(router, session, clock=clock)  # 40 s later: read again
        assert router.paused == frozenset({"anthropic"})


async def test_applying_a_change_needs_the_admin_step_up(database_url: str) -> None:
    settings = make_settings(database_url, EZO_AUTH_MODE="token", EZO_API_TOKEN=OWNER_TOKEN)
    app = create_app(
        settings,
        providers={"anthropic": FakeProvider("anthropic"), "openai": FakeProvider("openai")},
    )
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as api:
            setup = await api.post(
                "/api/auth/owner-setup", json={"setup_key": OWNER_TOKEN, "password": ADMIN_PASS}
            )
            auth = {"Authorization": "Bearer " + setup.json()["token"]}
            made = await api.post(
                "/api/admin/doctor/changes",
                json={"kind": "prefer_provider", "target": "openai", "reason": "tezroq"},
                headers=auth,
            )
            assert made.status_code == 201, made.text
            path = f"/api/admin/doctor/changes/{made.json()['id']}/apply"
            denied = await api.post(path, headers=auth)
            assert denied.status_code == 403
            assert denied.json()["error"]["code"] == "step_up_required"
            ok = await api.post("/api/auth/step-up", json={"password": ADMIN_PASS}, headers=auth)
            assert ok.status_code == 200
            assert (await api.post(path, headers=auth)).json()["status"] == "applied"
            run = await api.post("/api/admin/doctor/self-test", headers=auth)
            assert run.status_code == 200 and run.json()["passed"] is True
    finally:
        await app.state.services.db.dispose()
