"""Questions about the world reach web research; chat never does (fixtures, no network).

These prove Optimus's routing and diagnostics with fake providers. They are not evidence that
any live search provider works.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from fastapi import FastAPI, HTTPException
from httpx import ASGITransport, AsyncClient

from ezo_api.api.routes.system import _require_owner
from ezo_api.main import create_app
from ezo_api.tools.web_search import ChainWebSearch, WebResult
from tests.conftest import make_settings
from tests.fakes import FakeProvider, FakeWebSearch
from tests.integration.helpers import stream_chat

HIT = WebResult("Apple Newsroom", "https://www.apple.com/newsroom/a", "iPhone 16", None, "fake")


def _app(database_url: str, provider: FakeProvider, search: object) -> FastAPI:
    return create_app(
        make_settings(database_url, EZO_WEATHER_PLACE="Xatirchi"),
        providers={"anthropic": provider},
        web_search=search,  # type: ignore[arg-type]
    )


@pytest.mark.parametrize(
    "question",
    [
        "iPhone 16 qachon chiqarilgan?",
        "Python 3.14 qachon chiqdi?",  # used to stay with the developer agent, from memory
        "Who won the 2022 World Cup?",
        "Кто сейчас президент Франции?",
        "Eng so'nggi Python versiyasi qaysi?",
    ],
)
async def test_world_facts_are_searched_not_answered_from_memory(
    database_url: str, question: str
) -> None:
    provider = FakeProvider(name="anthropic", replies=['{"queries": ["q"]}', "Javob."])
    search = FakeWebSearch(results=[HIT])
    app = _app(database_url, provider, search)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        events = await stream_chat(client, message=question)
    await app.state.services.db.dispose()
    assert events[0][1]["agent"] == "research", question
    assert search.queries, question


@pytest.mark.parametrize(
    "message",
    [
        "Salom, qalaysan?",
        "2+2 nechchi?",
        "Inglizchaga tarjima qil: Bugun dunyoda nima bo'ldi?",
        "Sherlok Xolms haqida she'r yoz",
        "Bu matnni tahrir qil: Xatirchi hokimi kim ekanini bilmayman",
    ],
)
async def test_chat_translation_editing_and_arithmetic_never_search(
    database_url: str, message: str
) -> None:
    provider = FakeProvider(name="anthropic", replies=["Mayli."] * 3)
    search = FakeWebSearch(results=[HIT])
    app = _app(database_url, provider, search)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        events = await stream_chat(client, message=message)
    await app.state.services.db.dispose()
    assert events[0][1]["agent"] != "research", message
    assert search.queries == [], message


async def test_a_bare_follow_up_is_searched_with_the_question_it_continues(
    database_url: str,
) -> None:
    provider = FakeProvider(name="anthropic", replies=["{}", "Sentabr.", "{}", "9-sentabr."])
    search = FakeWebSearch(results=[HIT])
    app = _app(database_url, provider, search)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        first = await stream_chat(client, message="iPhone 16 qachon chiqarilgan?")
        conversation = first[0][1]["conversation_id"]
        second = await stream_chat(client, message="Qaysi sanada?", conversation_id=conversation)
    await app.state.services.db.dispose()
    assert second[0][1]["agent"] == "research"
    # The model planner gave nothing usable ("{}"), so the fallback query carries the topic.
    assert "iPhone 16" in search.queries[-1] and "Qaysi sanada" in search.queries[-1]


async def test_empty_main_search_falls_through_to_the_next_provider_end_to_end(
    database_url: str,
) -> None:
    provider = FakeProvider(name="anthropic", replies=["{}", "Javob."])
    empty = FakeWebSearch(results=[], name="tavily")
    second = FakeWebSearch(results=[HIT], name="gemini")
    app = _app(database_url, provider, ChainWebSearch([empty, second]))
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        events = await stream_chat(client, message="iPhone 16 qachon chiqarilgan?")
        run_id = events[-1][1]["message"]["agent_run_id"]
        run = (await client.get(f"/api/agent-runs/{run_id}")).json()
    await app.state.services.db.dispose()
    assert empty.queries and second.queries
    searches = [c for c in run["tool_calls"] if c["tool"] == "web_search"]
    assert searches[0]["ok"] and "via gemini" in searches[0]["summary"]
    assert "apple.com/newsroom" in (provider.requests[-1].system or "")


async def test_owner_sees_web_search_diagnostics_without_any_provider_call(
    database_url: str,
) -> None:
    provider = FakeProvider(name="anthropic", replies=["x"])
    rejected = FakeWebSearch(error="key rejected", kind="auth", name="tavily")
    wiki = FakeWebSearch(results=[HIT], name="wikipedia")
    wiki.encyclopedic = True
    app = _app(database_url, provider, ChainWebSearch([rejected, wiki]))
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        status = (await client.get("/api/status/web-search")).json()
        assert rejected.queries == [] and wiki.queries == []  # status is free
        assert [p["name"] for p in status["chain"]] == ["tavily", "wikipedia"]
        assert status["general_web_configured"] is True
        assert status["lexuz_enabled"] is False
        assert status["probe"].startswith("not run")
        assert set(status["keys_set"]) == {"TAVILY_API_KEY", "ANTHROPIC_API_KEY", "GEMINI_API_KEY"}

        tested = (await client.post("/api/status/web-search/test")).json()
        rows = {p["name"]: (p["status"], p["outcome"], p["paid"]) for p in tested["providers"]}
        assert rows == {
            "tavily": ("rejected", "auth", True),
            "wikipedia": ("tested", "ok", False),
        }
        assert rejected.queries == ["Navoiy viloyati"]  # a fixed public query, no user data
    await app.state.services.db.dispose()


def test_diagnostics_are_owner_only() -> None:
    services = SimpleNamespace(settings=SimpleNamespace(owner_email="owner@example.org"))
    stranger = SimpleNamespace(role="user", email="someone@example.org")
    with pytest.raises(HTTPException) as error:
        _require_owner(services, stranger, "see web search diagnostics")  # type: ignore[arg-type]
    assert error.value.status_code == 403
    owner = SimpleNamespace(role="user", email="owner@example.org")
    _require_owner(services, owner, "see web search diagnostics")  # type: ignore[arg-type]
