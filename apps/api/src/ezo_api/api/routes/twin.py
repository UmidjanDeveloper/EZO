"""Xatirchi digital twin API: the map's data, and confirmed, dated, sourced imports.

The hokim reads the administrator's twin; only the administrator (or a single-owner
installation's owner) imports. Every import needs an explicit confirmation, a source and a
reporting date that is not in the future, and is audited.
"""

from __future__ import annotations

import uuid
from datetime import date
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import select

from ezo_api.account import workspace
from ezo_api.api.deps import CurrentUser, ServicesDep, SessionDep, rate_limit
from ezo_api.db.models import AreaFeature, User
from ezo_api.district import service as district
from ezo_api.security.audit import audit
from ezo_api.twin import service as twin

router = APIRouter(prefix="/api/twin", tags=["twin"], dependencies=[Depends(rate_limit("default"))])

Indicator = Literal["unemployment", "poverty", "tax_arrears", "population", "employment"]
FeatureKind = Literal[
    "school",
    "kindergarten",
    "hospital",
    "clinic",
    "construction",
    "power",
    "gas",
    "water",
    "road",
]


def _manager(user: User) -> None:
    if workspace.reads_shared(user):
        raise HTTPException(
            403,
            detail={
                "code": "admin_only",
                "message": "The twin's figures are imported by the administrator.",
            },
        )


def _fail(exc: twin.TwinError) -> HTTPException:
    return HTTPException(422, detail={"code": exc.code, "message": exc.message})


def _dated(confirmed: bool, observed_on: date, source: str, services: Any) -> None:
    if not confirmed or observed_on > district.today(services.settings) or len(source.strip()) < 2:
        raise HTTPException(
            422,
            detail={
                "code": "confirm_source_date",
                "message": "Confirm the source and a reporting date that is not in the future.",
            },
        )


@router.get("")
async def get_twin(user: CurrentUser, session: SessionDep, response: Response) -> dict[str, Any]:
    response.headers["Cache-Control"] = "no-store"
    owner = await workspace.owner_id(session, user.id)
    return await twin.overview(session, owner)


class AreaValue(BaseModel):
    area: str = Field(min_length=1, max_length=80)
    value: float = Field(ge=0, le=1e12, allow_inf_nan=False)


class ObservationImport(BaseModel):
    indicator: Indicator
    source: str = Field(min_length=2, max_length=120)
    observed_on: date
    rows: list[AreaValue] = Field(min_length=1, max_length=160)
    confirmed: bool = False


@router.post("/observations")
async def import_observations(
    body: ObservationImport, user: CurrentUser, session: SessionDep, services: ServicesDep
) -> dict[str, int]:
    _manager(user)
    _dated(body.confirmed, body.observed_on, body.source, services)
    try:
        count = await twin.save_observations(
            session,
            user.id,
            indicator=body.indicator,
            observed_on=body.observed_on,
            source=body.source.strip(),
            rows=[(row.area, row.value) for row in body.rows],
        )
    except twin.TwinError as exc:
        raise _fail(exc) from exc
    audit(
        session,
        user.id,
        "twin.observations_import",
        "area_observations",
        None,
        {"indicator": body.indicator, "rows": count, "date": body.observed_on.isoformat()},
    )
    await session.commit()
    return {"rows": count}


class FeatureIn(BaseModel):
    area: str = Field(min_length=1, max_length=80)
    kind: FeatureKind
    name: str = Field(min_length=2, max_length=200)
    status: Literal["ok", "problem", "building"] = "ok"
    note: str = Field(default="", max_length=300)


class FeatureImport(BaseModel):
    source: str = Field(min_length=2, max_length=120)
    observed_on: date
    rows: list[FeatureIn] = Field(min_length=1, max_length=300)
    confirmed: bool = False


@router.post("/features")
async def import_features(
    body: FeatureImport, user: CurrentUser, session: SessionDep, services: ServicesDep
) -> dict[str, int]:
    _manager(user)
    _dated(body.confirmed, body.observed_on, body.source, services)
    try:
        count = await twin.save_features(
            session,
            user.id,
            observed_on=body.observed_on,
            source=body.source.strip(),
            rows=[
                {
                    "area": row.area,
                    "kind": row.kind,
                    "name": row.name.strip(),
                    "status": row.status,
                    "note": row.note.strip(),
                }
                for row in body.rows
            ],
        )
    except twin.TwinError as exc:
        raise _fail(exc) from exc
    audit(
        session,
        user.id,
        "twin.features_import",
        "area_features",
        None,
        {"rows": count, "date": body.observed_on.isoformat()},
    )
    await session.commit()
    return {"rows": count}


@router.delete("/features/{feature_id}", status_code=204)
async def delete_feature(feature_id: uuid.UUID, user: CurrentUser, session: SessionDep) -> None:
    _manager(user)
    row = await session.scalar(
        select(AreaFeature).where(AreaFeature.user_id == user.id, AreaFeature.id == feature_id)
    )
    if row is None:
        raise HTTPException(404, detail="Object not found.")
    audit(session, user.id, "twin.feature_delete", "area_feature", row.id, {"kind": row.kind})
    await session.delete(row)
    await session.commit()
