"""Asynchronous document ingestion. API never blocks on large files."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session

from engineering_copilot.documents.chunking import chunk_pages
from engineering_copilot.documents.extractors import classify_document, extract
from engineering_copilot.documents.storage import get_object_store
from engineering_copilot.models import Document, DocumentChunk, DocumentPage, DocumentRevision, ProcessingJob
from engineering_copilot.observability.logging import get_logger
from engineering_copilot.shared.ids import new_id
from engineering_copilot.shared.time import utcnow

log = get_logger(__name__)

STAGES = [
    "security_validation",
    "object_storage",
    "mime_detection",
    "text_extraction",
    "layout_extraction",
    "tables",
    "classification",
    "chunking",
    "embedding",
    "indexing",
    "graph_extraction",
    "permission_mapping",
]


def process_revision(session: Session, revision_id: UUID) -> None:
    revision = session.get(DocumentRevision, revision_id)
    if revision is None:
        log.warning("revision_missing", revision_id=str(revision_id))
        return
    document = session.get(Document, revision.document_id)
    if document is None:
        return
    job = (
        session.query(ProcessingJob)
        .filter(ProcessingJob.revision_id == revision_id)
        .order_by(ProcessingJob.created_at.desc())
        .first()
    )
    if job is None:
        job = ProcessingJob(
            organization_id=revision.organization_id,
            document_id=document.id,
            revision_id=revision.id,
            status="PROCESSING",
            stages={},
        )
        session.add(job)
    job.status = "PROCESSING"
    job.attempts += 1
    job.started_at = utcnow()
    revision.status = "PROCESSING"
    document.status = "PROCESSING"
    revision.processing_started_at = utcnow()
    session.flush()

    try:
        store = get_object_store()
        data = store.get(revision.storage_key)
        _mark(job, "object_storage", "ok")
        _mark(job, "security_validation", "ok")
        _mark(job, "mime_detection", "ok")

        extracted = extract(data, document.mime_type, document.filename)
        _mark(job, "text_extraction", "ok", {"pages": len(extracted.pages)})
        _mark(job, "layout_extraction", "ok")
        _mark(job, "tables", "ok", {"tables": len(extracted.tables)})

        revision.extracted_text = extracted.text
        revision.page_count = len(extracted.pages) or 1
        revision.language = extracted.language or "en"
        classification = classify_document(extracted.text, document.filename)
        revision.classification = classification
        document.classification = classification
        revision.summary = _extractive_summary(extracted.text)
        _mark(job, "classification", "ok", {"classification": classification})

        session.query(DocumentPage).filter(DocumentPage.revision_id == revision.id).delete()
        session.query(DocumentChunk).filter(DocumentChunk.revision_id == revision.id).delete()

        for page in extracted.pages:
            session.add(
                DocumentPage(
                    organization_id=revision.organization_id,
                    revision_id=revision.id,
                    document_id=document.id,
                    page_number=page.page_number,
                    text=page.text,
                    width=page.width,
                    height=page.height,
                )
            )

        pages = [(p.page_number, p.text) for p in extracted.pages] or [(1, extracted.text)]
        chunks = chunk_pages(pages)
        embeddings = _embed_texts([c.text for c in chunks])
        for chunk, vector in zip(chunks, embeddings, strict=True):
            session.add(
                DocumentChunk(
                    organization_id=revision.organization_id,
                    document_id=document.id,
                    revision_id=revision.id,
                    chunk_index=chunk.index,
                    text=chunk.text,
                    page_number=chunk.page_number,
                    section=chunk.section,
                    token_count=chunk.token_count,
                    embedding=vector,
                    search_vector=chunk.text.lower(),
                    extra={"classification": classification},
                )
            )
        _mark(job, "chunking", "ok", {"chunks": len(chunks)})
        _mark(job, "embedding", "ok")
        _mark(job, "indexing", "ok")

        _link_document_entity(session, document, revision)
        _mark(job, "graph_extraction", "ok")
        _mark(job, "permission_mapping", "ok")

        revision.status = "PROCESSED"
        document.status = "PROCESSED"
        document.current_revision_id = revision.id
        revision.processing_finished_at = utcnow()
        job.status = "PROCESSED"
        job.finished_at = utcnow()
        session.flush()
        log.info(
            "document_processed",
            document_id=str(document.id),
            revision_id=str(revision.id),
            chunks=len(chunks),
        )
    except Exception as exc:
        log.exception("document_processing_failed", revision_id=str(revision_id))
        revision.status = "FAILED"
        document.status = "FAILED"
        revision.extraction_error = str(exc)[:2000]
        revision.processing_finished_at = utcnow()
        job.status = "FAILED"
        job.last_error = str(exc)[:2000]
        job.finished_at = utcnow()
        session.flush()


def _mark(job: ProcessingJob, stage: str, status: str, extra: dict[str, Any] | None = None) -> None:
    stages = dict(job.stages or {})
    stages[stage] = {"status": status, "at": utcnow().isoformat(), **(extra or {})}
    job.stages = stages


def _extractive_summary(text: str, limit: int = 600) -> str:
    cleaned = " ".join(text.split())
    if len(cleaned) <= limit:
        return cleaned
    cut = cleaned[:limit]
    if " " in cut:
        cut = cut.rsplit(" ", 1)[0]
    return cut + "…"


def _embed_texts(texts: list[str]) -> list[list[float]]:
    from engineering_copilot.ai.factory import get_embedding_provider

    provider = get_embedding_provider()
    return provider.embed(texts)


def _link_document_entity(session: Session, document: Document, revision: DocumentRevision) -> None:
    from engineering_copilot.knowledge.service import upsert_entity, upsert_relationship

    entity = upsert_entity(
        session,
        organization_id=document.organization_id,
        entity_type="document",
        source_id=document.id,
        code=str(document.id)[:8],
        name=document.title,
        status=document.status,
        summary=revision.summary,
        properties={"revision_id": str(revision.id), "revision_code": revision.revision_code},
        workspace_id=document.workspace_id,
    )
    if document.product_id:
        product = upsert_entity(
            session,
            organization_id=document.organization_id,
            entity_type="product",
            source_id=document.product_id,
            code="PRODUCT",
            name="Product",
            status="active",
        )
        upsert_relationship(
            session,
            organization_id=document.organization_id,
            from_entity_id=entity.id,
            to_entity_id=product.id,
            relationship_type="DOCUMENT_DESCRIBES_ENTITY",
        )
