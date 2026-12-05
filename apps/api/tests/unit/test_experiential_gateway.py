"""The Experiential gateway: "claude-haiku-5.5" through an OpenAI-compatible base URL with
EXPLABS_API_KEY, streamed by the same code as OpenAI."""

from __future__ import annotations

import json

import httpx
import openai

from ezo_api.providers.openai_provider import ExperientialProvider
from ezo_api.providers.registry import build_providers
from ezo_api.providers.router import load_routing_config
from ezo_api.providers.types import ChatMessage, ChatRequest, StreamEnd, TextDelta
from ezo_api.settings import API_DIR, Settings

GATEWAY = "https://api.experientiallabs.ai/v1"


def _settings(**env: str) -> Settings:
    base = {"EZO_ENV": "test", "OPENAI_API_KEY": "", "ANTHROPIC_API_KEY": "", "GEMINI_API_KEY": ""}
    return Settings(**(base | env))  # type: ignore[arg-type]


def test_the_key_turns_the_gateway_on_with_its_base_url() -> None:
    assert "explabs" not in build_providers(_settings(EXPLABS_API_KEY=""))
    provider = build_providers(_settings(EXPLABS_API_KEY="test-key"))["explabs"]
    inner = provider.inner  # type: ignore[attr-defined]
    assert isinstance(inner, ExperientialProvider)
    assert str(inner._client.base_url).rstrip("/") == GATEWAY


def test_the_chat_route_tries_claude_haiku_on_the_gateway_first() -> None:
    config = load_routing_config(API_DIR / "config" / "models.toml")
    first = config.routes["chat"].candidates[0]
    assert (first.provider, first.model, first.effort) == ("explabs", "claude-haiku-5.5", None)


def _sse(*chunks: dict[str, object]) -> bytes:
    lines = [f"data: {json.dumps(c)}\n\n" for c in chunks] + ["data: [DONE]\n\n"]
    return "".join(lines).encode()


async def test_streams_from_the_gateway_with_the_exact_model_id() -> None:
    seen: list[httpx.Request] = []

    def handle(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        base = {"id": "c1", "object": "chat.completion.chunk", "created": 1,
                "model": "claude-haiku-5.5"}  # fmt: skip
        body = _sse(
            base | {"choices": [{"index": 0, "delta": {"content": "Salom"}}]},
            base | {"choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}]},
            base
            | {
                "choices": [],
                "usage": {"prompt_tokens": 7, "completion_tokens": 2, "total_tokens": 9},
            },
        )
        return httpx.Response(200, content=body, headers={"content-type": "text/event-stream"})

    client = openai.AsyncOpenAI(
        api_key="test-key",
        base_url=GATEWAY,
        http_client=httpx.AsyncClient(transport=httpx.MockTransport(handle)),
    )
    provider = ExperientialProvider("test-key", 10, GATEWAY, client=client)
    request = ChatRequest(model="claude-haiku-5.5", messages=[ChatMessage("user", "salom")])

    events = [event async for event in provider.stream_chat(request)]

    assert str(seen[0].url) == f"{GATEWAY}/chat/completions"
    assert seen[0].headers["authorization"] == "Bearer test-key"
    sent = json.loads(seen[0].content)
    assert sent["model"] == "claude-haiku-5.5" and sent["stream"] is True
    assert "reasoning_effort" not in sent
    assert "".join(e.text for e in events if isinstance(e, TextDelta)) == "Salom"
    end = events[-1]
    assert isinstance(end, StreamEnd)
    assert (end.usage.input_tokens, end.usage.output_tokens) == (7, 2)
