"""Application settings.

All configuration comes from environment variables (or a `.env` file in the
repository root). Secrets are never hardcoded: see `.env.example`.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import AliasChoices, Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

API_DIR = Path(__file__).resolve().parents[2]
"""The `apps/api` directory (or `/app` inside Docker)."""


def _env_files() -> tuple[Path, ...]:
    """`.env` in the repository root first, then `apps/api/.env` (later wins)."""
    candidates = [API_DIR / ".env"]
    if len(API_DIR.parents) >= 2:
        candidates.insert(0, API_DIR.parents[1] / ".env")
    return tuple(candidates)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=_env_files(),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    environment: Literal["development", "production", "test"] = Field(
        default="development", alias="EZO_ENV"
    )
    deployment_profile: Literal["full", "free-beta", "serverless"] = Field(
        default="full", alias="EZO_DEPLOYMENT_PROFILE"
    )
    """"serverless" (Vercel): every feature, but no in-process background loops. A cron call
    to /api/cron/tick (EZO_CRON_SECRET) runs the scheduler and Telegram reading instead."""
    cron_secret: SecretStr | None = Field(
        default=None, validation_alias=AliasChoices("EZO_CRON_SECRET", "CRON_SECRET")
    )
    storage_provider: Literal["local", "supabase"] = Field(
        default="local", alias="EZO_STORAGE_PROVIDER"
    )
    supabase_url: str = Field(default="", alias="EZO_SUPABASE_URL")
    supabase_storage_key: SecretStr | None = Field(default=None, alias="EZO_SUPABASE_STORAGE_KEY")
    supabase_storage_bucket: str = Field(default="ezo-private", alias="EZO_SUPABASE_STORAGE_BUCKET")
    storage_max_bytes: int = Field(
        default=5_000_000, ge=1, le=5_000_000, alias="EZO_STORAGE_MAX_BYTES"
    )
    log_level: str = Field(default="INFO", alias="EZO_LOG_LEVEL")

    database_url: str = Field(
        default="postgresql+psycopg://ezo:ezo@localhost:5432/ezo", alias="DATABASE_URL"
    )

    cors_origins: Annotated[list[str], NoDecode] = Field(
        default=["http://localhost:3000", "http://127.0.0.1:3000"], alias="EZO_CORS_ORIGINS"
    )

    # Authentication (see ezo_api/auth).
    auth_mode: Literal["local", "token"] = Field(default="local", alias="EZO_AUTH_MODE")
    api_token: SecretStr | None = Field(default=None, alias="EZO_API_TOKEN")
    owner_email: str = Field(default="owner@ezo.local", alias="EZO_OWNER_EMAIL")
    owner_name: str = Field(default="Owner", alias="EZO_OWNER_NAME")
    totp_keys: dict[str, SecretStr] = Field(default_factory=dict, alias="EZO_TOTP_KEYS", repr=False)

    @field_validator("totp_keys")
    @classmethod
    def validate_totp(cls, keys: dict[str, SecretStr]) -> dict[str, SecretStr]:
        from ezo_api.auth.totp import code

        for secret in keys.values():
            code(secret.get_secret_value(), 1)
        return {email.strip().lower(): secret for email, secret in keys.items()}

    admin_password: SecretStr | None = Field(default=None, alias="EZO_ADMIN_PASSWORD")
    """With EZO_AUTH_MODE=token: the administrator (EZO_OWNER_EMAIL) signs in on /login with
    this password. No sign-up and no setup key; changing it in the hosting settings resets it."""

    # Account emails (sign-up confirmation, password reset) over SMTP, e.g. a noreply@ mailbox
    # at the domain's mail host. Unset: sign-ups wait for the administrator's approval instead.
    smtp_host: str | None = Field(default=None, alias="EZO_SMTP_HOST")
    smtp_port: int = Field(default=465, ge=1, le=65535, alias="EZO_SMTP_PORT")
    smtp_user: str | None = Field(default=None, alias="EZO_SMTP_USER")
    smtp_password: SecretStr | None = Field(default=None, alias="EZO_SMTP_PASSWORD")
    email_from: str | None = Field(default=None, alias="EZO_EMAIL_FROM")
    """The sender, e.g. "Hamroh <noreply@987.uz>"; defaults to EZO_SMTP_USER."""

    # Model providers. Leave empty to disable a provider.
    openai_api_key: SecretStr | None = Field(default=None, alias="OPENAI_API_KEY")
    openai_base_url: str | None = Field(default=None, alias="OPENAI_BASE_URL")
    anthropic_api_key: SecretStr | None = Field(default=None, alias="ANTHROPIC_API_KEY")
    gemini_api_key: SecretStr | None = Field(default=None, alias="GEMINI_API_KEY")
    # JARVIS Telegram delivery (Bot API). Never logged, stored or returned by the API.
    jarvis_work_signing_key: SecretStr | None = Field(
        default=None, alias="EZO_JARVIS_WORK_SIGNING_KEY"
    )
    telegram_bot_token: SecretStr | None = Field(default=None, alias="EZO_TELEGRAM_BOT_TOKEN")
    dispatch_sender: str = Field(
        default="Xatirchi tumani hokimi", max_length=120, alias="EZO_DISPATCH_SENDER"
    )
    """On whose behalf Telegram messages to staff are written ("Xatirchi tumani hokimi")."""
    telegram_webhook_secret: SecretStr | None = Field(
        default=None, alias="EZO_TELEGRAM_WEBHOOK_SECRET"
    )
    """Set = Telegram pushes updates to /api/telegram/webhook (buttons answer at once) and the
    cron stops polling; Telegram sends it back in X-Telegram-Bot-Api-Secret-Token."""
    # District center: SMS through the owner's Eskiz.uz account, and the official data API's
    # token. Never logged, stored in the database or returned by the API.
    telegram_poll_seconds: float = Field(
        default=20.0, ge=0, le=3600, alias="EZO_TELEGRAM_POLL_SECONDS"
    )
    """How often Hamroh reads its bot's messages (employees' reports, /start links); 0 = never."""
    eskiz_email: str | None = Field(default=None, alias="EZO_ESKIZ_EMAIL")
    eskiz_password: SecretStr | None = Field(default=None, alias="EZO_ESKIZ_PASSWORD")
    eskiz_sender: str = Field(default="4546", alias="EZO_ESKIZ_SENDER")
    ilovepdf_public_key: SecretStr | None = Field(
        default=None,
        validation_alias=AliasChoices("EZO_ILOVEPDF_PUBLIC_KEY", "ILOVEPDF_PUBLIC_KEY"),
    )
    ilovepdf_secret_key: SecretStr | None = Field(
        default=None,
        validation_alias=AliasChoices("EZO_ILOVEPDF_SECRET_KEY", "ILOVEPDF_SECRET_KEY"),
    )
    """iLovePDF API keys (developer.ilovepdf.com). With both set, PDF, Word, Excel,
    PowerPoint and image uploads are read by iLovePDF where Hamroh's isolated document worker
    is not running (Vercel). The files are sent to iLovePDF; only their text is kept."""
    district_api_token: SecretStr | None = Field(default=None, alias="EZO_DISTRICT_API_TOKEN")
    district_token_hosts: dict[str, str] = Field(
        default_factory=dict, alias="EZO_DISTRICT_TOKEN_HOSTS"
    )
    """Pins a district token to one host, as JSON: {"EZO_DISTRICT_API_TOKEN_X": "api.x.uz"}.
    A pinned token is sent only to that exact host, whoever edits the project's URL."""
    preferred_provider: Literal["openai", "anthropic", "gemini"] | None = Field(
        default=None, alias="EZO_PREFERRED_PROVIDER"
    )
    provider_max_output_tokens: int = Field(
        default=16000, ge=1, le=32000, alias="EZO_PROVIDER_MAX_OUTPUT_TOKENS"
    )
    provider_max_input_chars: int = Field(
        default=512000, ge=1000, le=1000000, alias="EZO_PROVIDER_MAX_INPUT_CHARS"
    )
    provider_calls_per_day: int = Field(
        default=1000, ge=1, le=10000, alias="EZO_PROVIDER_CALLS_PER_DAY"
    )
    provider_concurrency: int = Field(default=2, ge=1, le=8, alias="EZO_PROVIDER_CONCURRENCY")
    provider_operation_seconds: float = Field(
        default=180, ge=1, le=600, alias="EZO_PROVIDER_OPERATION_SECONDS"
    )
    provider_timeout_seconds: float = Field(default=120.0, alias="EZO_PROVIDER_TIMEOUT")

    models_config_path: Path = Field(
        default=API_DIR / "config" / "models.toml", alias="EZO_MODELS_CONFIG"
    )
    personality_config_path: Path = Field(
        default=API_DIR / "config" / "personality.toml", alias="EZO_PERSONALITY_CONFIG"
    )

    # Limits and safety.
    rate_limit_chat_per_minute: int = Field(default=30, alias="EZO_RATE_LIMIT_CHAT")
    rate_limit_default_per_minute: int = Field(default=240, alias="EZO_RATE_LIMIT_DEFAULT")
    rate_limit_chat_per_day: int = Field(default=1000, alias="EZO_RATE_LIMIT_CHAT_PER_DAY")
    """Daily cap on calls that may reach a paid AI provider (chat, voice, translation);
    0 turns it off. Keep provider-side spending limits too."""
    max_message_chars: int = Field(default=16_000, alias="EZO_MAX_MESSAGE_CHARS")
    context_message_limit: int = Field(default=30, alias="EZO_CONTEXT_MESSAGES")
    context_char_budget: int = Field(default=60_000, alias="EZO_CONTEXT_CHARS")

    timezone: str = Field(default="Asia/Tashkent", alias="EZO_TIMEZONE")
    weather_place: str = Field(default="Toshkent", alias="EZO_WEATHER_PLACE")
    """Where "Ob-havo qanday?" is answered for when the question names no place: a built-in
    place ("Xatirchi", "Navoiy", "Toshkent", ...) or "lat,lon,Name"."""
    expose_debug_traces: bool = Field(default=True, alias="EZO_DEBUG_TRACES")

    # Public data APIs (ezo_api.apis). Empty = that source stays off or uses its keyless mode.
    api_contact: str = Field(default="", alias="EZO_API_CONTACT")
    """An email or website providers can reach the operator at; sent in the User-Agent. Several
    free services (MET Norway, Wikipedia, Crossref, ...) require it. Never invented by Hamroh."""
    commercial_mode: bool = Field(default=True, alias="EZO_COMMERCIAL_MODE")
    """True keeps sources whose free tier is non-commercial only (public Open-Meteo, OpenSky)
    switched off. Set false only if this installation is genuinely non-commercial."""
    allow_paid: bool = Field(default=False, alias="EZO_ALLOW_PAID")
    openaq_api_key: SecretStr | None = Field(default=None, alias="OPENAQ_API_KEY")
    openalex_api_key: SecretStr | None = Field(default=None, alias="OPENALEX_API_KEY")
    geonames_username: SecretStr | None = Field(default=None, alias="GEONAMES_USERNAME")
    open_sky_client_id: SecretStr | None = Field(default=None, alias="OPEN_SKY_CLIENT_ID")
    open_sky_client_secret: SecretStr | None = Field(default=None, alias="OPEN_SKY_CLIENT_SECRET")
    comtrade_api_key: SecretStr | None = Field(default=None, alias="COMTRADE_API_KEY")
    nominatim_base_url: str = Field(default="", alias="EZO_NOMINATIM_BASE_URL")
    osrm_base_url: str = Field(default="", alias="EZO_OSRM_BASE_URL")
    open_meteo_base_url: str = Field(default="", alias="EZO_OPEN_METEO_BASE_URL")

    # Files and knowledge (Milestone 2).
    storage_dir: Path = Field(default=API_DIR / "storage", alias="EZO_STORAGE_DIR")
    max_upload_mb: int = Field(default=25, alias="EZO_MAX_UPLOAD_MB")
    # A local isolated document worker runs beside the API (docker compose profile
    # "documents"): PDF/DOCX/EPUB/PNG/JPEG uploads go to it instead of being refused.
    # Compose passes COMPOSE_PROFILES here, so "documents" in that list turns it on.
    document_worker: Annotated[bool, NoDecode] = Field(default=False, alias="EZO_DOCUMENT_WORKER")
    scheduler_seconds: int = Field(default=30, ge=0, le=3600, alias="EZO_SCHEDULER_SECONDS")
    """How often the Jadval scheduler looks for due jobs (0 = off)."""
    skill_worker: Annotated[bool, NoDecode] = Field(default=False, alias="EZO_SKILL_WORKER")
    """The Compose "skills" profile runs the skill worker (owner-approved skills in a locked
    container); like EZO_DOCUMENT_WORKER, it is set from COMPOSE_PROFILES."""
    vector_store: Literal["auto", "pgvector", "local"] = Field(
        default="auto", alias="EZO_VECTOR_STORE"
    )
    ingestion_mode: Literal["background", "inline"] = Field(
        default="background", alias="EZO_INGESTION_MODE"
    )

    # Opt-in CPU speaker comparison. Never an authentication factor.
    speaker_recognition: bool = Field(default=False, alias="EZO_SPEAKER_RECOGNITION")
    speaker_threshold: float = Field(default=0.80, ge=0.65, le=0.99, alias="EZO_SPEAKER_THRESHOLD")

    # Research tools.
    # "auto": every configured provider in order (Tavily, Claude web search, Grounding with
    # Google Search through the Gemini key); the next one answers when one fails or finds
    # nothing. A named provider: only that one. "none": no web search (not even Wikipedia).
    web_search_provider: Literal["auto", "anthropic", "tavily", "gemini", "none"] = Field(
        default="auto", alias="EZO_WEB_SEARCH_PROVIDER"
    )
    web_search_model: str = Field(default="claude-sonnet-5-5", alias="EZO_WEB_SEARCH_MODEL")
    web_search_gemini_model: str = Field(
        default="gemini-3.6-flash",
        pattern=r"^([A-Za-z0-9][A-Za-z0-9._-]{0,99})?$",
        alias="EZO_WEB_SEARCH_GEMINI_MODEL",
    )
    tavily_api_key: SecretStr | None = Field(default=None, alias="TAVILY_API_KEY")
    # The chain's last link: Wikipedia's search API (no key) when every provider failed or
    # found nothing. Never used for recent news. "none" turns it off.
    web_search_fallback: Literal["wikipedia", "none"] = Field(
        default="wikipedia", alias="EZO_WEB_SEARCH_FALLBACK"
    )
    # Research limits. "quick" answers after one round when the evidence is enough;
    # "deep" may run more rounds. Both stop at the time, query and page limits and then
    # answer with what was found plus what is still unknown.
    research_mode: Literal["quick", "deep"] = Field(default="quick", alias="EZO_RESEARCH_MODE")
    research_max_seconds: float = Field(
        default=40.0, ge=5.0, le=300.0, alias="EZO_RESEARCH_MAX_SECONDS"
    )
    research_max_queries: int = Field(default=6, ge=1, le=20, alias="EZO_RESEARCH_MAX_QUERIES")
    research_max_pages: int = Field(default=5, ge=1, le=20, alias="EZO_RESEARCH_MAX_PAGES")
    # Optional reranker for library search (Cohere-compatible /rerank API; Jina uses the same
    # shape). Without a key the fused keyword+vector order is kept.
    rerank_provider: Literal["none", "cohere", "jina"] = Field(
        default="none", alias="EZO_RERANK_PROVIDER"
    )
    rerank_api_key: SecretStr | None = Field(default=None, alias="EZO_RERANK_API_KEY")
    rerank_model: str = Field(
        default="", pattern=r"^([A-Za-z0-9][A-Za-z0-9._/-]{0,99})?$", alias="EZO_RERANK_MODEL"
    )
    fetch_allow_private_networks: bool = Field(
        default=False, alias="EZO_FETCH_ALLOW_PRIVATE_NETWORKS"
    )

    # Knowledge OS (learning sources). The GitHub token is optional: without it the public
    # API allows 60 requests per hour; it is sent only to api.github.com.
    github_token: SecretStr | None = Field(default=None, alias="EZO_GITHUB_TOKEN")
    learning_enabled: bool = Field(default=True, alias="EZO_LEARNING_ENABLED")

    # Voice (server-side speech). The browser's speech features stay as fallback.
    voice_providers: Annotated[list[str], NoDecode] = Field(
        default=["auto"], alias="EZO_VOICE_PROVIDERS"
    )
    elevenlabs_api_key: SecretStr | None = Field(default=None, alias="ELEVENLABS_API_KEY")
    elevenlabs_voice_id: str = Field(
        default="",
        pattern=r"^[A-Za-z0-9_-]{0,100}$",
        alias="EZO_ELEVENLABS_VOICE_ID",
        validation_alias=AliasChoices("EZO_ELEVENLABS_VOICE_ID", "ELEVENLABS_VOICE_ID"),
    )
    elevenlabs_stt_model: str = Field(
        default="scribe_v3", pattern=r"^[A-Za-z0-9_-]{1,100}$", alias="EZO_ELEVENLABS_STT_MODEL"
    )
    elevenlabs_tts_model: str = Field(
        default="eleven_multilingual_v2",
        pattern=r"^[A-Za-z0-9_-]{1,100}$",
        alias="EZO_ELEVENLABS_TTS_MODEL",
    )
    elevenlabs_tts_languages: Annotated[list[str], NoDecode] = Field(
        default=["uz", "en", "ru"], alias="EZO_ELEVENLABS_TTS_LANGUAGES"
    )
    # Per-language voice and model (each falls back to the single setting above). Uzbek
    # needs a model that speaks it: Eleven v4 (the newest, 90+ languages) does and is the
    # Uzbek default; multilingual v2 does not. A language with no voice is never spoken
    # by ElevenLabs.
    elevenlabs_voice_id_uz: str = Field(
        default="",
        pattern=r"^[A-Za-z0-9_-]{0,100}$",
        alias="EZO_ELEVENLABS_VOICE_ID_UZ",
        validation_alias=AliasChoices("EZO_ELEVENLABS_VOICE_ID_UZ", "ELEVENLABS_VOICE_ID_UZ"),
    )
    elevenlabs_voice_id_en: str = Field(
        default="", pattern=r"^[A-Za-z0-9_-]{0,100}$", alias="EZO_ELEVENLABS_VOICE_ID_EN"
    )
    elevenlabs_voice_id_ru: str = Field(
        default="", pattern=r"^[A-Za-z0-9_-]{0,100}$", alias="EZO_ELEVENLABS_VOICE_ID_RU"
    )
    elevenlabs_tts_model_uz: str = Field(
        default="eleven_v4", pattern=r"^[A-Za-z0-9_-]{0,100}$", alias="EZO_ELEVENLABS_TTS_MODEL_UZ"
    )
    elevenlabs_tts_model_en: str = Field(
        default="", pattern=r"^[A-Za-z0-9_-]{0,100}$", alias="EZO_ELEVENLABS_TTS_MODEL_EN"
    )
    elevenlabs_tts_model_ru: str = Field(
        default="", pattern=r"^[A-Za-z0-9_-]{0,100}$", alias="EZO_ELEVENLABS_TTS_MODEL_RU"
    )
    voice_calls_per_day: int = Field(default=100, ge=1, le=10000, alias="EZO_VOICE_CALLS_PER_DAY")
    voice_concurrency: int = Field(default=1, ge=1, le=4, alias="EZO_VOICE_CONCURRENCY")
    voice_max_text_chars: int = Field(default=4000, ge=1, le=4000, alias="EZO_VOICE_MAX_TEXT_CHARS")
    # Live speech-to-speech (voice/realtime.py). "auto": Gemini Live when GEMINI_API_KEY is
    # set, then OpenAI Realtime (OPENAI_API_KEY) as the fallback; "off" keeps turn-by-turn voice.
    # The owner's ElevenLabs Conversational AI agent (its own voice, languages and prompt are
    # set in the ElevenLabs dashboard). With ELEVENLABS_API_KEY it is the first live voice.
    elevenlabs_agent_id: str = Field(
        default="", pattern=r"^([A-Za-z0-9_-]{1,100})?$", alias="EZO_ELEVENLABS_AGENT_ID"
    )
    realtime_provider: Literal["auto", "elevenlabs", "openai", "gemini", "off"] = Field(
        default="auto", alias="EZO_REALTIME_PROVIDER"
    )
    realtime_openai_model: str = Field(
        default="gpt-realtime",
        pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]{0,99}$",
        alias="EZO_REALTIME_OPENAI_MODEL",
    )
    realtime_openai_voice: str = Field(
        default="cedar", pattern=r"^[a-z0-9_-]{1,40}$", alias="EZO_REALTIME_OPENAI_VOICE"
    )
    # Empty: the best Live model the key has (the default model when available).
    realtime_gemini_model: str = Field(
        default="", pattern=r"^([A-Za-z0-9][A-Za-z0-9._-]{0,99})?$", alias="EZO_GEMINI_LIVE_MODEL"
    )
    realtime_gemini_voice: str = Field(
        default="", pattern=r"^[A-Za-z0-9_-]{0,40}$", alias="EZO_GEMINI_LIVE_VOICE"
    )
    realtime_output_voice: Literal["auto", "native", "elevenlabs"] = Field(
        default="auto", alias="EZO_REALTIME_OUTPUT_VOICE"
    )
    realtime_max_minutes: int = Field(default=15, ge=1, le=60, alias="EZO_REALTIME_MAX_MINUTES")
    realtime_sessions_per_day: int = Field(
        default=60, ge=1, le=1000, alias="EZO_REALTIME_SESSIONS_PER_DAY"
    )
    voicestudio_url: str | None = Field(default=None, alias="VOICESTUDIO_URL")
    voicestudio_api_key: SecretStr | None = Field(default=None, alias="VOICESTUDIO_API_KEY")
    voicestudio_voice: str = Field(default="default", alias="VOICESTUDIO_VOICE")

    # Optional multi-agent orchestration (docs/RUFLO_INTEGRATION_PLAN.md). Native is the
    # default; Ruflo is never required and is off unless explicitly enabled.
    orchestration_provider: Literal["native", "ruflo"] = Field(
        default="native", alias="EZO_ORCHESTRATION_PROVIDER"
    )
    ruflo_enabled: bool = Field(default=False, alias="EZO_RUFLO_ENABLED")
    ruflo_command: str = Field(default="", alias="EZO_RUFLO_COMMAND")
    ruflo_timeout_seconds: float = Field(
        default=600.0, ge=10, le=7200, alias="EZO_RUFLO_TIMEOUT_SECONDS"
    )
    openai_stt_model: str = Field(default="gpt-4o-mini-transcribe", alias="EZO_OPENAI_STT_MODEL")
    openai_tts_model: str = Field(default="gpt-4o-mini-tts", alias="EZO_OPENAI_TTS_MODEL")
    openai_tts_voice: str = Field(default="alloy", alias="EZO_OPENAI_TTS_VOICE")
    voice_max_audio_mb: int = Field(default=10, ge=1, le=25, alias="EZO_VOICE_MAX_AUDIO_MB")
    voice_timeout_seconds: float = Field(
        default=60.0, ge=1, le=180, alias="EZO_VOICE_TIMEOUT_SECONDS"
    )

    # Images (Visual Agent). Exact model IDs are configuration: check your provider's
    # current model list. "none" disables image generation entirely.
    image_providers: Annotated[list[str], NoDecode] = Field(
        default=["auto"], alias="EZO_IMAGE_PROVIDERS"
    )
    openai_image_model: str = Field(default="gpt-image-2", alias="EZO_OPENAI_IMAGE_MODEL")
    gemini_image_model: str = Field(
        default="gemini-2.5-flash-image", alias="EZO_GEMINI_IMAGE_MODEL"
    )
    image_quality: Literal["low", "medium", "high"] = Field(
        default="medium", alias="EZO_IMAGE_QUALITY"
    )
    image_max_per_request: int = Field(default=4, ge=1, le=8, alias="EZO_IMAGE_MAX_PER_REQUEST")
    image_max_per_deck: int = Field(default=4, ge=0, le=20, alias="EZO_IMAGE_MAX_PER_DECK")
    image_timeout_seconds: float = Field(default=120.0, ge=10, le=600, alias="EZO_IMAGE_TIMEOUT")

    # OCR (docs/OCR.md). "auto" uses Tesseract when it is installed; language identifiers
    # must be Tesseract pack names (uzb = Uzbek Latin, uzb_cyrl = Uzbek Cyrillic).
    ocr_provider: Literal["auto", "tesseract", "none"] = Field(
        default="auto", alias="EZO_OCR_PROVIDER"
    )
    tesseract_cmd: str = Field(default="tesseract", alias="EZO_TESSERACT_CMD")
    ocr_languages: Annotated[list[str], NoDecode] = Field(
        default=["uzb", "uzb_cyrl", "rus", "eng"], alias="EZO_OCR_LANGUAGES"
    )
    ocr_timeout_seconds: float = Field(default=60.0, ge=5, le=600, alias="EZO_OCR_TIMEOUT_SECONDS")
    ocr_max_pages: int = Field(default=100, ge=1, le=2000, alias="EZO_OCR_MAX_PAGES")

    # Word/Excel → PDF with LibreOffice (docs/EZO_OFFICE.md). "auto" uses it when installed.
    office_converter: Literal["auto", "none"] = Field(default="auto", alias="EZO_OFFICE_CONVERTER")
    soffice_cmd: str = Field(default="soffice", alias="EZO_SOFFICE_CMD")
    scholar_provider: Literal["openalex", "none"] = Field(
        default="openalex", alias="EZO_SCHOLAR_PROVIDER"
    )
    """Scholarly literature search for research plans (OpenAlex: free, no key)."""
    openalex_mailto: str = Field(default="", alias="EZO_OPENALEX_MAILTO")
    office_convert_timeout_seconds: float = Field(
        default=120.0, ge=10, le=900, alias="EZO_OFFICE_CONVERT_TIMEOUT_SECONDS"
    )

    # Official knowledge sources (docs/OFFICIAL_SOURCES.md). Off unless listed here, after
    # the owner has reviewed the source's terms: e.g. EZO_OFFICIAL_SOURCES=lexuz
    official_sources: Annotated[list[str], NoDecode] = Field(
        default=[], alias="EZO_OFFICIAL_SOURCES"
    )
    official_min_interval_seconds: float = Field(
        default=5.0, ge=1.0, le=600.0, alias="EZO_OFFICIAL_MIN_INTERVAL_SECONDS"
    )
    official_max_documents_per_run: int = Field(
        default=25, ge=1, le=500, alias="EZO_OFFICIAL_MAX_DOCUMENTS_PER_RUN"
    )
    official_max_retry_after_seconds: float = Field(
        default=120.0, ge=0, le=3600, alias="EZO_OFFICIAL_MAX_RETRY_AFTER_SECONDS"
    )

    @field_validator(
        "elevenlabs_api_key",
        "openai_api_key",
        "anthropic_api_key",
        "gemini_api_key",
        "api_token",
        "admin_password",
        "smtp_password",
        "tavily_api_key",
        "rerank_api_key",
        "voicestudio_api_key",
        mode="before",
    )
    @classmethod
    def _blank_is_none(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator(
        "preferred_provider",
        "openai_base_url",
        "voicestudio_url",
        "smtp_host",
        "smtp_user",
        "email_from",
        mode="before",
    )
    @classmethod
    def _blank_str_is_none(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("storage_dir", mode="before")
    @classmethod
    def _blank_storage_is_default(cls, value: object) -> object:
        # `EZO_STORAGE_DIR=` (empty, as in .env.example) must not mean "current folder".
        if value is None or (isinstance(value, str) and not value.strip()):
            return API_DIR / "storage"
        return value

    @field_validator("district_token_hosts", mode="before")
    @classmethod
    def _token_hosts(cls, value: object) -> object:
        """JSON text ({"EZO_DISTRICT_API_TOKEN_X": "api.x.uz"}) or a mapping; empty = none."""
        if isinstance(value, str):
            return json.loads(value) if value.strip() else {}
        return value

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _split_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @field_validator("skill_worker", mode="before")
    @classmethod
    def _skill_worker(cls, value: object) -> object:
        if isinstance(value, str):
            names = {part.strip().lower() for part in value.split(",")}
            return bool(names & {"skills", "1", "true", "yes", "on"})
        return value

    @field_validator("document_worker", mode="before")
    @classmethod
    def _document_worker(cls, value: object) -> object:
        if isinstance(value, str):
            names = {part.strip().lower() for part in value.split(",")}
            return bool(names & {"documents", "1", "true", "yes", "on"})
        return value

    @field_validator("voice_providers", "elevenlabs_tts_languages", mode="before")
    @classmethod
    def _split_voice_providers(cls, value: object) -> object:
        if isinstance(value, str):
            names = [name.strip().lower() for name in value.split(",") if name.strip()]
            return names or ["auto"]
        return value

    @field_validator("official_sources", mode="before")
    @classmethod
    def _split_official_sources(cls, value: object) -> object:
        if isinstance(value, str):
            return [name.strip().lower() for name in value.split(",") if name.strip()]
        return value

    @field_validator("ocr_languages", mode="before")
    @classmethod
    def _split_ocr_languages(cls, value: object) -> object:
        if isinstance(value, str):
            names = [n.strip() for n in value.replace("+", ",").split(",") if n.strip()]
            return names or ["uzb", "uzb_cyrl", "rus", "eng"]
        return value

    @field_validator("image_providers", mode="before")
    @classmethod
    def _split_image_providers(cls, value: object) -> object:
        if isinstance(value, str):
            names = [name.strip().lower() for name in value.split(",") if name.strip()]
            return names or ["auto"]
        return value

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024

    @property
    def serverless(self) -> bool:
        return self.deployment_profile == "serverless"

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")


@lru_cache
def get_settings() -> Settings:
    return Settings()
