"""Password sign-in for owner-invited accounts (EZO_AUTH_MODE=token).

- POST /api/auth/invite          {code}            → whose invite it is (email, name)
- POST /api/auth/accept-invite   {code, password}  → sets the password, signs in
- POST /api/auth/login           {email, password} → signs in
- POST /api/auth/logout                            → revokes this sign-in
- POST /api/auth/signup   {email, first_name, last_name, password, position?}
                                                    → a pending employee account. With account
                                                      emails set up (EZO_SMTP_*), a confirmation
                                                      link goes to that address and opening it
                                                      activates the account; without them the
                                                      admin or the hokim approves it
- POST /api/auth/verify-email    {code}            → confirms the address, signs in
- POST /api/auth/forgot-password {email}           → a password reset link by email
- POST /api/auth/reset-password  {code, password}  → sets a new password, signs in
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
from ezo_api.db.models import EmailCode, User, UserInvite, UserToken
from ezo_api.mail import Mail, MailError
from ezo_api.security import step_up
from ezo_api.security.audit import audit
from ezo_api.security.rate_limit import RateLimitExceededError

router = APIRouter(prefix="/api/auth", tags=["auth"])

SESSION_DAYS = 30
PER_MINUTE = 10
VERIFY_HOURS = 48
RESET_MINUTES = 60


class CodeIn(BaseModel):
    otp: str = Field(default="", max_length=6)
    code: str = Field(min_length=10, max_length=200)


class AcceptIn(CodeIn):
    password: str = Field(min_length=1, max_length=200)


class SignupIn(BaseModel):
    email: str = Field(min_length=3, max_length=320, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    first_name: str | None = Field(default=None, max_length=100)
    last_name: str | None = Field(default=None, max_length=100)
    display_name: str | None = Field(default=None, max_length=200)
    """Older clients send the whole name here instead of first and last name."""
    password: str = Field(min_length=1, max_length=200)
    position: str | None = Field(default=None, max_length=200)


class EmailIn(BaseModel):
    email: str = Field(min_length=3, max_length=320)


class ResetIn(CodeIn):
    password: str = Field(min_length=1, max_length=200)


class OwnerSetupIn(BaseModel):
    otp: str = Field(default="", max_length=6)
    setup_key: str = Field(min_length=16, max_length=500)
    password: str = Field(min_length=1, max_length=200)


class StepUpIn(BaseModel):
    otp: str = Field(default="", max_length=6)
    password: str = Field(default="", max_length=200)


class LoginIn(BaseModel):
    otp: str = Field(default="", max_length=6)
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


async def _sign_in(
    session: SessionDep, user: User, label: str, services: ServicesDep, otp: str
) -> dict[str, Any]:
    key = services.settings.totp_keys.get(user.email.strip().lower())
    if key is not None:
        if not await step_up.check_totp(session, user, key.get_secret_value(), otp):
            raise HTTPException(
                401,
                detail={"code": "otp_required", "message": "TOTP · 6 raqamli yangi kod kiriting."},
            )
        audit(session, user.id, "account.totp_verified", "user", user.id, {})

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
    signed = await _sign_in(session, user, "Veb (taklif)", services, body.otp)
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
    admin = await _admin_login(body.password, email, session, services, body.otp)
    if admin is not None:
        return admin
    user = await session.scalar(select(User).where(User.email == email))
    ok = verify_password(body.password, user.password_hash if user else None)
    if user is not None and ok and user.status == "pending":
        # Only someone who knows the password learns that the account is still waiting.
        if services.mail().configured and user.email_verified_at is None:
            raise HTTPException(
                403,
                detail={
                    "code": "email_not_verified",
                    "message": "Confirm your email first: open the link we sent to it.",
                },
            )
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
    signed = await _sign_in(session, user, "Veb (parol)", services, body.otp)
    audit(session, user.id, "account.login", "user", user.id, {})
    await session.commit()
    return signed


async def _admin_login(
    password: str, email: str, session: SessionDep, services: ServicesDep, otp: str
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
    signed = await _sign_in(session, owner, "Veb (admin)", services, otp)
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
    """An employee registers with their own email and password.

    With account emails set up, a confirmation link goes to that address and opening it
    activates the account (the employee role; only the admin makes someone a hokim).
    Without them the account waits for the admin's or the hokim's approval.

    The reply is the same whether or not the email is already taken, so the form cannot be
    used to find out who has an account."""
    _token_mode(services)
    email = body.email.strip().lower()
    _limit(services, request, f"auth-email:{email}")
    _weak(body.password)
    first = (body.first_name or "").strip()
    last = (body.last_name or "").strip()
    name = " ".join(p for p in (first, last) if p) or (body.display_name or "").strip()
    if len(name) < 2:
        raise HTTPException(
            422, detail={"code": "name_required", "message": "Enter your first and last name."}
        )
    mailer = services.mail()
    if mailer.configured:
        accepted = {
            "status": "verify_email",
            "message": "Check your email: open the confirmation link we sent.",
        }
    else:
        accepted = {
            "status": "pending",
            "message": "Request sent. The administrator will review it.",
        }
    if email == services.settings.owner_email.lower():
        return accepted  # the owner account is set up with the setup key, never by sign-up
    existing = await session.scalar(select(User).where(User.email == email))
    if existing is not None:
        if (
            mailer.configured
            and existing.status == "pending"
            and existing.email_verified_at is None
        ):
            # Signed up before and lost the email: a fresh link (the new password wins,
            # since only the address's owner can open it).
            existing.password_hash = hash_password(body.password)
            await _send_code(session, services, request, existing, "verify")
            await session.commit()
        return accepted
    preferences: dict[str, Any] = {}
    if body.position and body.position.strip():
        preferences["position"] = body.position.strip()
    user = User(
        email=email,
        display_name=name[:200],
        first_name=first[:100] or None,
        last_name=last[:100] or None,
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
    if mailer.configured:
        await _send_code(session, services, request, user, "verify")
    await session.commit()
    return accepted


def _web_origin(request: Request, services: ServicesDep) -> str:
    """Where links in emails point: the site the request came from when it is one of the
    allowed web origins, else the first allowed origin."""
    allowed = [o.rstrip("/") for o in services.settings.cors_origins if o.startswith("http")]
    origin = (request.headers.get("origin") or "").rstrip("/")
    if origin in allowed:
        return origin
    return allowed[0] if allowed else "http://localhost:3000"


_MAIL_TEXT = {
    "verify": (
        "Hamroh: emailingizni tasdiqlang",
        "Assalomu alaykum, {name}!\n\nHamroh'da ro‘yxatdan o‘tishni yakunlash uchun "
        "havolani oching:\n{link}\n\nHavola {hours} soat amal qiladi. Agar siz ro‘yxatdan "
        "o‘tmagan bo‘lsangiz, bu xatga e'tibor bermang.\n\n— Hamroh",
    ),
    "reset": (
        "Hamroh: parolni tiklash",
        "Assalomu alaykum, {name}!\n\nYangi parol qo‘yish uchun havolani oching:\n{link}"
        "\n\nHavola {minutes} daqiqa amal qiladi. Agar parolni tiklashni so‘ramagan "
        "bo‘lsangiz, bu xatga e'tibor bermang: parolingiz o‘zgarmaydi.\n\n— Hamroh",
    ),
}


async def _send_code(
    session: SessionDep, services: ServicesDep, request: Request, user: User, purpose: str
) -> None:
    """Make a one-time link for this person and email it. Earlier unused links of the same
    kind stop working, so only the newest email counts."""
    now = utcnow()
    earlier = await session.scalars(
        select(EmailCode).where(
            EmailCode.user_id == user.id,
            EmailCode.purpose == purpose,
            EmailCode.used_at.is_(None),
        )
    )
    for row in earlier:
        row.used_at = now
    code = secrets.token_urlsafe(32)
    lifetime = (
        timedelta(hours=VERIFY_HOURS) if purpose == "verify" else timedelta(minutes=RESET_MINUTES)
    )
    session.add(
        EmailCode(
            user_id=user.id,
            purpose=purpose,
            code_sha256=token_hash(code),
            expires_at=now + lifetime,
        )
    )
    await session.flush()
    page = "verify" if purpose == "verify" else "reset"
    link = f"{_web_origin(request, services)}/{page}?code={code}"
    subject, text = _MAIL_TEXT[purpose]
    name = user.first_name or user.display_name.split(" ")[0]
    try:
        await services.mail().send(
            Mail(
                to=user.email,
                subject=subject,
                text=text.format(name=name, link=link, hours=VERIFY_HOURS, minutes=RESET_MINUTES),
            )
        )
    except MailError as exc:
        audit(
            session, user.id, f"account.email_failed.{purpose}", "user", user.id, {"kind": exc.kind}
        )
        await session.commit()
        raise HTTPException(
            503,
            detail={
                "code": "email_failed",
                "message": "The email could not be sent. Try again later or ask the administrator.",
            },
        ) from exc
    audit(session, user.id, f"account.email_sent.{purpose}", "user", user.id, {})


async def _use_code(session: SessionDep, code: str, purpose: str) -> tuple[EmailCode, User]:
    row = await session.scalar(select(EmailCode).where(EmailCode.code_sha256 == token_hash(code)))
    user = await session.get(User, row.user_id) if row is not None else None
    if (
        row is None
        or user is None
        or row.purpose != purpose
        or row.used_at is not None
        or row.expires_at <= utcnow()
        or user.status == "disabled"
    ):
        raise HTTPException(
            404,
            detail={"code": "link_invalid", "message": "The link is invalid or expired."},
        )
    row.used_at = utcnow()
    return row, user


@router.post("/verify-email")
async def verify_email(
    body: CodeIn, request: Request, session: SessionDep, services: ServicesDep
) -> dict[str, Any]:
    """The person opened the confirmation link: the address is theirs, the account is on."""
    _token_mode(services)
    _limit(services, request)
    _, user = await _use_code(session, body.code.strip(), "verify")
    user.email_verified_at = utcnow()
    if user.status == "pending":
        user.status = "active"
    signed = await _sign_in(session, user, "Veb (parol)", services, body.otp)
    audit(session, user.id, "account.email_verified", "user", user.id, {})
    await session.commit()
    return signed


@router.post("/forgot-password", status_code=202)
async def forgot_password(
    body: EmailIn, request: Request, session: SessionDep, services: ServicesDep
) -> dict[str, Any]:
    """A reset link by email. The same reply for every address, so it reveals nobody."""
    _token_mode(services)
    email = body.email.strip().lower()
    _limit(services, request, f"auth-email:{email}")
    if not services.mail().configured:
        raise HTTPException(
            409,
            detail={
                "code": "email_not_configured",
                "message": "Password reset by email is not set up. Ask the administrator.",
            },
        )
    user = await session.scalar(select(User).where(User.email == email))
    if user is not None and user.status == "active":
        await _send_code(session, services, request, user, "reset")
        await session.commit()
    return {"status": "sent", "message": "If this address has an account, a link was sent."}


@router.post("/reset-password")
async def reset_password(
    body: ResetIn, request: Request, session: SessionDep, services: ServicesDep
) -> dict[str, Any]:
    """A new password from the emailed link. Every earlier sign-in of the account ends."""
    _token_mode(services)
    _limit(services, request)
    _weak(body.password)
    _, user = await _use_code(session, body.code.strip(), "reset")
    user.password_hash = hash_password(body.password)
    user.email_verified_at = user.email_verified_at or utcnow()
    now = utcnow()
    tokens = await session.scalars(
        select(UserToken).where(UserToken.user_id == user.id, UserToken.revoked_at.is_(None))
    )
    for token in tokens:
        token.revoked_at = now
    signed = await _sign_in(session, user, "Veb (parol)", services, body.otp)
    audit(session, user.id, "account.password_reset", "user", user.id, {})
    await session.commit()
    return signed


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
    signed = await _sign_in(session, owner, "Veb (admin)", services, body.otp)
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


@router.get("/step-up")
async def step_up_status(
    request: Request, user: CurrentUser, session: SessionDep, services: ServicesDep
) -> dict[str, Any]:
    """Whether this sign-in may open confidential data now, and how to prove it if not."""
    until = await step_up.elevated_until(session, user, services.settings, request)
    return {
        "method": step_up.method_for(user, services.settings, request),
        "elevated": until is not None,
        "until": until.isoformat() if until else None,
        "minutes": step_up.STEP_UP_MINUTES,
    }


@router.post("/step-up")
async def step_up_verify(
    body: StepUpIn,
    request: Request,
    user: CurrentUser,
    session: SessionDep,
    services: ServicesDep,
) -> dict[str, Any]:
    """A fresh TOTP code (or the password when TOTP is not set up) opens confidential data
    for this sign-in for a few minutes. Failures look alike and are rate limited."""
    user_id = user.id  # read before a failed TOTP check rolls the session back
    _limit(services, request, f"step-up:{user_id}")
    method = step_up.method_for(user, services.settings, request)
    if method == "unavailable":
        raise HTTPException(
            409,
            detail={
                "code": "step_up_unavailable",
                "message": "Bu hisobda parol yoki TOTP sozlanmagan.",
            },
        )
    ok = await step_up.verify(
        session, user, services.settings, request, otp=body.otp, password=body.password
    )
    if not ok:
        audit(session, user_id, "account.step_up_failed", "user", user_id, {"method": method})
        await session.commit()
        raise HTTPException(
            401,
            detail={
                "code": "step_up_failed",
                "message": "Kod yoki parol noto'g'ri.",
                "method": method,
            },
        )
    until = await step_up.grant(session, user_id, request, method)
    audit(session, user_id, "account.step_up", "user", user_id, {"method": method})
    await session.commit()
    return {"elevated": True, "until": until.isoformat(), "method": method}
