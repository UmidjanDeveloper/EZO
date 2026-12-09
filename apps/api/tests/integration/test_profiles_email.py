"""Employees sign up with their own email and password, confirm the address from a link,
reset a forgotten password by email, and edit their own profile (name, photo, password).
Hamroh calls each person by their first name and the hokim always by title.

Emails go to a fake mailer: these are mock tests, not a live SMTP check."""

from __future__ import annotations

import re
from collections.abc import AsyncIterator

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from ezo_api.mail import Mail, Mailer, MailError
from ezo_api.main import create_app
from ezo_api.settings import Settings
from tests.conftest import make_settings
from tests.fakes import FakeProvider
from tests.integration.helpers import parse_sse
from tests.integration.test_accounts import OWNER_TOKEN
from tests.integration.test_roles_signup import ADMIN_PASS, STAFF_PASS, _bearer, _user_id

NEW_PASS = "-".join(("Yangi", "parol", "2027"))
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
WEB = "https://www.987.uz"


class FakeMailer(Mailer):
    def __init__(self, settings: Settings, *, fail: str | None = None) -> None:
        super().__init__(settings)
        self.sent: list[Mail] = []
        self.fail = fail

    @property
    def configured(self) -> bool:
        return True

    async def send(self, mail: Mail) -> None:
        if self.fail:
            raise MailError(self.fail)
        self.sent.append(mail)

    def last_code(self, page: str) -> str:
        match = re.search(rf"/{page}\?code=([\w-]+)", self.sent[-1].text)
        assert match, self.sent[-1].text
        return match.group(1)


@pytest.fixture
async def app(database_url: str) -> AsyncIterator[FastAPI]:
    settings = make_settings(
        database_url,
        EZO_AUTH_MODE="token",
        EZO_API_TOKEN=OWNER_TOKEN,
        EZO_CORS_ORIGINS=f"{WEB},http://localhost:3000",
    )
    fake = FakeProvider("anthropic")
    app = create_app(settings, providers={"anthropic": fake})
    app.state.services.mailer = FakeMailer(settings)
    app.state.fake_provider = fake
    yield app
    await app.state.services.db.dispose()


@pytest.fixture
async def api(app: FastAPI) -> AsyncIterator[AsyncClient]:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as client:
        yield client


async def _chat(api: AsyncClient, headers: dict[str, str]) -> None:
    reply = await api.post("/api/chat/stream", json={"message": "Salom"}, headers=headers)
    assert reply.status_code == 200, reply.text
    assert parse_sse(reply.text)


def _mailer(app: FastAPI) -> FakeMailer:
    mailer = app.state.services.mailer
    assert isinstance(mailer, FakeMailer)
    return mailer


async def _signup(api: AsyncClient, email: str = "jasur@xatirchi.uz") -> None:
    reply = await api.post(
        "/api/auth/signup",
        json={
            "email": email,
            "first_name": "Jasur",
            "last_name": "Karimov",
            "password": STAFF_PASS,
        },
        headers={"Origin": WEB},
    )
    assert reply.status_code == 202, reply.text
    assert reply.json()["status"] == "verify_email"


async def _verified(api: AsyncClient, app: FastAPI) -> dict[str, str]:
    await _signup(api)
    code = _mailer(app).last_code("verify")
    done = await api.post("/api/auth/verify-email", json={"code": code})
    assert done.status_code == 200, done.text
    return _bearer(done.json()["token"])


async def test_signup_sends_a_link_and_opening_it_activates_the_account(
    api: AsyncClient, app: FastAPI
) -> None:
    await _signup(api)
    mail = _mailer(app).sent[-1]
    assert mail.to == "jasur@xatirchi.uz"
    assert "Jasur" in mail.text and f"{WEB}/verify?code=" in mail.text

    early = await api.post(
        "/api/auth/login", json={"email": "jasur@xatirchi.uz", "password": STAFF_PASS}
    )
    assert early.status_code == 403 and early.json()["error"]["code"] == "email_not_verified"

    code = _mailer(app).last_code("verify")
    done = await api.post("/api/auth/verify-email", json={"code": code})
    assert done.status_code == 200, done.text
    me = (await api.get("/api/me", headers=_bearer(done.json()["token"]))).json()
    assert me["role"] == "user" and me["email_verified"] is True
    assert (me["first_name"], me["last_name"]) == ("Jasur", "Karimov")
    assert me["display_name"] == "Jasur Karimov"

    again = await api.post("/api/auth/verify-email", json={"code": code})
    assert again.status_code == 404 and again.json()["error"]["code"] == "link_invalid"
    login = await api.post(
        "/api/auth/login", json={"email": "jasur@xatirchi.uz", "password": STAFF_PASS}
    )
    assert login.status_code == 200


async def test_signing_up_again_sends_a_fresh_link_and_the_old_one_stops(
    api: AsyncClient, app: FastAPI
) -> None:
    await _signup(api)
    first = _mailer(app).last_code("verify")
    await _signup(api)
    second = _mailer(app).last_code("verify")
    assert first != second
    old = await api.post("/api/auth/verify-email", json={"code": first})
    assert old.status_code == 404
    assert (await api.post("/api/auth/verify-email", json={"code": second})).status_code == 200
    # Once confirmed, signing up again with the address sends nothing more.
    count = len(_mailer(app).sent)
    await _signup(api)
    assert len(_mailer(app).sent) == count


async def test_signup_needs_a_name_and_never_creates_the_owner(
    api: AsyncClient, app: FastAPI
) -> None:
    nameless = await api.post(
        "/api/auth/signup", json={"email": "a@xatirchi.uz", "password": STAFF_PASS}
    )
    assert nameless.status_code == 422
    owner = await api.post(
        "/api/auth/signup",
        json={
            "email": app.state.services.settings.owner_email,
            "first_name": "Kimdir",
            "password": STAFF_PASS,
        },
    )
    assert owner.status_code == 202 and _mailer(app).sent == []


async def test_a_failed_email_is_reported_without_details(api: AsyncClient, app: FastAPI) -> None:
    _mailer(app).fail = "smtp_auth_failed"
    reply = await api.post(
        "/api/auth/signup",
        json={"email": "b@xatirchi.uz", "first_name": "Bobur", "password": STAFF_PASS},
    )
    assert reply.status_code == 503 and reply.json()["error"]["code"] == "email_failed"
    assert "smtp" not in reply.text.lower()


async def test_forgot_and_reset_password(api: AsyncClient, app: FastAPI) -> None:
    old_session = await _verified(api, app)
    unknown = await api.post("/api/auth/forgot-password", json={"email": "no@xatirchi.uz"})
    assert unknown.status_code == 202
    sent = len(_mailer(app).sent)
    known = await api.post("/api/auth/forgot-password", json={"email": "jasur@xatirchi.uz"})
    assert known.status_code == 202 and known.json() == unknown.json()
    assert len(_mailer(app).sent) == sent + 1
    code = _mailer(app).last_code("reset")

    weak = await api.post("/api/auth/reset-password", json={"code": code, "password": "123"})
    assert weak.status_code == 422
    reset = await api.post("/api/auth/reset-password", json={"code": code, "password": NEW_PASS})
    assert reset.status_code == 200, reset.text
    # Earlier sign-ins end; the old password stops working, the new one works.
    assert (await api.get("/api/me", headers=old_session)).status_code == 401
    wrong = await api.post(
        "/api/auth/login", json={"email": "jasur@xatirchi.uz", "password": STAFF_PASS}
    )
    assert wrong.status_code == 401
    right = await api.post(
        "/api/auth/login", json={"email": "jasur@xatirchi.uz", "password": NEW_PASS}
    )
    assert right.status_code == 200
    reused = await api.post("/api/auth/reset-password", json={"code": code, "password": NEW_PASS})
    assert reused.status_code == 404


async def test_without_email_set_up_signup_waits_for_approval(database_url: str) -> None:
    settings = make_settings(database_url, EZO_AUTH_MODE="token", EZO_API_TOKEN=OWNER_TOKEN)
    app = create_app(settings, providers={"anthropic": FakeProvider("anthropic")})
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as api:
        reply = await api.post(
            "/api/auth/signup",
            json={"email": "c@xatirchi.uz", "first_name": "Cho'lpon", "password": STAFF_PASS},
        )
        assert reply.status_code == 202 and reply.json()["status"] == "pending"
        forgot = await api.post("/api/auth/forgot-password", json={"email": "c@xatirchi.uz"})
        assert forgot.status_code == 409
        assert forgot.json()["error"]["code"] == "email_not_configured"
    await app.state.services.db.dispose()


async def test_profile_name_photo_and_password(api: AsyncClient, app: FastAPI) -> None:
    headers = await _verified(api, app)
    named = await api.patch(
        "/api/me/profile",
        json={"first_name": " Jasurbek ", "last_name": "Karimov"},
        headers=headers,
    )
    assert named.status_code == 200, named.text
    assert named.json()["display_name"] == "Jasurbek Karimov"

    assert (await api.get("/api/me/avatar", headers=headers)).status_code == 404
    not_image = await api.put(
        "/api/me/avatar", files={"file": ("a.png", b"<svg></svg>", "image/png")}, headers=headers
    )
    assert not_image.status_code == 415
    too_big = await api.put(
        "/api/me/avatar",
        files={"file": ("a.png", PNG + b"\x00" * 600_000, "image/png")},
        headers=headers,
    )
    assert too_big.status_code == 413
    uploaded = await api.put(
        "/api/me/avatar", files={"file": ("a.bin", PNG, "text/plain")}, headers=headers
    )
    assert uploaded.status_code == 200 and uploaded.json()["avatar_updated_at"]
    photo = await api.get("/api/me/avatar", headers=headers)
    assert photo.status_code == 200 and photo.content == PNG
    assert photo.headers["content-type"] == "image/png"
    removed = await api.delete("/api/me/avatar", headers=headers)
    assert removed.json()["avatar_updated_at"] is None

    # Sign in a second time, then change the password from the first session.
    other = await api.post(
        "/api/auth/login", json={"email": "jasur@xatirchi.uz", "password": STAFF_PASS}
    )
    elsewhere = _bearer(other.json()["token"])
    wrong = await api.post(
        "/api/me/password",
        json={"current_password": "not-it-at-all", "new_password": NEW_PASS},
        headers=headers,
    )
    assert wrong.status_code == 403 and wrong.json()["error"]["code"] == "wrong_password"
    changed = await api.post(
        "/api/me/password",
        json={"current_password": STAFF_PASS, "new_password": NEW_PASS},
        headers=headers,
    )
    assert changed.status_code == 200 and changed.json()["signed_out_elsewhere"] >= 1
    assert (await api.get("/api/me", headers=headers)).status_code == 200
    assert (await api.get("/api/me", headers=elsewhere)).status_code == 401


async def test_the_admin_can_set_their_own_password(database_url: str) -> None:
    settings = make_settings(
        database_url,
        EZO_AUTH_MODE="token",
        EZO_API_TOKEN=OWNER_TOKEN,
        EZO_ADMIN_PASSWORD=ADMIN_PASS,
    )
    app = create_app(settings, providers={"anthropic": FakeProvider("anthropic")})
    owner = settings.owner_email
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as api:
        login = await api.post("/api/auth/login", json={"email": owner, "password": ADMIN_PASS})
        headers = _bearer(login.json()["token"])
        changed = await api.post(
            "/api/me/password",
            json={"current_password": ADMIN_PASS, "new_password": NEW_PASS},
            headers=headers,
        )
        assert changed.status_code == 200, changed.text
        mine = await api.post("/api/auth/login", json={"email": owner, "password": NEW_PASS})
        assert mine.status_code == 200
    await app.state.services.db.dispose()


async def test_hamroh_calls_people_by_name_and_the_hokim_by_title(
    api: AsyncClient, app: FastAPI
) -> None:
    fake: FakeProvider = app.state.fake_provider
    headers = await _verified(api, app)
    await _chat(api, headers)
    system = fake.requests[-1].system or ""
    assert "The user's name is Jasur." in system
    assert "Hurmatli tuman hokimi" not in system

    admin = await api.post(
        "/api/auth/owner-setup", json={"setup_key": OWNER_TOKEN, "password": ADMIN_PASS}
    )
    admin_headers = _bearer(admin.json()["token"])
    user_id = await _user_id(api, admin_headers, "jasur@xatirchi.uz")
    made = await api.patch(
        f"/api/admin/users/{user_id}", json={"role": "hokim"}, headers=admin_headers
    )
    assert made.status_code == 200, made.text
    await _chat(api, headers)
    system = fake.requests[-1].system or ""
    assert '"Hurmatli tuman hokimi"' in system
    assert "The user's name is" not in system
