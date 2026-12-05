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


async def test_live_small_talk_is_kept_in_the_chat_and_remembered(live) -> None:  # type: ignore[no-untyped-def]
    """The live voice answers small talk itself: the browser reports each exchange, which
    lands in the open chat, and facts the user said about themselves become memories
    that the next live session already knows."""
    _, client, _ = live
    await client.post("/api/personal/consent", json={"consent": True, "auto_memory": True})
    token = (await client.post("/api/voice/realtime/gemini", json={})).json()["token"]

    first = await client.post(
        "/api/voice/realtime/turn",
        json={
            "token": token,
            "heard": "Mening ismim Shoniyoz, Xatirchi hokimiyatida ishlayman.",
            "said": "Tanishganimdan xursandman, Shoniyoz!",
            "language": "uz",
        },
    )
    assert first.status_code == 200, first.text
    reported = first.json()
    assert reported["saved"] is True and reported["memories_saved"] >= 1
    conversation = reported["conversation_id"]

    # A turn the `ezo` tool already saved is not written twice, but still read for memories.
    second = await client.post(
        "/api/voice/realtime/turn",
        json={
            "token": token,
            "heard": "Bugun ob-havo qanday?",
            "said": "Quyoshli.",
            "tool_used": True,
            "conversation_id": conversation,
        },
    )
    assert second.json() == {"conversation_id": conversation, "saved": False, "memories_saved": 0}
    messages = (await client.get(f"/api/conversations/{conversation}/messages")).json()
    assert [(m["role"], m["metadata"]["channel"]) for m in messages] == [
        ("user", "voice"),
        ("assistant", "voice"),
    ]

    # The chat is deleted; the memory is not, and the next live session is told about it.
    assert (await client.delete(f"/api/conversations/{conversation}")).status_code == 204
    memories = (await client.get("/api/memories")).json()
    assert any("Shoniyoz" in m["content"] for m in memories)
    setup = (await client.post("/api/voice/realtime/gemini", json={})).json()["setup"]
    assert "Shoniyoz" in setup["systemInstruction"]["parts"][0]["text"]


async def test_live_turn_reports_need_a_session_and_respect_consent(live) -> None:  # type: ignore[no-untyped-def]
    _, client, _ = live
    forged = await client.post(
        "/api/voice/realtime/turn",
        json={"token": "abcdefghijk.lmnop", "heard": "Ismim Ali", "said": "Salom"},
    )
    assert forged.status_code == 403

    token = (await client.post("/api/voice/realtime/gemini", json={})).json()["token"]
    # No memory consent: the exchange is still kept in the chat, nothing is remembered.
    reply = await client.post(
        "/api/voice/realtime/turn",
        json={"token": token, "heard": "Mening ismim Ali.", "said": "Salom, Ali!"},
    )
    assert reply.json()["saved"] is True and reply.json()["memories_saved"] == 0
    assert (await client.get("/api/memories")).json() == []
    setup = (await client.post("/api/voice/realtime/gemini", json={})).json()["setup"]
    assert "FOYDALANUVCHI HAQIDA" not in setup["systemInstruction"]["parts"][0]["text"]

    foreign = await client.post(
        "/api/voice/realtime/turn",
        json={
            "token": token,
            "heard": "Salom",
            "said": "Salom",
            "conversation_id": "00000000-0000-0000-0000-000000000001",
        },
    )
    assert foreign.status_code == 404
