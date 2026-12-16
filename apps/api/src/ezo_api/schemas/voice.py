"""Schemas for the voice API. Mirrored in packages/shared/src/types.ts."""

from __future__ import annotations

import uuid
from typing import Any, Literal

from pydantic import BaseModel, Field


class VoiceAttemptOut(BaseModel):
    provider: str
    ok: bool
    kind: str | None = None
    message: str | None = None


class VoiceStatusOut(BaseModel):
    speech_to_text: list[str]
    text_to_speech: list[str]
    realtime: bool
    # Live speech-to-speech providers in the order to try ("gemini", "openai"); [] = off.
    realtime_providers: list[str] = Field(default_factory=list)
    realtime_max_minutes: int = 15
    realtime_output_voice: Literal["native", "elevenlabs"] = "native"
    max_audio_mb: int
    stores_audio: bool
    browser_fallback: bool
    health: dict[str, dict[str, object]] = Field(default_factory=dict)
    """Per provider: ok, or resting after repeated failures (and for how many seconds)."""


class TranscriptOut(BaseModel):
    text: str
    language: str | None
    provider: str
    attempts: list[VoiceAttemptOut]


class SpeakIn(BaseModel):
    text: str = Field(min_length=1, max_length=4000)
    language: Literal["uz", "en", "ru"] | None = None


VoiceLanguage = Literal["uz", "en", "ru"]


class RealtimeOpenAIIn(BaseModel):
    conversation_id: uuid.UUID | None = None
    sdp: str = Field(min_length=10, max_length=80_000)
    language: VoiceLanguage | None = None


class RealtimeOpenAIOut(BaseModel):
    conversation_id: uuid.UUID | None = None
    sdp: str
    token: str
    max_seconds: int


class RealtimeGeminiIn(BaseModel):
    conversation_id: uuid.UUID | None = None
    language: VoiceLanguage | None = None
    # Busy-room mode: less sensitive to distant voices (see gemini_setup).
    focus: bool = False


class RealtimeGeminiOut(BaseModel):
    output_voice: Literal["native", "elevenlabs"] = "native"
    conversation_id: uuid.UUID | None = None
    ws_url: str
    setup: dict[str, Any]
    token: str
    max_seconds: int


class RealtimeElevenLabsIn(BaseModel):
    conversation_id: uuid.UUID | None = None
    language: VoiceLanguage | None = None


class RealtimeElevenLabsOut(BaseModel):
    context: str = ""
    conversation_id: uuid.UUID | None = None
    conversation_token: str
    token: str
    max_seconds: int


class RealtimeToolIn(BaseModel):
    token: str = Field(min_length=10, max_length=2000)
    name: str = Field(max_length=80)
    arguments: dict[str, Any] = Field(default_factory=dict)
    conversation_id: uuid.UUID | None = None
    language: VoiceLanguage | None = None


class RealtimeToolOut(BaseModel):
    output: str
    ok: bool
    conversation_id: uuid.UUID | None = None
    # Which agent answered, and whether a Telegram message was prepared: the voice stage
    # lights that agent's brain while Hamroh speaks the answer.
    agent: str | None = None
    dispatched: bool = False
    citations: list[dict[str, Any]] = Field(default_factory=list)
    # Hamroh's structured result (an Atlas command: view, mahalla, indicator, verified
    # data, what is missing, the words to say): the screen and the voice use the same one.
    presentation: dict[str, Any] | None = None


class RealtimeTurnIn(BaseModel):
    token: str = Field(min_length=10, max_length=2000)
    heard: str = Field(default="", max_length=8000)
    said: str = Field(default="", max_length=20_000)
    tool_used: bool = False
    speaker_status: Literal["recognized", "unknown", "uncertain"] | None = None
    conversation_id: uuid.UUID | None = None
    language: VoiceLanguage | None = None


class RealtimeTurnOut(BaseModel):
    conversation_id: uuid.UUID | None = None
    saved: bool = False
    memories_saved: int = 0
    pass_to_tool: bool = False
    """The user gave a Telegram order ("Umiddan so'ra, ...") that the live model answered
    itself instead of passing it to the `ezo` tool: the browser passes it on now."""


class RealtimeSpeakIn(BaseModel):
    token: str = Field(min_length=10, max_length=2000)
    text: str = Field(min_length=1, max_length=500)
    language: VoiceLanguage | None = None


class RealtimeHangupIn(BaseModel):
    token: str = Field(min_length=10, max_length=2000)
