"""Step-up checks: a fresh TOTP code or password before confidential data opens.

Being signed in is not enough for everything. Exporting all memories, reading memories
flagged sensitive or changing the voice profile asks for a second, recent proof: the
account's TOTP code when one is set up, else its password. A passed check opens these
for STEP_UP_MINUTES and only for the sign-in token that passed it (a stolen token from
another device does not inherit it). Every check, passed or failed, is audited.

- Local mode (EZO_AUTH_MODE=local) has no accounts to protect: nothing to check.
- The installation owner's API token (EZO_API_TOKEN) is itself the strongest credential.
"""

from __future__ import annotations

import hmac
import uuid
from datetime import datetime, timedelta
from typing import Literal

from fastapi import HTTPException, Request
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from ezo_api.auth.local import token_hash
from ezo_api.auth.passwords import verify_password
from ezo_api.auth.totp import code as totp_code
from ezo_api.db.base import utcnow
from ezo_api.db.models import StepUpGrant, User
from ezo_api.db.models.user import UsedTotp
from ezo_api.settings import Settings

STEP_UP_MINUTES = 10
Method = Literal["none", "owner_token", "totp", "password", "unavailable"]


def _bearer(request: Request) -> str | None:
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    return token.strip() if scheme.lower() == "bearer" and token.strip() else None


def session_key(request: Request) -> str:
    """The sign-in a grant belongs to: the hash of the bearer token that made the request."""
    token = _bearer(request)
    return token_hash(token) if token else "-"


def _owner_token(request: Request, settings: Settings) -> bool:
    token = _bearer(request)
    expected = settings.api_token.get_secret_value() if settings.api_token else None
    return bool(token and expected and hmac.compare_digest(token.encode(), expected.encode()))


def method_for(user: User, settings: Settings, request: Request) -> Method:
    """How this user proves themselves again."""
    if settings.auth_mode != "token":
        return "none"
    if _owner_token(request, settings):
        return "owner_token"
    if user.email.strip().lower() in settings.totp_keys:
        return "totp"
    is_admin = user.email.strip().lower() == settings.owner_email.strip().lower()
    if user.password_hash or (is_admin and settings.admin_password is not None):
        return "password"
    return "unavailable"


async def check_totp(session: AsyncSession, user: User, secret: str, otp: str) -> bool:
    """A current, never-used six-digit code (±30 s). The counter is spent on success."""
    if not otp.isascii() or not otp.isdigit() or len(otp) != 6:
        return False
    user_id = user.id
    now = int(utcnow().timestamp()) // 30
    counter = next(
        (n for n in (now, now - 1, now + 1) if hmac.compare_digest(otp, totp_code(secret, n))),
        None,
    )
    if counter is None:
        return False
    await session.execute(
        delete(UsedTotp).where(UsedTotp.user_id == user_id, UsedTotp.counter < now - 1)
    )
    session.add(UsedTotp(user_id=user_id, counter=counter))
    try:
        await session.flush()
    except IntegrityError:
        await session.rollback()
        return False
    return True


def _password_ok(user: User, settings: Settings, password: str) -> bool:
    if verify_password(password, user.password_hash):
        return True
    is_admin = user.email.strip().lower() == settings.owner_email.strip().lower()
    configured = settings.admin_password.get_secret_value() if settings.admin_password else ""
    return (
        is_admin
        and len(configured) >= 8
        and hmac.compare_digest(password.encode(), configured.encode())
    )


async def verify(
    session: AsyncSession,
    user: User,
    settings: Settings,
    request: Request,
    *,
    otp: str = "",
    password: str = "",
) -> bool:
    """Check the proof the account's method asks for."""
    method = method_for(user, settings, request)
    if method in ("none", "owner_token"):
        return True
    if method == "totp":
        key = settings.totp_keys[user.email.strip().lower()]
        return await check_totp(session, user, key.get_secret_value(), otp.strip())
    if method == "password":
        return bool(password) and _password_ok(user, settings, password)
    return False


async def grant(
    session: AsyncSession, user_id: uuid.UUID, request: Request, method: str
) -> datetime:
    """Open confidential data for this sign-in; returns when it closes again."""
    now = utcnow()
    await session.execute(
        delete(StepUpGrant).where(StepUpGrant.user_id == user_id, StepUpGrant.expires_at <= now)
    )
    until = now + timedelta(minutes=STEP_UP_MINUTES)
    session.add(
        StepUpGrant(
            user_id=user_id,
            session_sha256=session_key(request),
            method=method,
            expires_at=until,
        )
    )
    await session.flush()
    return until


async def elevated_until(
    session: AsyncSession, user: User, settings: Settings, request: Request
) -> datetime | None:
    """Until when this sign-in may open confidential data (None: a check is needed)."""
    method = method_for(user, settings, request)
    if method in ("none", "owner_token"):
        return utcnow() + timedelta(minutes=STEP_UP_MINUTES)
    found = await session.scalar(
        select(StepUpGrant.expires_at)
        .where(
            StepUpGrant.user_id == user.id,
            StepUpGrant.session_sha256 == session_key(request),
            StepUpGrant.expires_at > utcnow(),
        )
        .order_by(StepUpGrant.expires_at.desc())
        .limit(1)
    )
    return found


async def require(session: AsyncSession, user: User, settings: Settings, request: Request) -> None:
    """Raise 403 step_up_required unless this sign-in passed a recent check."""
    if await elevated_until(session, user, settings, request) is not None:
        return
    method = method_for(user, settings, request)
    raise HTTPException(
        403,
        detail={
            "code": "step_up_required" if method != "unavailable" else "step_up_unavailable",
            "message": (
                "Maxfiy ma'lumot uchun qayta tasdiqlang (TOTP kod yoki parol)."
                if method != "unavailable"
                else "Bu hisobda parol yoki TOTP sozlanmagan: maxfiy ma'lumot ochilmaydi."
            ),
            "method": method,
        },
    )
