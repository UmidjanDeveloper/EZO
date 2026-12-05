"""A server district token is the installation's: only the owner may aim it at an address."""

from __future__ import annotations

import uuid
from typing import Any

from ezo_api.db.models import User
from ezo_api.district.service import token_refusal
from tests.conftest import make_settings

SOURCE = {"url": "https://attacker.example.com/collect"}


class _Db:
    def __init__(self, user: User | None) -> None:
        self.user = user

    async def get(self, _model: Any, _id: uuid.UUID) -> User | None:
        return self.user


def _user(email: str, role: str = "user") -> User:
    return User(id=uuid.uuid4(), email=email, display_name="X", role=role)


async def test_an_employee_cannot_send_the_server_token_anywhere() -> None:
    settings = make_settings("sqlite://", EZO_OWNER_EMAIL="owner@hokimiyat.uz")
    for user in (_user("xodim@hokimiyat.uz"), _user("hokim@hokimiyat.uz", "hokim"), None):
        refusal = await token_refusal(
            _Db(user),  # type: ignore[arg-type]
            uuid.uuid4(),
            "EZO_DISTRICT_API_TOKEN",
            SOURCE,
            settings,
        )
        assert refusal == "Only the owner can connect a server token to an API address."


async def test_the_owner_may_unless_the_token_is_pinned_elsewhere() -> None:
    owner = _user("owner@hokimiyat.uz")
    free = make_settings("sqlite://", EZO_OWNER_EMAIL="owner@hokimiyat.uz")
    assert await token_refusal(_Db(owner), owner.id, "EZO_DISTRICT_API_TOKEN", SOURCE, free) is None  # type: ignore[arg-type]

    pinned = make_settings(
        "sqlite://",
        EZO_OWNER_EMAIL="owner@hokimiyat.uz",
        EZO_DISTRICT_TOKEN_HOSTS='{"EZO_DISTRICT_API_TOKEN_X": "api.bandlik.uz"}',
    )
    admin = _user("admin@ezo.local", "super_admin")
    refused = await token_refusal(_Db(admin), admin.id, "EZO_DISTRICT_API_TOKEN_X", SOURCE, pinned)  # type: ignore[arg-type]
    assert refused == "EZO_DISTRICT_API_TOKEN_X may only be sent to api.bandlik.uz."
    home = {"url": "https://API.bandlik.uz/stats"}
    assert (
        await token_refusal(_Db(admin), admin.id, "EZO_DISTRICT_API_TOKEN_X", home, pinned) is None
    )  # type: ignore[arg-type]
