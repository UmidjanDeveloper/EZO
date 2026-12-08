"""Telegram Bot API adapter: recipient linking and document delivery with real receipts.

Constraints honoured (Telegram Bot API):
- a bot can only message a chat that started it, so every recipient is linked by the
  person sending ``/start <one-time code>`` to Optimus's bot; Optimus stores that chat id;
- a delivery is only recorded as delivered when Telegram answers ``ok: true`` with a
  ``message_id`` for exactly that chat. Anything else is a failure with its reason.

The bot token is server configuration (``EZO_TELEGRAM_BOT_TOKEN``); it is never logged,
stored in the database, returned by the API or put into error messages.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
from dataclasses import dataclass
from typing import Any

import httpx

API = "https://api.telegram.org"
MAX_DOCUMENT_BYTES = 20 * 1024 * 1024


class _RedactBotURL(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        # HTTPX INFO records include full request URLs (and hence bot credentials).
        record.msg = re.sub(
            r"https://api\.telegram\.org/bot[^/\s]+/",
            "https://api.telegram.org/bot[REDACTED]/",
            record.getMessage(),
        )
        record.args = ()
        return True


logging.getLogger("httpx").addFilter(_RedactBotURL())


class TelegramError(Exception):
    def __init__(self, code: str, message: str, *, outcome_unknown: bool = False) -> None:
        self.code = code
        self.message = message
        self.outcome_unknown = outcome_unknown
        super().__init__(message)


@dataclass(frozen=True, slots=True)
class StartMessage:
    chat_id: str
    name: str


@dataclass(frozen=True, slots=True)
class DeliveryReceipt:
    chat_id: str
    message_id: int
    date: int
    document_sha256: str
    file_name: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "provider": "telegram",
            "chat_id": self.chat_id,
            "message_id": self.message_id,
            "date": self.date,
            "document_sha256": self.document_sha256,
            "file_name": self.file_name,
        }


def _ipv4_transport() -> httpx.AsyncHTTPTransport:
    """IPv4 only, and a failed connect is retried (nothing was sent yet, so it is safe).

    Serverless hosts without IPv6 egress can hang on Telegram's AAAA address until the
    connect timeout; binding to 0.0.0.0 keeps the connection on IPv4."""
    # The outgoing source address (it picks IPv4); nothing listens on it.
    return httpx.AsyncHTTPTransport(local_address="0.0.0.0", retries=2)  # noqa: S104


class TelegramClient:
    def __init__(self, token: str, *, transport: httpx.AsyncBaseTransport | None = None) -> None:
        if not token or ":" not in token:
            raise ValueError("A Telegram bot token is required")
        self._token = token
        self._transport = transport

    def _url(self, method: str) -> str:
        return f"{API}/bot{self._token}/{method}"

    async def _call(
        self,
        method: str,
        *,
        data: dict[str, Any] | None = None,
        files: Any = None,
        sends: bool = False,
    ) -> Any:
        try:
            async with httpx.AsyncClient(
                transport=self._transport or _ipv4_transport(),
                timeout=httpx.Timeout(30.0, connect=10.0),
            ) as client:
                response = await client.post(self._url(method), data=data, files=files)
        except httpx.TimeoutException:
            # A send may have reached Telegram before the timeout: never auto-retry it.
            raise TelegramError(
                "timeout", "Telegram did not answer in time.", outcome_unknown=sends
            ) from None
        except httpx.HTTPError:
            raise TelegramError(
                "unreachable", "Telegram could not be reached.", outcome_unknown=sends
            ) from None
        try:
            body = response.json()
        except ValueError:
            raise TelegramError(
                "bad_response",
                f"Telegram answered HTTP {response.status_code}.",
                outcome_unknown=sends,
            ) from None
        if not isinstance(body, dict) or body.get("ok") is not True:
            description = (
                str((body or {}).get("description", ""))[:160] if isinstance(body, dict) else ""
            )
            raise TelegramError(
                "rejected",
                f"Telegram refused the request: {description.replace(self._token, chr(42) * 3)}",
            )
        return body.get("result")

    async def bot_username(self) -> str:
        result = await self._call("getMe")
        username = result.get("username") if isinstance(result, dict) else None
        if not username:
            raise TelegramError("bad_response", "Telegram did not return the bot name.")
        return str(username)

    async def find_start(self, code: str) -> StartMessage | None:
        """The private chat that sent exactly ``/start <code>`` (recent updates only)."""
        result = await self._call(
            "getUpdates", data={"limit": 100, "allowed_updates": '["message"]'}
        )
        for update in result if isinstance(result, list) else []:
            message = update.get("message") if isinstance(update, dict) else None
            if not isinstance(message, dict):
                continue
            chat = message.get("chat") or {}
            if chat.get("type") != "private" or message.get("text") != f"/start {code}":
                continue
            sender = message.get("from") or {}
            name = " ".join(
                str(part) for part in (sender.get("first_name"), sender.get("last_name")) if part
            ) or str(sender.get("username") or "")
            return StartMessage(chat_id=str(chat.get("id")), name=name[:120])
        return None

    async def send_document(
        self, chat_id: str, data: bytes, file_name: str, caption: str
    ) -> DeliveryReceipt:
        if not data or len(data) > MAX_DOCUMENT_BYTES:
            raise TelegramError("too_large", "The document is empty or over 20 MB.")
        result = await self._call(
            "sendDocument",
            data={"chat_id": chat_id, "caption": caption[:1000]},
            files={"document": (file_name, data, "application/pdf")},
            sends=True,
        )
        if (
            not isinstance(result, dict)
            or not isinstance(result.get("message_id"), int)
            or str((result.get("chat") or {}).get("id")) != str(chat_id)
            or not result.get("document")
        ):
            raise TelegramError(
                "unverified",
                "Telegram's answer does not confirm this delivery.",
                outcome_unknown=True,
            )
        return DeliveryReceipt(
            chat_id=str(chat_id),
            message_id=int(result["message_id"]),
            date=int(result.get("date") or 0),
            document_sha256=hashlib.sha256(data).hexdigest(),
            file_name=file_name,
        )


@dataclass(frozen=True, slots=True)
class TextReceipt:
    chat_id: str
    message_id: int


Buttons = list[list[tuple[str, str]]]
"""Inline keyboard rows of (label, callback data ≤ 64 bytes)."""


def _markup(buttons: Buttons) -> str:
    return json.dumps(
        {
            "inline_keyboard": [
                [{"text": label, "callback_data": data} for label, data in row] for row in buttons
            ]
        },
        ensure_ascii=False,
    )


def _confirmed(result: Any, chat_id: str) -> dict[str, Any]:
    if (
        not isinstance(result, dict)
        or not isinstance(result.get("message_id"), int)
        or str((result.get("chat") or {}).get("id")) != str(chat_id)
    ):
        raise TelegramError(
            "unverified", "Telegram's answer does not confirm this delivery.", outcome_unknown=True
        )
    return result


def _contact_keyboard(label: str) -> str:
    return json.dumps(
        {
            "keyboard": [[{"text": label, "request_contact": True}]],
            "one_time_keyboard": True,
            "resize_keyboard": True,
        },
        ensure_ascii=False,
    )


async def send_text(
    client: TelegramClient,
    chat_id: str,
    text: str,
    *,
    buttons: Buttons | None = None,
    ask_contact: str | None = None,
    remove_keyboard: bool = False,
) -> TextReceipt:
    """A text message, recorded only when Telegram confirms it for exactly that chat.

    `ask_contact` shows one button with that label that shares the person's own phone number
    (Telegram only offers their own); `remove_keyboard` hides it again."""
    data: dict[str, Any] = {"chat_id": chat_id, "text": text[:4000]}
    if buttons:
        data["reply_markup"] = _markup(buttons)
    elif ask_contact:
        data["reply_markup"] = _contact_keyboard(ask_contact)
    elif remove_keyboard:
        data["reply_markup"] = json.dumps({"remove_keyboard": True})
    result = _confirmed(await client._call("sendMessage", data=data, sends=True), chat_id)
    return TextReceipt(chat_id=str(chat_id), message_id=int(result["message_id"]))


@dataclass(frozen=True, slots=True)
class VoiceReceipt:
    chat_id: str
    message_id: int
    file_id: str
    """Telegram's id for the uploaded audio: later recipients get it without a new upload."""


async def send_voice(
    client: TelegramClient,
    chat_id: str,
    *,
    caption: str,
    audio: bytes | None = None,
    file_name: str = "ezo.mp3",
    mime_type: str = "audio/mpeg",
    file_id: str | None = None,
) -> VoiceReceipt:
    """A playable voice message (Telegram takes OGG/Opus, MP3 or M4A), from bytes or an
    earlier upload's file id."""
    data: dict[str, Any] = {"chat_id": chat_id, "caption": caption[:1000]}
    files = None
    if file_id:
        data["voice"] = file_id
    elif audio and len(audio) <= MAX_DOCUMENT_BYTES:
        files = {"voice": (file_name, audio, mime_type)}
    else:
        raise TelegramError("too_large", "The voice message is empty or over 20 MB.")
    result = _confirmed(
        await client._call("sendVoice", data=data, files=files, sends=True), chat_id
    )
    # Telegram sends a file it cannot play as a voice note back as an audio/document.
    sent = result.get("voice") or result.get("audio") or result.get("document") or {}
    return VoiceReceipt(
        chat_id=str(chat_id),
        message_id=int(result["message_id"]),
        file_id=str(sent.get("file_id") or ""),
    )


async def send_file(
    client: TelegramClient, chat_id: str, data: bytes, file_name: str, mime_type: str, caption: str
) -> TextReceipt:
    if not data or len(data) > MAX_DOCUMENT_BYTES:
        raise TelegramError("too_large", "The document is empty or over 20 MB.")
    result = _confirmed(
        await client._call(
            "sendDocument",
            data={"chat_id": chat_id, "caption": caption[:1000]},
            files={"document": (file_name, data, mime_type)},
            sends=True,
        ),
        chat_id,
    )
    return TextReceipt(chat_id=str(chat_id), message_id=int(result["message_id"]))


async def answer_callback(client: TelegramClient, callback_id: str, text: str = "") -> None:
    """Stops the button's loading spinner (and shows `text` briefly)."""
    data = {"callback_query_id": callback_id}
    if text:
        data["text"] = text[:200]
    await client._call("answerCallbackQuery", data=data)


async def edit_text(client: TelegramClient, chat_id: str, message_id: int, text: str) -> None:
    """Replace a sent message's text and drop its buttons (shows the person's answer in it)."""
    await client._call(
        "editMessageText",
        data={
            "chat_id": chat_id, "message_id": message_id, "text": text[:4096],
            "reply_markup": _markup([]),
        },
    )  # fmt: skip


async def remove_buttons(client: TelegramClient, chat_id: str, message_id: int) -> None:
    await client._call(
        "editMessageReplyMarkup",
        data={"chat_id": chat_id, "message_id": message_id, "reply_markup": _markup([])},
    )


WEBHOOK_UPDATES = '["message","callback_query"]'


async def set_webhook(client: TelegramClient, url: str, secret: str) -> None:
    await client._call(
        "setWebhook",
        data={"url": url, "secret_token": secret, "allowed_updates": WEBHOOK_UPDATES},
    )


async def delete_webhook(client: TelegramClient) -> None:
    await client._call("deleteWebhook", data={"drop_pending_updates": "false"})


async def webhook_info(client: TelegramClient) -> dict[str, Any]:
    """Whether a webhook is set and its last error; the URL itself is not returned."""
    result = await client._call("getWebhookInfo")
    info = result if isinstance(result, dict) else {}
    return {
        "set": bool(info.get("url")),
        "pending_updates": int(info.get("pending_update_count") or 0),
        "last_error": str(info.get("last_error_message") or "")[:200],
        "last_error_date": int(info.get("last_error_date") or 0),
    }


@dataclass(frozen=True, slots=True)
class IncomingText:
    update_id: int
    chat_id: str
    name: str
    text: str
    date: int
    callback_id: str = ""
    """Set for a pressed inline button; `text` is then "/cb <callback data>"."""


def _sender_name(sender: dict[str, Any]) -> str:
    name = " ".join(
        str(part) for part in (sender.get("first_name"), sender.get("last_name")) if part
    ) or str(sender.get("username") or "")
    return name[:120]


def parse_update(update: Any) -> IncomingText | None:
    """A private text message or a pressed button; other updates give an empty chat id (the
    caller skips them but moves past them). None when it is not an update at all."""
    if not isinstance(update, dict) or not isinstance(update.get("update_id"), int):
        return None
    update_id = update["update_id"]
    callback = update.get("callback_query")
    if isinstance(callback, dict):
        message = callback.get("message") or {}
        chat = message.get("chat") or {}
        data = callback.get("data")
        if chat.get("type") != "private" or not isinstance(data, str):
            return IncomingText(update_id, "", "", "", 0)
        return IncomingText(
            update_id,
            str(chat.get("id")),
            _sender_name(callback.get("from") or {}),
            "/cb " + data[:64],
            int(message.get("date") or 0),
            callback_id=str(callback.get("id") or ""),
        )
    message = update.get("message")
    contact = message.get("contact") if isinstance(message, dict) else None
    if isinstance(message, dict) and isinstance(contact, dict):
        # A shared phone number counts only when it is the sender's own (Telegram sets
        # contact.user_id to the sender for the "share my number" button).
        chat = message.get("chat") or {}
        sender = message.get("from") or {}
        own = contact.get("user_id") is not None and contact.get("user_id") == sender.get("id")
        phone = re.sub(r"\D", "", str(contact.get("phone_number") or ""))[:16]
        return IncomingText(
            update_id,
            str(chat.get("id")) if chat.get("type") == "private" else "",
            _sender_name(sender),
            f"/contact {phone}" if own and phone else "/contact-other",
            int(message.get("date") or 0),
        )
    if not isinstance(message, dict) or not isinstance(message.get("text"), str):
        return IncomingText(update_id, "", "", "", 0)  # skip, but move past it
    chat = message.get("chat") or {}
    return IncomingText(
        update_id,
        str(chat.get("id")) if chat.get("type") == "private" else "",
        _sender_name(message.get("from") or {}),
        message["text"][:4000],
        int(message.get("date") or 0),
    )


async def get_updates(client: TelegramClient, offset: int | None) -> list[IncomingText]:
    """Private text messages and pressed buttons after `offset` (Telegram forgets the earlier
    ones once asked with a higher offset, so callers store what they read)."""
    data: dict[str, Any] = {"limit": 100, "timeout": 0, "allowed_updates": WEBHOOK_UPDATES}
    if offset is not None:
        data["offset"] = offset
    result = await client._call("getUpdates", data=data)
    return [item for u in (result if isinstance(result, list) else []) if (item := parse_update(u))]
