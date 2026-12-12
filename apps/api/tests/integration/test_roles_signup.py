"""Roles: the owner signs in as admin with a password, employees sign up and wait for
approval, the admin can make a hokim, and the hokim only reviews employees."""

from __future__ import annotations

from collections.abc import AsyncIterator

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from ezo_api.main import create_app
from tests.conftest import make_settings
from tests.fakes import FakeProvider
from tests.integration.test_accounts import OWNER_TOKEN

# Throwaway passwords for these tests only.
ADMIN_PASS = "-".join(("Admin", "Toshkent", "2026"))
STAFF_PASS = "-".join(("Xodim", "parol", "77"))


@pytest.fixture
async def token_app(database_url: str) -> AsyncIterator[FastAPI]:
    settings = make_settings(database_url, EZO_AUTH_MODE="token", EZO_API_TOKEN=OWNER_TOKEN)
    app = create_app(settings, providers={"anthropic": FakeProvider("anthropic")})
    yield app
    await app.state.services.db.dispose()


@pytest.fixture
async def api(token_app: FastAPI) -> AsyncIterator[AsyncClient]:
    async with AsyncClient(transport=ASGITransport(app=token_app), base_url="http://t") as client:
        yield client


def _bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def _admin(api: AsyncClient) -> dict[str, str]:
    setup = await api.post(
        "/api/auth/owner-setup", json={"setup_key": OWNER_TOKEN, "password": ADMIN_PASS}
    )
    assert setup.status_code == 200, setup.text
    return _bearer(setup.json()["token"])


async def _signup(api: AsyncClient, email: str, name: str = "Karimov Jasur") -> None:
    reply = await api.post(
        "/api/auth/signup",
        json={
            "email": email,
            "display_name": name,
            "password": STAFF_PASS,
            "position": "Bosh mutaxassis",
        },
    )
    assert reply.status_code == 202, reply.text
    assert reply.json()["status"] == "pending"


async def _user_id(api: AsyncClient, headers: dict[str, str], email: str) -> str:
    users = await api.get("/api/admin/users", headers=headers)
    assert users.status_code == 200, users.text
    return next(u["id"] for u in users.json() if u["email"] == email)


async def _login(api: AsyncClient, email: str, password: str = STAFF_PASS) -> dict[str, str]:
    reply = await api.post("/api/auth/login", json={"email": email, "password": password})
    assert reply.status_code == 200, reply.text
    return _bearer(reply.json()["token"])


async def test_owner_setup_needs_the_setup_key_and_makes_an_admin(api: AsyncClient) -> None:
    wrong = await api.post(
        "/api/auth/owner-setup",
        json={"setup_key": "not-the-installation-token-at-all", "password": ADMIN_PASS},
    )
    assert wrong.status_code == 401 and wrong.json()["error"]["code"] == "setup_key_invalid"
    weak = await api.post(
        "/api/auth/owner-setup", json={"setup_key": OWNER_TOKEN, "password": "123"}
    )
    assert weak.status_code == 422

    headers = await _admin(api)
    me = await api.get("/api/me", headers=headers)
    assert me.status_code == 200 and me.json()["role"] == "super_admin"
    # From now on the owner signs in with email and password like everyone else.
    again = await _login(api, me.json()["email"], ADMIN_PASS)
    assert (await api.get("/api/me", headers=again)).json()["role"] == "super_admin"


async def test_signup_waits_for_approval_then_signs_in(api: AsyncClient) -> None:
    await _signup(api, "jasur@hokimiyat.uz")
    pending = await api.post(
        "/api/auth/login", json={"email": "jasur@hokimiyat.uz", "password": STAFF_PASS}
    )
    assert pending.status_code == 403
    assert pending.json()["error"]["code"] == "pending_approval"
    # A wrong password never reveals that the account exists.
    wrong = await api.post(
        "/api/auth/login", json={"email": "jasur@hokimiyat.uz", "password": "x" * 12}
    )
    assert wrong.status_code == 401 and wrong.json()["error"]["code"] == "login_failed"

    admin = await _admin(api)
    user_id = await _user_id(api, admin, "jasur@hokimiyat.uz")
    listed = await api.get("/api/admin/users", headers=admin)
    row = next(u for u in listed.json() if u["id"] == user_id)
    assert row["status"] == "pending" and row["position"] == "Bosh mutaxassis"

    approved = await api.patch(
        f"/api/admin/users/{user_id}", headers=admin, json={"status": "active"}
    )
    assert approved.status_code == 200, approved.text
    staff = await _login(api, "jasur@hokimiyat.uz")
    me = await api.get("/api/me", headers=staff)
    assert me.json()["role"] == "user"
    # An employee cannot manage accounts.
    assert (await api.get("/api/admin/users", headers=staff)).status_code == 403


async def test_signup_does_not_reveal_taken_emails_or_claim_the_owner(api: AsyncClient) -> None:
    await _signup(api, "dup@hokimiyat.uz", "Birinchi")
    await _signup(api, "dup@hokimiyat.uz", "Ikkinchi")  # same reply, nothing changes
    await _signup(api, "owner@ezo.local", "Firibgar")  # the owner email is never registered
    admin = await _admin(api)
    users = (await api.get("/api/admin/users", headers=admin)).json()
    dups = [u for u in users if u["email"] == "dup@hokimiyat.uz"]
    assert len(dups) == 1 and dups[0]["display_name"] == "Birinchi"
    owner = [u for u in users if u["email"] == "owner@ezo.local"]
    assert len(owner) == 1 and owner[0]["role"] == "super_admin"


async def test_admin_makes_a_hokim_who_only_reviews_employees(api: AsyncClient) -> None:
    admin = await _admin(api)
    await _signup(api, "hokim@hokimiyat.uz", "Hokim Aka")
    await _signup(api, "xodim@hokimiyat.uz", "Xodim Uka")
    hokim_id = await _user_id(api, admin, "hokim@hokimiyat.uz")
    staff_id = await _user_id(api, admin, "xodim@hokimiyat.uz")
    made = await api.patch(
        f"/api/admin/users/{hokim_id}", headers=admin, json={"status": "active", "role": "hokim"}
    )
    assert made.status_code == 200 and made.json()["role"] == "hokim"

    hokim = await _login(api, "hokim@hokimiyat.uz")
    # The hokim sees employees and approves the waiting one.
    assert (await api.get("/api/admin/users", headers=hokim)).status_code == 200
    ok = await api.patch(f"/api/admin/users/{staff_id}", headers=hokim, json={"status": "active"})
    assert ok.status_code == 200 and ok.json()["status"] == "active"
    # But cannot hand out roles, touch the admin, or reach technical admin routes.
    promote = await api.patch(f"/api/admin/users/{staff_id}", headers=hokim, json={"role": "hokim"})
    assert promote.status_code == 403
    owner_id = await _user_id(api, admin, "owner@ezo.local")
    touch = await api.patch(
        f"/api/admin/users/{owner_id}", headers=hokim, json={"status": "disabled"}
    )
    assert touch.status_code == 403
    tokens = await api.post(
        f"/api/admin/users/{staff_id}/tokens", headers=hokim, json={"label": "x"}
    )
    assert tokens.status_code == 403
    # Nobody becomes super_admin through the API.
    escalate = await api.patch(
        f"/api/admin/users/{staff_id}", headers=admin, json={"role": "super_admin"}
    )
    assert escalate.status_code == 422


async def test_disabling_signs_the_employee_out(api: AsyncClient) -> None:
    admin = await _admin(api)
    await _signup(api, "ketdi@hokimiyat.uz")
    user_id = await _user_id(api, admin, "ketdi@hokimiyat.uz")
    await api.patch(f"/api/admin/users/{user_id}", headers=admin, json={"status": "active"})
    staff = await _login(api, "ketdi@hokimiyat.uz")
    assert (await api.get("/api/me", headers=staff)).status_code == 200
    await api.patch(f"/api/admin/users/{user_id}", headers=admin, json={"status": "disabled"})
    assert (await api.get("/api/me", headers=staff)).status_code == 401


ADMIN_ENV_PASS = "-".join(("Hokimiyat", "Admin", "2026"))


@pytest.fixture
async def admin_api(database_url: str) -> AsyncIterator[AsyncClient]:
    settings = make_settings(
        database_url,
        EZO_AUTH_MODE="token",
        EZO_API_TOKEN=OWNER_TOKEN,
        EZO_ADMIN_PASSWORD=ADMIN_ENV_PASS,
    )
    app = create_app(settings, providers={"anthropic": FakeProvider("anthropic")})
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as client:
        yield client
    await app.state.services.db.dispose()


async def test_admin_signs_in_with_the_configured_password_without_signing_up(
    admin_api: AsyncClient,
) -> None:
    # No sign-up, no setup key: the owner email and EZO_ADMIN_PASSWORD are enough.
    headers = await _login(admin_api, "OWNER@ezo.local", ADMIN_ENV_PASS)
    me = await admin_api.get("/api/me", headers=headers)
    assert me.json()["role"] == "super_admin"
    assert (await admin_api.get("/api/admin/users", headers=headers)).status_code == 200
    # A wrong password, or the admin password with another email, is a normal failure.
    for email, password in [
        ("owner@ezo.local", "Notthe-password-1"),
        ("jasur@hokimiyat.uz", ADMIN_ENV_PASS),
    ]:
        bad = await admin_api.post("/api/auth/login", json={"email": email, "password": password})
        assert bad.status_code == 401 and bad.json()["error"]["code"] == "login_failed"


async def test_the_admin_password_does_nothing_when_unset(api: AsyncClient) -> None:
    bad = await api.post("/api/auth/login", json={"email": "owner@ezo.local", "password": ""})
    assert bad.status_code in (401, 422)


async def test_an_employee_never_sees_or_changes_the_hokims_chancery(api: AsyncClient) -> None:
    """Closed records: the hokim's appeals and tasks are the hokim's own; an employee's list
    is empty and a direct change by id looks like a missing record."""
    admin = await _admin(api)
    await _signup(api, "hokim@hokimiyat.uz", "Hokim Aka")
    await _signup(api, "xodim@hokimiyat.uz", "Xodim Uka")
    for email, role in (("hokim@hokimiyat.uz", "hokim"), ("xodim@hokimiyat.uz", "user")):
        user_id = await _user_id(api, admin, email)
        made = await api.patch(
            f"/api/admin/users/{user_id}", headers=admin, json={"status": "active", "role": role}
        )
        assert made.status_code == 200, made.text
    hokim = await _login(api, "hokim@hokimiyat.uz")
    staff = await _login(api, "xodim@hokimiyat.uz")

    appeal = await api.post(
        "/api/chancery/appeals",
        headers=hokim,
        json={"applicant": "Fuqaro A.", "summary": "Yopiq murojaat: yer masalasi"},
    )
    task = await api.post(
        "/api/chancery/tasks", headers=hokim, json={"title": "Yopiq topshiriq: hisobot tayyorlash"}
    )
    assert appeal.status_code == 201 and task.status_code == 201, appeal.text + task.text

    assert (await api.get("/api/chancery/appeals", headers=staff)).json() == []
    assert (await api.get("/api/chancery/tasks", headers=staff)).json() == []
    change = await api.patch(
        f"/api/chancery/tasks/{task.json()['id']}", headers=staff, json={"status": "done"}
    )
    assert change.status_code == 404
    close = await api.patch(
        f"/api/chancery/appeals/{appeal.json()['id']}", headers=staff, json={"status": "closed"}
    )
    assert close.status_code == 404
    # Nor can the employee open the people list or the technical admin routes.
    assert (await api.get("/api/admin/users", headers=staff)).status_code == 403
    # The hokim still sees both, unchanged.
    [kept] = (await api.get("/api/chancery/tasks", headers=hokim)).json()
    assert kept["status"] == "open"
    assert len((await api.get("/api/chancery/appeals", headers=hokim)).json()) == 1


async def test_configured_owner_requires_fresh_totp(database_url: str) -> None:
    from ezo_api.auth.totp import code
    from ezo_api.db.base import utcnow

    key = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"
    assert code(key, 1) == "287082"
    email = "owner@ezo.local"
    settings = make_settings(
        database_url,
        EZO_AUTH_MODE="token",
        EZO_API_TOKEN=OWNER_TOKEN,
        EZO_ADMIN_PASSWORD=ADMIN_ENV_PASS,
        EZO_TOTP_KEYS={email: key},
    )
    app = create_app(settings, providers={"anthropic": FakeProvider("anthropic")})
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as client:
        body = {"email": email, "password": ADMIN_ENV_PASS}
        path = "/api/auth/login"
        assert (await client.post(path, json=body)).status_code == 401
        body["otp"] = code(key, int(utcnow().timestamp()) // 30)
        assert (await client.post(path, json=body)).status_code == 200
        assert (await client.post(path, json=body)).status_code == 401
    await app.state.services.db.dispose()
