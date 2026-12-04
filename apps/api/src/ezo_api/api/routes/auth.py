"""Password sign-in for owner-invited accounts (EZO_AUTH_MODE=token).

- POST /api/auth/invite          {code}            → whose invite it is (email, name)
- POST /api/auth/accept-invite   {code, password}  → sets the password, signs in
- POST /api/auth/login           {email, password} → signs in
- POST /api/auth/logout                            → revokes this sign-in
- POST /api/auth/signup   {email, display_name, password, position?}
                                                    → a pending employee account; the admin
                                                      or the hokim approves it before it can
                                                      sign in
- POST /api/auth/owner-setup {setup_key, password}  → the installation owner (EZO_OWNER_EMAIL)
                                                      sets their admin password; the setup key
                                                      is EZO_API_TOKEN, which already acts as
                                                      the owner

Signing in issues a normal per-user token (30 days), stored only as SHA-256. These three
public routes are rate limited per address and per account; wrong answers all look alike.
"""

from __future__ import annotations

import hmac
import secrets
from datetime import timedelta
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from ezo_api.api.deps import CurrentUser, ServicesDep, SessionDep
from ezo_api.auth.local import USER_TOKEN_PREFIX, token_hash
from ezo_api.auth.passwords import PasswordError, check_strength, hash_password, verify_password
from ezo_api.db.base import utcnow
from ezo_api.db.models import User, UserInvite, UserToken
from ezo_api.security.audit import audit
from ezo_api.security.rate_limit import RateLimitExceededError

router = APIRouter(prefix="/api/auth", tags=["auth"])

SESSION_DAYS = 30
PER_MINUTE = 10


class CodeIn(BaseModel):
    code: str = Field(min_length=10, max_length=200)


class AcceptIn(CodeIn):
    password: str = Field(min_length=1, max_length=200)


class SignupIn(BaseModel):
    email: str = Field(min_length=3, max_length=320, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    display_name: str = Field(min_length=2, max_length=200)
    password: str = Field(min_length=1, max_length=200)
    position: str | None = Field(default=None, max_length=200)


class OwnerSetupIn(BaseModel):
    setup_key: str = Field(min_length=16, max_length=500)
    password: str = Field(min_length=1, max_length=200)


class LoginIn(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=200)


def _limit(services: ServicesDep, request: Request, *keys: str) -> None:
    address = request.client.host if request.client else "unknown"
    try:
        for key in (f"auth-ip:{address}", *keys):
            services.rate_limiter.check(key, PER_MINUTE)
    except RateLimitExceededError as exc:
        raise HTTPException(
            429,
            detail={
                "code": "rate_limited",
                "message": f"Too many attempts. Try again in {exc.retry_after_seconds} seconds.",
            },
        ) from exc


def _token_mode(services: ServicesDep) -> None:
    if services.settings.auth_mode != "token":
        raise HTTPException(
            409, detail={"code": "local_mode", "message": "Sign-in is used only in token mode."}
        )


async def _invite(session: SessionDep, code: str) -> UserInvite:
    invite = await session.scalar(
        select(UserInvite).where(UserInvite.code_sha256 == token_hash(code))
    )
    if (
        invite is None
        or invite.used_at is not None
        or invite.revoked_at is not None
        or invite.expires_at <= utcnow()
    ):
        raise HTTPException(
            404,
            detail={"code": "invite_invalid", "message": "The invite link is invalid or expired."},
        )
    return invite


async def _sign_in(session: SessionDep, user: User, label: str) -> dict[str, Any]:
    secret = USER_TOKEN_PREFIX + secrets.token_urlsafe(32)
    session.add(
        UserToken(
            user_id=user.id,
            token_sha256=token_hash(secret),
            label=label,
            expires_at=utcnow() + timedelta(days=SESSION_DAYS),
        )
    )
    await session.flush()
    return {
        "token": secret,
        "user": {"id": str(user.id), "email": user.email, "display_name": user.display_name},
    }


@router.post("/invite")
async def invite_info(
    body: CodeIn, request: Request, session: SessionDep, services: ServicesDep
) -> dict[str, Any]:
    _token_mode(services)
    _limit(services, request)
    invite = await _invite(session, body.code)
    user = await session.get(User, invite.user_id)
    assert user is not None
    return {
        "email": user.email,
        "display_name": user.display_name,
        "expires_at": invite.expires_at.isoformat(),
    }


@router.post("/accept-invite")
async def accept_invite(
    body: AcceptIn, request: Request, session: SessionDep, services: ServicesDep
) -> dict[str, Any]:
    _token_mode(services)
    _limit(services, request)
    invite = await _invite(session, body.code)
    try:
        check_strength(body.password)
    except PasswordError as exc:
        raise HTTPException(422, detail={"code": "weak_password", "message": str(exc)}) from exc
    user = await session.get(User, invite.user_id)
    if user is None or user.status != "active":
        raise HTTPException(
            404,
            detail={"code": "invite_invalid", "message": "The invite link is invalid or expired."},
        )
    invite.used_at = utcnow()
    user.password_hash = hash_password(body.password)
    signed = await _sign_in(session, user, "Veb (taklif)")
    audit(session, user.id, "account.invite_accepted", "user", user.id, {})
    await session.commit()
    return signed


@router.post("/login")
async def login(
    body: LoginIn, request: Request, session: SessionDep, services: ServicesDep
) -> dict[str, Any]:
    _token_mode(services)
    email = body.email.strip().lower()
    _limit(services, request, f"auth-email:{email}")
    admin = await _admin_login(body.password, email, session, services)
    if admin is not None:
        return admin
    user = await session.scalar(select(User).where(User.email == email))
    ok = verify_password(body.password, user.password_hash if user else None)
    if user is not None and ok and user.status == "pending":
        # Only someone who knows the password learns that the account is still waiting.
        raise HTTPException(
            403,
            detail={
                "code": "pending_approval",
                "message": "Your account is waiting for approval by the administrator.",
            },
        )
    if user is None or not ok or user.status != "active":
        raise HTTPException(
            401, detail={"code": "login_failed", "message": "Wrong email or password."}
        )
    signed = await _sign_in(session, user, "Veb (parol)")
    audit(session, user.id, "account.login", "user", user.id, {})
    await session.commit()
    return signed


async def _admin_login(
    password: str, email: str, session: SessionDep, services: ServicesDep
) -> dict[str, Any] | None:
    """The administrator signs in with EZO_OWNER_EMAIL and EZO_ADMIN_PASSWORD, both set by
    the owner in the hosting settings. Nothing to sign up for or approve. Returns None when
    this is not the administrator, so the normal sign-in runs (same error either way)."""
    configured = services.settings.admin_password
    if configured is None or email != services.settings.owner_email.strip().lower():
        return None
    expected = configured.get_secret_value()
    if len(expected) < 8 or not hmac.compare_digest(password.encode(), expected.encode()):
        return None
    owner = await services.auth.ensure_owner(session)
    owner.role = "super_admin"
    owner.status = "active"
    signed = await _sign_in(session, owner, "Veb (admin)")
    audit(session, owner.id, "account.admin_login", "user", owner.id, {})
    await session.commit()
    return signed


def _weak(password: str) -> None:
    try:
        check_strength(password)
    except PasswordError as exc:
        raise HTTPException(422, detail={"code": "weak_password", "message": str(exc)}) from exc


@router.post("/signup", status_code=202)
async def signup(
    body: SignupIn, request: Request, session: SessionDep, services: ServicesDep
) -> dict[str, Any]:
    """An employee registers; the account stays pending until the admin or hokim approves.

    The reply is the same whether or not the email is already taken, so the form cannot be
    used to find out who has an account."""
    _token_mode(services)
    email = body.email.strip().lower()
    _limit(services, request, f"auth-email:{email}")
    _weak(body.password)
    accepted = {"status": "pending", "message": "Request sent. The administrator will review it."}
    if email == services.settings.owner_email.lower():
        return accepted  # the owner account is set up with the setup key, never by sign-up
    existing = await session.scalar(select(User).where(User.email == email))
    if existing is not None:
        return accepted
    preferences: dict[str, Any] = {}
    if body.position and body.position.strip():
        preferences["position"] = body.position.strip()
    user = User(
        email=email,
        display_name=body.display_name.strip(),
        role="user",
        status="pending",
        tier="free",
        preferences=preferences,
        password_hash=hash_password(body.password),
    )
    session.add(user)
    try:
        await session.flush()
    except IntegrityError:
        await session.rollback()  # a concurrent sign-up with the same email
        return accepted
    audit(session, user.id, "account.signup", "user", user.id, {})
    await session.commit()
    return accepted


@router.post("/owner-setup")
async def owner_setup(
    body: OwnerSetupIn, request: Request, session: SessionDep, services: ServicesDep
) -> dict[str, Any]:
    """The installation owner sets (or resets) their admin password with the setup key.

    The setup key is EZO_API_TOKEN, which already acts as the owner on every route, so this
    grants nothing the key holder did not have; it only lets them sign in with a password.
    """
    _token_mode(services)
    _limit(services, request, "auth-owner-setup")
    if not services.auth.is_owner_token(body.setup_key.strip()):
        raise HTTPException(
            401, detail={"code": "setup_key_invalid", "message": "The setup key is not valid."}
        )
    _weak(body.password)
    owner = await services.auth.ensure_owner(session)
    owner.password_hash = hash_password(body.password)
    owner.role = "super_admin"
    owner.status = "active"
    signed = await _sign_in(session, owner, "Veb (admin)")
    audit(session, owner.id, "account.owner_setup", "user", owner.id, {})
    await session.commit()
    return signed


@router.post("/logout", status_code=204)
async def logout(request: Request, user: CurrentUser, session: SessionDep) -> None:
    header = request.headers.get("authorization", "")
    scheme, _, token = header.partition(" ")
    if scheme.lower() == "bearer" and token.strip().startswith(USER_TOKEN_PREFIX):
        row = await session.scalar(
            select(UserToken).where(UserToken.token_sha256 == token_hash(token.strip()))
        )
        if row is not None and row.user_id == user.id and row.revoked_at is None:
            row.revoked_at = utcnow()
            await session.commit()
