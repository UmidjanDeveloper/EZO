"""Model-found memories: only messages about the user are sent, and the reply is checked."""

from __future__ import annotations

import pytest

from ezo_api.memory.model_extraction import extract_with_model, mentions_self
from ezo_api.providers.offline import OfflineProvider
from ezo_api.providers.router import ModelRouter, parse_routing_config
from tests.fakes import FakeProvider

CONFIG = parse_routing_config(
    {"routes": {"chat": {"candidates": [{"provider": "fake", "model": "m"}]}}}
)


@pytest.mark.parametrize(
    ("text", "about_me"),
    [
        ("Men Umidman", True),
        ("Mening ismim Umid", True),
        ("Hisobotlarni menga jadval bilan yoz", True),
        ("I work at the district office", True),
        ("Меня зовут Умид", True),
        ("Xatirchida nechta maktab bor?", False),
        ("Bugun ob-havo qanday?", False),
        ("Which color palette should we use?", False),
        ("Men Umidman. Bugun ob-havo qanday?", True),
        ("Foydalanuvchining ismi Umid, buni eslab qol.", True),  # from the live voice
    ],
)
def test_only_messages_about_the_user_go_to_the_model(text: str, about_me: bool) -> None:
    assert mentions_self(text) is about_me


async def test_reads_the_model_reply_and_clamps_it() -> None:
    fake = FakeProvider(
        name="fake",
        reply='```json\n{"memories": [{"content": "Foydalanuvchining ismi Umid.",'
        ' "category": "personal", "importance": 3}, {"content": "x"},'
        ' {"content": "Foydalanuvchi qisqa javob yoqtiradi.", "category": "style"}]}\n```',
    )
    router = ModelRouter(CONFIG, {"fake": fake}, OfflineProvider())

    found = await extract_with_model(router, "Men Umidman, qisqa javob yoqtiraman.")

    assert [(m.content, m.category, m.importance) for m in found] == [
        ("Foydalanuvchining ismi Umid.", "personal", 1.0),
        ("Foydalanuvchi qisqa javob yoqtiradi.", "fact", 0.7),
    ]


async def test_failures_and_unrelated_messages_store_nothing() -> None:
    broken = FakeProvider(name="fake", reply="not json")
    router = ModelRouter(CONFIG, {"fake": broken}, OfflineProvider())
    assert await extract_with_model(router, "Men Umidman") == []
    assert await extract_with_model(router, "Bugun ob-havo qanday?") == []
    assert broken.requests and len(broken.requests) == 1  # the weather question never went
    assert await extract_with_model(None, "Men Umidman") == []
