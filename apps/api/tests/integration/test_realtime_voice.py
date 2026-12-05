"""Live voice over the API: session start, the `ezo` tool, hang-up and limits."""

from __future__ import annotations

from collections.abc import AsyncIterator

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from ezo_api.main import create_app
from tests.conftest import make_settings
from tests.fakes import FakeProvider
from tests.realtime_fake import ANSWER_SDP, OFFER_SDP, FakeRealtimeApi


@pytest.fixture
async def live(database_url: str) -> AsyncIterator[tuple[FastAPI, AsyncClient, FakeRealtimeApi]]:
    api = FakeRealtimeApi()
    app = create_app(
        make_settings(database_url, EZO_REALTIME_SESSIONS_PER_DAY="3"),
        providers={
            "anthropic": FakeProvider(name="anthropic", reply="Ertaga quyoshli, +12 daraja.")
        },
        realtime=api.service(sessions_per_day=3),
    )
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield app, client, api
    await app.state.services.db.dispose()


async def test_status_lists_live_providers(live) -> None:  # type: ignore[no-untyped-def]
    _, client, _ = live
    status = (await client.get("/api/voice/status")).json()
    assert status["realtime"] is True
    assert status["realtime_providers"] == ["elevenlabs", "gemini", "openai"]
    assert status["realtime_max_minutes"] == 15


async def test_openai_session_tool_and_hangup(live) -> None:  # type: ignore[no-untyped-def]
    _, client, api = live
    started = await client.post(
        "/api/voice/realtime/openai", json={"sdp": OFFER_SDP, "language": "uz"}
    )
    assert started.status_code == 200, started.text
    body = started.json()
    assert body["sdp"] == ANSWER_SDP and body["max_seconds"] == 15 * 60
    token = body["token"]

    answer = await client.post(
        "/api/voice/realtime/tool",
        json={"token": token, "name": "ezo", "arguments": {"request": "Ertaga ob-havo qanday?"}},
    )
    assert answer.status_code == 200, answer.text
    result = answer.json()
    assert result["ok"] is True and "quyoshli" in result["output"]
    conversation = result["conversation_id"]
    assert conversation

    # The next question continues the same EZO conversation.
    again = await client.post(
        "/api/voice/realtime/tool",
        json={
            "token": token,
            "name": "ezo",
            "arguments": {"request": "Indinga-chi?"},
            "conversation_id": conversation,
        },
    )
    assert again.json()["conversation_id"] == conversation
    messages = (await client.get(f"/api/conversations/{conversation}/messages")).json()
    user_texts = [m["content"] for m in messages if m["role"] == "user"]
    assert user_texts == ["Ertaga ob-havo qanday?", "Indinga-chi?"]

    odd = await client.post(
        "/api/voice/realtime/tool", json={"token": token, "name": "other", "arguments": {}}
    )
    assert odd.json()["ok"] is False

    ended = await client.post("/api/voice/realtime/hangup", json={"token": token})
    assert ended.status_code == 204
    assert api.by_path("/v1/realtime/calls/rtc_test123/hangup")


async def test_tool_needs_a_genuine_session(live) -> None:  # type: ignore[no-untyped-def]
    _, client, _ = live
    forged = await client.post(
        "/api/voice/realtime/tool",
        json={"token": "abcdefghijk.lmnop", "name": "ezo", "arguments": {"request": "Salom"}},
    )
    assert forged.status_code == 403
    assert forged.json()["error"]["code"] == "session_invalid"


async def test_elevenlabs_agent_session_and_its_ezo_tool(live) -> None:  # type: ignore[no-untyped-def]
    _, client, api = live
    started = await client.post("/api/voice/realtime/elevenlabs", json={"language": "en"})
    assert started.status_code == 200, started.text
    body = started.json()
    assert body["conversation_token"] == api.eleven_token
    assert body["max_seconds"] == 15 * 60
    assert "sk_test_eleven" not in started.text  # the key never reaches the browser
    # The agent's `ezo` client tool runs with the signed session like the others.
    answer = await client.post(
        "/api/voice/realtime/tool",
        json={"token": body["token"], "name": "ezo", "arguments": {"request": "Salom"}},
    )
    assert answer.status_code == 200 and answer.json()["ok"] is True
    assert (
        await client.post("/api/voice/realtime/hangup", json={"token": body["token"]})
    ).status_code == 204

    api.eleven_status = 401
    refused = await client.post("/api/voice/realtime/elevenlabs", json={})
    assert refused.status_code == 502
    assert refused.json()["error"]["code"] == "key_rejected"


async def test_gemini_session_returns_socket_and_setup(live) -> None:  # type: ignore[no-untyped-def]
    _, client, _ = live
    started = await client.post("/api/voice/realtime/gemini", json={})
    assert started.status_code == 200, started.text
    body = started.json()
    assert body["ws_url"].startswith("wss://generativelanguage.googleapis.com/")
    assert body["setup"]["tools"][0]["functionDeclarations"][0]["name"] == "ezo"
    assert "gm-test-gemini" not in started.text  # the key never reaches the browser
    assert (
        await client.post("/api/voice/realtime/hangup", json={"token": body["token"]})
    ).status_code == 204


async def test_provider_errors_and_daily_limit(live) -> None:  # type: ignore[no-untyped-def]
    _, client, api = live
    api.openai_status = 429
    refused = await client.post("/api/voice/realtime/openai", json={"sdp": OFFER_SDP})
    assert refused.status_code == 502
    assert refused.json()["error"]["code"] == "quota"
    api.openai_status = 201
    for _ in range(2):
        assert (await client.post("/api/voice/realtime/gemini", json={})).status_code == 200
    limited = await client.post("/api/voice/realtime/gemini", json={})
    assert limited.status_code == 429


async def test_live_voice_is_off_without_keys(client: AsyncClient) -> None:
    status = (await client.get("/api/voice/status")).json()
    assert status["realtime"] is False and status["realtime_providers"] == []
    off = await client.post("/api/voice/realtime/openai", json={"sdp": OFFER_SDP})
    assert off.status_code == 503
    assert (await client.post("/api/voice/realtime/gemini", json={})).status_code == 503
    assert (await client.post("/api/voice/realtime/elevenlabs", json={})).status_code == 503
