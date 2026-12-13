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


def test_the_owners_elevenlabs_agent_comes_first() -> None:
    agent = {"ELEVENLABS_API_KEY": "sk_x", "EZO_ELEVENLABS_AGENT_ID": "agent_6601abc"}
    both = {"OPENAI_API_KEY": "sk-a", "GEMINI_API_KEY": "gm-b"}
    assert _config(**agent, **both).providers == ["elevenlabs", "gemini", "openai"]
    assert _config(**agent).providers == ["elevenlabs"]
    # The key alone (used for turn-by-turn voice) does not turn the agent on.
    assert _config(ELEVENLABS_API_KEY="sk_x", **both).providers == ["gemini", "openai"]
    assert _config(EZO_ELEVENLABS_AGENT_ID="agent_6601abc").providers == []
    assert _config(EZO_REALTIME_PROVIDER="elevenlabs", **agent, **both).providers == ["elevenlabs"]
    assert _config(EZO_REALTIME_PROVIDER="gemini", **agent, **both).providers == ["gemini"]
    with pytest.raises(ValueError):
        _config(EZO_ELEVENLABS_AGENT_ID="agent id with spaces")


async def test_elevenlabs_connect_fetches_a_conversation_token() -> None:
    api = FakeRealtimeApi()
    token = await api.service().elevenlabs_connect()
    assert token == api.eleven_token
    request = api.by_path("/v1/convai/conversation/token")[0]
    assert request.method == "GET"
    assert request.url.params["agent_id"] == "agent_test123"
    assert request.headers["xi-api-key"] == "sk_test_eleven"


async def test_elevenlabs_refusals_never_echo_the_key() -> None:
    with pytest.raises(RealtimeError) as caught:
        await FakeRealtimeApi(eleven_status=401).service().elevenlabs_connect()
    assert caught.value.code == "key_rejected"
    assert "sk_abcdef" not in caught.value.message and "sk_test" not in caught.value.message
    with pytest.raises(RealtimeError) as caught:
        await FakeRealtimeApi(eleven_status=429).service().elevenlabs_connect()
    assert caught.value.code == "quota"
    for odd in (None, "short", "has spaces in it, not a token"):
        with pytest.raises(RealtimeError) as caught:
            await FakeRealtimeApi(eleven_token=odd).service().elevenlabs_connect()
        assert caught.value.code == "bad_answer"
    with pytest.raises(RealtimeError) as caught:
        await FakeRealtimeApi().service(providers=["gemini"]).elevenlabs_connect()
    assert caught.value.code == "not_configured"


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
    # "Auto": no fixed language, so English and Russian are written as themselves.
    assert "language" not in audio_in["transcription"]
    assert "Xatirchi" in audio_in["transcription"]["prompt"]
    assert "inglizchani inglizcha" in audio_in["transcription"]["prompt"]
    uzbek = openai_session(_config(OPENAI_API_KEY="sk-a"), "uz")["audio"]["input"]
    assert uzbek["transcription"]["language"] == "uz"
    assert uzbek["transcription"]["prompt"].startswith("Bu o'zbekcha nutq")
    assert session["output_modalities"] == ["audio"]
    assert session["tools"][0]["name"] == TOOL_NAME
    assert "o'zbek" in session["instructions"] and "bo'lsa darhol to'xta" in session["instructions"]
    # Any language the user speaks is answered in that language.
    assert "Har doim foydalanuvchi gapirgan tilda javob ber" in session["instructions"]

    russian = openai_session(_config(OPENAI_API_KEY="sk-a"), "ru")
    assert russian["audio"]["input"]["transcription"] == {
        "model": "gpt-4o-transcribe",
        "language": "ru",
    }
    assert "rus tilini tanlagan" in russian["instructions"]


def test_gemini_setup_carries_language_tool_and_transcripts() -> None:
    setup = gemini_setup(_config(GEMINI_API_KEY="gm-b"), "m-live", None)
    assert setup["model"] == "models/m-live"
    assert setup["inputAudioTranscription"]["languageCodes"] == ["uz-UZ", "en-US", "ru-RU"]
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
    assert "realtimeInputConfig" not in setup
    busy = gemini_setup(_config(GEMINI_API_KEY="gm-b"), "m", "uz", focus=True)
    detection = busy["realtimeInputConfig"]["automaticActivityDetection"]
    assert detection["startOfSpeechSensitivity"] == "START_SENSITIVITY_LOW"
    assert "ATROFDAGI ODAMLAR" in busy["systemInstruction"]["parts"][0]["text"]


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


def test_gemini_understands_while_elevenlabs_only_speaks() -> None:
    config = _config(
        GEMINI_API_KEY="gm-test",
        ELEVENLABS_API_KEY="xi-test",
        EZO_ELEVENLABS_VOICE_ID_UZ="chosen_voice",
    )
    assert config.providers == ["gemini"]
    assert config.output_voice == "elevenlabs"
    # An ElevenLabs agent ID is not needed: no ElevenLabs/OpenAI recognition is selected.
    setup = gemini_setup(config, "gemini-3.1-flash-live-preview", "uz")
    assert setup["inputAudioTranscription"]["languageCodes"] == ["uz-UZ"]
    assert "Xatirchi" in setup["inputAudioTranscription"]["customVocabulary"]
    assert setup["outputAudioTranscription"] == {}


def test_native_output_is_an_explicit_choice() -> None:
    config = _config(
        GEMINI_API_KEY="gm-test",
        ELEVENLABS_API_KEY="xi-test",
        EZO_ELEVENLABS_VOICE_ID="chosen_voice",
        EZO_REALTIME_OUTPUT_VOICE="native",
    )
    assert config.output_voice == "native"
    assert config.providers == ["gemini"]


def test_standard_voice_id_alias_is_accepted_but_agent_id_is_not_a_voice() -> None:
    alias = _config(
        GEMINI_API_KEY="gm-test", ELEVENLABS_API_KEY="xi-test", ELEVENLABS_VOICE_ID="chosen_voice"
    )
    assert alias.output_voice == "elevenlabs" and alias.providers == ["gemini"]
    agent_only = _config(
        GEMINI_API_KEY="gm-test", ELEVENLABS_API_KEY="xi-test", EZO_ELEVENLABS_AGENT_ID="agent_demo"
    )
    assert agent_only.output_voice == "native"
