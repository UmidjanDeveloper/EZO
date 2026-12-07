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


# --- files attached in chat (Vercel: no isolated worker) ----------------------------------

SHEET_TEXT = "Buxoro viloyati\nTuman\nAholi\nG'ijduvon\n120500\nVobkent\n98300\n"
SHEET_TABLE = (
    "# Buxoro viloyati\n\n| Tuman | Aholi |\n|---|---|\n| G'ijduvon | 120500 |\n| Vobkent | 98300 |"
)


async def _sheet(vercel: AsyncClient, fake: FakeILovePdf) -> dict:
    fake.outputs["extract"] = SHEET_TEXT.encode()
    response = await vercel.post(
        "/api/knowledge/documents",
        files={"file": ("Buxoro viloyati.xlsx", b"PK\x03\x04sheet", "x")},
    )
    assert response.status_code == 201, response.text
    return response.json()["document"]


async def _word_tables(vercel: AsyncClient, artifact: dict) -> list[list[str]]:
    from io import BytesIO

    from docx import Document

    data = (await vercel.get(f"/api/artifacts/{artifact['id']}/versions/1/download")).content
    return [[c.text for c in row.cells] for t in Document(BytesIO(data)).tables for row in t.rows]


async def test_an_attached_excel_becomes_word_with_its_table_rebuilt(
    vercel: AsyncClient, fake: FakeILovePdf, fake_anthropic
) -> None:
    from tests.integration.helpers import stream_chat
    from tests.integration.test_document_agent import created

    document = await _sheet(vercel, fake)
    fake_anthropic.replies = [SHEET_TABLE]
    events = await stream_chat(
        vercel, message="shuni menga wordga aylantirib ber", attachments=[document["id"]]
    )
    [artifact] = created(events)
    assert await _word_tables(vercel, artifact) == [
        ["Tuman", "Aholi"],
        ["G'ijduvon", "120500"],
        ["Vobkent", "98300"],
    ]
    # The chip under the user's message shows the name they uploaded, not "….xlsx.txt".
    conversation = events[-1][1]["message"]["conversation_id"]
    messages = (await vercel.get(f"/api/conversations/{conversation}/messages")).json()
    user = next(m for m in messages if m["role"] == "user")
    assert user["metadata"]["attachment_names"] == ["Buxoro viloyati.xlsx"]


async def test_a_rebuild_that_changes_a_number_is_not_used(
    vercel: AsyncClient, fake: FakeILovePdf, fake_anthropic
) -> None:
    from tests.integration.helpers import stream_chat
    from tests.integration.test_document_agent import created

    document = await _sheet(vercel, fake)
    fake_anthropic.replies = [SHEET_TABLE.replace("98300", "98 300") + "\n| Jami | 218800 |"]
    events = await stream_chat(
        vercel, message="Excel faylni Word qilib ber", attachments=[document["id"]]
    )
    [artifact] = created(events)
    assert await _word_tables(vercel, artifact) == []  # the extracted text as it is
    data = (await vercel.get(f"/api/artifacts/{artifact['id']}/versions/1/download")).content
    assert b"word/document.xml" in data


async def test_i_already_sent_it_reruns_the_request_on_that_file(
    vercel: AsyncClient, fake: FakeILovePdf, fake_anthropic
) -> None:
    """The screenshot: a file + "convert it", then "yubordimku, tepada turibdi"."""
    from tests.integration.helpers import stream_chat
    from tests.integration.test_document_agent import created

    document = await _sheet(vercel, fake)
    fake_anthropic.replies = [SHEET_TABLE]
    first = await stream_chat(
        vercel, message="shuni menga wordga aylantirib ber", attachments=[document["id"]]
    )
    conversation = first[-1][1]["message"]["conversation_id"]
    fake_anthropic.replies = [SHEET_TABLE]
    again = await stream_chat(
        vercel, message="yubordimku mana tepada turibdi", conversation_id=conversation
    )
    [artifact] = created(again)
    assert artifact["type"] == "document"
    messages = (await vercel.get(f"/api/conversations/{conversation}/messages")).json()
    follow_up = [m for m in messages if m["role"] == "user"][-1]
    assert follow_up["content"] == "yubordimku mana tepada turibdi"
    assert follow_up["metadata"]["reused_attachments"] == [document["id"]]
    assert "attachment_names" not in follow_up["metadata"]  # not shown as its own file


async def test_a_new_question_about_the_file_reads_it_without_reattaching(
    vercel: AsyncClient, fake: FakeILovePdf, fake_anthropic
) -> None:
    from tests.integration.helpers import stream_chat

    document = await _sheet(vercel, fake)
    fake_anthropic.replies = [SHEET_TABLE]
    first = await stream_chat(
        vercel, message="shuni menga wordga aylantirib ber", attachments=[document["id"]]
    )
    conversation = first[-1][1]["message"]["conversation_id"]
    fake_anthropic.requests.clear()
    await stream_chat(
        vercel, message="Shu fayldagi Vobkent aholisi qancha?", conversation_id=conversation
    )
    prompt = "\n".join(
        m.content for r in fake_anthropic.requests for m in r.messages if isinstance(m.content, str)
    ) + "".join(r.system or "" for r in fake_anthropic.requests)
    assert "98300" in prompt  # the file's text reached the model
