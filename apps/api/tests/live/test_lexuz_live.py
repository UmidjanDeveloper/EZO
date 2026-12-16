"""LEX.UZ end to end against the REAL website (the model is still a fake).

These tests read lex.uz itself through Hamroh's polite client (robots.txt, at least 5 s between
requests), so they are slow and need the network. They are skipped unless EZO_LIVE_LEXUZ=1:

    EZO_LIVE_LEXUZ=1 .venv/bin/python -m pytest tests/live -q -p no:cacheprovider

What they prove: a question names an act → Hamroh finds it on lex.uz, reads the official page,
takes LEX.UZ's own in-force mark from its list, and appends the exact article text with a link
to lex.uz. What they do not prove: the wording of a real model's answer (the model is fake).
"""

from __future__ import annotations

import os
import re
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from ezo_api.main import create_app
from ezo_api.providers.base import ModelProvider
from ezo_api.services import Services
from tests.conftest import make_settings
from tests.fakes import FakeProvider
from tests.integration.helpers import stream_chat

pytestmark = pytest.mark.skipif(
    os.environ.get("EZO_LIVE_LEXUZ") != "1",
    reason="reads the real lex.uz; set EZO_LIVE_LEXUZ=1 to run",
)


@dataclass
class Live:
    client: AsyncClient
    services: Services


@pytest.fixture
async def live(database_url: str, providers: dict[str, ModelProvider]) -> AsyncIterator[Live]:
    settings = make_settings(database_url, EZO_OFFICIAL_SOURCES="lexuz")
    app: FastAPI = create_app(settings, providers=providers)
    services: Services = app.state.services
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://t", timeout=600
        ) as client:
            yield Live(client, services)
    finally:
        await services.db.dispose()


def final(events: list[tuple[str, dict[str, Any]]]) -> dict[str, Any]:
    return events[-1][1]["message"]  # type: ignore[no-any-return]


def official_block(content: str) -> str:
    assert "```lexuz\n" in content, content[-800:]
    return content.split("```lexuz\n", 1)[1].split("\n```", 1)[0]


def lexuz_links(message: dict[str, Any]) -> list[str]:
    return [
        str(c["url"])
        for c in message["metadata"].get("citations", [])
        if str(c.get("url", "")).startswith("https://lex.uz/")
    ]


async def test_labour_code_article_is_read_from_lexuz_verbatim(
    live: Live, fake_anthropic: FakeProvider
) -> None:
    fake_anthropic.reply = "Mehnat kodeksining 131-moddasi bo‘yicha [1]."
    events = await stream_chat(live.client, message="Mehnat kodeksining 131-moddasini aytib ber")
    message = final(events)
    assert events[0][1]["agent"] == "legal_research"
    block = official_block(message["content"])
    assert re.match(r"^131-модда\.", block) or block.startswith("131-modda"), block[:200]
    links = lexuz_links(message)
    assert links and all(re.fullmatch(r"https://lex\.uz/docs/\d+", u) for u in links), links
    acts = message["metadata"]["verification"]["legal"]["acts"]
    assert acts[0]["status"] == "in_force", acts[0]
    assert "Меҳнат кодекси" in acts[0]["title"] or "Mehnat kodeksi" in acts[0]["title"]


async def test_constitution_article_by_name(live: Live, fake_anthropic: FakeProvider) -> None:
    fake_anthropic.reply = "Konstitutsiyaning 5-moddasi [1]."
    events = await stream_chat(live.client, message="Konstitutsiyaning 5-moddasini ko‘rsat")
    message = final(events)
    part = next(c for c in message["metadata"]["citations"] if c.get("official_part"))
    assert part["url"] == "https://lex.uz/docs/6445145"
    assert part["heading"] == "5-modda"
    assert "рамз" in part["excerpt"].lower(), part["excerpt"][:300]


async def test_act_found_by_its_official_number(live: Live, fake_anthropic: FakeProvider) -> None:
    """ЎРҚ-682 «Норматив-ҳуқуқий ҳужжатлар тўғрисида»: found by LEX.UZ's number search."""
    fake_anthropic.reply = "1-modda [1]."
    events = await stream_chat(
        live.client, message="O'RQ-682 qonunining 1-moddasini nuqta vergulgacha aytib ber"
    )
    message = final(events)
    block = official_block(message["content"])
    assert block.lower().startswith(("1-модда", "1-modda")), block[:200]
    acts = message["metadata"]["verification"]["legal"]["acts"]
    assert acts[0]["number"] == "ЎРҚ-682", acts[0]


async def test_a_repealed_act_is_flagged(live: Live, fake_anthropic: FakeProvider) -> None:
    """The 1995 Labour Code (LEX.UZ 142859) lost force on 30.04.2023: LEX.UZ marks it so."""
    response = await live.client.post(
        "/api/official/sources/lexuz/sync",
        json={"document_ids": ["142859"], "language": "uz"},
    )
    assert response.status_code == 201, response.text
    documents = (await live.client.get("/api/official/documents")).json()
    act = next(d for d in documents if d["source_doc_id"] == "142859")
    assert act["status"] == "repealed", act


@pytest.mark.parametrize(
    "question",
    [
        "Меҳнат кодексининг 131-моддаси нима дейди?",  # Uzbek, Cyrillic
        "Что говорит статья 131 Трудового кодекса?",  # Russian
        "What does article 131 of the Labour Code say?",  # English
    ],
)
async def test_the_same_article_in_other_scripts_and_languages(
    live: Live, fake_anthropic: FakeProvider, question: str
) -> None:
    fake_anthropic.reply = "131 [1]."
    events = await stream_chat(live.client, message=question)
    message = final(events)
    assert events[0][1]["agent"] == "legal_research"
    block = official_block(message["content"])
    assert block.lower().startswith(("131-модда", "131-modda")), block[:200]
    assert message["metadata"]["verification"]["legal"]["acts"][0]["status"] == "in_force"


async def test_administrative_liability_code_in_russian(
    live: Live, fake_anthropic: FakeProvider
) -> None:
    fake_anthropic.reply = "47 [1]."
    events = await stream_chat(
        live.client, message="Статья 47 Кодекса об административной ответственности"
    )
    message = final(events)
    acts = message["metadata"]["verification"]["legal"]["acts"]
    assert "Маъмурий жавобгарлик" in acts[0]["title"], acts[0]
    block = official_block(message["content"])
    assert block.lower().startswith(("47-модда", "47-modda")), block[:200]
