"""JARVIS durable governed tasks: paired devices, tasks, steps, approvals, recipients.

Nothing here is an execution authority by itself. A step runs only through the fixed
action registry in `ezo_api.jarvis`, and any external effect needs an approval bound
to the exact action parameters (`scope_sha256`).
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    false,
)
from sqlalchemy.orm import Mapped, mapped_column

from ezo_api.db.base import Base, Timestamps, UTCDateTime, UUIDPrimaryKey
from ezo_api.db.models.types import JSONType

TASK_STATES = ("queued", "awaiting_authorization", "running", "completed", "failed", "cancelled")
PLATFORMS = ("windows", "android", "linux", "chrome")
STEP_STATES = (
    "pending",
    "awaiting_authorization",
    "awaiting_device",
    "running",
    "completed",
    "failed",
    "cancelled",
)


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN (" + ",".join(f"'{v}'" for v in values) + ")"


class JarvisDevice(UUIDPrimaryKey, Timestamps, Base):
    """A companion app that proved possession of its Ed25519 key and was confirmed by the
    owner with the code it displayed. `pending` devices can do nothing."""

    __tablename__ = "jarvis_devices"
    __table_args__ = (
        CheckConstraint(_in("status", ("pending", "paired", "revoked")), name="status"),
        CheckConstraint(_in("platform", PLATFORMS), name="platform"),
        UniqueConstraint("public_key"),
        Index("ix_jarvis_devices_user", "user_id", "status"),
    )
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(80))
    platform: Mapped[str] = mapped_column(String(16))
    public_key: Mapped[str] = mapped_column(String(64))
    """Ed25519 public key, hex."""
    status: Mapped[str] = mapped_column(String(16), default="pending")
    code_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    code_expires_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    confirm_attempts: Mapped[int] = mapped_column(default=0)
    capabilities: Mapped[list[str]] = mapped_column(JSONType, default=list)
    paired_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    last_seen_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)


class JarvisTask(UUIDPrimaryKey, Timestamps, Base):
    __tablename__ = "jarvis_tasks"
    __table_args__ = (
        CheckConstraint(_in("state", TASK_STATES), name="state"),
        UniqueConstraint("user_id", "idempotency_key"),
        Index("ix_jarvis_tasks_user", "user_id", "created_at"),
        Index("ix_jarvis_tasks_runnable", "state"),
    )
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    device_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("jarvis_devices.id", ondelete="SET NULL"), nullable=True
    )
    idempotency_key: Mapped[str] = mapped_column(String(80))
    kind: Mapped[str] = mapped_column(String(40))
    request_text: Mapped[str] = mapped_column(Text, default="")
    language: Mapped[str] = mapped_column(String(2), default="uz")
    state: Mapped[str] = mapped_column(String(24), default="queued")
    plan: Mapped[dict[str, Any]] = mapped_column(JSONType, default=dict)
    """The validated, parsed request (never model text) the steps were built from."""
    report: Mapped[str] = mapped_column(Text, default="")
    """Truthful final summary built by Optimus from step outcomes."""
    error_code: Mapped[str | None] = mapped_column(String(40), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)


class JarvisTaskStep(UUIDPrimaryKey, Timestamps, Base):
    __tablename__ = "jarvis_task_steps"
    __table_args__ = (
        CheckConstraint(_in("state", STEP_STATES), name="state"),
        UniqueConstraint("task_id", "position"),
    )
    task_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("jarvis_tasks.id", ondelete="CASCADE"))
    position: Mapped[int] = mapped_column()
    action: Mapped[str] = mapped_column(String(48))
    state: Mapped[str] = mapped_column(String(24), default="pending")
    params: Mapped[dict[str, Any]] = mapped_column(JSONType, default=dict)
    output: Mapped[dict[str, Any]] = mapped_column(JSONType, default=dict)
    receipt: Mapped[dict[str, Any]] = mapped_column(JSONType, default=dict)
    """Provider/device evidence (e.g. Telegram message_id). Never invented."""
    scope_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    """Hash of the exact external action an approval must match."""
    device_request_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    device_request_expires_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(40), nullable=True)
    error_message: Mapped[str | None] = mapped_column(String(300), nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)


class JarvisAuthorization(UUIDPrimaryKey, Base):
    """The owner's decision on one exact external action (hash-bound, single use)."""

    __tablename__ = "jarvis_authorizations"
    __table_args__ = (
        CheckConstraint(_in("decision", ("approved", "rejected")), name="decision"),
        UniqueConstraint("step_id"),
    )
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    task_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("jarvis_tasks.id", ondelete="CASCADE"))
    step_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("jarvis_task_steps.id", ondelete="CASCADE")
    )
    action: Mapped[str] = mapped_column(String(48))
    scope_sha256: Mapped[str] = mapped_column(String(64))
    decision: Mapped[str] = mapped_column(String(16))
    decided_at: Mapped[datetime] = mapped_column(UTCDateTime)
    used_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)


RECIPIENT_STATES = ("pending", "requested", "verified", "revoked")


class TelegramRecipient(UUIDPrimaryKey, Timestamps, Base):
    """A person in the owner's Telegram contacts.

    Telegram bots can only message chats that started them; Optimus never guesses a chat. A
    person is linked either by a one-time `/start <code>` link, or through the owner's shared
    invite link by sharing their own phone number (Telegram vouches for it), which must match
    the phone in the imported contact list. A number not on the list becomes "requested"
    and waits for the owner.
    """

    __tablename__ = "telegram_recipients"
    __table_args__ = (
        UniqueConstraint("user_id", "label"),
        CheckConstraint(_in("status", RECIPIENT_STATES), name="status"),
        Index("ix_telegram_recipients_user_phone", "user_id", "phone"),
    )
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    label: Mapped[str] = mapped_column(String(160))
    """How the owner names this person (usually the full name); matched case-insensitively."""
    position: Mapped[str] = mapped_column(String(160), default="", server_default="")
    """Their job, e.g. "Hokim o'rinbosari (bandlik)": the owner can name people by role."""
    groups: Mapped[list[str]] = mapped_column(JSONType, default=list)
    """Groups the owner sends to at once, e.g. ["Hokim yordamchilari"]."""
    phone: Mapped[str | None] = mapped_column(String(16), nullable=True)
    """998XXXXXXXXX; a shared Telegram contact with this number links the person."""
    status: Mapped[str] = mapped_column(String(16), default="pending")
    link_code_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    link_expires_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    chat_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    telegram_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    verified_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    receives_reports: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    """The owner's own chat: dispatch reports and decline notes go here."""


class TelegramInvite(UUIDPrimaryKey, Timestamps, Base):
    """The owner's shared bot link (`/start j<code>`): whoever opens it is asked for their own
    phone number, which links them only if it is on the owner's contact list.

    The code is kept readable so the owner can copy the link again: on its own it links nobody
    (Telegram must vouch for a phone number that is already on the owner's list)."""

    __tablename__ = "telegram_invites"
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), unique=True
    )
    code: Mapped[str] = mapped_column(String(32), unique=True)


class TelegramInboxMessage(UUIDPrimaryKey, Base):
    """A private text message Optimus's bot received (kept 7 days).

    Optimus reads the bot's updates once and confirms them to Telegram, so every reader (recipient
    linking, employees' progress reports) works from this table instead of Telegram's queue.
    """

    __tablename__ = "telegram_inbox"
    __table_args__ = (Index("ix_telegram_inbox_chat", "chat_id", "received_at"),)

    update_id: Mapped[int] = mapped_column(BigInteger, unique=True, nullable=False)
    chat_id: Mapped[str] = mapped_column(String(32), nullable=False)
    sender_name: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    received_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)
    processed_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    outcome: Mapped[str] = mapped_column(String(40), default="", nullable=False)
