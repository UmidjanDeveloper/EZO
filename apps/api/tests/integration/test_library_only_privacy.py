"""Library-only mode: a conversation scoped to a knowledge library answers from that
library and sends nothing of the user's question to the internet (web search, data APIs,
page fetches), whatever the question looks like."""

from __future__ import annotations

from httpx import ASGITransport, AsyncClient

from ezo_api.apis.tool import build_hub
from ezo_api.main import create_app
from tests.apis_fake import FakeApis
from tests.conftest import make_settings
from tests.fakes import FakeProvider, FakeWebSearch
from tests.integration.helpers import stream_chat
from tests.integration.test_research_grounding import _result

QUESTIONS = [
    "Xatirchi tumani hokimi kim?",
    "Toshkentda bugun ob-havo qanday?",
    "Bugun dollar kursi qancha?",
    "Internetdan qidir: Xatirchi yangiliklari",
    "Bugun dunyoda nima bo'ldi?",
]


async def test_library_scope_never_reaches_the_internet(database_url: str) -> None:
    provider = FakeProvider(name="anthropic", replies=["Kutubxonada topilmadi."] * 20)
    search = FakeWebSearch(results=[_result("Kun", "https://kun.uz/a")])
    fake = FakeApis()
    settings = make_settings(
        database_url, EZO_WEATHER_PLACE="Xatirchi", EZO_API_CONTACT="ops@example.org"
    )
    app = create_app(settings, providers={"anthropic": provider}, web_search=search)
    app.state.services.apis = build_hub(settings, fake.transport())
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        library = (await client.post("/api/learning/libraries", json={"name": "Nizomlar"})).json()
        agents = []
        for question in QUESTIONS:
            events = await stream_chat(client, message=question, library_id=library["id"])
            agents.append(events[0][1]["agent"])
            assert events[0][1]["library_id"] == library["id"]
    await app.state.services.db.dispose()
    assert search.queries == [], search.queries
    assert fake.requests == [], [str(r.url) for r in fake.requests]
    assert set(agents) == {"research"}, agents
    system = provider.requests[-1].system or ""
    assert "library" in system.lower()
