"""Xatirchi's digital twin: what the map shows, built only from confirmed, dated rows.

Figures come from the twin's own imports and from the district centre's confirmed
unemployment imports (both reports they keep: the current and the previous one). Nothing is
interpolated: a mahalla without a report for an indicator simply has no figure.
"""

from __future__ import annotations

import uuid
from collections import defaultdict
from datetime import date
from statistics import fmean
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ezo_api.db.base import utcnow
from ezo_api.db.models import AreaFeature, AreaObservation, DistrictProject
from ezo_api.db.models.twin import TWIN_INDICATORS
from ezo_api.district.platform import XATIRCHI_AREAS
from ezo_api.twin import problems

MAX_OBSERVATIONS = 50_000
MAX_FEATURES = 3_000
# Percentages: a share of people can't exceed 100.
PERCENT_INDICATORS = ("unemployment", "poverty", "employment")


class TwinError(ValueError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def check_areas(names: list[str]) -> None:
    if len(set(names)) != len(names):
        raise TwinError("duplicate_area", "A mahalla appears twice in the same report.")
    unknown = sorted(set(names) - XATIRCHI_AREAS)
    if unknown:
        raise TwinError("unknown_area", "Not a Xatirchi mahalla: " + ", ".join(unknown[:5]))


async def save_observations(
    db: AsyncSession,
    owner: uuid.UUID,
    *,
    indicator: str,
    observed_on: date,
    source: str,
    rows: list[tuple[str, float]],
) -> int:
    """Insert or correct one dated report; the same mahalla and day is updated, not doubled."""
    if indicator not in TWIN_INDICATORS:
        raise TwinError("unknown_indicator", "Unknown indicator.")
    check_areas([area for area, _ in rows])
    if indicator in PERCENT_INDICATORS and any(value > 100 for _, value in rows):
        raise TwinError("not_a_percent", "A percentage can't be above 100.")
    existing = {
        row.area: row
        for row in await db.scalars(
            select(AreaObservation).where(
                AreaObservation.user_id == owner,
                AreaObservation.indicator == indicator,
                AreaObservation.observed_on == observed_on,
                AreaObservation.area.in_([area for area, _ in rows]),
            )
        )
    }
    for area, value in rows:
        row = existing.get(area)
        if row is None:
            db.add(
                AreaObservation(
                    user_id=owner,
                    area=area,
                    indicator=indicator,
                    value=float(value),
                    observed_on=observed_on,
                    source=source,
                )
            )
        else:
            row.value = float(value)
            row.source = source
    return len(rows)


async def save_features(
    db: AsyncSession,
    owner: uuid.UUID,
    *,
    observed_on: date,
    source: str,
    rows: list[dict[str, str]],
) -> int:
    """Insert or update objects; one name per kind per mahalla."""
    unknown = sorted({row["area"] for row in rows} - XATIRCHI_AREAS)
    if unknown:
        raise TwinError("unknown_area", "Not a Xatirchi mahalla: " + ", ".join(unknown[:5]))
    keys = [(row["area"], row["kind"], row["name"]) for row in rows]
    if len(set(keys)) != len(keys):
        raise TwinError("duplicate_feature", "The same object appears twice.")
    existing = {
        (row.area, row.kind, row.name): row
        for row in await db.scalars(
            select(AreaFeature).where(
                AreaFeature.user_id == owner,
                AreaFeature.area.in_({row["area"] for row in rows}),
            )
        )
    }
    for item in rows:
        row = existing.get((item["area"], item["kind"], item["name"]))
        if row is None:
            db.add(
                AreaFeature(
                    user_id=owner,
                    area=item["area"],
                    kind=item["kind"],
                    name=item["name"],
                    status=item["status"],
                    note=item.get("note", ""),
                    source=source,
                    observed_on=observed_on,
                )
            )
        else:
            row.status = item["status"]
            row.note = item.get("note", "")
            row.source = source
            row.observed_on = observed_on
    return len(rows)


def _rates(snapshot: dict[str, Any]) -> list[tuple[str, float]]:
    """The mahalla/percent rows of a district unemployment import snapshot."""
    out: list[tuple[str, float]] = []
    for table in snapshot.get("tables") or []:
        for row in table.get("rows") or []:
            if (
                isinstance(row, list)
                and len(row) >= 2
                and row[0] in XATIRCHI_AREAS
                and isinstance(row[1], int | float)
            ):
                out.append((str(row[0]), float(row[1])))
    return out


async def _district_rates(db: AsyncSession, owner: uuid.UUID) -> list[tuple[str, str, float, str]]:
    """(day, area, percent, source) from the district centre's confirmed area imports."""
    found: list[tuple[str, str, float, str]] = []
    for snapshot in await db.scalars(
        select(DistrictProject.snapshot).where(
            DistrictProject.user_id == owner, DistrictProject.source_kind == "import"
        )
    ):
        if not isinstance(snapshot, dict) or not snapshot.get("area_import"):
            continue
        source = str(snapshot.get("source") or "")
        for report in (snapshot, snapshot.get("previous") or {}):
            day = str(report.get("observed_on") or "")
            if day:
                found.extend((day, area, value, source) for area, value in _rates(report))
    return found


async def overview(db: AsyncSession, owner: uuid.UUID) -> dict[str, Any]:
    series: dict[str, dict[str, dict[str, float]]] = defaultdict(lambda: defaultdict(dict))
    sources: dict[str, set[str]] = defaultdict(set)
    for obs in await db.scalars(
        select(AreaObservation)
        .where(AreaObservation.user_id == owner)
        .order_by(AreaObservation.observed_on)
        .limit(MAX_OBSERVATIONS)
    ):
        series[obs.indicator][obs.area][obs.observed_on.isoformat()] = obs.value
        sources[obs.indicator].add(obs.source)
    for day, area, value, source in await _district_rates(db, owner):
        # The twin's own row for that day wins; the district import fills the gaps.
        if day not in series["unemployment"][area]:
            series["unemployment"][area][day] = value
            if source:
                sources["unemployment"].add(source)

    ordered: dict[str, problems.Series] = {
        indicator: {area: sorted(days.items()) for area, days in by_area.items() if days}
        for indicator, by_area in series.items()
    }
    features = [
        {
            "id": str(row.id),
            "area": row.area,
            "kind": row.kind,
            "name": row.name,
            "status": row.status,
            "note": row.note,
            "source": row.source,
            "observed_on": row.observed_on.isoformat(),
        }
        for row in await db.scalars(
            select(AreaFeature)
            .where(AreaFeature.user_id == owner)
            .order_by(AreaFeature.area, AreaFeature.kind, AreaFeature.name)
            .limit(MAX_FEATURES)
        )
    ]
    indicators = []
    for key in TWIN_INDICATORS:
        by_area = ordered.get(key) or {}
        dates = sorted({day for rows in by_area.values() for day, _ in rows})
        latest = dates[-1] if dates else None
        today = {area: rows[-1][1] for area, rows in by_area.items() if rows[-1][0] == latest}
        top = max(today.items(), key=lambda kv: (kv[1], kv[0])) if today else None
        indicators.append(
            {
                "key": key,
                "dates": dates,
                "latest": latest,
                "reported": len(today),
                "average": round(fmean(today.values()), 2) if today else None,
                "max": {"area": top[0], "value": top[1]} if top else None,
                "sources": sorted(sources.get(key, set())),
            }
        )
    return {
        "areas": sorted(XATIRCHI_AREAS),
        "indicators": indicators,
        "series": {
            key: {area: [[day, value] for day, value in rows] for area, rows in by_area.items()}
            for key, by_area in ordered.items()
            if by_area
        },
        "features": features,
        "problems": problems.find(ordered, features),
        "generated_at": utcnow().isoformat(),
    }
