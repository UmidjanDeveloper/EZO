from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, ForeignKey, Index, LargeBinary, String
from sqlalchemy.orm import Mapped, mapped_column

from ezo_api.db.base import Base, Timestamps, UTCDateTime, UUIDPrimaryKey, utcnow
from ezo_api.db.models.types import JSONType


class User(UUIDPrimaryKey, Timestamps, Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("tier IN ('free','pro','premium')", name="tier"),
        CheckConstraint("status IN ('active','disabled','pending')", name="status"),
        CheckConstraint("role IN ('user','hokim','super_admin')", name="role"),
    )

    email: Mapped[str] = mapped_column(String(320), unique=True, nullable=False)
    display_name: Mapped[str] = mapped_column(String(200), nullable=False)
    role: Mapped[str] = mapped_column(String(30), default="user", nullable=False)
    preferences: Mapped[dict[str, Any]] = mapped_column(JSONType, default=dict, nullable=False)
    tier: Mapped[str] = mapped_column(String(16), default="free", server_default="free")
    """Entitlement tier for quotas. Never grants authority (see require_super_admin)."""
    status: Mapped[str] = mapped_column(String(16), default="active", server_default="active")
    password_hash: Mapped[str | None] = mapped_column(String(200), nullable=True)
    """scrypt hash (`ezo_api.auth.passwords`), set when the person accepts an invite."""
    first_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    last_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    email_verified_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    """Set when the person opened the confirmation link sent to this address."""
    avatar_updated_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    """Set while a profile picture exists (its bytes live in user_avatars)."""


class UserAvatar(Base):
    """A person's profile picture (a small image they uploaded), apart from `users` so the
    account row that every request loads stays small."""

    __tablename__ = "user_avatars"
    __table_args__ = (
        CheckConstraint(
            "content_type IN ('image/png','image/jpeg','image/webp')", name="content_type"
        ),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    content_type: Mapped[str] = mapped_column(String(20))
    data: Mapped[bytes] = mapped_column(LargeBinary)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class EmailCode(UUIDPrimaryKey, Base):
    """A one-time link sent by email: confirming a sign-up or resetting a password. Only its
    SHA-256 is stored; it expires and works once."""

    __tablename__ = "email_codes"
    __table_args__ = (
        CheckConstraint("purpose IN ('verify','reset')", name="purpose"),
        Index("ix_email_codes_user", "user_id"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    purpose: Mapped[str] = mapped_column(String(10))
    code_sha256: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)


class UserInvite(UUIDPrimaryKey, Base):
    """A one-time invite link the Super Admin made for an account. Only its SHA-256 is
    stored; using it sets the person's password and is then impossible a second time."""

    __tablename__ = "user_invites"
    __table_args__ = (Index("ix_user_invites_user", "user_id"),)

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    code_sha256: Mapped[str] = mapped_column(String(64), unique=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)


class UserToken(UUIDPrimaryKey, Base):
    """A per-user API token issued by the Super Admin. Only its SHA-256 is stored."""

    __tablename__ = "user_tokens"
    __table_args__ = (Index("ix_user_tokens_user", "user_id"),)

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    token_sha256: Mapped[str] = mapped_column(String(64), unique=True)
    label: Mapped[str] = mapped_column(String(80))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    last_used_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)


class UsageEvent(UUIDPrimaryKey, Base):
    """One counted use of a quota. Kept apart from the content so deleting a
    conversation or a document never gives the quota back."""

    __tablename__ = "usage_events"
    __table_args__ = (Index("ix_usage_events_user_quota_time", "user_id", "quota", "created_at"),)

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    quota: Mapped[str] = mapped_column(String(40))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class UsedTotp(Base):
    """A unique database claim prevents concurrent reuse across workers."""

    __tablename__ = "used_totp"
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    counter: Mapped[int] = mapped_column(primary_key=True)


class StepUpGrant(UUIDPrimaryKey, Base):
    """A short re-check (TOTP or password) that opens confidential data for one sign-in.

    Bound to the hash of the bearer token that proved it, so another device or a stolen
    older token does not inherit it."""

    __tablename__ = "step_up_grants"
    __table_args__ = (Index("ix_step_up_grants_user_session", "user_id", "session_sha256"),)

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    session_sha256: Mapped[str] = mapped_column(String(64))
    method: Mapped[str] = mapped_column(String(16))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime)
