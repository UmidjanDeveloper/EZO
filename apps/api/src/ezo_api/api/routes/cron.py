"""Cron entry point for serverless hosting (Vercel): the work that a long-running server
does in background loops — due Jadval jobs, the new-decisions watch and reading the
Telegram bot — runs here when
the platform's scheduler calls it.

Protected by its own secret (EZO_CRON_SECRET, sent as `Authorization: Bearer …`, as Vercel
Cron and the GitHub Actions workflow do). Without a configured secret the route does not
exist (404), so it is never an open surface.
"""

from __future__ import annotations

import hmac
import logging
from typing import Any

from fastapi import APIRouter, HTTPException, Request

from ezo_api.api.deps import ServicesDep

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/cron", tags=["cron"], include_in_schema=False)


def _authorized(request: Request, secret: str) -> bool:
    header = request.headers.get("authorization", "")
    scheme, _, value = header.partition(" ")
    return scheme.lower() == "bearer" and hmac.compare_digest(
        value.strip().encode(), secret.encode()
    )


@router.api_route("/tick", methods=["GET", "POST"])
async def tick(request: Request, services: ServicesDep) -> dict[str, Any]:
    settings = services.settings
    secret = settings.cron_secret.get_secret_value().strip() if settings.cron_secret else ""
    if not secret:
        raise HTTPException(404, detail={"code": "not_found", "message": "Not found."})
    if not _authorized(request, secret):
        raise HTTPException(401, detail={"code": "unauthorized", "message": "Unauthorized."})
    result: dict[str, Any] = {}

    from ezo_api.schedule.service import tick as run_due

    try:
        result["jobs"] = await run_due(services)
    except Exception:
        logger.exception("Cron: scheduler failed")
        result["jobs"] = "failed"

    from ezo_api.decisions.service import watch_due

    try:
        result["decisions"] = await watch_due(services)
    except Exception:
        logger.exception("Cron: decisions watch failed")
        result["decisions"] = "failed"

    from ezo_api.improve.changes import watch

    try:
        async with services.db.sessionmaker() as session:
            result["doctor"] = len(await watch(session, services.router))
            await session.commit()
    except Exception:
        logger.exception("Cron: runtime change watch failed")
        result["doctor"] = "failed"

    bot_token = (
        settings.telegram_bot_token.get_secret_value().strip()
        if settings.telegram_bot_token
        else ""
    )
    from ezo_api.api.routes.telegram import webhook_mode

    if bot_token and webhook_mode(settings):
        # Telegram pushes updates to the webhook; getUpdates would be refused (409).
        result["telegram"] = "webhook"
    elif bot_token:
        from ezo_api.district.telegram_reports import poll_once
        from ezo_api.jarvis.telegram import TelegramClient, TelegramError

        client = TelegramClient(bot_token)
        try:
            async with services.db.sessionmaker() as session:
                stored, handled = await poll_once(session, client)
                await session.commit()
            result["telegram"] = {"stored": stored, "handled": handled}
        except TelegramError as exc:
            logger.warning("Cron: Telegram reading failed: %s", exc.message)
            result["telegram"] = "failed"
        except Exception:
            logger.exception("Cron: Telegram reading failed")
            result["telegram"] = "failed"

    return result
