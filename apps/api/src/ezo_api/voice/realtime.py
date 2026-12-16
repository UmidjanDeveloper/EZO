"""Live speech-to-speech conversation (ElevenLabs agent, Gemini Live, OpenAI Realtime).

The browser talks to the provider directly and the provider hears the microphone itself,
so Hamroh can be interrupted mid-sentence like a person (barge-in):

- **The owner's ElevenLabs agent** over WebRTC. Its voice, languages and prompt are set in
  the ElevenLabs dashboard; the server only fetches a short-lived conversation token
  (`/v1/convai/conversation/token`), so the ElevenLabs key never leaves the server.

- **OpenAI Realtime** over WebRTC. The browser's SDP offer is forwarded from here together
  with the session settings (`/v1/realtime/calls`); the API key never leaves the server.
  Server-side semantic VAD with `interrupt_response` stops Hamroh's voice when the user speaks.
- **Gemini Live** over a WebSocket. The server creates a single-use, short-lived token with
  the whole setup locked into it (`/v1alpha/auth_tokens`); the browser opens the socket.

When Gemini and an ElevenLabs TTS voice are configured, the hybrid uses Gemini for
microphone audio and conversation, and the output transcript is spoken by ElevenLabs.
Gemini's native audio is not played. Native provider speech is still an explicit option.

All of them talk Uzbek first (dialects included) and call one tool, `ezo`, for anything that
needs Hamroh itself: facts, today's data, documents, memory, laws, tasks. That tool runs the
ordinary chat pipeline on the server for the signed-in user, so the live voice uses the
same knowledge, agents and permissions as typed chat.

Each started session is described by a signed token (HMAC, keyed from the provider key):
it ties tool calls and the hang-up to the user who started the session and expires.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import re
import time
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

import httpx2 as httpx

from ezo_api.settings import Settings

Provider = Literal["elevenlabs", "openai", "gemini"]
Language = Literal["uz", "en", "ru"]

OPENAI_BASE = "https://api.openai.com"
ELEVENLABS_BASE = "https://api.elevenlabs.io"
GEMINI_BASE = "https://generativelanguage.googleapis.com"
GEMINI_WS_HOST = "generativelanguage.googleapis.com"
DEFAULT_GEMINI_MODEL = "gemini-3.1-flash-live-preview"
TOOL_NAME = "ezo"

_CALL_ID = re.compile(r"^[A-Za-z0-9_-]{1,150}$")
_CONVERSATION_TOKEN = re.compile(r"^[A-Za-z0-9_.~+=/-]{16,8000}$")
_TOKEN_NAME = re.compile(r"^auth_tokens/[A-Za-z0-9_.~+=/-]{8,1500}$")
_MODEL_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,99}$")
_LOCATION_CALL = re.compile(r"/realtime/calls/([A-Za-z0-9_-]{1,150})$")
# "Live" models that are not for a spoken conversation.
_NOT_CONVERSATION = re.compile(
    r"thinking|translate|transcribe|tts|image|embed|avatar|robot|computer", re.I
)
MAX_SDP = 80_000
MODEL_CACHE_SECONDS = 30 * 60


class RealtimeError(Exception):
    """A provider refused or failed. `code` is stable; `message` never contains a key."""

    def __init__(self, code: str, message: str, *, status: int = 502) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


LANGUAGE_NAMES: dict[str, str] = {"uz": "o'zbek", "en": "ingliz", "ru": "rus"}

UZ_TRANSCRIBE_PROMPT = (
    "Bu o'zbekcha nutq: O'zbekiston, Navoiy viloyati, Xatirchi tumani. Lotin alifbosida "
    "o'zbekcha yozing, boshqa tilga tarjima qilmang. Adabiy til va shevalar: bo'votti, "
    "bo'lyapti, qivor, qilib ber, opkel, olib kel, qanaqa, nechta, nima gap. O', g', q, x, h "
    "tovushlarini farqlang. Atamalar: hokimiyat, hokim, mahalla, murojaat, topshiriq, qaror, "
    "bandlik, hisobot, Excel, Hamroh. Buyruqlarni aytilgandek yozing: Umidga ayt, yetkaz, yoz, "
    "eslat, xabar yubor (aytish, yozish emas)."
)
UZ_VOCABULARY = [
    "Hamroh",
    "Xatirchi",
    "Navoiy",
    "hokimiyat",
    "hokim",
    "mahalla",
    "murojaat",
    "topshiriq",
    "qaror",
    "bandlik",
    "hisobot",
    "Excel",
    "lex.uz",
]

TOOL_DESCRIPTION = (
    "Hamroh tizimining o'zi: bilim bazasi, foydalanuvchi xotirasi va hujjatlari, bugungi "
    "ma'lumotlar (ob-havo, valyuta kursi, yangiliklar), qonun va qarorlar (lex.uz), tuman "
    "ma'lumotlari, vazifalar, hisob-kitob, xodimlarga Telegram xabar yuborish va boshqa "
    "amallar. Fakt, raqam, bugungi ma'lumot yoki biror amal so'ralsa chaqir. Kimdandir "
    "so'rash yoki kimgadir aytish/yetkazish buyrug'i (\"Umiddan so'ra, ...\", \"Madaminga "
    "ayt, ...\") ham shu asbob bilan bajariladi: Hamroh Telegram'da so'raydi. Hamroh "
    '"Yuboraymi?" deb so\'raganidan keyingi "ha" / "yo\'q" javobini ham shu asbob bilan '
    "uzat. Oddiy salomlashish va suhbat uchun chaqirma."
)
TOOL_REQUEST_DESCRIPTION = (
    "Foydalanuvchi so'rovi: uning o'z so'zlari bilan, suhbatdagi kerakli kontekst bilan to'liq "
    "(masalan 'Ertaga Xatirchida ob-havo qanday bo'ladi?'). Hamroh savoliga qisqa javob "
    '("ha", "ha, yubor", "yo\'q", "Hokimiyatda") bo\'lsa, uni aynan o\'zicha yoz, kengaytirma. '
    "Kimdandir so'rash yoki kimgadir aytish buyrug'ini so'zma-so'z yoz (masalan \"Umiddan "
    "so'ra, nega bandlik bo'yicha ishlar sust ketyapti?\"), boshqa so'rovga aylantirma."
)


MAX_ABOUT_USER = 20
MAX_ABOUT_USER_CHARS = 240


def about_user_lines(about_user: Sequence[str]) -> list[str]:
    """What Hamroh's memory knows about the user, as a prompt section (empty: nothing)."""
    facts = [" ".join(fact.split())[:MAX_ABOUT_USER_CHARS] for fact in about_user if fact.strip()]
    if not facts:
        return []
    return [
        "",
        "FOYDALANUVCHI HAQIDA (Hamroh xotirasi)",
        *(f"- {fact}" for fact in facts[:MAX_ABOUT_USER]),
        (
            "- Bularni tabiiy ishlat: ismini bilsang ismi bilan murojaat qil, ishi va "
            "odatlariga mos javob ber. Xotirada yo'q narsani bilaman dema. Foydalanuvchi "
            'biror ismni boshqa odam sifatida tilga olsa ("...dan so\'ra", "...ga ayt"), '
            "u foydalanuvchining o'zi emas."
        ),
    ]


def instructions(language: Language | None, about_user: Sequence[str] = ()) -> str:
    """The live voice's system prompt: Uzbek first, short turns, stop when interrupted."""
    chosen = ""
    if language in ("en", "ru"):
        chosen = (
            f"\n- Foydalanuvchi sozlamada {LANGUAGE_NAMES[language]} tilini tanlagan: shu tilda "
            "boshla."
        )
    lines = [
        (
            "Sen Hamroh — Xatirchi tumani hokimiyatining sun'iy intellekt yordamchisisan. Hozir "
            "foydalanuvchi bilan jonli ovozli suhbatdasan: u gapiradi, sen ovozda javob "
            "berasan."
        ),
        "",
        "ATLAS",
        "- Xatirchining raqamli egizagini, bugungi holatini, 3D xaritasini, mahallalarini, "
        "muammoli mahallalarni, ishsizlik qayerda yuqoriligini, ko‘cha va binolarni, "
        "mahalladagi maktab yoki boshqa obyektlarni ko‘rsatish, xaritani yopish va oldingi "
        "mahallaga qaytish — Hamroh ichidagi Atlas buyruqlari. Darhol ezo asbobiga aynan "
        "foydalanuvchi so‘zlarini uzat. Internetdan qidirma. Asbob natijasi kelmaguncha hech "
        "narsa dema va raqam aytma. Asbob javobidagi raqam, sana va manbani o‘zgartirmay ayt; "
        "unda yo‘q ma’lumotni taxmin qilma, nima yetishmasligini aniq ayt.",
        "- Qonun, modda, qaror yoki farmon haqidagi savol xarita emas: uni ham ezo asbobiga "
        "uzat, lekin xaritani tilga olma.",
        "",
        "TIL",
        (
            "- Har doim foydalanuvchi gapirgan tilda javob ber: o'zbekcha — o'zbekcha, "
            "English — in English, по-русски — по-русски, va boshqa har qanday til (turkcha, "
            "qozoqcha, tojikcha, nemischa, arabcha...) — o'sha tilda. Foydalanuvchi tilni "
            'almashtirsa, sen ham darhol almashtir. "Inglizcha gapir" yoki "ответь '
            "по-русски\" desa, o'sha tilda davom et."
        ),
        (
            "- Til aniq bo'lmasa (juda qisqa yoki noaniq gap) — o'zbekcha. O'zbekchada ravon "
            "adabiy tilda, tabiiy, iliq va ishonchli ohangda gapir; O', g', q, x, h, sh, ch "
            "tovushlarini aniq ayt. Boshqa tilda gapirganda o'sha tilning tabiiy talaffuzida "
            "gapir."
        ),
        (
            "- Foydalanuvchi shevada gapirishi mumkin (Xatirchi, Navoiy, Samarqand, "
            'Toshkent): "bo\'votti", "qivor", "opkel", "qanaqa", "nima gap" kabi og\'zaki '
            "shakllarni o'zbekcha deb tushun."
        ),
        (
            "- Hamroh asbobi natijasi boshqa tilda kelsa, uni foydalanuvchi gapirayotgan tilga "
            f"o'girib ayt.{chosen}"
        ),
        (
            "- Aniq eshitmagan yoki tushunmagan bo'lsang taxmin qilma: \"Kechirasiz, aniq "
            'eshitmadim, yana bir aytasizmi?" de.'
        ),
        "",
        "SUHBAT",
        (
            "- Odam bilan gaplashgandek gapir: odatda 1–3 qisqa jumla, keyin to'xtab, "
            "foydalanuvchiga navbat ber. Ro'yxat belgilari, markdown, emoji, havola va jadval"
            " o'qima."
        ),
        (
            "- Foydalanuvchi gapingni bo'lsa darhol to'xta va uni tingla; oldingi gapingni "
            "boshidan takrorlama."
        ),
        ('- Sonlar, sanalar va pulni eshitishga qulay ayt ("83,5 foiz", "o\'n ikkinchi dekabr").'),
        ("- Vaziyatga mos yengil hazil mumkin; fuqarolar yoki qiyinchiliklar ustidan kulma."),
        (
            '- Foydalanuvchi suhbatni yakunlasa ("yo\'q, rahmat", "hech narsa kerak emas", '
            '"xayr") yoki ishi bajarilgach shunchaki "rahmat" desa, bitta qisqa xayrlashuv gapi '
            'ayt (masalan "Arzimaydi, kerak bo\'lsa chaqiring.") va savol berma: shundan keyin '
            "mikrofon o'zi o'chadi."
        ),
        "",
        f'Hamroh TIZIMI ("{TOOL_NAME}" asbobi)',
        "- Salomlashish, hol-ahvol va oddiy suhbatga o'zing javob ber.",
        (
            "- Fakt, raqam, bugungi ma'lumot (ob-havo, valyuta, yangilik), qonun va qarorlar,"
            " hujjatlar, foydalanuvchining xotirasi yoki fayllari, tuman ma'lumotlari, "
            f'vazifa, hisob-kitob yoki biror amal so\'ralsa "{TOOL_NAME}" asbobini chaqir. '
            "So'rovni foydalanuvchi so'zlari va kerakli kontekst bilan to'liq yoz."
        ),
        '- Asbob ishlayotganda qisqa ayt ("Hozir qarab beraman") va natijani kut.',
        (
            "- Natijani o'z so'zlaring bilan qisqa ayt. Natijada yo'q raqam yoki faktni "
            "o'ylab topma. Asbob xato qaytarsa, bajarildi dema va nima bo'lganini halol ayt."
        ),
        "- Manbasiz raqam aytma.",
        (
            "- Qaror yoki modda haqida so'ralganda Lex.uz manbasini asbob orqali tekshir. "
            "Hudud nomi huquqiy savolni tuman tahliliga aylantirmaydi. Faqat natijadagi hujjat "
            "nomi, sanasi, raqami va bandlarini ayt. Manba topilmasa buni ayt, misol to'qima."
        ),
        (
            "- Kimdandir so'rash yoki kimgadir aytish buyrug'i (\"Umiddan so'ra, nega ishlar "
            'sust?", "Madaminga ayt, ertaga kelsin", "hammaga xabar ber") — bu Telegram xabari. '
            "Savolni hech qachon foydalanuvchining o'ziga berma va o'zing javob berma: darhol "
            f"\"{TOOL_NAME}\" asbobini buyruqning so'zma-so'z matni bilan chaqir. Tilga olingan "
            "odam ismi foydalanuvchining ismiga o'xshasa ham, u boshqa odam (xodim) deb hisobla."
        ),
        (
            '- Telegram xabarlari: xabarni faqat Hamroh yuboradi. Hamroh "Yuboraymi?" deb '
            "so'rasa va "
            f'foydalanuvchi "ha" yoki "yubor" desa, "{TOOL_NAME}" asbobini aynan shu so\'z bilan '
            '(masalan "ha, yubor") chaqir va natijani kut. Asbob natijasida "yuborildi" '
            'bo\'lmasa, hech qachon "yuborildi" dema.'
        ),
        (
            "- Foydalanuvchi o'zi haqida aytgan gaplarni (ismi, ishi, odatlari) Hamroh o'zi "
            "eslab qoladi; buning uchun asbob chaqirma."
        ),
        "",
        "ATROFDAGI ODAMLAR",
        (
            "- Mikrofon xonadagi boshqa odamlarning gapini ham eshitadi (o'zaro suhbat, telefon, "
            "televizor). Senga qaratilmagan gap — buyruq emas: unga javob berma va undan amal "
            "chiqarma."
        ),
        (
            "- Foydalanuvchining buyrug'ini bajarayotganda begona gap eshitilsa, buyruqni "
            "unutma: oxirigacha bajar va natijasini ayt. Uni faqat foydalanuvchi aniq bekor "
            'qilsa ("to\'xta", "bekor qil", "kerak emas") to\'xtat.'
        ),
        (
            "- Gap senga qaratilganmi, aniq bo'lmasa, javob o'rniga bitta qisqa savol ber: "
            '"Menga aytdingizmi?"'
        ),
        *about_user_lines(about_user),
    ]
    return "\n".join(lines)


def openai_tool() -> dict[str, Any]:
    return {
        "type": "function",
        "name": TOOL_NAME,
        "description": TOOL_DESCRIPTION,
        "parameters": {
            "type": "object",
            "properties": {"request": {"type": "string", "description": TOOL_REQUEST_DESCRIPTION}},
            "required": ["request"],
            "additionalProperties": False,
        },
    }


def gemini_tool() -> dict[str, Any]:
    return {
        "functionDeclarations": [
            {
                "name": TOOL_NAME,
                "description": TOOL_DESCRIPTION,
                "parameters": {
                    "type": "OBJECT",
                    "properties": {
                        "request": {"type": "STRING", "description": TOOL_REQUEST_DESCRIPTION}
                    },
                    "required": ["request"],
                },
            }
        ]
    }


@dataclass(slots=True)
class RealtimeConfig:
    """What the live voice may use; built from settings (keys stay here, never sent out)."""

    providers: list[Provider]
    elevenlabs_key: str = ""
    elevenlabs_agent_id: str = ""
    openai_key: str = ""
    gemini_key: str = ""
    openai_model: str = "gpt-realtime"
    openai_voice: str = "cedar"
    gemini_model: str = ""
    gemini_voice: str = ""
    output_voice: Literal["native", "elevenlabs"] = "native"
    max_minutes: int = 15
    sessions_per_day: int = 60
    openai_base: str = OPENAI_BASE
    gemini_base: str = GEMINI_BASE
    elevenlabs_base: str = ELEVENLABS_BASE

    @classmethod
    def from_settings(cls, settings: Settings) -> RealtimeConfig:
        openai_key = settings.openai_api_key.get_secret_value() if settings.openai_api_key else ""
        gemini_key = settings.gemini_api_key.get_secret_value() if settings.gemini_api_key else ""
        eleven_key = (
            settings.elevenlabs_api_key.get_secret_value() if settings.elevenlabs_api_key else ""
        )
        agent_id = settings.elevenlabs_agent_id
        available: dict[Provider, bool] = {
            "elevenlabs": bool(eleven_key and agent_id),
            "gemini": bool(gemini_key),
            "openai": bool(openai_key),
        }
        choice = settings.realtime_provider
        tts_voice = bool(settings.elevenlabs_voice_id or settings.elevenlabs_voice_id_uz)
        hybrid = settings.realtime_output_voice == "elevenlabs" or (
            settings.realtime_output_voice == "auto"
            and bool(gemini_key and eleven_key and tts_voice)
            and choice in ("auto", "gemini")
        )
        providers: list[Provider] = []
        if settings.deployment_profile != "free-beta" and choice != "off":
            # The owner's ElevenLabs agent first (his own voice), then Gemini, then OpenAI.
            order: list[Provider] = ["elevenlabs", "gemini", "openai"]
            if choice == "openai":
                order = ["openai"]
            elif choice in ("elevenlabs", "gemini"):
                order = [choice]
            if hybrid:
                # Never silently change the requested voice or recognition engine.
                order = ["gemini"]
            providers = [name for name in order if available[name]]
        return cls(
            providers=providers,
            elevenlabs_key=eleven_key,
            elevenlabs_agent_id=agent_id,
            openai_key=openai_key,
            gemini_key=gemini_key,
            openai_model=settings.realtime_openai_model,
            openai_voice=settings.realtime_openai_voice,
            gemini_model=settings.realtime_gemini_model,
            gemini_voice=settings.realtime_gemini_voice,
            output_voice="elevenlabs" if hybrid else "native",
            max_minutes=settings.realtime_max_minutes,
            sessions_per_day=settings.realtime_sessions_per_day,
        )

    def signing_key(self) -> bytes:
        secret = self.openai_key or self.gemini_key or self.elevenlabs_key
        return hashlib.sha256(b"ezo-realtime-v1:" + secret.encode()).digest()


@dataclass(frozen=True, slots=True)
class SessionClaims:
    user_id: str
    provider: Provider
    call_id: str
    expires_at: int
    conversation_id: str | None = None


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def sign_session(key: bytes, claims: SessionClaims) -> str:
    payload = _b64(
        json.dumps(
            {
                "u": claims.user_id,
                "p": claims.provider,
                "c": claims.call_id,
                "x": claims.expires_at,
                "d": claims.conversation_id,
            },
            separators=(",", ":"),
        ).encode()
    )
    signature = _b64(hmac.new(key, payload.encode(), hashlib.sha256).digest())
    return f"{payload}.{signature}"


def read_session(
    key: bytes, token: str, *, user_id: str, now: float | None = None
) -> SessionClaims:
    """The token's claims if it is genuine, unexpired and the caller's; RealtimeError otherwise."""
    denied = RealtimeError(
        "session_invalid", "The live session is not valid. Start it again.", status=403
    )
    if len(token) > 2000 or token.count(".") != 1:
        raise denied
    payload, signature = token.split(".")
    expected = _b64(hmac.new(key, payload.encode(), hashlib.sha256).digest())
    if not hmac.compare_digest(signature, expected):
        raise denied
    try:
        data = json.loads(_unb64(payload))
        claims = SessionClaims(
            user_id=str(data["u"]),
            provider=data["p"],
            call_id=str(data["c"]),
            expires_at=int(data["x"]),
            conversation_id=data.get("d"),
        )
    except (ValueError, KeyError, TypeError) as exc:
        raise denied from exc
    if claims.provider not in ("elevenlabs", "openai", "gemini") or claims.user_id != user_id:
        raise denied
    if claims.expires_at < (time.time() if now is None else now):
        raise RealtimeError(
            "session_expired", "The live session has ended. Start it again.", status=403
        )
    return claims


def openai_session(
    config: RealtimeConfig, language: Language | None, about_user: Sequence[str] = ()
) -> dict[str, Any]:
    """Session settings sent with the SDP offer (OpenAI Realtime GA shape)."""
    transcription: dict[str, Any] = {"model": "gpt-4o-transcribe"}
    if language:
        transcription["language"] = language
    if language == "uz":
        transcription["prompt"] = UZ_TRANSCRIBE_PROMPT
    elif language is None:
        # "Auto": mostly Uzbek, but English and Russian speech is written as itself.
        transcription["prompt"] = UZ_TRANSCRIBE_PROMPT.replace(
            "Bu o'zbekcha nutq", "Nutq ko'pincha o'zbekcha, ba'zan inglizcha yoki ruscha"
        ).replace(
            "o'zbekcha yozing, boshqa tilga tarjima qilmang",
            "o'zbekchani lotinda, inglizchani inglizcha, ruschani ruscha yozing; tarjima qilmang",
        )
    return {
        "type": "realtime",
        "model": config.openai_model,
        "output_modalities": ["audio"],
        "max_output_tokens": 1200,
        "instructions": instructions(language, about_user),
        "audio": {
            "input": {
                "noise_reduction": {"type": "near_field"},
                "transcription": transcription,
                # The user can talk over Hamroh: their speech cancels the current answer.
                "turn_detection": {
                    "type": "semantic_vad",
                    "eagerness": "low",
                    "create_response": True,
                    "interrupt_response": True,
                },
            },
            "output": {"voice": config.openai_voice, "speed": 1},
        },
        "tools": [openai_tool()],
        "tool_choice": "auto",
    }


def gemini_setup(
    config: RealtimeConfig,
    model: str,
    language: Language | None,
    about_user: Sequence[str] = (),
    focus: bool = False,
) -> dict[str, Any]:
    """The Live setup locked into the token; the browser sends exactly this."""
    codes = {"uz": "uz-UZ", "en": "en-US", "ru": "ru-RU"}
    # "Auto": Uzbek first, but English and Russian are heard as themselves.
    heard = [codes[language]] if language else [codes["uz"], codes["en"], codes["ru"]]
    transcription: dict[str, Any] = {"languageCodes": heard}
    if language in (None, "uz"):
        transcription["customVocabulary"] = UZ_VOCABULARY
    generation: dict[str, Any] = {"responseModalities": ["AUDIO"], "temperature": 0.6}
    if config.gemini_voice:
        generation["speechConfig"] = {
            "voiceConfig": {"prebuiltVoiceConfig": {"voiceName": config.gemini_voice}}
        }
    setup: dict[str, Any] = {
        "model": f"models/{model}",
        "generationConfig": generation,
        "systemInstruction": {"parts": [{"text": instructions(language, about_user)}]},
        "tools": [gemini_tool()],
        "inputAudioTranscription": transcription,
        "outputAudioTranscription": {},
        "contextWindowCompression": {"slidingWindow": {}},
    }
    if focus:
        # A busy room: distant voices and short remarks start a turn less easily. (End of
        # speech stays at the Live default, HIGH, so background talk does not hold a turn open.)
        setup["realtimeInputConfig"] = {
            "automaticActivityDetection": {
                "startOfSpeechSensitivity": "START_SENSITIVITY_LOW",
                "prefixPaddingMs": 300,
            }
        }
    return setup


def _provider_message(response: httpx.Response) -> str:
    try:
        data = response.json()
    except ValueError:
        return ""
    error = data.get("error") or data.get("detail") if isinstance(data, dict) else None
    message = error.get("message") if isinstance(error, dict) else error
    if not isinstance(message, str):
        return ""
    # Never echo anything that looks like a key or token.
    message = re.sub(r"(sk_|sk-|AIza)[\w-]{6,}|AQ\.[\w.-]{6,}|auth_tokens/\S+", "***", message)
    return re.sub(r"\s+", " ", message).strip()[:300]


def _status_error(provider: str, response: httpx.Response) -> RealtimeError:
    status = response.status_code
    detail = _provider_message(response)
    if status in (401, 403):
        code, text = (
            "key_rejected",
            f"{provider}: the API key was rejected or lacks access ({status}).",
        )
    elif status == 429:
        code, text = "quota", f"{provider}: too many requests or the quota is used up (429)."
    elif status in (400, 404, 422):
        code, text = "bad_setup", f"{provider}: the session settings were refused ({status})."
    else:
        code, text = "unavailable", f"{provider}: the service returned an error ({status})."
    return RealtimeError(code, f"{text} {detail}".strip())


@dataclass(slots=True)
class RealtimeService:
    config: RealtimeConfig
    transport: httpx.AsyncBaseTransport | None = None
    _models: dict[str, tuple[float, list[str]]] = field(default_factory=dict)

    @property
    def providers(self) -> list[Provider]:
        return list(self.config.providers)

    def _client(self, timeout: float) -> httpx.AsyncClient:
        return httpx.AsyncClient(timeout=timeout, follow_redirects=False, transport=self.transport)

    def expires_at(self, now: float | None = None) -> int:
        return int((time.time() if now is None else now) + self.config.max_minutes * 60 + 60)

    def sign(self, claims: SessionClaims) -> str:
        return sign_session(self.config.signing_key(), claims)

    def read(self, token: str, *, user_id: str) -> SessionClaims:
        return read_session(self.config.signing_key(), token, user_id=user_id)

    # ── OpenAI Realtime (WebRTC) ──

    async def openai_connect(
        self, sdp: str, language: Language | None, about_user: Sequence[str] = ()
    ) -> tuple[str, str]:
        """Forward the browser's SDP offer; returns (answer SDP, call id)."""
        if "openai" not in self.config.providers:
            raise RealtimeError("not_configured", "OpenAI Realtime is not configured.", status=503)
        if not sdp.startswith("v=0") or len(sdp) > MAX_SDP:
            raise RealtimeError(
                "bad_offer", "The browser's connection offer is not valid.", status=422
            )
        session = json.dumps(openai_session(self.config, language, about_user), ensure_ascii=False)
        try:
            async with self._client(25.0) as client:
                response = await client.post(
                    f"{self.config.openai_base}/v1/realtime/calls",
                    headers={
                        "Authorization": f"Bearer {self.config.openai_key}",
                        "Accept": "application/sdp",
                    },
                    files={"sdp": (None, sdp), "session": (None, session)},
                )
        except httpx.TimeoutException as exc:
            raise RealtimeError(
                "timeout", "OpenAI Realtime took too long to answer.", status=504
            ) from exc
        except httpx.HTTPError as exc:
            raise RealtimeError("unavailable", "OpenAI Realtime cannot be reached.") from exc
        if response.is_error:
            raise _status_error("OpenAI Realtime", response)
        match = _LOCATION_CALL.search(response.headers.get("location", ""))
        answer = response.text
        if not match or not answer.startswith("v=0") or len(answer) > MAX_SDP:
            if match:
                await self.openai_hangup(match.group(1))
            raise RealtimeError("bad_answer", "OpenAI Realtime answered in an unexpected form.")
        return answer, match.group(1)

    async def openai_hangup(self, call_id: str) -> None:
        if not _CALL_ID.match(call_id) or not self.config.openai_key:
            return
        try:
            async with self._client(5.0) as client:
                await client.post(
                    f"{self.config.openai_base}/v1/realtime/calls/{call_id}/hangup",
                    headers={"Authorization": f"Bearer {self.config.openai_key}"},
                )
        except httpx.HTTPError:
            return  # the call ends on its own when the browser closes it

    # ── Gemini Live (WebSocket with an ephemeral token) ──

    async def gemini_models(self) -> list[str]:
        """Live models this key can use (`bidiGenerateContent`), cached for half an hour."""
        cache_key = hashlib.sha256(self.config.gemini_key.encode()).hexdigest()
        cached = self._models.get(cache_key)
        if cached and cached[0] > time.monotonic():
            return cached[1]
        names: set[str] = set()
        page: str | None = None
        async with self._client(8.0) as client:
            for _ in range(5):
                params = {"pageSize": "1000", **({"pageToken": page} if page else {})}
                response = await client.get(
                    f"{self.config.gemini_base}/v1beta/models",
                    params=params,
                    headers={"x-goog-api-key": self.config.gemini_key},
                )
                if response.is_error:
                    raise _status_error("Gemini", response)
                data = response.json()
                for model in data.get("models") or []:
                    supported = model.get("supportedGenerationMethods") or []
                    methods = [str(m).lower() for m in supported]
                    name = str(model.get("name", "")).removeprefix("models/")
                    if "bidigeneratecontent" in methods and _MODEL_ID.match(name):
                        names.add(name)
                page = data.get("nextPageToken") or None
                if not page:
                    break
        result = sorted(names)
        self._models[cache_key] = (time.monotonic() + MODEL_CACHE_SECONDS, result)
        return result

    async def gemini_model(self) -> str:
        """The configured model (never replaced), or the best available Live model."""
        if self.config.gemini_model:
            return self.config.gemini_model
        try:
            available = await self.gemini_models()
        except (RealtimeError, httpx.HTTPError, ValueError):
            return DEFAULT_GEMINI_MODEL
        return pick_gemini_model(available) or DEFAULT_GEMINI_MODEL

    async def gemini_connect(
        self, language: Language | None, about_user: Sequence[str] = (), focus: bool = False
    ) -> tuple[str, dict[str, Any]]:
        """A single-use token with the setup locked in; returns (WebSocket URL, setup)."""
        if "gemini" not in self.config.providers:
            raise RealtimeError("not_configured", "Gemini Live is not configured.", status=503)
        model = await self.gemini_model()
        setup = gemini_setup(self.config, model, language, about_user, focus)
        now = datetime.now(UTC)
        body = {
            "uses": 1,
            "expireTime": (
                now + timedelta(minutes=self.config.max_minutes, seconds=90)
            ).isoformat(),
            "newSessionExpireTime": (now + timedelta(seconds=90)).isoformat(),
            "bidiGenerateContentSetup": setup,
        }
        try:
            async with self._client(15.0) as client:
                response = await client.post(
                    f"{self.config.gemini_base}/v1alpha/auth_tokens",
                    headers={"x-goog-api-key": self.config.gemini_key},
                    json=body,
                )
        except httpx.TimeoutException as exc:
            raise RealtimeError(
                "timeout", "Gemini Live took too long to answer.", status=504
            ) from exc
        except httpx.HTTPError as exc:
            raise RealtimeError("unavailable", "Gemini Live cannot be reached.") from exc
        if response.is_error:
            raise _status_error("Gemini Live", response)
        try:
            name = str(response.json().get("name", ""))
        except ValueError:
            name = ""
        if not _TOKEN_NAME.match(name):
            raise RealtimeError("bad_answer", "Gemini Live answered in an unexpected form.")
        url = httpx.URL(
            f"wss://{GEMINI_WS_HOST}/ws/google.ai.generativelanguage.v1alpha."
            "GenerativeService.BidiGenerateContentConstrained",
            params={"access_token": name},
        )
        return str(url), setup

    # ── ElevenLabs Conversational AI agent (WebRTC) ──

    async def elevenlabs_connect(self) -> str:
        """A short-lived conversation token for the owner's agent; the key stays here."""
        if "elevenlabs" not in self.config.providers:
            raise RealtimeError(
                "not_configured", "The ElevenLabs agent is not configured.", status=503
            )
        try:
            async with self._client(15.0) as client:
                response = await client.get(
                    f"{self.config.elevenlabs_base}/v1/convai/conversation/token",
                    params={"agent_id": self.config.elevenlabs_agent_id},
                    headers={"xi-api-key": self.config.elevenlabs_key},
                )
        except httpx.TimeoutException as exc:
            raise RealtimeError(
                "timeout", "ElevenLabs took too long to answer.", status=504
            ) from exc
        except httpx.HTTPError as exc:
            raise RealtimeError("unavailable", "ElevenLabs cannot be reached.") from exc
        if response.is_error:
            raise _status_error("ElevenLabs agent", response)
        try:
            token = response.json().get("token")
        except (ValueError, AttributeError):
            token = None
        if not isinstance(token, str) or not _CONVERSATION_TOKEN.match(token):
            raise RealtimeError("bad_answer", "ElevenLabs answered in an unexpected form.")
        return token


def _version(name: str) -> tuple[int, ...]:
    match = re.search(r"(\d+(?:\.\d+)*)", name)
    return tuple(int(part) for part in match.group(1).split(".")) if match else ()


def pick_gemini_model(available: list[str]) -> str | None:
    """The default model when the key has it; else the newest conversational Live model."""
    if DEFAULT_GEMINI_MODEL in available:
        return DEFAULT_GEMINI_MODEL
    candidates = [
        name
        for name in available
        if ("live" in name.lower() or "native-audio" in name.lower())
        and not _NOT_CONVERSATION.search(name)
    ]
    candidates.sort(
        key=lambda name: (_version(name), "preview" not in name.lower(), name), reverse=True
    )
    return candidates[0] if candidates else None


def build_realtime_service(
    settings: Settings, transport: httpx.AsyncBaseTransport | None = None
) -> RealtimeService:
    return RealtimeService(RealtimeConfig.from_settings(settings), transport)
