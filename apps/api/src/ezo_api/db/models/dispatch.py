"""Telegram dispatches: the owner's task or meeting message to linked people, and their answers.

A dispatch is a draft until the owner confirms it (a "ha"/"yubor" in chat or the card's
"Yuborish" button). Each person gets one delivery row: what Telegram confirmed, and the
person's answer (attending / declined with a reason / accepted / a written answer to a
question such as "why was the task not done?"). A decline reason is the
"Audit & Note" the owner reads in the report.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import BigInteger, Boolean, CheckConstraint, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from ezo_api.db.base import Base, Timestamps, UTCDateTime, UUIDPrimaryKey

KINDS = ("task", "meeting", "question")
STATUSES = ("draft", "sending", "sent", "partly_sent", "failed", "cancelled")
DELIVERY_STATUSES = ("pending", "sent", "failed")
RESPONSES = ("attending", "declined", "accepted", "answered")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN (" + ",".join(f"'{v}'" for v in values) + ")"


class Dispatch(UUIDPrimaryKey, Timestamps, Base):
    __tablename__ = "dispatches"
    __table_args__ = (
        CheckConstraint(_in("kind", KINDS), name="kind"),
        CheckConstraint(_in("status", STATUSES), name="status"),
        Index("ix_dispatches_user_created", "user_id", "created_at"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    conversation_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("conversations.id", ondelete="SET NULL"), nullable=True
    )
    kind: Mapped[str] = mapped_column(String(16), default="task")
    title: Mapped[str] = mapped_column(String(200), default="")
    text: Mapped[str] = mapped_column(Text, default="")
    when_text: Mapped[str] = mapped_column(String(120), default="")
    """When the meeting is, as the owner said it ("ertaga soat 10:00 da")."""
    place: Mapped[str] = mapped_column(String(200), default="")
    """Where the meeting is ("hokimiyatda", "Uyshun mahallasida"); a meeting is not sent
    without one."""
    status: Mapped[str] = mapped_column(String(16), default="draft")
    voice: Mapped[str] = mapped_column(String(16), default="")
    """'sent', 'failed' (the text still went) or '' before sending."""
    voice_error: Mapped[str] = mapped_column(String(200), default="")
    sent_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)


class DispatchDelivery(UUIDPrimaryKey, Timestamps, Base):
    __tablename__ = "dispatch_deliveries"
    __table_args__ = (
        CheckConstraint(_in("status", DELIVERY_STATUSES), name="status"),
        CheckConstraint("response IS NULL OR " + _in("response", RESPONSES), name="response"),
        Index("ix_dispatch_deliveries_chat", "chat_id", "awaiting_reason"),
    )

    dispatch_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("dispatches.id", ondelete="CASCADE"), index=True
    )
    recipient_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("telegram_recipients.id", ondelete="SET NULL"), nullable=True
    )
    label: Mapped[str] = mapped_column(String(160))
    chat_id: Mapped[str] = mapped_column(String(32))
    status: Mapped[str] = mapped_column(String(16), default="pending")
    error: Mapped[str] = mapped_column(String(300), default="")
    text_message_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    voice_message_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    response: Mapped[str | None] = mapped_column(String(16), nullable=True)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    awaiting_reason: Mapped[bool] = mapped_column(Boolean, default=False)
    responded_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
