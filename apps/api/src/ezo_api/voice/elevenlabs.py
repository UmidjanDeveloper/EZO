"""Bounded ElevenLabs REST adapter; server-only credentials, no SDK dependency.

STT and TTS are separate capabilities. TTS needs an explicitly selected voice.
A language is advertised only after the operator verifies their model supports it; the
voice and the model may differ per language (EZO_ELEVENLABS_VOICE_ID_UZ/_EN/_RU,
EZO_ELEVENLABS_TTS_MODEL_UZ/_EN/_RU), each falling back to the single setting.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
from typing import Any

import httpx

from ezo_api.voice.base import (
    SpeechAudio,
    SpeechToTextProvider,
    TextToSpeechProvider,
    Transcript,
    VoiceError,
    VoiceErrorKind,
)
from ezo_api.voice.meeting import MeetingTranscript, segments_from_words

# Hamroh's languages as Scribe language codes (ISO 639-3), and back.
STT_LANGUAGES = {"uz": "uzb", "en": "eng", "ru": "rus"}
_FROM_STT = {code: key for key, code in STT_LANGUAGES.items()}

logger = logging.getLogger(__name__)


class _Refused(VoiceError):
    """A non-200 answer, with ElevenLabs' short error code ("-" when it gave none)."""

    def __init__(self, kind: VoiceErrorKind, code: str, status: int = 0) -> None:
        super().__init__(kind, "ElevenLabs could not complete this request.")
        self.code = code
        self.status = status


RETRY_PAUSE = 0.35
"""Seconds before the one retry of a passing failure (HTTP 429/5xx, a dropped connection)."""


def _transient(error: VoiceError) -> bool:
    if isinstance(error, _Refused):
        return error.status == 429 or error.status >= 500
    return error.kind == "unavailable"  # the connection itself failed


def _error_code(body: bytes) -> str:
    """ElevenLabs' short machine code (e.g. "paid_plan_required"), never its free text."""
    try:
        detail = json.loads(body).get("detail")
        code = detail.get("status") or detail.get("code") if isinstance(detail, dict) else None
    except (ValueError, AttributeError):
        return "-"
    return code if isinstance(code, str) and re.fullmatch(r"[a-z0-9_]{1,64}", code) else "-"


class ElevenLabsProvider(SpeechToTextProvider, TextToSpeechProvider):
    name = "elevenlabs"

    def __init__(
        self,
        api_key: str,
        *,
        voice_id: str,
        stt_model: str,
        tts_model: str,
        languages: list[str],
        timeout: float,
        max_audio: int,
        max_text: int,
        transport: httpx.AsyncBaseTransport | None = None,
        voice_ids: dict[str, str] | None = None,
        tts_models: dict[str, str] | None = None,
    ) -> None:
        for identifier in (stt_model, tts_model, *(tts_models or {}).values()):
            if identifier and not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", identifier):
                raise ValueError("Invalid ElevenLabs model identifier")
        for identifier in (voice_id, *(voice_ids or {}).values()):
            if identifier and not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", identifier):
                raise ValueError("Invalid ElevenLabs voice identifier")
        self._key, self.voice_id = api_key, voice_id
        self.voice_ids = {k: v for k, v in (voice_ids or {}).items() if v}
        self.tts_models = {k: v for k, v in (tts_models or {}).items() if v}
        self.stt_model, self.tts_model, self.languages = stt_model, tts_model, languages
        self.timeout, self.max_audio, self.max_text = timeout, max_audio, max_text
        self.transport = transport

    async def _request(self, path: str, limit: int, **kwargs: Any) -> tuple[bytes, str]:
        """One call, retried once after a short pause when the failure is passing (a busy
        or restarting service, a dropped connection); never after a timeout, a refused key
        or a bad request, which a second try would only repeat more slowly."""
        try:
            return await self._request_once(path, limit, **kwargs)
        except VoiceError as error:
            if not _transient(error):
                raise
            logger.info("ElevenLabs %s: passing failure, one retry", path.split("/")[2])
            await asyncio.sleep(RETRY_PAUSE)
            return await self._request_once(path, limit, **kwargs)

    async def _request_once(self, path: str, limit: int, **kwargs: Any) -> tuple[bytes, str]:
        try:
            async with asyncio.timeout(self.timeout):
                async with (
                    httpx.AsyncClient(
                        base_url="https://api.elevenlabs.io",
                        headers={"xi-api-key": self._key, "Accept-Encoding": "identity"},
                        timeout=httpx.Timeout(self.timeout, connect=10),
                        follow_redirects=False,
                        transport=self.transport,
                    ) as client,
                    client.stream("POST", path, **kwargs) as response,
                ):
                    if response.status_code != 200:
                        small = bytearray()
                        async for chunk in response.aiter_bytes(chunk_size=4096):
                            small.extend(chunk)
                            if len(small) > 4096:
                                break
                        # Status and ElevenLabs' short code only: enough to tell a bad voice,
                        # plan limit or quota apart, without echoing text or credentials.
                        code = _error_code(bytes(small[:4096]))
                        logger.warning(
                            "ElevenLabs %s answered HTTP %s (%s)",
                            path.split("/")[2],
                            response.status_code,
                            code,
                        )
                        kind: VoiceErrorKind = (
                            "auth"
                            if response.status_code in (401, 403)
                            else "rate_limit"
                            if response.status_code == 429
                            else "unavailable"
                        )
                        raise _Refused(kind, code, response.status_code)
                    if response.headers.get("content-encoding", "identity") != "identity":
                        raise VoiceError("failed", "ElevenLabs returned unsupported encoding.")
                    data = bytearray()
                    async for chunk in response.aiter_bytes():
                        if len(data) + len(chunk) > limit:
                            raise VoiceError("failed", "ElevenLabs response size limit exceeded.")
                        data.extend(chunk)
                    return bytes(data), response.headers.get("content-type", "").split(";")[0]
        except (TimeoutError, httpx.TimeoutException):
            raise VoiceError("timeout", "ElevenLabs deadline exceeded.") from None
        except httpx.HTTPError:
            raise VoiceError("unavailable", "ElevenLabs cannot be reached.") from None

    async def transcribe(
        self, audio: bytes, mime_type: str, filename: str, language: str | None
    ) -> Transcript:
        if not audio or len(audio) > self.max_audio:
            raise VoiceError("bad_audio", "Recording exceeds the configured audio limit.")
        # Filenames come from sniff_audio at the API boundary, not client paths.
        fields: dict[str, str | list[str]] = {
            "model_id": self.stt_model,
            "tag_audio_events": "false",
            "diarize": "false",
        }
        if self.stt_model.startswith("scribe_v3"):
            # Scribe v3 can be told which languages to expect: Hamroh's three. Without this an
            # Uzbek sentence is easily heard as Turkish or Kazakh. With no hint, Uzbek leads.
            primary = language if language in STT_LANGUAGES else "uz"
            fields["language_code"] = STT_LANGUAGES[primary]
            fields["secondary_language_codes"] = [
                code for key, code in STT_LANGUAGES.items() if key != primary
            ]
            fields["numbers_format"] = "digits"
        elif language:
            fields["language_code"] = STT_LANGUAGES.get(language, language)
        data, mime = await self._request(
            "/v1/speech-to-text", 256_000, data=fields, files={"file": ("speech", audio, mime_type)}
        )
        try:
            if mime != "application/json":
                raise ValueError
            result = httpx.Response(200, content=data).json()
            text = result.get("text")
            if not isinstance(text, str) or not text.strip():
                raise ValueError
            detected = result.get("language_code")
            heard = (
                _FROM_STT.get(detected, detected)
                if isinstance(detected, str) and detected
                else language
            )
            return Transcript(text.strip(), heard, self.name)
        except (ValueError, AttributeError):
            raise VoiceError("failed", "ElevenLabs returned an invalid transcript.") from None

    async def transcribe_meeting(
        self, audio: bytes, mime_type: str, language: str | None, num_speakers: int | None
    ) -> MeetingTranscript:
        """A whole meeting with each word labelled by speaker (Scribe diarization)."""
        if not audio or len(audio) > self.max_audio:
            raise VoiceError("bad_audio", "Recording exceeds the configured audio limit.")
        fields: dict[str, str | list[str]] = {
            "model_id": self.stt_model,
            "tag_audio_events": "false",
            "diarize": "true",
            "timestamps_granularity": "word",
        }
        if num_speakers:
            fields["num_speakers"] = str(num_speakers)
        if language:
            fields["language_code"] = STT_LANGUAGES.get(language, language)
        data, mime = await self._request(
            "/v1/speech-to-text",
            8_000_000,
            data=fields,
            files={"file": ("meeting", audio, mime_type)},
        )
        try:
            if mime != "application/json":
                raise ValueError
            result = httpx.Response(200, content=data).json()
            words = result.get("words")
            if not isinstance(words, list):
                raise ValueError
            detected = result.get("language_code")
            heard = _FROM_STT.get(detected, detected) if isinstance(detected, str) else language
            return MeetingTranscript(
                segments_from_words(w for w in words if isinstance(w, dict)),
                heard,
                self.name,
                diarized=True,
            )
        except (ValueError, AttributeError, TypeError):
            raise VoiceError("failed", "ElevenLabs returned an invalid transcript.") from None

    def voice_for(self, language: str | None) -> str:
        """The voice for a language, else the default voice ('' when none is configured)."""
        return (self.voice_ids.get(language) if language else None) or self.voice_id

    def model_for(self, language: str | None) -> str:
        return (self.tts_models.get(language) if language else None) or self.tts_model

    def supports_language(self, language: str | None) -> bool:
        """True when this language was verified by the operator AND has a voice."""
        if not self.voice_for(language):
            return False
        return language is None or language in self.languages

    def _tts_body(self, text: str, language: str | None) -> dict[str, str]:
        model = self.model_for(language)
        body = {"text": text, "model_id": model}
        # Naming the language keeps short Uzbek replies from being read with another
        # language's accent. Multilingual v2 does not take the field.
        if language and not model.startswith("eleven_multilingual_v2"):
            body["language_code"] = language
        return body

    async def synthesize(self, text: str, language: str | None) -> SpeechAudio:
        voice = self.voice_for(language)
        if not voice:
            raise VoiceError("unavailable", "ElevenLabs TTS needs a configured voice.")
        if language and language not in self.languages:
            raise VoiceError("unavailable", "This ElevenLabs model language has not been verified.")
        if not text.strip() or len(text) > self.max_text:
            raise VoiceError("bad_audio", "Speech text exceeds the configured limit.")
        body = self._tts_body(text, language)
        try:
            data, mime = await self._request(
                "/v1/text-to-speech/" + voice,
                self.max_audio,
                params={"output_format": "mp3_44100_128"},
                json=body,
            )
        except _Refused as refused:
            # Some voices/models refuse an explicit language code they otherwise speak
            # (seen in production for Uzbek on Eleven v3). Without the code the model
            # takes the language from the text itself, so ask once more without it.
            if refused.code != "unsupported_language" or "language_code" not in body:
                raise
            body.pop("language_code")
            data, mime = await self._request(
                "/v1/text-to-speech/" + voice,
                self.max_audio,
                params={"output_format": "mp3_44100_128"},
                json=body,
            )
        if mime != "audio/mpeg" or not data:
            raise VoiceError("failed", "ElevenLabs returned invalid audio.")
        return SpeechAudio(data, mime, self.name)
