"""iLovePDF client against a fake iLovePDF (httpx.MockTransport).

These are fixture tests of Optimus's side of the protocol, NOT evidence that the live
iLovePDF API accepts these calls; that needs the owner's keys (POST /api/status/documents/test).
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import io
import json
import zipfile
from collections.abc import Callable
from typing import Any

import httpx
import pytest

from ezo_api.documents.ilovepdf import (
    ILovePdfClient,
    ILovePdfError,
    client_from_settings,
    make_token,
)

PUBLIC, SECRET = "project_public_test", "secret_key_test"
PDF = b"%PDF-1.7 fake"
LONG_TEXT = "Xatirchi tumani hokimligi. " * 20


class FakeILovePdf:
    """Records calls; `outputs` maps a tool to the bytes its download returns."""

    def __init__(
        self,
        outputs: dict[str, bytes] | None = None,
        *,
        server: str = "api11.ilovepdf.com",
        fail: Callable[[httpx.Request], httpx.Response | None] | None = None,
    ) -> None:
        self.outputs = {"extract": LONG_TEXT.encode(), "officepdf": PDF, "imagepdf": PDF}
        self.outputs.update(outputs or {})
        self.outputs.setdefault("pdfocr", PDF)
        self.server = server
        self.fail = fail
        self.tools: list[str] = []
        self.processed: list[dict[str, Any]] = []
        self.tokens: set[str] = set()
        self._task_tool: dict[str, str] = {}

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.tokens.add(request.headers.get("authorization", ""))
        if self.fail is not None and (failed := self.fail(request)) is not None:
            return failed
        path = request.url.path
        if path.startswith("/v1/start/"):
            assert request.url.host == "api.ilovepdf.com"
            tool = path.rsplit("/", 1)[1]
            task = f"task{len(self._task_tool) + 1}"
            self._task_tool[task] = tool
            self.tools.append(tool)
            return httpx.Response(
                200, json={"server": self.server, "task": task, "remaining_files": 241}
            )
        assert request.url.host == self.server
        if path == "/v1/upload":
            assert b'name="task"' in request.content and b'name="file"' in request.content
            return httpx.Response(200, json={"server_filename": "srv_file.bin"})
        if path == "/v1/process":
            self.processed.append(json.loads(request.content))
            return httpx.Response(200, json={"status": "TaskSuccess"})
        if path.startswith("/v1/download/"):
            task = path.rsplit("/", 1)[1]
            return httpx.Response(200, content=self.outputs[self._task_tool[task]])
        return httpx.Response(404)


def client_for(fake: FakeILovePdf) -> ILovePdfClient:
    return ILovePdfClient(PUBLIC, SECRET, transport=httpx.MockTransport(fake))


def _unb64(part: str) -> bytes:
    return base64.urlsafe_b64decode(part + "=" * (-len(part) % 4))


def test_token_is_an_hs256_jwt_signed_with_the_secret_key() -> None:
    token = make_token(PUBLIC, SECRET, now=1_700_000_000)
    header, payload, signature = token.split(".")
    assert json.loads(_unb64(header)) == {"alg": "HS256", "typ": "JWT"}
    claims = json.loads(_unb64(payload))
    assert claims["jti"] == PUBLIC and claims["exp"] > claims["iat"]
    expected = hmac.new(SECRET.encode(), f"{header}.{payload}".encode(), hashlib.sha256).digest()
    assert _unb64(signature) == expected
    assert SECRET not in token


async def test_a_text_pdf_is_extracted_in_one_step() -> None:
    fake = FakeILovePdf()
    result = await client_for(fake).read_text("hisobot.pdf", PDF)
    assert result.text == LONG_TEXT and result.steps == ("extract",)
    assert result.remaining_files == 241
    assert fake.processed[0]["tool"] == "extract"
    assert fake.processed[0]["files"] == [
        {"server_filename": "srv_file.bin", "filename": "hisobot.pdf"}
    ]
    assert all(t.startswith("Bearer ") and SECRET not in t for t in fake.tokens)


async def test_word_goes_through_office_to_pdf_first() -> None:
    fake = FakeILovePdf()
    result = await client_for(fake).read_text("buyruq.docx", b"PK\x03\x04docx")
    assert fake.tools == ["officepdf", "extract"] and result.steps == ("officepdf", "extract")
    assert fake.processed[1]["files"][0]["filename"] == "buyruq.pdf"


async def test_a_scan_gets_ocr_in_uzbek_russian_and_english() -> None:
    fake = FakeILovePdf({"extract": b"  "})
    calls = {"n": 0}

    def extract_after_ocr(request: httpx.Request) -> httpx.Response | None:
        if request.url.path.startswith("/v1/download/") and fake.tools[-1] == "extract":
            calls["n"] += 1
            if calls["n"] == 2:
                return httpx.Response(200, content=b"Skanerlangan matn " * 20)
        return None

    fake.fail = extract_after_ocr
    result = await client_for(fake).read_text("skan.pdf", PDF)
    assert result.steps == ("extract", "pdfocr", "extract")
    ocr = next(p for p in fake.processed if p["tool"] == "pdfocr")
    assert ocr["ocr_languages"] == ["uzb", "uzb_cyrl", "rus", "eng"]
    assert result.text.startswith("Skanerlangan matn")


async def test_a_photo_is_made_a_pdf_then_read_with_ocr() -> None:
    fake = FakeILovePdf()
    result = await client_for(fake).read_text("ariza.jpg", b"\xff\xd8\xff photo")
    assert result.steps == ("imagepdf", "pdfocr", "extract")


async def test_several_text_outputs_in_a_zip_are_joined() -> None:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("b.txt", "ikkinchi " * 30)
        archive.writestr("a.txt", "birinchi " * 30)
    fake = FakeILovePdf({"extract": buffer.getvalue()})
    result = await client_for(fake).read_text("x.pdf", PDF)
    assert result.text.index("birinchi") < result.text.index("ikkinchi")


async def test_a_worker_server_outside_ilovepdf_never_gets_the_file() -> None:
    fake = FakeILovePdf(server="evil.example.com")
    with pytest.raises(ILovePdfError) as caught:
        await client_for(fake).read_text("x.pdf", PDF)
    assert caught.value.code == "unavailable"
    assert fake.processed == []


@pytest.mark.parametrize(
    ("status", "body", "code"),
    [
        (401, {"name": "Unauthorized", "message": "Signature verification failed"}, "auth"),
        (401, {"error": {"type": "AuthError", "message": "Not enough credits"}}, "quota"),
        (429, {"message": "Too Many Requests"}, "rate_limited"),
        (500, {"message": "boom"}, "unavailable"),
        (400, {"error": {"message": "Damaged file"}}, "rejected"),
    ],
)
async def test_errors_become_safe_kinds(status: int, body: dict[str, Any], code: str) -> None:
    fake = FakeILovePdf(fail=lambda _request: httpx.Response(status, json=body))
    with pytest.raises(ILovePdfError) as caught:
        await client_for(fake).read_text("x.pdf", PDF)
    assert caught.value.code == code
    assert SECRET not in caught.value.message and PUBLIC not in caught.value.message


async def test_unsupported_types_are_refused_without_a_call() -> None:
    fake = FakeILovePdf()
    with pytest.raises(ILovePdfError):
        await client_for(fake).read_text("arxiv.zip", b"PK")
    assert fake.tools == []


def test_client_needs_both_keys() -> None:
    from pydantic import SecretStr

    class S:
        ilovepdf_public_key = SecretStr(PUBLIC)
        ilovepdf_secret_key: SecretStr | None = None

    assert client_from_settings(S()) is None
    S.ilovepdf_secret_key = SecretStr(" ")
    assert client_from_settings(S()) is None
    S.ilovepdf_secret_key = SecretStr(SECRET)
    assert client_from_settings(S()) is not None
