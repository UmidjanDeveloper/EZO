"""On Vercel (no isolated worker), iLovePDF reads PDF/Office/image uploads.

Fixture tests against a fake iLovePDF, not live provider evidence.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Iterator

import httpx
import pytest
from httpx import ASGITransport, AsyncClient

from ezo_api.api.routes import knowledge as knowledge_routes
from ezo_api.api.routes import system as system_routes
from ezo_api.documents import isolation
from ezo_api.documents.ilovepdf import ILovePdfClient
from ezo_api.main import create_app
from tests.conftest import make_settings
from tests.unit.test_ilovepdf import LONG_TEXT, PDF, PUBLIC, SECRET, FakeILovePdf

KEYS = {"EZO_ILOVEPDF_PUBLIC_KEY": PUBLIC, "EZO_ILOVEPDF_SECRET_KEY": SECRET}


@pytest.fixture
def production_isolation() -> Iterator[None]:
    token = isolation._FIXTURES.set(False)
    try:
        yield
    finally:
        isolation._FIXTURES.reset(token)


@pytest.fixture
def fake(monkeypatch: pytest.MonkeyPatch) -> FakeILovePdf:
    fake = FakeILovePdf()

    def configured(settings: object) -> ILovePdfClient | None:
        if getattr(settings, "ilovepdf_public_key", None) is None:
            return None
        return ILovePdfClient(PUBLIC, SECRET, transport=httpx.MockTransport(fake))

    monkeypatch.setattr(knowledge_routes, "client_from_settings", configured)
    monkeypatch.setattr(system_routes, "client_from_settings", configured)
    return fake


@pytest.fixture
async def vercel(
    database_url: str, providers: dict, production_isolation: None, fake: FakeILovePdf
) -> AsyncIterator[AsyncClient]:
    app = create_app(make_settings(database_url, **KEYS), providers=providers)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client
    await app.state.services.db.dispose()


async def test_a_pdf_is_read_by_ilovepdf_and_indexed_as_text(
    vercel: AsyncClient, fake: FakeILovePdf
) -> None:
    status = (await vercel.get("/api/knowledge/status")).json()
    assert {".pdf", ".docx", ".xlsx", ".pptx", ".jpg"} <= set(status["allowed_extensions"])

    response = await vercel.post(
        "/api/knowledge/documents", files={"file": ("hisobot.pdf", PDF, "application/pdf")}
    )
    assert response.status_code == 201, response.text
    document = response.json()["document"]
    assert document["filename"] == "hisobot.pdf.txt"
    assert fake.tools == ["extract"]

    detail = (await vercel.get(f"/api/knowledge/documents/{document['id']}")).json()
    assert detail["metadata"]["converted_by"] == "ilovepdf"
    assert detail["metadata"]["source_filename"] == "hisobot.pdf"
    assert "source_hash" not in detail["metadata"]

    # The same file again: no second conversion (it would use credits again).
    again = await vercel.post(
        "/api/knowledge/documents", files={"file": ("hisobot.pdf", PDF, "application/pdf")}
    )
    assert again.status_code == 200 and again.json()["duplicate"] is True
    assert fake.tools == ["extract"]


async def test_word_and_errors_are_reported_with_their_own_codes(
    vercel: AsyncClient, fake: FakeILovePdf
) -> None:
    word = await vercel.post(
        "/api/knowledge/documents", files={"file": ("buyruq.docx", b"PK\x03\x04doc", "x")}
    )
    assert word.status_code == 201, word.text
    assert fake.tools == ["officepdf", "extract"]

    fake.fail = lambda _r: httpx.Response(401, json={"message": "Signature verification failed"})
    refused = await vercel.post(
        "/api/knowledge/documents", files={"file": ("boshqa.pdf", PDF + b"2", "application/pdf")}
    )
    body = refused.json()
    error = body.get("error") or body.get("detail")
    assert refused.status_code == 502 and error["code"] == "ilovepdf_auth"
    assert SECRET not in refused.text and PUBLIC not in refused.text


async def test_a_fake_pdf_is_refused_before_anything_is_sent(
    vercel: AsyncClient, fake: FakeILovePdf
) -> None:
    response = await vercel.post(
        "/api/knowledge/documents", files={"file": ("x.pdf", b"not a pdf", "application/pdf")}
    )
    assert response.status_code == 422
    assert fake.tools == []


async def test_without_keys_pdfs_are_still_refused(
    client: AsyncClient, production_isolation: None, fake: FakeILovePdf
) -> None:
    response = await client.post(
        "/api/knowledge/documents", files={"file": ("x.pdf", PDF, "application/pdf")}
    )
    assert response.status_code == 422
    assert fake.tools == []
    diagnostics = (await client.get("/api/status/documents")).json()
    assert diagnostics["reader"] == "none"
    assert diagnostics["keys_set"] == {
        "EZO_ILOVEPDF_PUBLIC_KEY": False,
        "EZO_ILOVEPDF_SECRET_KEY": False,
    }


async def test_owner_diagnostics_never_show_keys_and_the_test_is_separate(
    vercel: AsyncClient, fake: FakeILovePdf
) -> None:
    status = await vercel.get("/api/status/documents")
    assert status.json()["reader"] == "ilovepdf"
    assert fake.tools == []  # the GET calls nothing
    assert SECRET not in status.text and PUBLIC not in status.text

    probe = (await vercel.post("/api/status/documents/test")).json()
    assert probe == {"configured": True, "status": "ok", "message": "", "remaining_files": 241}
    assert fake.tools == ["extract"] and fake.processed == []  # started, nothing processed
    assert LONG_TEXT not in str(probe)
