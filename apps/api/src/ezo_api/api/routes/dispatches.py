"""Telegram dispatches: list, send (the owner's confirmation), cancel and report.

Only the administrator (installation owner) and the hokim may send in the hokimiyat's name.
"""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select

from ezo_api.api.deps import CurrentUser, ServicesDep, SessionDep, rate_limit
from ezo_api.db.models import Dispatch, User
from ezo_api.dispatch import service as dispatch
from ezo_api.jarvis.telegram import TelegramClient

router = APIRouter(
    prefix="/api/dispatches", tags=["dispatches"], dependencies=[Depends(rate_limit("default"))]
)


def _fail(exc: dispatch.DispatchError) -> HTTPException:
    return HTTPException(exc.status, detail={"code": exc.code, "message": exc.message})


async def _own(session: SessionDep, user_id: uuid.UUID, dispatch_id: uuid.UUID) -> Dispatch:
    row = await session.get(Dispatch, dispatch_id)
    if row is None or row.user_id != user_id:
        raise HTTPException(404, detail={"code": "not_found", "message": "Message not found."})
    return row


def _owner(user: User, services: ServicesDep) -> None:
    if not dispatch.can_send(user, services.settings.owner_email):
        raise HTTPException(
            403,
            detail={
                "code": "forbidden",
                "message": "Only the administrator or the hokim can send messages.",
            },
        )


def _client(services: ServicesDep) -> TelegramClient:
    client = dispatch.client_for(services)
    if client is None:
        raise HTTPException(
            409,
            detail={
                "code": "telegram_not_configured",
                "message": "EZO_TELEGRAM_BOT_TOKEN is not set on the server.",
            },
        )
    return client


@router.get("")
async def list_dispatches(user: CurrentUser, session: SessionDep) -> list[dict[str, Any]]:
    rows = list(
        await session.scalars(
            select(Dispatch)
            .where(Dispatch.user_id == user.id)
            .order_by(Dispatch.created_at.desc())
            .limit(30)
        )
    )
    return [dispatch.dispatch_out(r, await dispatch.deliveries(session, r.id)) for r in rows]


@router.get("/{dispatch_id}")
async def get_dispatch(
    dispatch_id: uuid.UUID, user: CurrentUser, session: SessionDep
) -> dict[str, Any]:
    row = await _own(session, user.id, dispatch_id)
    return dispatch.dispatch_out(row, await dispatch.deliveries(session, row.id))


@router.post("/{dispatch_id}/send", dependencies=[Depends(rate_limit("chat"))])
async def send_dispatch(
    dispatch_id: uuid.UUID, user: CurrentUser, session: SessionDep, services: ServicesDep
) -> dict[str, Any]:
    _owner(user, services)
    row = await _own(session, user.id, dispatch_id)
    client = _client(services)
    try:
        await dispatch.send(session, row, telegram=client, voice=services.voice)
    except dispatch.DispatchError as exc:
        raise _fail(exc) from exc
    await session.commit()
    return dispatch.dispatch_out(row, await dispatch.deliveries(session, row.id))


@router.post("/{dispatch_id}/cancel")
async def cancel_dispatch(
    dispatch_id: uuid.UUID, user: CurrentUser, session: SessionDep
) -> dict[str, Any]:
    row = await _own(session, user.id, dispatch_id)
    try:
        await dispatch.cancel(session, row)
    except dispatch.DispatchError as exc:
        raise _fail(exc) from exc
    await session.commit()
    return dispatch.dispatch_out(row, await dispatch.deliveries(session, row.id))


@router.post("/{dispatch_id}/report", dependencies=[Depends(rate_limit("chat"))])
async def send_dispatch_report(
    dispatch_id: uuid.UUID, user: CurrentUser, session: SessionDep, services: ServicesDep
) -> dict[str, Any]:
    _owner(user, services)
    row = await _own(session, user.id, dispatch_id)
    if row.status not in ("sent", "partly_sent"):
        raise HTTPException(
            409, detail={"code": "not_sent", "message": "This message has not been sent."}
        )
    try:
        result = await dispatch.send_report(
            session, row, telegram=_client(services), voice=services.voice
        )
    except dispatch.DispatchError as exc:
        raise _fail(exc) from exc
    await session.commit()
    return result
