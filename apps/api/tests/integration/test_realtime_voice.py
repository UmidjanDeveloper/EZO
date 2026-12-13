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
    # The stage lights the agent that answered; nothing was sent to Telegram.
    assert isinstance(result["agent"], str) and result["agent"]
    assert result["dispatched"] is False
    conversation = result["conversation_id"]
    assert conversation

    # The next question continues the same Hamroh conversation.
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
    assert second.json() == {
        "conversation_id": conversation,
        "saved": False,
        "memories_saved": 0,
        "pass_to_tool": False,
    }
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


async def test_a_telegram_order_the_live_model_answered_itself_is_passed_on(live) -> None:  # type: ignore[no-untyped-def]
    """ "Umiddan so'ra, ..." is never a question for the user: the wrong exchange (the
    model asking the user himself) is not kept, and the browser is told to pass it on."""
    _, client, _ = live
    token = (await client.post("/api/voice/realtime/gemini", json={})).json()["token"]
    order = "Umiddan so'ra, nimaga bandlik bo'yicha ishlar yaxshi ketmayapti?"
    reply = await client.post(
        "/api/voice/realtime/turn",
        json={
            "token": token,
            "heard": order,
            "said": "Umidjon, nima deb o'ylaysiz, ishlar nega sust ketyapti?",
            "language": "uz",
        },
    )
    assert reply.status_code == 200, reply.text
    body = reply.json()
    assert body["pass_to_tool"] is True and body["saved"] is False
    assert body["memories_saved"] == 0

    # When the model did call the tool, nothing more is needed.
    used = await client.post(
        "/api/voice/realtime/turn",
        json={"token": token, "heard": order, "said": "Yuboraymi?", "tool_used": True},
    )
    assert used.json()["pass_to_tool"] is False


@pytest.mark.parametrize(
    "question",
    [
        "Internet qidir Navoiy yangiliklarini",
        "Lexuzdan Mehnat kodeksida taʼtil haqida top",
    ],
)
async def test_live_retries_search_when_provider_skips_tool(live, question: str) -> None:  # type: ignore[no-untyped-def]
    _, client, _ = live
    token = (await client.post("/api/voice/realtime/gemini", json={})).json()["token"]
    turn = {"token": token, "heard": question, "said": "Bilmayman.", "language": "uz"}
    reply = await client.post("/api/voice/realtime/turn", json=turn)
    assert reply.status_code == 200, reply.text
    assert reply.json()["pass_to_tool"] is True and reply.json()["saved"] is False
    used = await client.post("/api/voice/realtime/turn", json={**turn, "tool_used": True})
    assert used.json()["pass_to_tool"] is False


def test_live_instructions_send_ask_and_tell_orders_to_the_tool() -> None:
    from ezo_api.voice.realtime import TOOL_DESCRIPTION, TOOL_REQUEST_DESCRIPTION, instructions

    text = instructions("uz", ["Ismi Umidjon"])
    assert "Savolni hech qachon foydalanuvchining o'ziga berma" in text
    assert "foydalanuvchining o'zi emas" in text
    assert "Umiddan so'ra" in TOOL_DESCRIPTION
    assert "so'zma-so'z" in TOOL_REQUEST_DESCRIPTION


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
    assert foreign.status_code == 409
    assert foreign.json()["error"]["code"] == "live_conversation_mismatch"


async def test_session_binds_tool_calls_without_client_conversation_id(live) -> None:  # type: ignore[no-untyped-def]
    _, client, _ = live
    started = (await client.post("/api/voice/realtime/elevenlabs", json={})).json()
    ids = []
    questions = [
        "Salom",
        "Isming nima?",
        "Mening ismim Umidjon",
        "Xatirchi haqida gapir",
        "O'zbekcha gapir",
        "Yana salom",
        "Boshqa mavzuga o'tamiz",
        "Hikoya ayt",
        "Ismim nima?",
        "Rahmat",
    ]
    for question in questions:
        response = await client.post(
            "/api/voice/realtime/tool",
            json={
                "token": started["token"],
                "name": "ezo",
                "arguments": {"request": question},
            },
        )
        assert response.status_code == 200, response.text
        ids.append(response.json()["conversation_id"])
    assert ids == [started["conversation_id"]] * len(questions)
    assert len((await client.get("/api/conversations")).json()) == 1


async def test_name_survives_delete_and_is_in_elevenlabs_context(live) -> None:  # type: ignore[no-untyped-def]
    app, client, _ = live
    await client.post("/api/personal/consent", json={"consent": True, "auto_memory": True})
    started = (await client.post("/api/voice/realtime/elevenlabs", json={})).json()
    response = await client.post(
        "/api/voice/realtime/turn",
        json={
            "token": started["token"],
            "heard": "Mening ismim Umidjon.",
            "said": "Salom!",
        },
    )
    assert response.json()["memories_saved"] >= 1
    assert (
        await client.delete(f"/api/conversations/{started['conversation_id']}")
    ).status_code == 204
    new = (await client.post("/api/voice/realtime/elevenlabs", json={})).json()
    assert "Umidjon" in new["context"]
    # Recall works without embeddings or a memory-extraction model response.
    from sqlalchemy import select

    from ezo_api.db.models import User
    from ezo_api.memory.service import MemoryService

    async with app.state.services.db.sessionmaker() as session:
        user = await session.scalar(select(User))
        found = await MemoryService(session).retrieve(user.id, "Mening ismim nima?")
        assert any("Umidjon" in item.memory.content for item in found)


async def test_unknown_voice_does_not_overwrite_name(live) -> None:  # type: ignore[no-untyped-def]
    _, client, _ = live
    await client.post("/api/personal/consent", json={"consent": True, "auto_memory": True})
    start = (await client.post("/api/voice/realtime/gemini", json={})).json()
    response = await client.post(
        "/api/voice/realtime/turn",
        json={
            "token": start["token"],
            "heard": "Mening ismim Boshqa.",
            "said": "Salom",
            "speaker_status": "unknown",
        },
    )
    assert response.json()["memories_saved"] == 0
    assert (await client.get("/api/memories")).json() == []


async def test_voice_profile_requires_consent_and_can_be_revoked(live, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    from ezo_api.voice import speakers

    app, client, _ = live
    app.state.services.settings.speaker_recognition = True
    monkeypatch.setattr(speakers, "available", lambda: True)
    monkeypatch.setattr(speakers, "embed", lambda _: [1.0] + [0.0] * 255)
    files = {"file": ("voice.wav", b"controlled fixture", "audio/wav")}
    denied = await client.post("/api/voice/speaker", files=files, data={"name": "Umidjon"})
    assert denied.status_code == 422
    stored = await client.post(
        "/api/voice/speaker", files=files, data={"name": "Umidjon", "consent": "true"}
    )
    assert stored.status_code == 200
    assert (await client.get("/api/voice/speaker")).json()["enrolled"] is True
    # Templates are private server data, never included in normal user preferences.
    assert "embedding" not in (await client.get("/api/me")).text
    # Live Talk's own memory checkbox saves preferences; that must not drop the profile.
    saved = await client.patch(
        "/api/me/preferences",
        json={"memory_consent": True, "auto_memory": True, "memory_recall": True},
    )
    assert saved.status_code == 200
    assert "embedding" not in saved.text
    assert (await client.get("/api/voice/speaker")).json()["enrolled"] is True
    matched = await client.post("/api/voice/speaker/verify", files=files)
    assert matched.json() == {"status": "recognized", "name": "Umidjon"}
    path = "/api/voice/speaker/verify"
    assert (await client.post(path, files=files, data={"meeting": "true"})).status_code == 422
    flags = {"meeting": "true", "consent": "true"}
    owner = await client.post(path, files=files, data=flags)
    assert owner.json() == matched.json()
    guest = [0.0, 1.0] + [0.0] * 254
    monkeypatch.setattr(speakers, "embed", lambda _: guest)
    sample = await client.post(path, files=files, data=flags)
    assert sample.headers["cache-control"] == "no-store"
    assert sample.json()["guest_sample"] == guest
    assert "guest_sample" not in (await client.post(path, files=files)).json()
    assert (await client.delete("/api/voice/speaker")).status_code == 204
    assert (await client.get("/api/voice/speaker")).json()["enrolled"] is False
    assert (await client.post("/api/voice/speaker/verify", files=files)).json()["name"] is None


async def test_live_start_rejects_another_accounts_conversation(live) -> None:  # type: ignore[no-untyped-def]
    from ezo_api.db.models import Conversation, User

    app, client, upstream = live
    async with app.state.services.db.sessionmaker() as session:
        other = User(email="another@example.test", display_name="Other", preferences={})
        session.add(other)
        await session.flush()
        conversation = Conversation(user_id=other.id, title="Private")
        session.add(conversation)
        await session.commit()
        foreign_id = str(conversation.id)
    before = len(upstream.requests)
    denied = await client.post("/api/voice/realtime/gemini", json={"conversation_id": foreign_id})
    assert denied.status_code == 404
    assert len(upstream.requests) == before


async def test_hybrid_session_speaks_only_with_elevenlabs(live) -> None:  # type: ignore[no-untyped-def]
    from dataclasses import replace

    from ezo_api.voice.service import VoiceService
    from tests.fakes import FakeVoice

    app, client, _ = live
    app.state.services.realtime.config = replace(
        app.state.services.realtime.config, output_voice="elevenlabs"
    )
    chosen, other = FakeVoice("elevenlabs"), FakeVoice("openai")
    app.state.services.voice = VoiceService(tts=[other, chosen])
    started = await client.post("/api/voice/realtime/gemini", json={"language": "uz"})
    assert started.status_code == 200, started.text
    assert started.json()["output_voice"] == "elevenlabs"
    spoken = await client.post(
        "/api/voice/realtime/speak",
        json={
            "token": started.json()["token"],
            "text": "Umidjon, labbay, eshitaman.",
            "language": "uz",
        },
    )
    assert spoken.status_code == 200
    assert spoken.headers["X-EZO-Voice-Provider"] == "elevenlabs"
    assert chosen.calls and not other.calls


async def test_hybrid_never_changes_voice_after_elevenlabs_fails(live) -> None:  # type: ignore[no-untyped-def]
    from dataclasses import replace

    from ezo_api.voice.service import VoiceService
    from tests.fakes import FakeVoice

    app, client, _ = live
    app.state.services.realtime.config = replace(
        app.state.services.realtime.config, output_voice="elevenlabs"
    )
    chosen, other = FakeVoice("elevenlabs", fail_kind="unavailable"), FakeVoice("openai")
    app.state.services.voice = VoiceService(tts=[chosen, other])
    token = (await client.post("/api/voice/realtime/gemini", json={})).json()["token"]
    response = await client.post(
        "/api/voice/realtime/speak", json={"token": token, "text": "Salom", "language": "uz"}
    )
    assert response.status_code == 502
    assert not other.calls
    invalid = await client.post(
        "/api/voice/realtime/speak", json={"token": "invalid.fake-token", "text": "Salom"}
    )
    assert invalid.status_code == 403


async def test_hybrid_missing_voice_is_explained_before_connecting(live) -> None:  # type: ignore[no-untyped-def]
    from dataclasses import replace

    from ezo_api.voice.service import VoiceService

    app, client, upstream = live
    app.state.services.realtime.config = replace(
        app.state.services.realtime.config, output_voice="elevenlabs"
    )
    app.state.services.voice = VoiceService()
    before = len(upstream.requests)
    response = await client.post("/api/voice/realtime/gemini", json={})
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "hybrid_voice_not_configured"
    assert len(upstream.requests) == before


async def test_hybrid_phrases_do_not_exhaust_the_chat_request_bucket(live) -> None:  # type: ignore[no-untyped-def]
    from dataclasses import replace

    from ezo_api.voice.service import VoiceService
    from tests.fakes import FakeVoice

    app, client, _ = live
    app.state.services.settings.rate_limit_chat_per_minute = 2
    app.state.services.realtime.config = replace(
        app.state.services.realtime.config, output_voice="elevenlabs"
    )
    app.state.services.voice = VoiceService(tts=[FakeVoice("elevenlabs")])
    start = await client.post("/api/voice/realtime/gemini", json={})
    token = start.json()["token"]
    for _ in range(4):
        spoken = await client.post(
            "/api/voice/realtime/speak", json={"token": token, "text": "Labbay"}
        )
        assert spoken.status_code == 200
    tool = await client.post(
        "/api/voice/realtime/tool",
        json={"token": token, "name": "ezo", "arguments": {"request": "Salom"}},
    )
    assert tool.status_code == 200, tool.text
