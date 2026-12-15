"""Xatirchi's digital twin: dated, sourced figures per mahalla and the objects in each.

Every row comes from a confirmed import with its source and reporting date; nothing is
estimated. The history of a figure is its rows over time.
"""

from __future__ import annotations

import uuid
from datetime import date

from sqlalchemy import CheckConstraint, Date, Float, ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from ezo_api.db.base import Base, Timestamps, UUIDPrimaryKey

TWIN_INDICATORS = ("unemployment", "poverty", "tax_arrears", "population", "employment")
FEATURE_KINDS = (
    "school",
    "kindergarten",
    "hospital",
    "clinic",
    "construction",
    "power",
    "gas",
    "water",
    "road",
)
FEATURE_STATUSES = ("ok", "problem", "building")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN (" + ",".join(f"'{v}'" for v in values) + ")"


class AreaObservation(UUIDPrimaryKey, Timestamps, Base):
    """One figure for one mahalla on one reporting date."""

    __tablename__ = "area_observations"
    __table_args__ = (
        UniqueConstraint("user_id", "area", "indicator", "observed_on"),
        CheckConstraint(_in("indicator", TWIN_INDICATORS), name="indicator"),
        Index("ix_area_observations_user_indicator", "user_id", "indicator"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    area: Mapped[str] = mapped_column(String(80), nullable=False)
    indicator: Mapped[str] = mapped_column(String(24), nullable=False)
    value: Mapped[float] = mapped_column(Float, nullable=False)
    observed_on: Mapped[date] = mapped_column(Date, nullable=False)
    source: Mapped[str] = mapped_column(String(120), nullable=False)


class AreaFeature(UUIDPrimaryKey, Timestamps, Base):
    """A school, clinic, gas line … in a mahalla, with its state as the source reports it."""

    __tablename__ = "area_features"
    __table_args__ = (
        UniqueConstraint("user_id", "area", "kind", "name"),
        CheckConstraint(_in("kind", FEATURE_KINDS), name="kind"),
        CheckConstraint(_in("status", FEATURE_STATUSES), name="status"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    area: Mapped[str] = mapped_column(String(80), nullable=False)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    status: Mapped[str] = mapped_column(String(12), default="ok", nullable=False)
    note: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    source: Mapped[str] = mapped_column(String(120), nullable=False)
    observed_on: Mapped[date] = mapped_column(Date, nullable=False)
