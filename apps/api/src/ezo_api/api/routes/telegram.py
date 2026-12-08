"""Telegram webhook: the bot's updates pushed by Telegram (buttons answer at once).

Exists only when both EZO_TELEGRAM_BOT_TOKEN and EZO_TELEGRAM_WEBHOOK_SECRET are set (404
otherwise). Telegram sends the secret back in `X-Telegram-Bot-Api-Secret-Token`; a request
without the exact secret is refused, so nobody else can post fake button presses. Every
accepted update answers 200 (Telegram retries anything else), and errors are logged.

The owner registers the webhook from Optimus (one POST); while it is set, the cron no longer
reads the bot with getUpdates (Telegram refuses both at once).
"""

from __future__ import annotations

import hmac
import json
import logging
import re
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request

from ezo_api.account.entitlements import unlimited
from ezo_api.api.deps import CurrentUser, ServicesDep, SessionDep, rate_limit
from ezo_api.jarvis.telegram import (
    TelegramClient,
    TelegramError,
    answer_callback,
    delete_webhook,
    parse_update,
    set_webhook,
    webhook_info,
)
from ezo_api.security.audit import audit
from ezo_api.settings import Settings

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/telegram", tags=["telegram"])

MAX_UPDATE_BYTES = 256 * 1024
# Telegram's rule for secret_token: 1-256 characters A-Z, a-z, 0-9, _ and -.
_SECRET = re.compile(r"^[A-Za-z0-9_-]{16,256}$")


def _secret(settings: Settings) -> str:
    value = settings.telegram_webhook_secret
    return value.get_secret_value().strip() if value else ""


def _token(settings: Settings) -> str:
    value = settings.telegram_bot_token
    return value.get_secret_value().strip() if value else ""


def webhook_mode(settings: Settings) -> bool:
    return bool(_secret(settings) and _token(settings))


def _client(services: ServicesDep) -> TelegramClient:
    from ezo_api.dispatch.service import client_for

    client = client_for(services)
    if client is None:
        raise HTTPException(
            409,
            detail={
                "code": "telegram_not_configured",
                "message": "EZO_TELEGRAM_BOT_TOKEN is not set on the server.",
            },
        )
    return client


@router.post("/webhook", name="telegram_webhook", include_in_schema=False)
async def telegram_webhook(request: Request, services: ServicesDep) -> dict[str, Any]:
    secret = _secret(services.settings)
    if not webhook_mode(services.settings):
        raise HTTPException(404, detail={"code": "not_found", "message": "Not found."})
    given = request.headers.get("x-telegram-bot-api-secret-token", "")
    if not hmac.compare_digest(given.encode(), secret.encode()):
        raise HTTPException(401, detail={"code": "unauthorized", "message": "Unauthorized."})
    # The edge guard lets this path through without Optimus's API token, so the size limit is
    # enforced here while the body arrives.
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > MAX_UPDATE_BYTES:
            return {"ok": True}
    try:
        update = json.loads(body)
    except ValueError:
        return {"ok": True}
    item = parse_update(update)
    if item is None or not item.chat_id:
        return {"ok": True}
    client = _client(services)
    if item.callback_id:
        try:
            await answer_callback(client, item.callback_id)
        except TelegramError as exc:
            logger.info("Telegram callback answer failed: %s", exc.message)
    from ezo_api.district.telegram_reports import process, store

    try:
        async with services.db.sessionmaker() as session:
            await store(session, item)
            await session.commit()
            await process(session, client)
            await session.commit()
    except Exception:
        logger.exception("Telegram webhook update failed")
    return {"ok": True}


def _require_owner(user: Any, services: ServicesDep) -> None:
    if not unlimited(user, services.settings.owner_email):
        raise HTTPException(
            403, detail={"code": "forbidden", "message": "Only the owner can manage the bot."}
        )


@router.get("/webhook/status", dependencies=[Depends(rate_limit("default"))])
async def webhook_status(user: CurrentUser, services: ServicesDep) -> dict[str, Any]:
    """Configured / not configured and Telegram's own view of the webhook (no URL, no keys)."""
    _require_owner(user, services)
    settings = services.settings
    out: dict[str, Any] = {
        "token_set": bool(_token(settings)),
        "secret_set": bool(_secret(settings)),
        "mode": "webhook" if webhook_mode(settings) else "polling",
    }
    if out["token_set"]:
        try:
            out["telegram"] = await webhook_info(_client(services))
        except TelegramError as exc:
            out["telegram"] = {"error": exc.code}
    return out


@router.post("/webhook/register", dependencies=[Depends(rate_limit("chat"))])
async def register_webhook(
    request: Request, user: CurrentUser, session: SessionDep, services: ServicesDep
) -> dict[str, Any]:
    _require_owner(user, services)
    secret = _secret(services.settings)
    if not _SECRET.match(secret):
        raise HTTPException(
            409,
            detail={
                "code": "secret_not_configured",
                "message": "Set EZO_TELEGRAM_WEBHOOK_SECRET (16+ characters: letters, digits, "
                "_ or -) on the server first.",
            },
        )
    url = str(request.url_for("telegram_webhook"))
    if url.startswith("http://"):
        url = "https://" + url.removeprefix("http://")  # Telegram accepts HTTPS only
    try:
        await set_webhook(_client(services), url, secret)
    except TelegramError as exc:
        raise HTTPException(
            502, detail={"code": "telegram_" + exc.code, "message": exc.message}
        ) from None
    audit(session, user.id, "telegram.webhook_set", "telegram", None, {})
    await session.commit()
    return {"ok": True, "mode": "webhook"}


@router.delete("/webhook/register", dependencies=[Depends(rate_limit("chat"))])
async def unregister_webhook(
    user: CurrentUser, session: SessionDep, services: ServicesDep
) -> dict[str, Any]:
    _require_owner(user, services)
    try:
        await delete_webhook(_client(services))
    except TelegramError as exc:
        raise HTTPException(
            502, detail={"code": "telegram_" + exc.code, "message": exc.message}
        ) from None
    audit(session, user.id, "telegram.webhook_deleted", "telegram", None, {})
    await session.commit()
    return {"ok": True}
