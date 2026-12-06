"""Durable research missions: research → sourced report → presentation.

One row per mission. Each finished stage writes its result into `state` before the next
stage starts, so a mission survives a restart and resumes from the first unfinished stage
(a finished stage is never repeated). `idempotency_key` makes a retried create return the
same mission instead of starting a second one. A worker holds the mission only while its
`lease_until` is in the future; an expired lease means its worker died.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from ezo_api.db.base import Base, Timestamps, UTCDateTime, UUIDPrimaryKey
from ezo_api.db.models.types import JSONType

MISSION_STATUSES = ("queued", "running", "completed", "failed", "cancelled")
MISSION_STAGES = ("research", "report", "presentation", "done")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN (" + ",".join(f"'{v}'" for v in values) + ")"


class ResearchMission(UUIDPrimaryKey, Timestamps, Base):
    __tablename__ = "research_missions"
    __table_args__ = (
        UniqueConstraint("user_id", "idempotency_key"),
        CheckConstraint(_in("status", MISSION_STATUSES), name="status"),
        CheckConstraint(_in("stage", MISSION_STAGES), name="stage"),
        Index("ix_research_missions_status_updated", "status", "updated_at"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    conversation_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("conversations.id", ondelete="SET NULL"), nullable=True
    )
    idempotency_key: Mapped[str] = mapped_column(String(120), nullable=False)
    question: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="queued", nullable=False)
    stage: Mapped[str] = mapped_column(String(16), default="research", nullable=False)
    """The first stage that has not finished yet ("done" when all have)."""
    state: Mapped[dict[str, Any]] = mapped_column(JSONType, default=dict, nullable=False)
    """Results of finished stages: report markdown and sources, artifact IDs."""
    stage_errors: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONType, default=list, nullable=False
    )
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    cancel_requested: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    attempts: Mapped[int] = mapped_column(default=0, nullable=False)
    lease_until: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
