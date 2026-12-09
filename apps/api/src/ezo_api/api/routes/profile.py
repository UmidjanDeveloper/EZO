"""The signed-in person's own profile: name, photo and password.

- PATCH  /api/me/profile   {first_name, last_name}            → the updated user
- PUT    /api/me/avatar    multipart file (PNG, JPEG or WebP)  → the updated user
- GET    /api/me/avatar                                        → the photo
- DELETE /api/me/avatar                                        → the updated user
- POST   /api/me/password  {current_password, new_password}    → other sign-ins end
"""

from __future__ import annotations

import hmac
from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, Request, Response, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import select

from ezo_api.api.deps import CurrentUser, ServicesDep, SessionDep, rate_limit
from ezo_api.api.serializers import user_out
from ezo_api.auth.local import token_hash
from ezo_api.auth.passwords import PasswordError, check_strength, hash_password, verify_password
from ezo_api.db.base import utcnow
from ezo_api.db.models import User, UserAvatar, UserToken
from ezo_api.schemas.api import UserOut
from ezo_api.security.audit import audit

router = APIRouter(prefix="/api/me", tags=["profile"])
limited = [Depends(rate_limit("default"))]

MAX_AVATAR_BYTES = 512 * 1024


class ProfileIn(BaseModel):
    first_name: str = Field(min_length=1, max_length=100)
    last_name: str = Field(default="", max_length=100)


class PasswordIn(BaseModel):
    current_password: str = Field(min_length=1, max_length=200)
    new_password: str = Field(min_length=1, max_length=200)


async def _me(session: SessionDep, current: User) -> User:
    user = await session.get(User, current.id)
    if user is None:
        raise HTTPException(401, detail="User not found.")
    return user


@router.patch("/profile", dependencies=limited)
async def update_profile(body: ProfileIn, session: SessionDep, current: CurrentUser) -> UserOut:
    user = await _me(session, current)
    first = body.first_name.strip()
    last = body.last_name.strip()
    if not first:
        raise HTTPException(
            422, detail={"code": "name_required", "message": "Enter your first name."}
        )
    user.first_name = first
    user.last_name = last or None
    user.display_name = " ".join(p for p in (first, last) if p)[:200]
    audit(session, user.id, "account.profile_updated", "user", user.id, {})
    await session.commit()
    return user_out(user)


def _image_type(data: bytes) -> str | None:
    """The real type from the file's first bytes, never from its name or the browser."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


@router.put("/avatar", dependencies=limited)
async def upload_avatar(
    session: SessionDep,
    current: CurrentUser,
    file: UploadFile = File(...),  # noqa: B008 (FastAPI dependency declaration)
) -> UserOut:
    data = await file.read(MAX_AVATAR_BYTES + 1)
    if len(data) > MAX_AVATAR_BYTES:
        raise HTTPException(
            413, detail={"code": "avatar_too_large", "message": "The photo must be under 512 KB."}
        )
    kind = _image_type(data)
    if kind is None:
        raise HTTPException(
            415,
            detail={"code": "avatar_type", "message": "Use a PNG, JPEG or WebP photo."},
        )
    user = await _me(session, current)
    now = utcnow()
    row = await session.get(UserAvatar, user.id)
    if row is None:
        session.add(UserAvatar(user_id=user.id, content_type=kind, data=data, updated_at=now))
    else:
        row.content_type = kind
        row.data = data
        row.updated_at = now
    user.avatar_updated_at = now
    audit(session, user.id, "account.avatar_updated", "user", user.id, {"bytes": len(data)})
    await session.commit()
    return user_out(user)


@router.get("/avatar", dependencies=limited)
async def get_avatar(session: SessionDep, current: CurrentUser) -> Response:
    row = await session.get(UserAvatar, current.id)
    if row is None:
        raise HTTPException(404, detail={"code": "no_avatar", "message": "No photo yet."})
    return Response(
        content=row.data,
        media_type=row.content_type,
        headers={"Cache-Control": "private, max-age=300", "X-Content-Type-Options": "nosniff"},
    )


@router.delete("/avatar", dependencies=limited)
async def delete_avatar(session: SessionDep, current: CurrentUser) -> UserOut:
    user = await _me(session, current)
    row = await session.get(UserAvatar, user.id)
    if row is not None:
        await session.delete(row)
    user.avatar_updated_at = None
    audit(session, user.id, "account.avatar_removed", "user", user.id, {})
    await session.commit()
    return user_out(user)


def _current_ok(password: str, user: User, services: ServicesDep) -> bool:
    if verify_password(password, user.password_hash):
        return True
    # The administrator may still be on the password from the hosting settings.
    configured = services.settings.admin_password
    if (
        user.role == "super_admin"
        and configured is not None
        and user.email.lower() == services.settings.owner_email.strip().lower()
    ):
        expected = configured.get_secret_value()
        return len(expected) >= 8 and hmac.compare_digest(password.encode(), expected.encode())
    return False


@router.post("/password", dependencies=limited)
async def change_password(
    body: PasswordIn,
    request: Request,
    session: SessionDep,
    current: CurrentUser,
    services: ServicesDep,
) -> dict[str, Any]:
    """A new password. Every other sign-in of the account ends; this one stays."""
    user = await _me(session, current)
    if not _current_ok(body.current_password, user, services):
        raise HTTPException(
            403,
            detail={"code": "wrong_password", "message": "The current password is wrong."},
        )
    try:
        check_strength(body.new_password)
    except PasswordError as exc:
        raise HTTPException(422, detail={"code": "weak_password", "message": str(exc)}) from exc
    user.password_hash = hash_password(body.new_password)
    header = request.headers.get("authorization", "")
    this_token = header[7:].strip() if header.lower().startswith("bearer ") else ""
    keep = token_hash(this_token) if this_token else None
    now = utcnow()
    tokens = await session.scalars(
        select(UserToken).where(UserToken.user_id == user.id, UserToken.revoked_at.is_(None))
    )
    ended = 0
    for token in tokens:
        if token.token_sha256 != keep:
            token.revoked_at = now
            ended += 1
    audit(session, user.id, "account.password_changed", "user", user.id, {"ended": ended})
    await session.commit()
    return {"status": "changed", "signed_out_elsewhere": ended}
