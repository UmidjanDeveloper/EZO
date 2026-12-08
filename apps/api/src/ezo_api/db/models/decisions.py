"""Yangi qarorlar: new acts (LEX.UZ feed) and pasted meeting minutes (e.g. a President's
meeting) checked for the owner, with the assignments Optimus found in them.

An assignment becomes a tracked Devonxona task only when the owner converts it.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from ezo_api.db.base import Base, Timestamps, UTCDateTime, UUIDPrimaryKey
from ezo_api.db.models.types import JSONType

DECISION_SOURCES = ("lexuz", "manual")
DECISION_STATUSES = ("new", "seen", "analysed", "dismissed")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN (" + ",".join(f"'{v}'" for v in values) + ")"


class DecisionWatch(UUIDPrimaryKey, Timestamps, Base):
    """One account's watch settings: which words make an act important for them."""

    __tablename__ = "decision_watches"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    region: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    """The owner's region and district, e.g. "Navoiy viloyati, Xatirchi tumani"."""
    keywords: Mapped[str] = mapped_column(Text, default="", nullable=False)
    """Topics that matter to the owner, comma or line separated ("bandlik, maktab, suv")."""
    min_score: Mapped[int] = mapped_column(Integer, default=4, nullable=False)
    """Acts scoring at least this are "important" and are sent to Telegram."""
    notify_recipient_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("telegram_recipients.id", ondelete="SET NULL"), nullable=True
    )
    last_checked_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    last_error: Mapped[str] = mapped_column(String(500), default="", nullable=False)


class Decision(UUIDPrimaryKey, Timestamps, Base):
    __tablename__ = "decisions"
    __table_args__ = (
        UniqueConstraint("user_id", "source", "source_id"),
        CheckConstraint(_in("source", DECISION_SOURCES), name="source"),
        CheckConstraint(_in("status", DECISION_STATUSES), name="status"),
        Index("ix_decisions_user_score", "user_id", "score"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    source: Mapped[str] = mapped_column(String(16), nullable=False)
    source_id: Mapped[str] = mapped_column(String(64), nullable=False)
    """LEX.UZ document number, or a random id for pasted text."""
    title: Mapped[str] = mapped_column(Text, nullable=False)
    url: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    issuer: Mapped[str] = mapped_column(String(600), default="", nullable=False)
    doc_type: Mapped[str] = mapped_column(String(80), default="", nullable=False)
    number: Mapped[str] = mapped_column(String(80), default="", nullable=False)
    adopted_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    score: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    reasons: Mapped[list[str]] = mapped_column(JSONType, default=list, nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="new", nullable=False)
    body: Mapped[str] = mapped_column(Text, default="", nullable=False)
    """Pasted text (manual entries only); LEX.UZ texts are read from the source when analysed."""
    summary: Mapped[str] = mapped_column(Text, default="", nullable=False)
    assignments: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONType, default=list, nullable=False
    )
    """[{"title", "responsible", "due_on", "for_us", "task_id"}] as Optimus read them."""
    analysed_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    notified_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
