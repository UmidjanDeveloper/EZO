"""Server-side speech: transcribe a recording, read text aloud.

Audio is handled in memory only: it is never written to disk, the database or
the logs. Only the text transcript becomes part of the conversation (sent by the
client as a normal chat message).
"""

from __future__ import annotations

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import select

from ezo_api.api.deps import CurrentUser, ServicesDep, SessionDep, rate_limit
from ezo_api.api.routes.chat import run_chat
from ezo_api.core.ezo_core import make_title
from ezo_api.core.intent import Intent, classify_intent
from ezo_api.core.language import DEFAULT_LANGUAGE, Language, as_language, detect_language
from ezo_api.core.web_routing import route_web
from ezo_api.db.base import utcnow
from ezo_api.db.models import Conversation, Memory, Message, User
from ezo_api.dispatch import intent as dispatch_intent
from ezo_api.memory.consent import memory_policy
from ezo_api.memory.model_extraction import extract_with_model
from ezo_api.memory.service import MemoryService
from ezo_api.schemas.api import ChatIn
from ezo_api.schemas.voice import (
    RealtimeElevenLabsIn,
    RealtimeElevenLabsOut,
    RealtimeGeminiIn,
    RealtimeGeminiOut,
    RealtimeHangupIn,
    RealtimeOpenAIIn,
    RealtimeOpenAIOut,
    RealtimeSpeakIn,
    RealtimeToolIn,
    RealtimeToolOut,
    RealtimeTurnIn,
    RealtimeTurnOut,
    SpeakIn,
    TranscriptOut,
    VoiceAttemptOut,
    VoiceStatusOut,
)
from ezo_api.security import step_up
from ezo_api.security.audit import audit
from ezo_api.translation.translit import detect_script, to_latin
from ezo_api.voice import meeting
from ezo_api.voice.audio import sniff_audio
from ezo_api.voice.realtime import TOOL_NAME, RealtimeError, SessionClaims, instructions
from ezo_api.voice.service import AllVoiceProvidersFailedError, VoiceAttempt

router = APIRouter(prefix="/api/voice", tags=["voice"])

NOT_CONFIGURED_HINT = (
    "Add OPENAI_API_KEY or ELEVENLABS_API_KEY (TTS needs EZO_ELEVENLABS_VOICE_ID), "
    "or run VoiceStudio and set VOICESTUDIO_URL. "
    "Until then Hamroh uses the browser's own speech features."
)


def _attempts(attempts: list[VoiceAttempt]) -> list[VoiceAttemptOut]:
    return [
        VoiceAttemptOut(provider=a.provider, ok=a.ok, kind=a.kind, message=a.message)
        for a in attempts
    ]


def _not_configured(what: str) -> HTTPException:
    return HTTPException(
        503,
        detail={
            "code": "voice_not_configured",
            "message": f"No server {what} provider is configured.",
            "hint": NOT_CONFIGURED_HINT,
        },
    )


def _all_failed(exc: AllVoiceProvidersFailedError) -> HTTPException:
    bad_audio = any(a.kind == "bad_audio" for a in exc.attempts)
    return HTTPException(
        422 if bad_audio else 502,
        detail={
            "code": "bad_audio" if bad_audio else "voice_failed",
            "message": "The recording could not be understood."
            if bad_audio
            else "No voice provider could handle the request.",
            "hint": "Hamroh will use the browser's speech features instead."
            if not bad_audio
            else "",
            "attempts": [a.model_dump() for a in _attempts(exc.attempts)],
        },
    )


def heard_language(
    text: str, reported: str | None, requested: Language | None
) -> tuple[Language, str]:
    """The transcript's language (always uz, en or ru) and its display text.

    A provider's own detection wins when it names one of Hamroh's languages. Otherwise
    (no detection, or a near miss such as "turkish" for Uzbek speech) the words decide.
    Uzbek heard in Cyrillic is shown in Hamroh's Latin alphabet.
    """
    language = as_language(reported) or detect_language(text, requested or DEFAULT_LANGUAGE)
    if language == "uz" and detect_script(text) == "cyrillic":
        text = to_latin(text, apostrophe="modifier")
    return language, text


@router.get("/status", dependencies=[Depends(rate_limit("default"))])
async def voice_status(services: ServicesDep, _: CurrentUser) -> VoiceStatusOut:
    voice = services.voice
    live = services.realtime.providers
    return VoiceStatusOut(
        speech_to_text=[p.name for p in voice.stt],
        text_to_speech=[p.name for p in voice.tts],
        realtime=bool(live),
        realtime_providers=list(live),
        realtime_max_minutes=services.realtime.config.max_minutes,
        realtime_output_voice=services.realtime.config.output_voice,
        max_audio_mb=services.settings.voice_max_audio_mb,
        stores_audio=False,
        browser_fallback=True,
        health=voice.health(),
    )


@router.post("/transcribe", dependencies=[Depends(rate_limit("chat"))])
async def transcribe(
    services: ServicesDep,
    _: CurrentUser,
    audio: UploadFile = File(...),  # noqa: B008 (FastAPI dependency declaration)
    language: Literal["uz", "en", "ru"] | None = Form(default=None),
) -> TranscriptOut:
    if not services.voice.stt:
        raise _not_configured("speech-to-text")
    limit = services.settings.voice_max_audio_mb * 1024 * 1024
    data = await audio.read(limit + 1)
    if len(data) > limit:
        mb = services.settings.voice_max_audio_mb
        raise HTTPException(
            413,
            detail={"code": "too_large", "message": f"The recording is larger than {mb} MB."},
        )
    kind = sniff_audio(data)
    if kind is None:
        raise HTTPException(
            422,
            detail={
                "code": "bad_audio",
                "message": "The upload is not a supported audio recording.",
            },
        )
    try:
        result = await services.voice.transcribe(
            data, kind.mime_type, f"speech.{kind.extension}", language
        )
    except AllVoiceProvidersFailedError as exc:
        raise _all_failed(exc) from exc
    finally:
        del data  # never kept beyond this request
    transcript = result.value
    heard, text = heard_language(transcript.text, transcript.language, language)
    return TranscriptOut(
        text=text,
        language=heard,
        provider=transcript.provider,
        attempts=_attempts(result.attempts),
    )


class MeetingTextIn(BaseModel):
    text: str = Field(min_length=1, max_length=60_000)


@router.post("/meeting", dependencies=[Depends(rate_limit("chat"))])
async def meeting_transcript(
    services: ServicesDep,
    current: CurrentUser,
    session: SessionDep,
    audio: UploadFile = File(...),  # noqa: B008 (FastAPI dependency declaration)
    consent: bool = Form(False),
    speakers: int | None = Form(default=None, ge=1, le=meeting.MAX_SPEAKERS),
    language: Literal["uz", "en", "ru"] | None = Form(default=None),
) -> dict[str, object]:
    """A meeting recording split into speaker turns. Everyone recorded must have agreed;
    the audio is used for this request only and never stored."""
    if not consent:
        raise HTTPException(
            422,
            detail={
                "code": "consent_required",
                "message": "Yig'ilish qatnashchilari yozib olishga rozi bo'lishi kerak.",
            },
        )
    if not services.voice.stt:
        raise _not_configured("speech-to-text")
    limit = services.settings.voice_max_audio_mb * 1024 * 1024
    data = await audio.read(limit + 1)
    if len(data) > limit:
        mb = services.settings.voice_max_audio_mb
        raise HTTPException(
            413,
            detail={"code": "too_large", "message": f"The recording is larger than {mb} MB."},
        )
    kind = sniff_audio(data)
    if kind is None:
        raise HTTPException(
            422,
            detail={
                "code": "bad_audio",
                "message": "The upload is not a supported audio recording.",
            },
        )
    try:
        result = await services.voice.transcribe_meeting(
            data, kind.mime_type, f"meeting.{kind.extension}", language, speakers
        )
    except AllVoiceProvidersFailedError as exc:
        raise _all_failed(exc) from exc
    finally:
        del data  # never kept beyond this request
    found = result.value
    segments = [
        meeting.Segment(
            s.speaker, heard_language(s.text, found.language, language)[1], s.start, s.end
        )
        for s in found.segments
    ]
    audit(
        session,
        current.id,
        "voice.meeting_transcribe",
        "user",
        current.id,
        {"segments": len(segments), "diarized": found.diarized, "provider": found.provider},
    )
    await session.commit()
    return {
        "diarized": found.diarized,
        "language": found.language,
        "provider": found.provider,
        "segments": [s.as_dict() for s in segments],
        "speakers": meeting.speakers(segments),
        "attempts": [a.model_dump() for a in _attempts(result.attempts)],
    }


@router.post("/meeting/parse", dependencies=[Depends(rate_limit("default"))])
async def meeting_parse(body: MeetingTextIn, _: CurrentUser) -> dict[str, object]:
    """Speaker turns from a pasted transcript ("Ism: matn" lines); nothing is stored."""
    segments = meeting.parse_transcript(body.text)
    return {
        "diarized": len({s.speaker for s in segments}) > 1,
        "language": None,
        "provider": "text",
        "segments": [s.as_dict() for s in segments],
        "speakers": meeting.speakers(segments),
        "attempts": [],
    }


@router.post("/speak", dependencies=[Depends(rate_limit("chat"))])
async def speak(body: SpeakIn, services: ServicesDep, _: CurrentUser) -> Response:
    if not services.voice.tts:
        raise _not_configured("text-to-speech")
    try:
        result = await services.voice.synthesize(body.text, body.language)
    except AllVoiceProvidersFailedError as exc:
        raise _all_failed(exc) from exc
    audio = result.value
    return Response(
        content=audio.data,
        media_type=audio.mime_type,
        headers={"X-EZO-Voice-Provider": audio.provider, "Cache-Control": "no-store"},
    )


# ── Live speech-to-speech (voice/realtime.py) ──

MAX_TOOL_OUTPUT = 6000


def _realtime_error(exc: RealtimeError) -> HTTPException:
    return HTTPException(exc.status, detail={"code": exc.code, "message": exc.message})


def _start_session(services: ServicesDep, user_id: str) -> None:
    """Counts a new live session against the user's daily allowance (cost control)."""
    config = services.realtime.config
    services.daily_limiter.check(f"realtime:{user_id}", config.sessions_per_day)


async def _about_user(session: SessionDep, user: User) -> list[str]:
    """Profile memories the live voice may know (only when the user allows recall)."""
    if not memory_policy(user.preferences).recall:
        return []
    # An enrolled shared microphone is not assumed to be the account owner.
    # Personal recall stays in the Hamroh tool after the optional voice check.
    if (user.preferences or {}).get("_voice_profile"):
        return []
    rows = await session.scalars(
        select(Memory.content)
        .where(
            Memory.user_id == user.id,
            Memory.memory_type == "profile",
            Memory.sensitive.is_(False),
        )
        .order_by(Memory.importance.desc(), Memory.updated_at.desc())
        .limit(20)
    )
    return list(rows.all())


async def _live_conversation(
    session: SessionDep, user: User, conversation_id: uuid.UUID | None
) -> Conversation:
    if conversation_id is not None:
        row = await session.get(Conversation, conversation_id)
        if row is None or row.user_id != user.id:
            raise HTTPException(
                404, detail={"code": "conversation_not_found", "message": "Not found."}
            )
        return row
    row = Conversation(user_id=user.id, title="Live Talk")
    session.add(row)
    await session.flush()
    return row


def _bound_conversation(claims: SessionClaims, supplied: uuid.UUID | None) -> uuid.UUID | None:
    bound = uuid.UUID(claims.conversation_id) if claims.conversation_id else None
    if bound is not None and supplied is not None and bound != supplied:
        raise HTTPException(
            409,
            detail={
                "code": "live_conversation_mismatch",
                "message": "Start a new live session to switch conversations.",
            },
        )
    return bound or supplied


@router.post("/realtime/elevenlabs", dependencies=[Depends(rate_limit("chat"))])
async def realtime_elevenlabs(
    body: RealtimeElevenLabsIn, services: ServicesDep, current: CurrentUser, session: SessionDep
) -> RealtimeElevenLabsOut:
    """WebRTC: a short-lived conversation token for the owner's ElevenLabs agent."""
    if "elevenlabs" not in services.realtime.providers:
        raise _realtime_error(
            RealtimeError("not_configured", "The ElevenLabs agent is off.", status=503)
        )
    _start_session(services, str(current.id))
    conversation = await _live_conversation(session, current, body.conversation_id)
    try:
        conversation_token = await services.realtime.elevenlabs_connect()
    except RealtimeError as exc:
        raise _realtime_error(exc) from exc
    claims = SessionClaims(
        str(current.id), "elevenlabs", "", services.realtime.expires_at(), str(conversation.id)
    )
    await session.commit()
    return RealtimeElevenLabsOut(
        conversation_id=conversation.id,
        context=instructions(body.language, await _about_user(session, current)),
        conversation_token=conversation_token,
        token=services.realtime.sign(claims),
        max_seconds=services.realtime.config.max_minutes * 60,
    )


@router.post("/realtime/openai", dependencies=[Depends(rate_limit("chat"))])
async def realtime_openai(
    body: RealtimeOpenAIIn, services: ServicesDep, current: CurrentUser, session: SessionDep
) -> RealtimeOpenAIOut:
    """WebRTC: forward the browser's SDP offer with Hamroh's Uzbek session settings."""
    if "openai" not in services.realtime.providers:
        raise _realtime_error(
            RealtimeError("not_configured", "OpenAI Realtime is off.", status=503)
        )
    _start_session(services, str(current.id))
    conversation = await _live_conversation(session, current, body.conversation_id)
    try:
        answer, call_id = await services.realtime.openai_connect(
            body.sdp, body.language, await _about_user(session, current)
        )
    except RealtimeError as exc:
        raise _realtime_error(exc) from exc
    claims = SessionClaims(
        str(current.id), "openai", call_id, services.realtime.expires_at(), str(conversation.id)
    )
    await session.commit()
    return RealtimeOpenAIOut(
        conversation_id=conversation.id,
        sdp=answer,
        token=services.realtime.sign(claims),
        max_seconds=services.realtime.config.max_minutes * 60,
    )


@router.post("/realtime/gemini", dependencies=[Depends(rate_limit("chat"))])
async def realtime_gemini(
    body: RealtimeGeminiIn, services: ServicesDep, current: CurrentUser, session: SessionDep
) -> RealtimeGeminiOut:
    """WebSocket: a single-use Gemini Live token with Hamroh's settings locked into it."""
    if "gemini" not in services.realtime.providers:
        raise _realtime_error(RealtimeError("not_configured", "Gemini Live is off.", status=503))
    if services.realtime.config.output_voice == "elevenlabs":
        voice = next((p for p in services.voice.tts if p.name == "elevenlabs"), None)
        if voice is None or not getattr(voice, "supports_language", lambda _: True)(
            body.language or "uz"
        ):
            raise HTTPException(
                503,
                detail={
                    "code": "hybrid_voice_not_configured",
                    "message": "Gemini Live + ElevenLabs needs ELEVENLABS_API_KEY and a supported "
                    "EZO_ELEVENLABS_VOICE_ID (or _UZ). Agent ID is not a TTS voice ID.",
                },
            )
    _start_session(services, str(current.id))
    conversation = await _live_conversation(session, current, body.conversation_id)
    try:
        ws_url, setup = await services.realtime.gemini_connect(
            body.language, await _about_user(session, current), body.focus
        )
    except RealtimeError as exc:
        raise _realtime_error(exc) from exc
    claims = SessionClaims(
        str(current.id), "gemini", "", services.realtime.expires_at(), str(conversation.id)
    )
    await session.commit()
    return RealtimeGeminiOut(
        output_voice=services.realtime.config.output_voice,
        conversation_id=conversation.id,
        ws_url=ws_url,
        setup=setup,
        token=services.realtime.sign(claims),
        max_seconds=services.realtime.config.max_minutes * 60,
    )


# Phrase requests have their own HTTP bucket; VoiceService still enforces paid-call budgets.
@router.post("/realtime/speak", dependencies=[Depends(rate_limit("live-speech"))])
async def realtime_speak(
    body: RealtimeSpeakIn, services: ServicesDep, current: CurrentUser
) -> Response:
    """Gemini's output transcript, spoken ONLY by the configured ElevenLabs voice."""
    try:
        claims = services.realtime.read(body.token, user_id=str(current.id))
    except RealtimeError as exc:
        raise _realtime_error(exc) from exc
    if claims.provider != "gemini" or services.realtime.config.output_voice != "elevenlabs":
        raise HTTPException(
            409,
            detail={
                "code": "hybrid_voice_disabled",
                "message": "This session does not use ElevenLabs output.",
            },
        )
    try:
        result = await services.voice.synthesize(
            body.text,
            detect_language(body.text, body.language or DEFAULT_LANGUAGE),
            provider="elevenlabs",
        )
    except AllVoiceProvidersFailedError as exc:
        raise _all_failed(exc) from exc
    return Response(
        result.value.data,
        media_type=result.value.mime_type,
        headers={"X-EZO-Voice-Provider": "elevenlabs", "Cache-Control": "no-store"},
    )


@router.post("/realtime/tool", dependencies=[Depends(rate_limit("chat"))])
async def realtime_tool(
    body: RealtimeToolIn, services: ServicesDep, current: CurrentUser
) -> RealtimeToolOut:
    """The live voice's `ezo` tool: one ordinary chat turn for the signed-in user."""
    try:
        claims = services.realtime.read(body.token, user_id=str(current.id))
    except RealtimeError as exc:
        raise _realtime_error(exc) from exc
    conversation_id = _bound_conversation(claims, body.conversation_id)
    request = body.arguments.get("request")
    if body.name != TOOL_NAME or not isinstance(request, str) or not request.strip():
        return RealtimeToolOut(ok=False, output="Noma'lum asbob yoki bo'sh so'rov.")
    try:
        reply = await run_chat(
            ChatIn(
                message=request.strip()[: services.settings.max_message_chars],
                conversation_id=conversation_id,
                channel="voice",
                language_hint=body.language,
            ),
            services,
            current,
        )
    except HTTPException as exc:
        detail = exc.detail
        message = detail.get("message") if isinstance(detail, dict) else str(detail)
        return RealtimeToolOut(
            ok=False,
            output=f"Hamroh javob bera olmadi ({exc.status_code}): {message}. Bajarildi dema.",
            conversation_id=conversation_id,
        )
    return RealtimeToolOut(
        ok=True,
        output=reply.message.content[:MAX_TOOL_OUTPUT],
        conversation_id=reply.conversation_id,
        agent=reply.message.agent,
        dispatched=bool(reply.message.metadata.get("dispatches")),
        citations=reply.message.metadata.get("citations") or [],
        presentation=reply.message.metadata.get("presentation"),
    )


@router.post("/realtime/turn", dependencies=[Depends(rate_limit("default"))])
async def realtime_turn(
    body: RealtimeTurnIn, services: ServicesDep, current: CurrentUser, session: SessionDep
) -> RealtimeTurnOut:
    """One finished live-voice exchange, reported by the browser.

    The live voice answers small talk itself, so those words never reach Hamroh's chat
    pipeline. Here they are kept like typed turns: written into the open chat (unless
    the `ezo` tool already saved this turn) and read for facts about the user, which
    become memories under the same consent rules as typed chat.
    """
    try:
        claims = services.realtime.read(body.token, user_id=str(current.id))
    except RealtimeError as exc:
        raise _realtime_error(exc) from exc
    heard = " ".join(body.heard.split())[: services.settings.max_message_chars]
    said = body.said.strip()[:MAX_TOOL_OUTPUT]

    conversation_id = _bound_conversation(claims, body.conversation_id)

    # "Umiddan so'ra, nega ishlar sust?" is a Telegram order, never a question for the user
    # himself. When the live model answered it on its own, that wrong exchange is not kept
    # and the browser sends the user's words to the `ezo` tool instead.
    pass_to_tool = (
        bool(heard)
        and not body.tool_used
        and (
            dispatch_intent.wants_dispatch(heard)
            or classify_intent(heard).intent in (Intent.LEGAL_RESEARCH, Intent.DECISIONS)
            or route_web(heard).kind in ("web_search", "time_dependent")
        )
    )

    # The model read runs before any database work, so no pooled connection waits on it.
    policy = memory_policy(current.preferences)
    found = (
        await extract_with_model(services.router, heard)
        if heard
        and not pass_to_tool
        and policy.capture
        and services.settings.deployment_profile != "free-beta"
        and body.speaker_status not in ("unknown", "uncertain")
        else None
    )

    conversation: Conversation | None = None
    if conversation_id is not None:
        conversation = await session.get(Conversation, conversation_id)
        if conversation is None or conversation.user_id != current.id:
            raise HTTPException(
                404, detail={"code": "conversation_not_found", "message": "Not found."}
            )

    saved = False
    if heard and said and not body.tool_used and not pass_to_tool:
        if conversation is None:
            conversation = Conversation(user_id=current.id, title=make_title(heard))
            session.add(conversation)
            await session.flush()
        language = body.language or detect_language(heard)
        meta = {"channel": "voice", "live": claims.provider}
        session.add_all(
            [
                Message(
                    conversation_id=conversation.id,
                    role="user",
                    content=heard,
                    language=language,
                    meta=meta,
                ),
                Message(
                    conversation_id=conversation.id,
                    role="assistant",
                    content=said,
                    language=language,
                    agent="voice",
                    meta=meta,
                ),
            ]
        )
        conversation.updated_at = utcnow()
        conversation.archived_at = None
        saved = True

    created = 0
    if found is not None:
        capture = await MemoryService(session, services.memory_index).capture_from_message(
            current.id,
            heard,
            conversation.id if conversation else None,
            conversation.project_id if conversation else None,
            extra=found,
        )
        created = len(capture.created)
    await session.commit()
    return RealtimeTurnOut(
        conversation_id=conversation.id if conversation else None,
        saved=saved,
        memories_saved=created,
        pass_to_tool=pass_to_tool,
    )


@router.post("/realtime/hangup", status_code=204, dependencies=[Depends(rate_limit("default"))])
async def realtime_hangup(
    body: RealtimeHangupIn, services: ServicesDep, current: CurrentUser
) -> Response:
    """End a live session on the provider's side too (the browser has already closed)."""
    try:
        claims = services.realtime.read(body.token, user_id=str(current.id))
    except RealtimeError:
        return Response(status_code=204)  # expired or foreign: nothing to end
    if claims.provider == "openai" and claims.call_id:
        await services.realtime.openai_hangup(claims.call_id)
    return Response(status_code=204)


# Voice matching is opt-in, account-scoped and never grants access to an account.
@router.get("/speaker", dependencies=[Depends(rate_limit("default"))])
async def speaker_status(services: ServicesDep, current: CurrentUser) -> dict[str, object]:
    from ezo_api.voice import speakers

    profile = (current.preferences or {}).get(speakers.PROFILE_KEY) or {}
    return {
        "available": services.settings.speaker_recognition and speakers.available(),
        "enrolled": bool(profile.get("model") == speakers.MODEL),
        "name": profile.get("name") if profile.get("model") == speakers.MODEL else None,
        "experimental": True,
    }


async def _speaker_embedding(file: UploadFile, services: ServicesDep) -> list[float]:
    import asyncio

    from ezo_api.voice import speakers

    if not services.settings.speaker_recognition or not speakers.available():
        raise HTTPException(
            503,
            detail={
                "code": "speaker_unavailable",
                "message": "Local speaker encoder is not enabled.",
            },
        )
    data = await file.read(speakers.MAX_BYTES + 1)
    try:
        return await asyncio.to_thread(speakers.embed, data)
    except speakers.SpeakerError as exc:
        raise HTTPException(422, detail={"code": "speaker_sample", "message": str(exc)}) from exc
    except (ImportError, RuntimeError, OSError) as exc:
        raise HTTPException(
            503,
            detail={"code": "speaker_unavailable", "message": "Local voice model could not run."},
        ) from exc


@router.post("/speaker", dependencies=[Depends(rate_limit("chat"))])
async def enroll_speaker(
    request: Request,
    services: ServicesDep,
    current: CurrentUser,
    session: SessionDep,
    file: Annotated[UploadFile, File()],
    name: str = Form(..., min_length=1, max_length=80),
    consent: bool = Form(False),
) -> dict[str, object]:
    from ezo_api.voice import speakers

    if not consent:
        raise HTTPException(
            422,
            detail={"code": "consent_required", "message": "Voice profile consent is required."},
        )
    await step_up.require(session, current, services.settings, request)
    name = " ".join(name.split())
    if not name or len(name.split()) > 4 or any(not (c.isalpha() or c in " '-‘’ʻʼ") for c in name):
        raise HTTPException(
            422, detail={"code": "speaker_name", "message": "Enter a short personal name."}
        )
    vector = await _speaker_embedding(file, services)
    current.preferences = {
        **(current.preferences or {}),
        speakers.PROFILE_KEY: {
            "model": speakers.MODEL,
            "name": name.strip(),
            "embedding": vector,
            "consented_at": utcnow().isoformat(),
        },
    }
    audit(session, current.id, "voice.enroll", "user", current.id)
    await session.commit()
    return {"enrolled": True, "name": name.strip()}


@router.delete("/speaker", status_code=204, dependencies=[Depends(rate_limit("default"))])
async def forget_speaker(
    request: Request, current: CurrentUser, session: SessionDep, services: ServicesDep
) -> Response:
    from ezo_api.voice import speakers

    await step_up.require(session, current, services.settings, request)

    prefs = dict(current.preferences or {})
    prefs.pop(speakers.PROFILE_KEY, None)
    current.preferences = prefs
    audit(session, current.id, "voice.forget", "user", current.id)
    await session.commit()
    return Response(status_code=204)


@router.post("/speaker/verify", dependencies=[Depends(rate_limit("chat"))])
async def verify_speaker(
    response: Response,
    session: SessionDep,
    services: ServicesDep,
    current: CurrentUser,
    file: Annotated[UploadFile, File()],
    meeting: bool = Form(False),
    consent: bool = Form(False),
) -> dict[str, object]:
    from ezo_api.voice import speakers

    if meeting and not consent:
        raise HTTPException(
            422, detail={"code": "consent_required", "message": "Participant consent is required."}
        )
    response.headers["Cache-Control"] = "no-store"
    profile = (current.preferences or {}).get(speakers.PROFILE_KEY) or {}
    enrolled = profile.get("model") == speakers.MODEL
    if not enrolled and not meeting:
        return {"status": "not_enrolled", "name": None}
    vector = await _speaker_embedding(file, services)
    if meeting:
        audit(session, current.id, "voice.meeting_compare", "user", current.id)
        await session.commit()
    # Only the submitted guest sample can be returned, never the account template.
    if not enrolled:
        return {
            "status": "unknown",
            "name": None,
            "guest_sample": vector,
            "threshold": services.settings.speaker_threshold,
        }
    try:
        status = speakers.compare(
            profile.get("embedding"), vector, services.settings.speaker_threshold
        )
    except speakers.SpeakerError as exc:
        raise HTTPException(
            409, detail={"code": "speaker_profile", "message": "Re-enroll your voice profile."}
        ) from exc
    if meeting and status == "unknown":
        return {
            "status": status,
            "name": None,
            "guest_sample": vector,
            "threshold": services.settings.speaker_threshold,
        }
    return {"status": status, "name": profile["name"] if status == "recognized" else None}
