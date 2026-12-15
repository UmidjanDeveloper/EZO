import json

import httpx
import pytest

from ezo_api.settings import Settings
from ezo_api.voice.base import VoiceError
from ezo_api.voice.elevenlabs import ElevenLabsProvider
from ezo_api.voice.service import AllVoiceProvidersFailedError, VoiceService, build_voice_service
from tests.fakes import FakeVoice


def adapter(handler: object, **kwargs: object) -> ElevenLabsProvider:
    values = dict(
        voice_id="reviewed_voice",
        stt_model="scribe_v1",
        tts_model="eleven_multilingual_v2",
        languages=["en", "ru"],
        timeout=1,
        max_audio=128,
        max_text=100,
    )
    values.update(kwargs)
    return ElevenLabsProvider("fixture-secret", transport=httpx.MockTransport(handler), **values)  # type: ignore[arg-type]


async def test_exact_rest_contract_private_headers_and_no_file_retention() -> None:
    seen = []

    def handle(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        assert request.url.host == "api.elevenlabs.io"
        assert request.headers["xi-api-key"] == "fixture-secret"
        assert "fixture-secret" not in str(request.url)
        if request.url.path == "/v1/speech-to-text":
            assert b'name="file"' in request.content and b"uzb" in request.content
            return httpx.Response(200, json={"text": " Salom dunyo "})
        assert request.url.path == "/v1/text-to-speech/reviewed_voice"
        assert json.loads(request.content)["model_id"] == "eleven_multilingual_v2"
        assert request.url.params["output_format"] == "mp3_44100_128"
        return httpx.Response(200, content=b"ID3audio", headers={"content-type": "audio/mpeg"})

    provider = adapter(handle)
    result = await provider.transcribe(b"RIFFaudio", "audio/wav", "../../private", "uz")
    assert result.text == "Salom dunyo"
    assert (await provider.synthesize("Hello", "en")).data == b"ID3audio"
    assert len(seen) == 2


@pytest.mark.parametrize("status", [301, 307, 401, 403, 429, 500, 503])
async def test_failure_does_not_follow_redirect_or_disclose_body(status: int) -> None:
    seen = []

    def handle(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(
            status,
            text="fixture-secret private transcript",
            headers={"location": "https://other.invalid"},
        )

    with pytest.raises(VoiceError) as caught:
        await adapter(handle).synthesize("Hello", "en")
    # Never to the redirect target; a passing failure (429/5xx) is retried once, same URL.
    assert {r.url.host for r in seen} == {"api.elevenlabs.io"}
    assert len(seen) == (2 if status in (429, 500, 503) else 1)
    assert "fixture-secret" not in str(caught.value) and "transcript" not in str(caught.value)


async def test_limits_empty_and_unverified_language_reject_before_http() -> None:
    def never(_: httpx.Request) -> httpx.Response:
        pytest.fail("unsafe/unbounded request sent")

    provider = adapter(never)
    for text, lang in [("x" * 101, "en"), ("", "en"), ("Salom", "uz")]:
        with pytest.raises(VoiceError):
            await provider.synthesize(text, lang)
    with pytest.raises(VoiceError):
        await provider.transcribe(b"x" * 129, "audio/wav", "name", "en")


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(200, content=b"x" * 129, headers={"content-type": "audio/mpeg"}),
        httpx.Response(200, content=b"", headers={"content-type": "audio/mpeg"}),
        httpx.Response(200, json={"text": "not audio"}),
    ],
)
async def test_invalid_or_oversized_audio_is_not_accepted(response: httpx.Response) -> None:
    with pytest.raises(VoiceError):
        await adapter(lambda _: response).synthesize("Hello", "en")


def test_stt_only_without_voice_and_secrets_not_in_status_representation() -> None:
    conf = Settings(
        _env_file=None, ELEVENLABS_API_KEY="fixture-secret", EZO_VOICE_PROVIDERS="elevenlabs"
    )  # type: ignore[call-arg]
    voice = build_voice_service(conf)
    assert [p.name for p in voice.stt] == ["elevenlabs"] and voice.tts == []
    assert "fixture-secret" not in repr(conf)


async def test_voice_budget_and_text_limit_cover_fallback_providers() -> None:
    conf = Settings(_env_file=None, EZO_VOICE_CALLS_PER_DAY=1, EZO_VOICE_MAX_TEXT_CHARS=20)  # type: ignore[call-arg]
    service = build_voice_service(conf)
    fake = FakeVoice("fixture")
    service.tts = [fake]
    await service.synthesize("Hello", "en")
    with pytest.raises(AllVoiceProvidersFailedError):
        await service.synthesize("Hello", "en")
    assert len(fake.calls) == 1
    with pytest.raises(AllVoiceProvidersFailedError):
        await service.synthesize("x" * 21, "en")
    assert len(fake.calls) == 1


async def test_trickled_response_has_whole_operation_deadline_and_is_closed() -> None:
    import asyncio

    class SlowBody(httpx.AsyncByteStream):
        closed = False

        async def __aiter__(self):
            for _ in range(100):
                await asyncio.sleep(0.02)
                yield b"x"

        async def aclose(self) -> None:
            self.closed = True

    body = SlowBody()
    provider = adapter(
        lambda _: httpx.Response(200, stream=body, headers={"content-type": "audio/mpeg"}),
        timeout=0.03,
    )
    with pytest.raises(VoiceError) as caught:
        await provider.synthesize("Hello", "en")
    assert caught.value.kind == "timeout" and body.closed


# --- Section C: per-language voices and models, ElevenLabs-then-OpenAI ordering ---------


async def test_per_language_voice_and_model_with_fallback_to_the_single_setting() -> None:
    seen: list[tuple[str, str]] = []

    def handle(request: httpx.Request) -> httpx.Response:
        seen.append((request.url.path, json.loads(request.content)["model_id"]))
        return httpx.Response(200, content=b"ID3audio", headers={"content-type": "audio/mpeg"})

    provider = adapter(
        handle,
        languages=["uz", "en", "ru"],
        voice_ids={"uz": "uz_voice", "ru": "ru_voice"},
        tts_models={"uz": "eleven_v3"},
    )
    for lang in ("uz", "en", "ru"):
        assert (await provider.synthesize("Salom", lang)).provider == "elevenlabs"
    assert seen == [
        ("/v1/text-to-speech/uz_voice", "eleven_v3"),
        ("/v1/text-to-speech/reviewed_voice", "eleven_multilingual_v2"),  # en: single settings
        ("/v1/text-to-speech/ru_voice", "eleven_multilingual_v2"),
    ]


def test_supports_language_needs_both_verification_and_a_voice() -> None:
    provider = adapter(lambda _: httpx.Response(500), languages=["en", "ru"], voice_ids={"uz": "v"})
    assert provider.supports_language("en") and provider.supports_language("ru")
    assert not provider.supports_language("uz")  # a voice exists, but "uz" was not verified
    no_default = adapter(
        lambda _: httpx.Response(500), voice_id="", languages=["uz", "en"], voice_ids={"uz": "v"}
    )
    assert no_default.supports_language("uz") and not no_default.supports_language("en")


async def test_service_speaks_uzbek_with_openai_until_elevenlabs_uzbek_is_verified() -> None:
    calls: list[str] = []

    def handle(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        return httpx.Response(200, content=b"ID3audio", headers={"content-type": "audio/mpeg"})

    eleven = adapter(handle, languages=["en", "ru"])
    openai = FakeVoice("openai")
    service = VoiceService(tts=[eleven, openai])
    uz = await service.synthesize("Eshitaman seni.", "uz")
    assert uz.value.provider == "openai" and calls == []  # no ElevenLabs HTTP call for Uzbek
    assert [a.provider for a in uz.attempts] == ["elevenlabs", "openai"]
    assert uz.attempts[0].kind == "unavailable"
    en = await service.synthesize("I'm listening.", "en")
    assert en.value.provider == "elevenlabs" and calls == ["/v1/text-to-speech/reviewed_voice"]
    ru = await service.synthesize("Я тебя слушаю.", "ru")
    assert ru.value.provider == "elevenlabs" and len(calls) == 2
    # The owner verified Uzbek: one env var flips it to ElevenLabs.
    verified = adapter(handle, languages=["en", "ru", "uz"], voice_ids={"uz": "uz_voice"})
    assert (
        await VoiceService(tts=[verified, openai]).synthesize("Eshitaman seni.", "uz")
    ).value.provider == "elevenlabs"
    assert calls[-1] == "/v1/text-to-speech/uz_voice"


async def test_service_reports_unavailable_when_no_provider_can_speak_the_language() -> None:
    eleven = adapter(lambda _: httpx.Response(500), languages=["en"])
    with pytest.raises(AllVoiceProvidersFailedError) as caught:
        await VoiceService(tts=[eleven]).synthesize("Salom", "uz")
    assert [a.kind for a in caught.value.attempts] == ["unavailable"]
    with pytest.raises(AllVoiceProvidersFailedError):
        await VoiceService(tts=[]).synthesize("Salom", "uz")


def test_build_voice_service_reads_per_language_settings() -> None:
    conf = Settings(
        _env_file=None,
        ELEVENLABS_API_KEY="fixture-secret",
        EZO_VOICE_PROVIDERS="elevenlabs",
        EZO_ELEVENLABS_VOICE_ID_UZ="uz_voice",
        EZO_ELEVENLABS_TTS_MODEL_UZ="eleven_v3",
        EZO_ELEVENLABS_TTS_LANGUAGES="en,ru,uz",
    )  # type: ignore[call-arg]
    service = build_voice_service(conf)
    assert [p.name for p in service.tts] == ["elevenlabs"]  # a per-language voice is enough
    provider = service.tts[0]
    assert isinstance(provider, ElevenLabsProvider)
    assert provider.voice_for("uz") == "uz_voice" and provider.model_for("uz") == "eleven_v3"
    assert provider.voice_for("en") == "" and not provider.supports_language("en")
    assert "fixture-secret" not in repr(conf)


async def test_scribe_v3_expects_ezo_languages_with_uzbek_first() -> None:
    bodies: list[bytes] = []

    def handle(request: httpx.Request) -> httpx.Response:
        bodies.append(request.content)
        return httpx.Response(200, json={"text": "Salom", "language_code": "uzb"})

    provider = adapter(handle, stt_model="scribe_v3")
    auto = await provider.transcribe(b"RIFFaudio", "audio/wav", "speech", None)
    assert auto.language == "uz"  # Scribe's "uzb" comes back as Hamroh's "uz"
    russian = await provider.transcribe(b"RIFFaudio", "audio/wav", "speech", "ru")
    assert russian.text == "Salom"

    def field(body: bytes, name: str) -> list[str]:
        marker = f'name="{name}"\r\n\r\n'.encode()
        return [part.split(b"\r\n", 1)[0].decode() for part in body.split(marker)[1:]]

    assert field(bodies[0], "language_code") == ["uzb"]  # no hint: Uzbek leads
    assert field(bodies[0], "secondary_language_codes") == ["eng", "rus"]
    assert field(bodies[1], "language_code") == ["rus"]
    assert field(bodies[1], "secondary_language_codes") == ["uzb", "eng"]
    assert field(bodies[1], "numbers_format") == ["digits"]


async def test_older_scribe_gets_no_v3_only_fields() -> None:
    bodies: list[bytes] = []

    def handle(request: httpx.Request) -> httpx.Response:
        bodies.append(request.content)
        return httpx.Response(200, json={"text": "Hello"})

    provider = adapter(handle, stt_model="scribe_v2")
    assert (await provider.transcribe(b"RIFFaudio", "audio/wav", "speech", None)).language is None
    assert b"secondary_language_codes" not in bodies[0] and b"numbers_format" not in bodies[0]
    assert b'name="language_code"' not in bodies[0]


async def test_eleven_v3_is_told_the_language_but_multilingual_v2_is_not() -> None:
    bodies: list[dict[str, str]] = []

    def handle(request: httpx.Request) -> httpx.Response:
        bodies.append(json.loads(request.content))
        return httpx.Response(200, content=b"ID3audio", headers={"content-type": "audio/mpeg"})

    provider = adapter(
        handle,
        languages=["uz", "en"],
        voice_ids={"uz": "uz_voice"},
        tts_models={"uz": "eleven_v3"},
    )
    await provider.synthesize("Assalomu alaykum", "uz")
    await provider.synthesize("Hello", "en")
    assert bodies[0] == {"text": "Assalomu alaykum", "model_id": "eleven_v3", "language_code": "uz"}
    assert bodies[1] == {"text": "Hello", "model_id": "eleven_multilingual_v2"}


def test_defaults_speak_uzbek_with_eleven_v4_and_listen_with_scribe_v3() -> None:
    conf = Settings(
        _env_file=None,
        ELEVENLABS_API_KEY="fixture-secret",
        EZO_VOICE_PROVIDERS="elevenlabs",
        EZO_ELEVENLABS_VOICE_ID_UZ="uz_voice",
        EZO_ELEVENLABS_VOICE_ID_EN="en_voice",
        EZO_ELEVENLABS_VOICE_ID_RU="ru_voice",
    )  # type: ignore[call-arg]
    provider = build_voice_service(conf).tts[0]
    assert isinstance(provider, ElevenLabsProvider)
    assert provider.stt_model == "scribe_v3"
    assert all(provider.supports_language(lang) for lang in ("uz", "en", "ru"))
    assert provider.model_for("uz") == "eleven_v4"
    assert provider.model_for("ru") == "eleven_multilingual_v2"


async def test_refusal_logs_status_and_short_code_but_not_text(
    caplog: pytest.LogCaptureFixture,
) -> None:
    def handle(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            402,
            json={"detail": {"status": "paid_plan_required", "message": "fixture-secret private"}},
        )

    with (
        caplog.at_level("WARNING", logger="ezo_api.voice.elevenlabs"),
        pytest.raises(VoiceError) as caught,
    ):
        await adapter(handle).synthesize("Hello", "en")
    assert caught.value.kind == "unavailable"
    assert "HTTP 402 (paid_plan_required)" in caplog.text
    assert "text-to-speech" in caplog.text
    assert "fixture-secret" not in caplog.text and "reviewed_voice" not in caplog.text


async def test_refusal_with_free_text_code_logs_a_dash(caplog: pytest.LogCaptureFixture) -> None:
    def handle(request: httpx.Request) -> httpx.Response:
        return httpx.Response(400, json={"detail": {"status": "Bad thing: fixture-secret"}})

    with (
        caplog.at_level("WARNING", logger="ezo_api.voice.elevenlabs"),
        pytest.raises(VoiceError),
    ):
        await adapter(handle).synthesize("Hello", "en")
    assert "HTTP 400 (-)" in caplog.text and "fixture-secret" not in caplog.text


async def test_uzbek_refused_with_its_language_code_is_spoken_without_it() -> None:
    bodies: list[dict[str, str]] = []

    def handle(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        bodies.append(body)
        if "language_code" in body:
            return httpx.Response(400, json={"detail": {"status": "unsupported_language"}})
        return httpx.Response(200, content=b"ID3audio", headers={"content-type": "audio/mpeg"})

    provider = adapter(
        handle, languages=["uz"], voice_ids={"uz": "uz_voice"}, tts_models={"uz": "eleven_v3"}
    )
    assert (await provider.synthesize("Salom", "uz")).data == b"ID3audio"
    assert [body.get("language_code") for body in bodies] == ["uz", None]
    assert bodies[1]["model_id"] == "eleven_v3" and bodies[1]["text"] == "Salom"


async def test_other_refusals_are_not_retried() -> None:
    calls = 0

    def handle(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(402, json={"detail": {"status": "paid_plan_required"}})

    provider = adapter(
        handle, languages=["uz"], voice_ids={"uz": "uz_voice"}, tts_models={"uz": "eleven_v3"}
    )
    with pytest.raises(VoiceError) as caught:
        await provider.synthesize("Salom", "uz")
    assert caught.value.kind == "unavailable" and calls == 1
