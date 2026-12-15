"""Xatirchi digital twin: confirmed, dated imports, history, problem areas, and the hokim
reading (not importing) the administrator's twin."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from ezo_api.db.models import AuditLog
from ezo_api.main import create_app
from ezo_api.providers.base import ModelProvider
from ezo_api.twin import problems
from tests.conftest import make_settings
from tests.integration.test_district import api, district_app, make_project, web  # noqa: F401

AREAS = ("Mustaqillik", "Navbahor", "Guliston", "Uyshun", "Saroy")


def report(indicator: str, day: str, values: list[float], **extra: Any) -> dict[str, Any]:
    return {
        "indicator": indicator,
        "source": "Tuman statistika bo'limi",
        "observed_on": day,
        "rows": [{"area": a, "value": v} for a, v in zip(AREAS, values, strict=False)],
        "confirmed": True,
        **extra,
    }


def test_rules_flag_the_top_quarter_rises_and_broken_objects() -> None:
    series: dict[str, problems.Series] = {
        "unemployment": {
            "A": [("2026-11-01", 3.0), ("2026-12-01", 9.0)],
            "B": [("2026-12-01", 2.0)],
            "C": [("2026-12-01", 2.5)],
            "D": [("2026-11-01", 4.0), ("2026-12-01", 4.2)],  # +0.2: noise, not a rise
            "E": [("2026-12-01", 0.0)],
        }
    }
    found = problems.find(series, [{"area": "C", "status": "problem", "kind": "gas", "name": "X"}])
    # D (4.2) sits exactly on the 75th percentile, so it is in the top quarter too.
    assert [p["area"] for p in found] == ["A", "C", "D"]
    codes = [r["code"] for r in found[0]["reasons"]]
    assert codes == ["high", "rising"]
    assert found[0]["reasons"][0]["threshold"] == 4.2
    assert found[0]["reasons"][1] == {
        "code": "rising",
        "indicator": "unemployment",
        "value": 9.0,
        "previous": 3.0,
        "since": "2026-11-01",
        "on": "2026-12-01",
    }
    assert found[1]["reasons"][0]["code"] == "feature"
    # Fewer than four mahallas: no quartile, so nothing is "high" by comparison.
    few = {"unemployment": {"A": [("2026-12-01", 9.0)], "B": [("2026-12-01", 1.0)]}}
    assert problems.find(few, []) == []
    assert problems.percentile([1, 2, 3, 4], 0.75) == 3.25


async def test_twin_imports_need_confirmation_and_keep_history(
    api: AsyncClient,  # noqa: F811
    district_app: FastAPI,  # noqa: F811
) -> None:
    empty = (await api.get("/api/twin")).json()
    assert len(empty["areas"]) == 69 and empty["problems"] == [] and empty["features"] == []
    assert all(item["latest"] is None for item in empty["indicators"])

    url = "/api/twin/observations"
    first = report("unemployment", "2026-11-01", [3, 2, 2.5, 4, 0])
    assert (await api.post(url, json={**first, "confirmed": False})).status_code == 422
    future = (date.today() + timedelta(days=2)).isoformat()
    assert (await api.post(url, json={**first, "observed_on": future})).status_code == 422
    unknown = {**first, "rows": [{"area": "Atlantida", "value": 1}]}
    bad = await api.post(url, json=unknown)
    assert bad.status_code == 422 and bad.json()["error"]["code"] == "unknown_area"
    twice = {**first, "rows": [{"area": "Saroy", "value": 1}] * 2}
    assert (await api.post(url, json=twice)).json()["error"]["code"] == "duplicate_area"
    over = {**first, "rows": [{"area": "Saroy", "value": 140}]}
    assert (await api.post(url, json=over)).json()["error"]["code"] == "not_a_percent"

    assert (await api.post(url, json=first)).json() == {"rows": 5}
    second = report("unemployment", "2026-12-01", [9, 2, 2.5, 4.2, 0])
    assert (await api.post(url, json=second)).status_code == 200
    # Correcting the same day updates, it doesn't double.
    assert (await api.post(url, json=second)).status_code == 200

    features = {
        "source": "Hokimlik ijtimoiy soha",
        "observed_on": "2026-12-01",
        "confirmed": True,
        "rows": [
            {"area": "Guliston", "kind": "gas", "name": "Gaz tarmog'i", "status": "problem",
             "note": "Bosim past"},
            {"area": "Navbahor", "kind": "school", "name": "12-maktab"},
        ],
    }  # fmt: skip
    assert (await api.post("/api/twin/features", json=features)).json() == {"rows": 2}
    twin = (await api.get("/api/twin")).json()
    unemployment = next(i for i in twin["indicators"] if i["key"] == "unemployment")
    assert unemployment["dates"] == ["2026-11-01", "2026-12-01"]
    assert unemployment["reported"] == 5
    assert unemployment["max"] == {"area": "Mustaqillik", "value": 9.0}
    assert unemployment["sources"] == ["Tuman statistika bo'limi"]
    history = twin["series"]["unemployment"]["Mustaqillik"]
    assert history == [["2026-11-01", 3.0], ["2026-12-01", 9.0]]
    assert [p["area"] for p in twin["problems"]] == ["Mustaqillik", "Guliston", "Uyshun"]
    assert {f["name"]: f["status"] for f in twin["features"]} == {
        "Gaz tarmog'i": "problem",
        "12-maktab": "ok",
    }

    # Fixed: the problem object is re-reported as ok, and Guliston drops off.
    features["rows"] = [features["rows"][0] | {"status": "ok", "note": ""}]
    assert (await api.post("/api/twin/features", json=features)).status_code == 200
    twin = (await api.get("/api/twin")).json()
    assert [p["area"] for p in twin["problems"]] == ["Mustaqillik", "Uyshun"]
    school = next(f for f in twin["features"] if f["kind"] == "school")
    assert (await api.delete(f"/api/twin/features/{school['id']}")).status_code == 204
    assert len((await api.get("/api/twin")).json()["features"]) == 1

    async with district_app.state.services.db.sessionmaker() as db:
        actions = set(await db.scalars(select(AuditLog.action)))
    assert {"twin.observations_import", "twin.features_import", "twin.feature_delete"} <= actions


async def test_district_unemployment_import_feeds_the_twin(api: AsyncClient) -> None:  # noqa: F811
    row = await make_project(api, source_kind="import")
    url = f"/api/district/projects/{row['id']}/unemployment"
    for day, value in (("2026-10-01", 1.0), ("2026-11-01", 2.0), ("2026-12-01", 6.0)):
        body = {
            "source": "Bandlik bo'limi",
            "observed_on": day,
            "areas": [{"name": "Uyshun", "percent": value}],
            "confirmed": True,
        }
        assert (await api.post(url, json=body)).status_code == 200
    twin = (await api.get("/api/twin")).json()
    # The project keeps two reports; the twin keeps all three.
    assert twin["series"]["unemployment"]["Uyshun"] == [
        ["2026-10-01", 1.0],
        ["2026-11-01", 2.0],
        ["2026-12-01", 6.0],
    ]
    assert twin["problems"][0]["reasons"][0]["code"] == "rising"


async def test_the_hokim_reads_the_twin_but_cannot_import(
    database_url: str, providers: dict[str, ModelProvider]
) -> None:
    from tests.integration.test_hokimiyat_center import _accounts

    setup_key = "t" * 40
    settings = make_settings(database_url, EZO_AUTH_MODE="token", EZO_API_TOKEN=setup_key)
    app = create_app(settings, providers=providers)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as ac:
        as_admin, as_hokim = await _accounts(ac, setup_key)
        body = report("poverty", "2026-12-01", [12, 3, 4, 5, 6])
        denied = await ac.post("/api/twin/observations", json=body, headers=as_hokim)
        assert denied.status_code == 403
        made = await ac.post("/api/twin/observations", json=body, headers=as_admin)
        assert made.status_code == 200
        seen = (await ac.get("/api/twin", headers=as_hokim)).json()
        assert seen["series"]["poverty"]["Mustaqillik"] == [["2026-12-01", 12.0]]
        assert seen["problems"][0]["area"] == "Mustaqillik"
        assert (await ac.get("/api/twin")).status_code == 401
    await app.state.services.db.dispose()
