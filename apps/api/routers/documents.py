from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from fastapi.responses import Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session

from apps.api.deps import get_current_user, get_db, get_sync_db, require_permission
from apps.api.schemas import DocumentOut, RevisionOut
from engineering_copilot.auth.context import TenantContext
from engineering_copilot.documents.service import add_revision, download, get_document, upload_document
from engineering_copilot.models import Document, DocumentChunk, DocumentPage, DocumentRevision, ProcessingJob
from engineering_copilot.shared.errors import NotFound

router = APIRouter(prefix="/documents", tags=["documents"])


@router.get("")
async def list_documents(
    ctx: Annotated[TenantContext, Depends(require_permission("documents.read"))],
    session: Annotated[AsyncSession, Depends(get_db)],
    page: int = 1,
    page_size: int = 25,
    status: str | None = None,
    q: str | None = None,
):
    stmt = select(Document).where(Document.organization_id == ctx.organization_id)
    if status:
        stmt = stmt.where(Document.status == status)
    if q:
        stmt = stmt.where(Document.title.ilike(f"%{q}%"))
    total = int((await session.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one())
    rows = (
        await session.execute(stmt.order_by(Document.created_at.desc()).offset((page - 1) * page_size).limit(page_size))
    ).scalars().all()
    return {
        "items": [DocumentOut.model_validate(r).model_dump() for r in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.post("", status_code=201)
def upload(
    ctx: Annotated[TenantContext, Depends(require_permission("documents.create"))],
    session: Annotated[Session, Depends(get_sync_db)],
    file: UploadFile = File(...),
    title: str | None = Form(None),
    product_id: UUID | None = Form(None),
    project_id: UUID | None = Form(None),
):
    data = file.file.read()
    doc, rev = upload_document(
        session,
        ctx,
        filename=file.filename or "upload.bin",
        data=data,
        title=title,
        product_id=product_id,
        project_id=project_id,
        process_inline=True,
    )
    return {
        "document": DocumentOut.model_validate(doc).model_dump(),
        "revision": RevisionOut.model_validate(rev).model_dump(),
    }


@router.get("/{document_id}")
def document_detail(
    document_id: UUID,
    ctx: Annotated[TenantContext, Depends(require_permission("documents.read"))],
    session: Annotated[Session, Depends(get_sync_db)],
):
    doc = get_document(session, ctx, document_id)
    revs = (
        session.query(DocumentRevision)
        .filter(DocumentRevision.document_id == doc.id)
        .order_by(DocumentRevision.version_number.desc())
        .all()
    )
    pages = []
    chunks = []
    if doc.current_revision_id:
        pages = (
            session.query(DocumentPage)
            .filter(DocumentPage.revision_id == doc.current_revision_id)
            .order_by(DocumentPage.page_number)
            .all()
        )
        chunks = (
            session.query(DocumentChunk)
            .filter(DocumentChunk.revision_id == doc.current_revision_id)
            .order_by(DocumentChunk.chunk_index)
            .all()
        )
    jobs = session.query(ProcessingJob).filter(ProcessingJob.document_id == doc.id).all()
    from engineering_copilot.knowledge.graph import PostgresGraphStore

    store = PostgresGraphStore(session)
    related = []
    node = store.search(ctx.organization_id, doc.title, entity_types=["document"], limit=1)
    if node:
        nodes, edges = store.get_related(ctx.organization_id, node[0].id, depth=2)
        related = [{"type": n.entity_type, "code": n.code, "name": n.name} for n in nodes]
    return {
        "document": DocumentOut.model_validate(doc).model_dump(),
        "revisions": [RevisionOut.model_validate(r).model_dump() for r in revs],
        "pages": [{"page_number": p.page_number, "text": p.text} for p in pages],
        "chunks": [
            {
                "id": str(c.id),
                "index": c.chunk_index,
                "page": c.page_number,
                "section": c.section,
                "text": c.text,
            }
            for c in chunks
        ],
        "jobs": [{"id": str(j.id), "status": j.status, "stages": j.stages, "last_error": j.last_error} for j in jobs],
        "related_entities": related,
        "current_revision": next((RevisionOut.model_validate(r).model_dump() for r in revs if r.id == doc.current_revision_id), None),
    }


@router.post("/{document_id}/revisions", status_code=201)
def new_revision(
    document_id: UUID,
    ctx: Annotated[TenantContext, Depends(require_permission("documents.update"))],
    session: Annotated[Session, Depends(get_sync_db)],
    file: UploadFile = File(...),
    revision_code: str = Form(...),
):
    data = file.file.read()
    rev = add_revision(
        session, ctx, document_id, filename=file.filename or "upload.bin", data=data, revision_code=revision_code
    )
    return RevisionOut.model_validate(rev).model_dump()


@router.get("/{document_id}/download")
def download_file(
    document_id: UUID,
    ctx: Annotated[TenantContext, Depends(require_permission("documents.download"))],
    session: Annotated[Session, Depends(get_sync_db)],
    revision_id: UUID | None = None,
):
    data, filename, mime = download(session, ctx, document_id, revision_id)
    return Response(
        content=data,
        media_type=mime,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
