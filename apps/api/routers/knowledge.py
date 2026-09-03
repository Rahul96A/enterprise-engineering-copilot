from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from apps.api.deps import get_sync_db, require_permission
from apps.api.schemas import SearchRequest
from engineering_copilot.auth.context import TenantContext
from engineering_copilot.knowledge.graph import PostgresGraphStore
from engineering_copilot.knowledge.service import timeline_events, trace
from engineering_copilot.retrieval.hybrid import hybrid_search
from engineering_copilot.shared.errors import NotFound

router = APIRouter(tags=["knowledge"])


@router.post("/search")
def search(
    body: SearchRequest,
    ctx: Annotated[TenantContext, Depends(require_permission("search.read"))],
    session: Annotated[Session, Depends(get_sync_db)],
):
    hits = hybrid_search(
        session,
        ctx,
        body.query,
        filters={"product_id": body.product_id, "classification": body.classification},
        limit=body.limit,
    )
    store = PostgresGraphStore(session)
    entities = store.search(ctx.organization_id, body.query, limit=15)
    return {
        "query": body.query,
        "documents": [
            {
                **h.citation(),
                "text": h.text[:1500],
                "title": h.title,
                "classification": h.classification,
            }
            for h in hits
        ],
        "entities": [
            {
                "id": str(n.id),
                "type": n.entity_type,
                "code": n.code,
                "name": n.name,
                "status": n.status,
                "summary": n.summary,
            }
            for n in entities
        ],
    }


@router.get("/entities")
def entities(
    ctx: Annotated[TenantContext, Depends(require_permission("knowledge.read"))],
    session: Annotated[Session, Depends(get_sync_db)],
    q: str = "",
    entity_type: str | None = None,
    limit: int = 50,
):
    store = PostgresGraphStore(session)
    types = [entity_type] if entity_type else None
    nodes = store.search(ctx.organization_id, q or "", entity_types=types, limit=limit)
    if not q:
        from sqlalchemy import select
        from engineering_copilot.models import KnowledgeEntity

        stmt = select(KnowledgeEntity).where(KnowledgeEntity.organization_id == ctx.organization_id)
        if entity_type:
            stmt = stmt.where(KnowledgeEntity.entity_type == entity_type)
        rows = session.execute(stmt.limit(limit)).scalars().all()
        return [
            {
                "id": str(r.id),
                "type": r.entity_type,
                "code": r.code,
                "name": r.name,
                "status": r.status,
                "summary": r.summary,
                "source_id": str(r.source_id),
            }
            for r in rows
        ]
    return [
        {
            "id": str(n.id),
            "type": n.entity_type,
            "code": n.code,
            "name": n.name,
            "status": n.status,
            "summary": n.summary,
        }
        for n in nodes
    ]


@router.get("/entities/{entity_id}")
def entity_detail(
    entity_id: UUID,
    ctx: Annotated[TenantContext, Depends(require_permission("knowledge.read"))],
    session: Annotated[Session, Depends(get_sync_db)],
):
    store = PostgresGraphStore(session)
    node = store.get_entity(ctx.organization_id, entity_id)
    if node is None:
        raise NotFound("Entity not found")
    nodes, edges = store.get_related(ctx.organization_id, entity_id, depth=2)
    timeline = timeline_events(session, ctx.organization_id, node.code, depth=4)
    return {
        "entity": node.__dict__,
        "related": [n.__dict__ for n in nodes],
        "relationships": [
            {"id": str(e.id), "type": e.relationship_type, "from": str(e.from_id), "to": str(e.to_id)} for e in edges
        ],
        "timeline": timeline,
    }


@router.get("/graph/trace")
def graph_trace(
    ctx: Annotated[TenantContext, Depends(require_permission("knowledge.read"))],
    session: Annotated[Session, Depends(get_sync_db)],
    code: str,
    entity_type: str | None = None,
    depth: int = 3,
):
    return trace(session, ctx.organization_id, code=code, entity_type=entity_type, depth=depth)


@router.get("/timeline")
def timeline(
    ctx: Annotated[TenantContext, Depends(require_permission("knowledge.read"))],
    session: Annotated[Session, Depends(get_sync_db)],
    code: str,
):
    return {"code": code, "events": timeline_events(session, ctx.organization_id, code)}
