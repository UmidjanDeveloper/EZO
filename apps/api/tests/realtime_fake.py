"""Fake ElevenLabs agent, OpenAI Realtime and Gemini Live HTTP APIs for live-voice tests."""

from __future__ import annotations

import json
from dataclasses import dataclass, field

import httpx2 as httpx

from ezo_api.voice.realtime import RealtimeConfig, RealtimeService

ANSWER_SDP = "v=0\r\no=- 1 2 IN IP4 127.0.0.1\r\ns=-\r\n"
OFFER_SDP = "v=0\r\no=- 3 4 IN IP4 127.0.0.1\r\ns=-\r\n"


@dataclass
class FakeRealtimeApi:
    openai_status: int = 201
    answer: str = ANSWER_SDP
    location: str = "/v1/realtime/calls/rtc_test123"
    token_status: int = 200
    token_name: str = "auth_tokens/abcdefghijklmnop"
    eleven_status: int = 200
    eleven_token: object = "fake-conversation-token-for-tests"
    models: list[str] = field(
        default_factory=lambda: ["gemini-2.0-flash", "gemini-3.1-flash-live-preview"]
    )
    requests: list[httpx.Request] = field(default_factory=list)

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        path = request.url.path
        if request.url.host == "api.elevenlabs.io" and path == "/v1/convai/conversation/token":
            if self.eleven_status >= 400:
                return httpx.Response(
                    self.eleven_status,
                    json={
                        "detail": {"status": "invalid_api_key", "message": "bad sk_abcdef123456"}
                    },
                )
            return httpx.Response(200, json={"token": self.eleven_token})
        if request.url.host == "api.openai.com" and path == "/v1/realtime/calls":
            if self.openai_status >= 400:
                return httpx.Response(
                    self.openai_status, json={"error": {"message": "bad key sk-abcdefghijkl"}}
                )
            return httpx.Response(
                self.openai_status, text=self.answer, headers={"location": self.location}
            )
        if request.url.host == "api.openai.com" and path.endswith("/hangup"):
            return httpx.Response(200)
        if path == "/v1beta/models":
            return httpx.Response(
                200,
                json={
                    "models": [
                        {
                            "name": f"models/{name}",
                            "supportedGenerationMethods": ["bidiGenerateContent"]
                            if "live" in name or "native-audio" in name
                            else ["generateContent"],
                        }
                        for name in self.models
                    ]
                },
            )
        if path == "/v1alpha/auth_tokens":
            if self.token_status >= 400:
                return httpx.Response(self.token_status, json={"error": {"message": "quota"}})
            return httpx.Response(200, json={"name": self.token_name})
        return httpx.Response(404)

    def by_path(self, suffix: str) -> list[httpx.Request]:
        return [r for r in self.requests if r.url.path.endswith(suffix)]

    def json_body(self, suffix: str) -> dict[str, object]:
        return json.loads(self.by_path(suffix)[-1].content)

    def service(self, **config: object) -> RealtimeService:
        values: dict[str, object] = {
            "providers": ["elevenlabs", "gemini", "openai"],
            "elevenlabs_key": "sk_test_eleven",
            "elevenlabs_agent_id": "agent_test123",
            "openai_key": "sk-test-openai",
            "gemini_key": "gm-test-gemini",
        }
        values.update(config)
        return RealtimeService(RealtimeConfig(**values), httpx.MockTransport(self.handler))  # type: ignore[arg-type]
