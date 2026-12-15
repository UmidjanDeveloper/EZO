"""Ordered voice providers with fallback."""

from __future__ import annotations

import logging
import time
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, field
from typing import TypeVar

from ezo_api.providers.limits import CallBudget, UsageLimitError
from ezo_api.settings import Settings
from ezo_api.voice.base import (
    SpeechAudio,
    SpeechToTextProvider,
    TextToSpeechProvider,
    Transcript,
    VoiceError,
)
from ezo_api.voice.elevenlabs import ElevenLabsProvider
from ezo_api.voice.meeting import MeetingTranscript, Segment
from ezo_api.voice.openai_audio import OpenAIAudioProvider

logger = logging.getLogger(__name__)
T = TypeVar("T")
P = TypeVar("P", SpeechToTextProvider, TextToSpeechProvider)
AudioProvider = SpeechToTextProvider | TextToSpeechProvider


@dataclass(slots=True)
class VoiceAttempt:
    provider: str
    ok: bool
    kind: str | None = None
    message: str | None = None


class AllVoiceProvidersFailedError(Exception):
    def __init__(self, attempts: list[VoiceAttempt]) -> None:
        self.attempts = attempts
        super().__init__("; ".join(a.message or a.provider for a in attempts))


@dataclass(slots=True)
class VoiceResult[T]:
    value: T
    attempts: list[VoiceAttempt] = field(default_factory=list)


COOL_AFTER = 3
"""Consecutive failures after which a provider is rested and the next one answers at once."""
COOL_SECONDS = 60.0
AUTH_COOL_SECONDS = 600.0
"""A refused key will not fix itself in a minute."""


@dataclass(slots=True)
class ProviderHealth:
    failures: int = 0
    until: float = 0.0
    last_kind: str | None = None


class VoiceService:
    """Providers in order. One that keeps failing is rested for a while (per process), so
    a voice reply starts from the next provider instead of waiting for a dead one first;
    a rested provider is still tried as a last resort when every other one fails."""

    def __init__(
        self,
        stt: Sequence[SpeechToTextProvider] = (),
        tts: Sequence[TextToSpeechProvider] = (),
        *,
        budget: CallBudget | None = None,
        max_text: int = 4000,
        max_audio: int = 10 * 1024 * 1024,
    ) -> None:
        self.budget, self.max_text, self.max_audio = budget, max_text, max_audio
        self.stt = list(stt)
        self.tts = list(tts)
        self._health: dict[str, ProviderHealth] = {}
        self.clock: Callable[[], float] = time.monotonic

    def _resting(self, name: str) -> bool:
        health = self._health.get(name)
        return health is not None and health.until > self.clock()

    def _record(self, name: str, kind: str | None) -> None:
        health = self._health.setdefault(name, ProviderHealth())
        if kind is None:
            health.failures, health.until, health.last_kind = 0, 0.0, None
            return
        if kind == "bad_audio":
            return  # the recording was the problem, not the provider
        health.failures += 1
        health.last_kind = kind
        if kind == "auth":
            health.until = self.clock() + AUTH_COOL_SECONDS
        elif health.failures >= COOL_AFTER:
            health.until = self.clock() + COOL_SECONDS

    def health(self) -> dict[str, dict[str, object]]:
        """Each provider's state for the status page: ok, or resting and for how long."""
        now = self.clock()
        names = dict.fromkeys([*(p.name for p in self.stt), *(p.name for p in self.tts)])
        report: dict[str, dict[str, object]] = {}
        for name in names:
            health = self._health.get(name, ProviderHealth())
            resting = health.until > now
            report[name] = {
                "state": "resting" if resting else "ok",
                "failures": health.failures,
                "retry_in": round(health.until - now) if resting else 0,
                "last_error": health.last_kind,
            }
        return report

    async def _first_working(
        self, providers: Sequence[P], call: Callable[[P], Awaitable[T]]
    ) -> VoiceResult[T]:
        attempts: list[VoiceAttempt] = []
        # Ready providers first, in their order; a resting one only as the last resort.
        order = sorted(range(len(providers)), key=lambda i: self._resting(providers[i].name))
        for index in order:
            provider = providers[index]
            try:
                if self.budget is None:
                    value = await call(provider)
                else:
                    try:
                        async with self.budget.admit():
                            value = await call(provider)
                    except UsageLimitError:
                        raise VoiceError("rate_limit", "Voice call budget exhausted.") from None
                    except TimeoutError:
                        raise VoiceError("timeout", "Voice operation deadline exceeded.") from None
            except VoiceError as exc:
                logger.warning("Voice provider %s failed: %s", provider.name, exc.kind)
                self._record(provider.name, exc.kind)
                attempts.append(VoiceAttempt(provider.name, False, exc.kind, exc.message))
                if exc.kind == "bad_audio":
                    break  # the recording itself is the problem; another provider won't help
                continue
            self._record(provider.name, None)
            attempts.append(VoiceAttempt(provider.name, True))
            return VoiceResult(value, attempts)
        raise AllVoiceProvidersFailedError(attempts)

    async def transcribe(
        self, audio: bytes, mime_type: str, filename: str, language: str | None
    ) -> VoiceResult[Transcript]:
        if not audio or len(audio) > self.max_audio:
            raise AllVoiceProvidersFailedError(
                [VoiceAttempt("limits", False, "bad_audio", "Audio size limit exceeded.")]
            )
        return await self._first_working(
            self.stt, lambda p: p.transcribe(audio, mime_type, filename, language)
        )

    async def transcribe_meeting(
        self,
        audio: bytes,
        mime_type: str,
        filename: str,
        language: str | None,
        speakers: int | None,
    ) -> VoiceResult[MeetingTranscript]:
        """A meeting by speaker from a provider that can tell voices apart (ElevenLabs
        Scribe); otherwise the plain transcript as one speaker's text, marked undiarized."""
        if not audio or len(audio) > self.max_audio:
            raise AllVoiceProvidersFailedError(
                [VoiceAttempt("limits", False, "bad_audio", "Audio size limit exceeded.")]
            )
        diarizing = [p for p in self.stt if _diarizes(p)]
        attempts: list[VoiceAttempt] = []
        if diarizing:
            try:
                result = await self._first_working(
                    diarizing,
                    lambda p: getattr(p, "transcribe_meeting")(  # noqa: B009
                        audio, mime_type, language, speakers
                    ),
                )
                return result
            except AllVoiceProvidersFailedError as exc:
                attempts = exc.attempts
                if any(a.kind == "bad_audio" for a in attempts):
                    raise
        others = [p for p in self.stt if not _diarizes(p)]
        if not others:
            raise AllVoiceProvidersFailedError(
                attempts or [VoiceAttempt("none", False, "unavailable", "No speech-to-text.")]
            )
        plain = await self._first_working(
            others, lambda p: p.transcribe(audio, mime_type, filename, language)
        )
        transcript = plain.value
        return VoiceResult(
            MeetingTranscript(
                [Segment("speaker_0", transcript.text)] if transcript.text else [],
                transcript.language,
                transcript.provider,
                diarized=False,
            ),
            attempts + plain.attempts,
        )

    async def synthesize(
        self, text: str, language: str | None, *, provider: str | None = None
    ) -> VoiceResult[SpeechAudio]:
        if not text.strip() or len(text) > self.max_text:
            raise AllVoiceProvidersFailedError(
                [VoiceAttempt("limits", False, "bad_audio", "Speech text limit exceeded.")]
            )
        # A provider that says up front it cannot speak this language (ElevenLabs for an
        # unverified language) is skipped without an HTTP call; the next one (OpenAI) speaks.
        selected = [p for p in self.tts if provider is None or p.name == provider]
        able = [p for p in selected if _supports(p, language)]
        skipped = [
            VoiceAttempt(p.name, False, "unavailable", f"{p.name} is not verified for {language}.")
            for p in selected
            if not _supports(p, language)
        ]
        if not able:
            raise AllVoiceProvidersFailedError(
                skipped or [VoiceAttempt("none", False, "unavailable", "No voice provider.")]
            )
        result = await self._first_working(able, lambda p: p.synthesize(text, language))
        result.attempts = skipped + result.attempts
        return result


def _diarizes(provider: SpeechToTextProvider) -> bool:
    """Can tell the voices of a meeting apart (ElevenLabs Scribe)."""
    return callable(getattr(provider, "transcribe_meeting", None))


def _supports(provider: TextToSpeechProvider, language: str | None) -> bool:
    check = getattr(provider, "supports_language", None)
    return bool(check(language)) if callable(check) else True


def build_voice_service(settings: Settings) -> VoiceService:
    """Providers in the order of EZO_VOICE_PROVIDERS ("auto" = VoiceStudio, ElevenLabs, OpenAI)."""
    available: dict[str, OpenAIAudioProvider | ElevenLabsProvider] = {}
    if settings.voicestudio_url:
        key = (
            settings.voicestudio_api_key.get_secret_value() if settings.voicestudio_api_key else ""
        )
        available["voicestudio"] = OpenAIAudioProvider(
            "voicestudio",
            api_key=key or "not-needed",  # VoiceStudio on loopback/internal network needs no key
            base_url=settings.voicestudio_url.rstrip("/") + "/v1",
            stt_model="whisper-1",
            tts_model="tts-1",
            voice=settings.voicestudio_voice,
            send_language_to_tts=True,
            timeout=settings.voice_timeout_seconds,
            max_audio=settings.voice_max_audio_mb * 1024 * 1024,
        )
    if settings.elevenlabs_api_key:
        available["elevenlabs"] = ElevenLabsProvider(
            settings.elevenlabs_api_key.get_secret_value(),
            voice_id=settings.elevenlabs_voice_id,
            stt_model=settings.elevenlabs_stt_model,
            tts_model=settings.elevenlabs_tts_model,
            languages=settings.elevenlabs_tts_languages,
            timeout=settings.voice_timeout_seconds,
            max_audio=settings.voice_max_audio_mb * 1024 * 1024,
            max_text=settings.voice_max_text_chars,
            voice_ids={
                "uz": settings.elevenlabs_voice_id_uz,
                "en": settings.elevenlabs_voice_id_en,
                "ru": settings.elevenlabs_voice_id_ru,
            },
            tts_models={
                "uz": settings.elevenlabs_tts_model_uz,
                "en": settings.elevenlabs_tts_model_en,
                "ru": settings.elevenlabs_tts_model_ru,
            },
        )
    if settings.openai_api_key:
        available["openai"] = OpenAIAudioProvider(
            "openai",
            api_key=settings.openai_api_key.get_secret_value(),
            base_url=settings.openai_base_url,
            stt_model=settings.openai_stt_model,
            tts_model=settings.openai_tts_model,
            voice=settings.openai_tts_voice,
            steerable=settings.openai_tts_model.startswith("gpt-4o"),
            spelling_prompt=True,
            timeout=settings.voice_timeout_seconds,
            max_audio=settings.voice_max_audio_mb * 1024 * 1024,
        )
    order = (
        ["voicestudio", "elevenlabs", "openai"]
        if settings.voice_providers == ["auto"]
        else settings.voice_providers
    )
    chosen = [available[name] for name in order if name in available]
    return VoiceService(
        stt=chosen,
        tts=[
            p for p in chosen if not isinstance(p, ElevenLabsProvider) or p.voice_id or p.voice_ids
        ],
        budget=CallBudget(
            settings.voice_calls_per_day, settings.voice_concurrency, settings.voice_timeout_seconds
        ),
        max_text=settings.voice_max_text_chars,
        max_audio=settings.voice_max_audio_mb * 1024 * 1024,
    )
