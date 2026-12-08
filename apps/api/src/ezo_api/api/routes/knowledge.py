"""Knowledge base endpoints: upload files, add web pages, inspect, reindex, delete, search."""

from __future__ import annotations

import hashlib
import logging
import uuid
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ezo_api.account.http import require_quota
from ezo_api.api.deps import CurrentUser, ServicesDep, SessionDep, rate_limit
from ezo_api.db.models import (
    DocumentRevision,
    KnowledgeChunk,
    KnowledgeDocument,
    KnowledgeSource,
    LearnedSource,
    OcrPage,
    Project,
)
from ezo_api.documents.ilovepdf import (
    READABLE_EXTENSIONS,
    ILovePdfClient,
    ILovePdfError,
    client_from_settings,
    kind_of,
)
from ezo_api.documents.isolation import native_fixtures_allowed
from ezo_api.knowledge.fetch import FetchError
from ezo_api.knowledge.uploads import ALLOWED_EXTENSIONS, UploadRejectedError
from ezo_api.schemas.knowledge import (
    ChunkPreviewOut,
    KnowledgeDocumentDetailOut,
    KnowledgeDocumentOut,
    KnowledgeSourceOut,
    KnowledgeStatusOut,
    RevisionOut,
    SearchIn,
    SearchOut,
    UploadOut,
    UrlIn,
)
from ezo_api.security.audit import audit
from ezo_api.storage.base import StorageError

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/api/knowledge", tags=["knowledge"], dependencies=[Depends(rate_limit("default"))]
)

_PUBLIC_META = (
    "layout_pdf_size",  # the PDF kept from an Office file/image (its key stays internal)
    "category",
    "pages",
    "sheets",
    "rows",
    "truncated",
    "chars",
    "embedding_model",
    "author",
    "date",
    "sitename",
    "final_url",
    "ocr",
    "refresh_observation",
    "converted_by",
    "source_filename",
)
# Counted per user and day for owner-managed accounts (the owner is unlimited).
DOCUMENT_QUOTA = [Depends(require_quota("document_jobs_per_day"))]
# Read only by the isolated document worker (never parsed in the API process).
_WORKER_EXTENSIONS = (".pdf", ".docx", ".epub", ".xlsx", ".png", ".jpg", ".jpeg")


def _rejected(exc: UploadRejectedError | FetchError) -> HTTPException:
    return HTTPException(422, detail={"code": exc.code, "message": exc.message})


async def _check_project(
    session: AsyncSession, user_id: uuid.UUID, project_id: uuid.UUID | None
) -> None:
    if project_id is not None:
        project = await session.get(Project, project_id)
        if project is None or project.user_id != user_id:
            raise HTTPException(404, detail="Project not found.")


async def _invalidate_source_analysis(session: AsyncSession, document: KnowledgeDocument) -> None:
    # Source -> document, the same lock order as governed refresh publication.
    source = await session.scalar(
        select(LearnedSource)
        .where(
            LearnedSource.knowledge_source_id == document.source_id,
            LearnedSource.user_id == document.user_id,
        )
        .with_for_update()
    )
    if source is not None and "capability_analysis" in (source.profile or {}):
        source.profile = {k: v for k, v in source.profile.items() if k != "capability_analysis"}


async def _document_out(session: AsyncSession, document: KnowledgeDocument) -> KnowledgeDocumentOut:
    source = await session.get(KnowledgeSource, document.source_id)
    revision_number = None
    if document.current_revision_id:
        revision_number = await session.scalar(
            select(DocumentRevision.revision_number).where(
                DocumentRevision.id == document.current_revision_id
            )
        )
    meta = document.meta or {}
    return KnowledgeDocumentOut(
        id=document.id,
        title=document.title,
        filename=document.filename,
        source_id=document.source_id,
        source_type=source.source_type if source else "upload",
        source_name=source.name if source else "",
        project_id=document.project_id,
        mime_type=document.mime_type,
        source_url=document.source_url,
        size_bytes=document.size_bytes,
        language=document.language,
        status=document.status,
        error=document.error,
        chunk_count=document.chunk_count,
        current_revision=revision_number,
        created_at=document.created_at,
        updated_at=document.updated_at,
        indexed_at=document.indexed_at,
        metadata={k: meta[k] for k in _PUBLIC_META if k in meta},
    )


async def _owned(
    session: AsyncSession, user_id: uuid.UUID, document_id: uuid.UUID
) -> KnowledgeDocument:
    document = await session.get(KnowledgeDocument, document_id)
    if document is None or document.user_id != user_id:
        raise HTTPException(404, detail="Document not found.")
    return document


@router.get("/status")
async def knowledge_status(
    session: SessionDep, user: CurrentUser, services: ServicesDep
) -> KnowledgeStatusOut:
    store = await services.vectors.get(session)
    rows = (
        await session.execute(
            select(KnowledgeDocument.status, func.count())
            .where(KnowledgeDocument.user_id == user.id)
            .group_by(KnowledgeDocument.status)
        )
    ).all()
    chunks = await session.scalar(
        select(func.count()).select_from(KnowledgeChunk).where(KnowledgeChunk.user_id == user.id)
    )
    by_status = {status: int(count) for status, count in rows}
    return KnowledgeStatusOut(
        vector_store=store.name,
        embedding_model=services.embeddings.model_key,
        semantic_search=services.embeddings.available,
        web_search=services.web_search.name if services.web_search else None,
        max_upload_mb=services.settings.max_upload_mb,
        allowed_extensions=sorted(
            set(
                ALLOWED_EXTENSIONS
                if native_fixtures_allowed()
                else [".txt", ".md", ".markdown", ".csv"]
                + (list(_WORKER_EXTENSIONS) if services.settings.document_worker else [])
                + (sorted(READABLE_EXTENSIONS) if _remote_reader(services) is not None else [])
            )
        ),
        documents=sum(by_status.values()),
        chunks=int(chunks or 0),
        by_status=by_status,
    )


@router.get("/documents")
async def list_documents(
    session: SessionDep,
    user: CurrentUser,
    project_id: uuid.UUID | None = None,
    library_id: uuid.UUID | None = None,
    limit: int = Query(default=200, ge=1, le=1000),
    include_learned: bool = False,
) -> list[KnowledgeDocumentOut]:
    """The user's files and pages. Pages of learned sources (Knowledge OS) are listed under
    their source (/api/learning/sources/{id}) unless `include_learned` is set."""
    statement = select(KnowledgeDocument).where(KnowledgeDocument.user_id == user.id)
    if library_id is not None:
        from ezo_api.learning.service import resolve_library_documents

        _lib, doc_ids = await resolve_library_documents(
            session, user_id=user.id, library_id=library_id
        )
        if not doc_ids:
            return []
        statement = statement.where(KnowledgeDocument.id.in_(doc_ids))
    elif not include_learned:
        learned = select(KnowledgeSource.id).where(
            KnowledgeSource.user_id == user.id, KnowledgeSource.source_type == "learned"
        )
        statement = statement.where(KnowledgeDocument.source_id.not_in(learned))
    if project_id is not None:
        statement = statement.where(KnowledgeDocument.project_id == project_id)
    statement = statement.order_by(KnowledgeDocument.updated_at.desc()).limit(limit)
    documents = (await session.scalars(statement)).all()
    return [await _document_out(session, d) for d in documents]


@router.post("/documents", status_code=201, dependencies=DOCUMENT_QUOTA)
async def upload_document(
    session: SessionDep,
    user: CurrentUser,
    services: ServicesDep,
    response: Response,
    file: UploadFile = File(...),  # noqa: B008 (FastAPI dependency declaration)
    project_id: uuid.UUID | None = Form(default=None),  # noqa: B008
) -> UploadOut:
    await _check_project(session, user.id, project_id)
    filename = file.filename or "file"
    remote = _remote_reader(services)
    if remote is not None and filename.lower().endswith(tuple(READABLE_EXTENSIONS)):
        return await _upload_via_ilovepdf(
            session, user, services, response, remote, file, filename, project_id
        )
    native = filename.lower().endswith(_WORKER_EXTENSIONS) and not native_fixtures_allowed()
    if native:
        return await _upload_to_document_worker(
            session, user, services, response, file, filename, project_id
        )
    limit = services.settings.max_upload_bytes
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(
            413,
            detail={
                "code": "too_large",
                "message": f"The file is larger than {services.settings.max_upload_mb} MB.",
            },
        )
    try:
        result = await services.knowledge.add_upload(
            session, user.id, file.filename or "file", data, project_id
        )
    except UploadRejectedError as exc:
        raise _rejected(exc) from exc
    if result.duplicate:
        response.status_code = 200
    else:
        audit(
            session,
            user.id,
            "knowledge.upload",
            "document",
            result.document.id,
            {"filename": result.document.filename, "revision": result.new_revision},
        )
    await session.commit()
    if not result.duplicate:
        await services.ingestion.submit(result.document.id)
        await session.refresh(result.document)
    return UploadOut(
        document=await _document_out(session, result.document),
        duplicate=result.duplicate,
        new_revision=result.new_revision,
    )


def _remote_reader(services: Any) -> ILovePdfClient | None:
    """iLovePDF reads documents only where Optimus cannot read them itself (no isolated
    worker, no trusted fixtures): on Vercel. A local worker keeps files on the server."""
    if native_fixtures_allowed() or services.settings.document_worker:
        return None
    return client_from_settings(services.settings)


_ILOVEPDF_STATUS = {"auth": 502, "quota": 402, "rate_limited": 429, "timeout": 504}
MAX_TEXT_BYTES = 2_000_000
"""The safe text pipeline's limit (knowledge/ingestion/service.py)."""


async def _upload_via_ilovepdf(
    session: AsyncSession,
    user: Any,
    services: Any,
    response: Response,
    client: ILovePdfClient,
    file: UploadFile,
    filename: str,
    project_id: uuid.UUID | None,
) -> UploadOut:
    """PDF/Office/image upload on a host without the document worker: iLovePDF extracts
    the text on its servers and Optimus indexes that text as a normal text document.

    The original file is not stored. The same file uploaded again is found by its hash
    and not sent to iLovePDF a second time (each conversion uses the account's credits).
    """
    from ezo_api.knowledge.uploads import sanitize_filename

    limit = services.settings.max_upload_bytes
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(
            413,
            detail={
                "code": "too_large",
                "message": f"The file is larger than {services.settings.max_upload_mb} MB.",
            },
        )
    if not data:
        raise HTTPException(422, detail={"code": "empty", "message": "The file is empty."})
    safe_name = sanitize_filename(filename)
    if safe_name.lower().endswith(".pdf") and data.lstrip()[:5] != b"%PDF-":
        raise HTTPException(
            422, detail={"code": "wrong_type", "message": "The file is not a real PDF."}
        )
    source_hash = hashlib.sha256(data).hexdigest()
    text_name = sanitize_filename(f"{safe_name}.txt")
    previous = await session.scalar(
        select(KnowledgeDocument).where(
            KnowledgeDocument.user_id == user.id,
            KnowledgeDocument.filename == text_name,
            KnowledgeDocument.project_id.is_not_distinct_from(project_id),
        )
    )
    wants_layout = kind_of("." + safe_name.rpartition(".")[2]) in ("office", "image")
    old_meta = (previous.meta or {}) if previous is not None else {}
    if (
        previous is not None
        and old_meta.get("source_hash") == source_hash
        and (old_meta.get("layout_pdf_key") or not wants_layout)
    ):
        response.status_code = 200
        return UploadOut(
            document=await _document_out(session, previous), duplicate=True, new_revision=False
        )
    try:
        result = await client.read_text(safe_name, data)
    except ILovePdfError as exc:
        raise HTTPException(
            _ILOVEPDF_STATUS.get(exc.code, 422),
            detail={"code": f"ilovepdf_{exc.code}", "message": exc.message},
        ) from exc
    text = result.text.strip()
    if not text:
        raise HTTPException(
            422,
            detail={"code": "no_text", "message": "No readable text was found in the file."},
        )
    encoded = text.encode("utf-8")
    truncated = len(encoded) > MAX_TEXT_BYTES
    if truncated:
        encoded = encoded[:MAX_TEXT_BYTES].decode("utf-8", errors="ignore").encode("utf-8")
    try:
        added = await services.knowledge.add_upload(
            session, user.id, text_name, encoded, project_id
        )
    except UploadRejectedError as exc:
        raise _rejected(exc) from exc
    document = added.document
    layout: dict[str, Any] = {}
    if result.pdf:
        # The PDF iLovePDF made from the Office file/image: "PDF qilib ber" returns it as
        # it is (the original's layout), instead of a PDF re-typeset from the text.
        key = f"ilovepdf/{user.id}/{uuid.uuid4().hex}.pdf"
        try:
            await services.storage.put(key, result.pdf)
            layout = {"layout_pdf_key": key, "layout_pdf_size": len(result.pdf)}
        except StorageError:  # the text is what matters; "PDF qilib ber" re-typesets it
            logger.warning("Could not keep the iLovePDF PDF")
        stale = old_meta.get("layout_pdf_key")
        if stale and layout:
            try:
                await services.storage.delete(stale)
            except StorageError:  # a leftover file is harmless
                logger.warning("Could not delete the previous iLovePDF PDF")
    kept = {k: v for k, v in (document.meta or {}).items() if not k.startswith("layout_pdf")}
    document.meta = {
        **kept,
        **layout,
        "converted_by": "ilovepdf",
        "source_filename": safe_name,
        "source_hash": source_hash,
        "ilovepdf_steps": list(result.steps),
        **({"truncated": True} if truncated else {}),
    }
    audit(
        session,
        user.id,
        "knowledge.upload",
        "document",
        document.id,
        {"filename": safe_name, "via": "ilovepdf", "steps": list(result.steps)},
    )
    await session.commit()
    if added.duplicate:
        response.status_code = 200
    else:
        await services.ingestion.submit(document.id)
        await session.refresh(document)
    return UploadOut(
        document=await _document_out(session, document),
        duplicate=added.duplicate,
        new_revision=added.new_revision,
    )


async def _upload_to_document_worker(
    session: AsyncSession,
    user: Any,
    services: Any,
    response: Response,
    file: UploadFile,
    filename: str,
    project_id: uuid.UUID | None,
) -> UploadOut:
    """PDF/DOCX/EPUB/images go to the isolated document worker, never the API process.

    The worker (docker compose profile "documents") reads each file in its own locked-down
    container; the document becomes a normal knowledge document once it is indexed.
    """
    if not services.settings.document_worker:
        raise HTTPException(
            422,
            detail={
                "code": "isolation_unavailable",
                "message": "Reading PDF, DOCX, EPUB and images needs Optimus's isolated document "
                "worker. Add COMPOSE_PROFILES=documents to .env, then run: "
                "docker compose up -d --build",
            },
        )
    from ezo_api.documents.executor.protocol import MAX_INPUT_BYTES
    from ezo_api.knowledge.jobs.service import JobError
    from ezo_api.student.ingestion import StudentIngestion

    data = await file.read(MAX_INPUT_BYTES + 1)
    if len(data) > MAX_INPUT_BYTES:
        raise HTTPException(
            413, detail={"code": "too_large", "message": "Documents can be up to 5 MB."}
        )
    try:
        job = await StudentIngestion(services.db).submit_raw(
            user.id, project_id, filename, data, None
        )
    except JobError as exc:
        raise HTTPException(exc.status, detail={"code": exc.code, "message": exc.message}) from exc
    document = await session.get(KnowledgeDocument, job.document_id)
    if document is None:  # pragma: no cover - created in the same call
        raise HTTPException(500, detail={"code": "internal", "message": "Upload was lost."})
    duplicate = document.status != "queued" or job.state != "queued"
    if duplicate:
        response.status_code = 200
    else:
        # Chat file tools (merge, split, convert) read the stored file; the worker reads its
        # own immutable raw revision. Both hold the same bytes.
        from ezo_api.knowledge.uploads import extension_of, sanitize_filename

        key = (
            f"uploads/{user.id}/{project_id or 'inbox'}/"
            f"{document.content_hash[:2]}/{document.content_hash}"
            f"{extension_of(sanitize_filename(filename))}"
        )
        await services.storage.put(key, data)
        document.storage_key = key
        audit(
            session,
            user.id,
            "knowledge.upload",
            "document",
            document.id,
            {"filename": document.filename, "worker": "isolated"},
        )
        await session.commit()
    return UploadOut(
        document=await _document_out(session, document),
        duplicate=duplicate,
        new_revision=not duplicate,
    )


@router.post("/urls", status_code=201, dependencies=DOCUMENT_QUOTA)
async def add_url(
    body: UrlIn, session: SessionDep, user: CurrentUser, services: ServicesDep, response: Response
) -> UploadOut:
    await _check_project(session, user.id, body.project_id)
    try:
        result = await services.knowledge.add_url(
            session, user.id, body.url.strip(), body.project_id
        )
    except (UploadRejectedError, FetchError) as exc:
        raise _rejected(exc) from exc
    if result.duplicate:
        response.status_code = 200
    else:
        audit(
            session, user.id, "knowledge.add_url", "document", result.document.id, {"url": body.url}
        )
    await session.commit()
    if not result.duplicate:
        await services.ingestion.submit(result.document.id)
        await session.refresh(result.document)
    return UploadOut(
        document=await _document_out(session, result.document),
        duplicate=result.duplicate,
        new_revision=result.new_revision,
    )


@router.get("/documents/{document_id}")
async def get_document(
    document_id: uuid.UUID, session: SessionDep, user: CurrentUser
) -> KnowledgeDocumentDetailOut:
    document = await _owned(session, user.id, document_id)
    revisions = (
        await session.scalars(
            select(DocumentRevision)
            .where(DocumentRevision.document_id == document.id)
            .order_by(DocumentRevision.revision_number.desc())
        )
    ).all()
    chunks = (
        (
            await session.scalars(
                select(KnowledgeChunk)
                .where(KnowledgeChunk.revision_id == document.current_revision_id)
                .order_by(KnowledgeChunk.chunk_index)
                .limit(5)
            )
        ).all()
        if document.current_revision_id
        else []
    )
    base = await _document_out(session, document)
    return KnowledgeDocumentDetailOut(
        **base.model_dump(),
        revisions=[
            RevisionOut(
                id=r.id,
                revision_number=r.revision_number,
                content_hash=r.content_hash,
                chars=len(r.raw_text),
                created_at=r.created_at,
                current=r.id == document.current_revision_id,
            )
            for r in revisions
        ],
        chunks_preview=[
            ChunkPreviewOut(chunk_index=c.chunk_index, text=c.text[:400], metadata=c.meta or {})
            for c in chunks
        ],
    )


@router.post("/documents/{document_id}/reindex", dependencies=DOCUMENT_QUOTA)
async def reindex_document(
    document_id: uuid.UUID, session: SessionDep, user: CurrentUser, services: ServicesDep
) -> KnowledgeDocumentOut:
    document = await _owned(session, user.id, document_id)
    if (document.meta or {}).get("student") is True:
        raise HTTPException(
            409,
            detail={
                "code": "student_managed",
                "message": "Use Student job retry for this document.",
            },
        )
    if document.status in ("queued", "processing"):
        raise HTTPException(409, detail="The document is already being processed.")
    await _invalidate_source_analysis(session, document)
    document.status = "queued"
    document.error = None
    audit(session, user.id, "knowledge.reindex", "document", document.id)
    await session.commit()
    await services.ingestion.submit(document.id)
    await session.refresh(document)
    return await _document_out(session, document)


@router.get("/documents/{document_id}/ocr")
async def get_document_ocr(
    document_id: uuid.UUID, session: SessionDep, user: CurrentUser
) -> list[dict[str, Any]]:
    """What OCR read on each page, with line boxes, language packs, the engine's own
    confidence (0-100, not a calibrated accuracy), preprocessing and warnings."""
    document = await _owned(session, user.id, document_id)
    rows = (
        await session.scalars(
            select(OcrPage)
            .where(OcrPage.document_id == document.id, OcrPage.user_id == user.id)
            .order_by(OcrPage.page_number)
        )
    ).all()
    return [
        {
            "page": r.page_number,
            "text": r.text,
            "lines": r.lines,
            "width": r.width,
            "height": r.height,
            "dpi": r.dpi,
            "languages": r.languages,
            "script": r.script,
            "detected_language": r.detected_language,
            "method": r.method,
            "engine_version": r.engine_version,
            "confidence": r.confidence,
            "rotation": r.rotation,
            "deskew_angle": r.deskew_angle,
            "current": r.source_content_hash == document.content_hash,
            "warnings": r.warnings,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


@router.delete("/documents/{document_id}", status_code=204)
async def delete_document(
    document_id: uuid.UUID, session: SessionDep, user: CurrentUser, services: ServicesDep
) -> Response:
    document = await _owned(session, user.id, document_id)
    await _invalidate_source_analysis(session, document)
    audit(session, user.id, "knowledge.delete", "document", document.id, {"title": document.title})
    await services.knowledge.delete_document(session, document)
    await session.commit()
    return Response(status_code=204)


@router.get("/sources")
async def list_sources(session: SessionDep, user: CurrentUser) -> list[KnowledgeSourceOut]:
    rows = (
        await session.execute(
            select(KnowledgeSource, func.count(KnowledgeDocument.id))
            .outerjoin(KnowledgeDocument, KnowledgeDocument.source_id == KnowledgeSource.id)
            .where(KnowledgeSource.user_id == user.id)
            .group_by(KnowledgeSource.id)
            .order_by(KnowledgeSource.created_at)
        )
    ).all()
    return [
        KnowledgeSourceOut(
            id=source.id,
            name=source.name,
            source_type=source.source_type,
            project_id=source.project_id,
            source_url=source.source_url,
            documents=int(count),
            last_sync_at=source.last_sync_at,
            created_at=source.created_at,
        )
        for source, count in rows
    ]


@router.post("/search")
async def search(
    body: SearchIn, session: SessionDep, user: CurrentUser, services: ServicesDep
) -> SearchOut:
    await _check_project(session, user.id, body.project_id)
    document_ids: frozenset[uuid.UUID] | None = None
    if body.library_id is not None:
        from ezo_api.learning.service import resolve_library_documents

        _lib, doc_ids = await resolve_library_documents(
            session, user_id=user.id, library_id=body.library_id
        )
        document_ids = doc_ids

    result = await services.retriever.retrieve(
        session,
        user.id,
        body.query,
        body.project_id,
        document_ids=document_ids,
        limit=body.limit,
    )
    for index, source in enumerate(result.sources, start=1):
        source.n = index
    results: list[dict[str, Any]] = [source.to_metadata() for source in result.sources]
    return SearchOut(mode=result.mode, results=results, diagnostics=result.diagnostics)
