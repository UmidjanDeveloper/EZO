"""The sign-in read must not keep a pooled database connection for the whole request."""

from __future__ import annotations

from starlette.requests import Request

from ezo_api.api.deps import get_current_user
from ezo_api.main import create_app
from tests.conftest import make_settings


async def test_sign_in_read_returns_its_connection(database_url: str) -> None:
    app = create_app(make_settings(database_url))
    services = app.state.services
    request = Request({"type": "http", "method": "GET", "path": "/", "headers": []})
    try:
        async with services.db.sessionmaker() as session:
            await get_current_user(request, services, session)  # first sign-in creates the owner
        async with services.db.sessionmaker() as session:
            user = await get_current_user(request, services, session)  # a plain read, as usual
            # A slow model call after this point holds no connection.
            assert not session.in_transaction()
            assert user.id is not None
    finally:
        await services.db.dispose()
