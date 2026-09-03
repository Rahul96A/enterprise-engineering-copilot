from __future__ import annotations

from uuid import UUID

from sqlalchemy.orm import Session

from engineering_copilot.auth.context import TenantContext
from engineering_copilot.config import get_settings
from engineering_copilot.documents.pipeline import process_revision
from engineering_copilot.documents.security_scan import validate_upload
from engineering_copilot.documents.storage import get_object_store, sha256_bytes, storage_key_for
from engineering_copilot.models import Document, DocumentPermission, DocumentRevision, ProcessingJob
from engineering_copilot.shared.errors import NotFound, PermissionDenied, ValidationError
from engineering_copilot.shared.ids import new_id
from engineering_copilot.shared.time import utcnow


def upload_document(
    session: Session,
    ctx: TenantContext,
    *,
    filename: str,
    data: bytes,
    title: str | None = None,
    product_id: UUID | None = None,
    project_id: UUID | None = None,
    workspace_id: UUID | None = None,
    process_inline: bool = True,
) -> tuple[Document, DocumentRevision]:
    ctx.require("documents.create")
    scan = validate_upload(data, filename)
    doc = Document(
        id=new_id(),
        organization_id=ctx.organization_id,
        workspace_id=workspace_id or ctx.workspace_id,
        title=title or filename,
        filename=filename,
        mime_type=scan.mime,
        status="UPLOADED",
        product_id=product_id,
        project_id=project_id,
        created_by_id=ctx.user_id,
        source="upload",
    )
    session.add(doc)
    session.flush()
    rev = _new_revision(session, ctx, doc, data, filename, scan.mime, version=1, revision_code="A")
    doc.current_revision_id = rev.id
    session.add(
        DocumentPermission(
            organization_id=ctx.organization_id,
            document_id=doc.id,
            principal_type="org",
            can_read=True,
            can_write=False,
            can_approve=False,
            can_download=True,
        )
    )
    job = ProcessingJob(
        organization_id=ctx.organization_id,
        document_id=doc.id,
        revision_id=rev.id,
        status="QUEUED",
        stages={},
    )
    session.add(job)
    session.flush()
    if process_inline or get_settings().app_env in {"test", "development"}:
        process_revision(session, rev.id)
    else:
        _enqueue(rev.id)
    return doc, rev


def add_revision(
    session: Session,
    ctx: TenantContext,
    document_id: UUID,
    *,
    filename: str,
    data: bytes,
    revision_code: str,
    process_inline: bool = True,
) -> DocumentRevision:
    ctx.require("documents.update")
    doc = session.get(Document, document_id)
    if doc is None or doc.organization_id != ctx.organization_id:
        raise NotFound("Document not found")
    scan = validate_upload(data, filename)
    current = (
        session.query(DocumentRevision)
        .filter(DocumentRevision.document_id == doc.id)
        .order_by(DocumentRevision.version_number.desc())
        .first()
    )
    version = (current.version_number + 1) if current else 1
    if current:
        current.status = "SUPERSEDED"
        doc.status = "SUPERSEDED"
    rev = _new_revision(
        session,
        ctx,
        doc,
        data,
        filename,
        scan.mime,
        version=version,
        revision_code=revision_code,
        supersedes=current.id if current else None,
    )
    session.add(
        ProcessingJob(
            organization_id=ctx.organization_id,
            document_id=doc.id,
            revision_id=rev.id,
            status="QUEUED",
        )
    )
    session.flush()
    if process_inline or get_settings().app_env in {"test", "development"}:
        process_revision(session, rev.id)
    else:
        _enqueue(rev.id)
    return rev


def _new_revision(
    session: Session,
    ctx: TenantContext,
    doc: Document,
    data: bytes,
    filename: str,
    mime: str,
    *,
    version: int,
    revision_code: str,
    supersedes: UUID | None = None,
) -> DocumentRevision:
    rev_id = new_id()
    key = storage_key_for(
        organization_id=ctx.organization_id, document_id=doc.id, revision_id=rev_id, filename=filename
    )
    store = get_object_store()
    s = get_settings()
    store.put(key, data, mime)
    rev = DocumentRevision(
        id=rev_id,
        organization_id=ctx.organization_id,
        document_id=doc.id,
        version_number=version,
        revision_code=revision_code,
        status="QUEUED",
        checksum_sha256=sha256_bytes(data),
        byte_size=len(data),
        storage_key=key,
        storage_bucket=s.object_storage_bucket,
        created_by_id=ctx.user_id,
        supersedes_revision_id=supersedes,
    )
    session.add(rev)
    session.flush()
    return rev


def get_document(session: Session, ctx: TenantContext, document_id: UUID) -> Document:
    ctx.require("documents.read")
    doc = session.get(Document, document_id)
    if doc is None or doc.organization_id != ctx.organization_id:
        raise NotFound("Document not found")
    return doc


def download(session: Session, ctx: TenantContext, document_id: UUID, revision_id: UUID | None = None) -> tuple[bytes, str, str]:
    ctx.require("documents.download")
    doc = get_document(session, ctx, document_id)
    rev_id = revision_id or doc.current_revision_id
    if not rev_id:
        raise NotFound("No revision")
    rev = session.get(DocumentRevision, rev_id)
    if rev is None or rev.organization_id != ctx.organization_id:
        raise NotFound("Revision not found")
    data = get_object_store().get(rev.storage_key)
    return data, doc.filename, doc.mime_type


def _enqueue(revision_id: UUID) -> None:
    try:
        from apps.worker.tasks import ingest_document

        ingest_document.delay(str(revision_id))
    except Exception:
        # Worker optional in unit tests
        pass
