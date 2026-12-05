"""Live voice: provider choice, signed sessions, Uzbek session settings, provider calls."""

from __future__ import annotations

import time

import pytest

from ezo_api.voice.realtime import (
    DEFAULT_GEMINI_MODEL,
    TOOL_NAME,
    RealtimeConfig,
    RealtimeError,
    SessionClaims,
    gemini_setup,
    openai_session,
    pick_gemini_model,
    read_session,
    sign_session,
)
from tests.conftest import make_settings
from tests.realtime_fake import ANSWER_SDP, OFFER_SDP, FakeRealtimeApi


def _config(**env: str) -> RealtimeConfig:
    return RealtimeConfig.from_settings(make_settings("sqlite+aiosqlite://", **env))


def test_provider_order_follows_keys_and_choice() -> None:
    both = {"OPENAI_API_KEY": "sk-a", "GEMINI_API_KEY": "gm-b"}
    assert _config().providers == []
    assert _config(**both).providers == ["gemini", "openai"]
    assert _config(OPENAI_API_KEY="sk-a").providers == ["openai"]
    assert _config(GEMINI_API_KEY="gm-b").providers == ["gemini"]
    assert _config(EZO_REALTIME_PROVIDER="openai", **both).providers == ["openai"]
    assert _config(EZO_REALTIME_PROVIDER="gemini", OPENAI_API_KEY="sk-a").providers == []
    assert _config(EZO_REALTIME_PROVIDER="off", **both).providers == []


def test_signed_session_is_bound_to_its_user_and_expires() -> None:
    key = b"k" * 32
    token = sign_session(key, SessionClaims("user-1", "openai", "rtc_1", int(time.time()) + 60))
    assert read_session(key, token, user_id="user-1").call_id == "rtc_1"
    for bad_key, user, bad_token in [
        (key, "user-2", token),  # someone else's session
        (b"x" * 32, "user-1", token),  # signed with another key
        (key, "user-1", token[:-2] + "AA"),  # tampered signature
        (key, "user-1", "nonsense"),
    ]:
        with pytest.raises(RealtimeError) as caught:
            read_session(bad_key, bad_token, user_id=user)
        assert caught.value.status == 403
    expired = sign_session(key, SessionClaims("user-1", "gemini", "", int(time.time()) - 1))
    with pytest.raises(RealtimeError) as caught:
        read_session(key, expired, user_id="user-1")
    assert caught.value.code == "session_expired"


def test_openai_session_hears_uzbek_and_can_be_interrupted() -> None:
    session = openai_session(_config(OPENAI_API_KEY="sk-a"), None)
    audio_in = session["audio"]["input"]
    assert audio_in["turn_detection"]["type"] == "semantic_vad"
    assert audio_in["turn_detection"]["interrupt_response"] is True
    assert audio_in["transcription"]["language"] == "uz"
    assert "Xatirchi" in audio_in["transcription"]["prompt"]
    assert session["output_modalities"] == ["audio"]
    assert session["tools"][0]["name"] == TOOL_NAME
    assert "o'zbek" in session["instructions"] and "bo'lsa darhol to'xta" in session["instructions"]

    russian = openai_session(_config(OPENAI_API_KEY="sk-a"), "ru")
    assert russian["audio"]["input"]["transcription"] == {
        "model": "gpt-4o-transcribe",
        "language": "ru",
    }
    assert "rus tilini tanlagan" in russian["instructions"]


def test_gemini_setup_carries_language_tool_and_transcripts() -> None:
    setup = gemini_setup(_config(GEMINI_API_KEY="gm-b"), "m-live", None)
    assert setup["model"] == "models/m-live"
    assert setup["inputAudioTranscription"]["languageCodes"] == ["uz-UZ"]
    assert "Xatirchi" in setup["inputAudioTranscription"]["customVocabulary"]
    assert setup["outputAudioTranscription"] == {}
    assert setup["generationConfig"]["responseModalities"] == ["AUDIO"]
    declaration = setup["tools"][0]["functionDeclarations"][0]
    assert declaration["name"] == TOOL_NAME and declaration["parameters"]["type"] == "OBJECT"
    assert "speechConfig" not in setup["generationConfig"]
    voiced = gemini_setup(_config(GEMINI_API_KEY="gm-b", EZO_GEMINI_LIVE_VOICE="Puck"), "m", "en")
    assert voiced["generationConfig"]["speechConfig"]["voiceConfig"]["prebuiltVoiceConfig"] == {
        "voiceName": "Puck"
    }
    assert voiced["inputAudioTranscription"] == {"languageCodes": ["en-US"]}


def test_pick_gemini_model() -> None:
    assert pick_gemini_model([DEFAULT_GEMINI_MODEL, "gemini-9-live"]) == DEFAULT_GEMINI_MODEL
    assert (
        pick_gemini_model(
            [
                "gemini-2.0-flash-live-001",
                "gemini-2.5-flash-native-audio-preview-12-2025",
                "gemini-2.5-flash-live-translate",
                "gemini-2.5-flash-preview-tts",
            ]
        )
        == "gemini-2.5-flash-native-audio-preview-12-2025"
    )
    assert pick_gemini_model(["gemini-2.0-flash"]) is None


async def test_openai_connect_forwards_the_offer_with_the_session() -> None:
    api = FakeRealtimeApi()
    answer, call_id = await api.service().openai_connect(OFFER_SDP, "uz")
    assert (answer, call_id) == (ANSWER_SDP, "rtc_test123")
    request = api.by_path("/v1/realtime/calls")[0]
    assert request.headers["authorization"] == "Bearer sk-test-openai"
    assert request.headers["accept"] == "application/sdp"
    body = request.content.decode()
    assert 'name="sdp"' in body and OFFER_SDP in body and '"semantic_vad"' in body


async def test_openai_connect_reports_refusals_without_the_key() -> None:
    api = FakeRealtimeApi(openai_status=401)
    with pytest.raises(RealtimeError) as caught:
        await api.service().openai_connect(OFFER_SDP, None)
    assert caught.value.code == "key_rejected" and "sk-abcdef" not in caught.value.message

    odd = FakeRealtimeApi(answer="not sdp")
    with pytest.raises(RealtimeError) as caught:
        await odd.service().openai_connect(OFFER_SDP, None)
    assert caught.value.code == "bad_answer"
    assert odd.by_path("/v1/realtime/calls/rtc_test123/hangup")  # the stray call is ended

    with pytest.raises(RealtimeError) as caught:
        await FakeRealtimeApi().service().openai_connect("hello", None)
    assert caught.value.code == "bad_offer"
    with pytest.raises(RealtimeError) as caught:
        await FakeRealtimeApi().service(providers=["gemini"]).openai_connect(OFFER_SDP, None)
    assert caught.value.code == "not_configured"


async def test_gemini_connect_locks_the_setup_into_a_single_use_token() -> None:
    api = FakeRealtimeApi()
    ws_url, setup = await api.service().gemini_connect(None)
    assert ws_url.startswith(
        "wss://generativelanguage.googleapis.com/ws/google.ai.generativelanguage.v1alpha."
        "GenerativeService.BidiGenerateContentConstrained?access_token=auth_tokens"
    )
    token_request = api.by_path("/v1alpha/auth_tokens")[0]
    assert token_request.headers["x-goog-api-key"] == "gm-test-gemini"
    body = api.json_body("/v1alpha/auth_tokens")
    assert body["uses"] == 1 and body["bidiGenerateContentSetup"] == setup
    assert setup["model"] == f"models/{DEFAULT_GEMINI_MODEL}"


async def test_gemini_model_auto_choice_and_configured_model() -> None:
    api = FakeRealtimeApi(models=["gemini-2.5-flash-native-audio-preview-12-2025"])
    _, setup = await api.service().gemini_connect("uz")
    assert setup["model"] == "models/gemini-2.5-flash-native-audio-preview-12-2025"

    fixed = FakeRealtimeApi(models=[])
    _, setup = await fixed.service(gemini_model="my-live-model").gemini_connect("uz")
    assert setup["model"] == "models/my-live-model" and not fixed.by_path("/v1beta/models")


async def test_gemini_quota_error_is_reported() -> None:
    with pytest.raises(RealtimeError) as caught:
        await FakeRealtimeApi(token_status=429).service().gemini_connect(None)
    assert caught.value.code == "quota"
    with pytest.raises(RealtimeError) as caught:
        await FakeRealtimeApi(token_name="bogus").service().gemini_connect(None)
    assert caught.value.code == "bad_answer"


def test_provider_errors_never_echo_a_key_of_either_google_format() -> None:
    import httpx

    from ezo_api.voice.realtime import _provider_message

    body = {
        "error": {
            "message": "API key AIzaSyAbcdefghijklmnop or AQ.Ab8RN6abcdefghijk "
            "and auth_tokens/xyz are not valid"
        }
    }
    message = _provider_message(httpx.Response(400, json=body))
    assert "AIzaSy" not in message and "AQ.Ab8" not in message and "xyz" not in message
    assert message.count("***") == 3
