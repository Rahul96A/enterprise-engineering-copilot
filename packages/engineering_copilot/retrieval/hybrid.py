"""Hybrid retrieval: vector + keyword + metadata + graph + permissions + rerank.

Never returns unauthorized content. Never mixes document revisions silently.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from engineering_copilot.ai.factory import get_embedding_provider, get_reranker
from engineering_copilot.auth.context import TenantContext
from engineering_copilot.knowledge.graph import PostgresGraphStore
from engineering_copilot.models import Document, DocumentChunk, DocumentPermission, DocumentRevision
from engineering_copilot.observability.metrics import metrics


@dataclass
class RetrievalHit:
    document_id: UUID
    revision_id: UUID
    revision_code: str
    chunk_id: UUID
    text: str
    page: int | None
    section: str | None
    score: float
    retrieval_method: str
    entity_refs: list[Any] = field(default_factory=list)
    title: str = ""
    classification: str | None = None
    permissions: dict[str, bool] = field(default_factory=dict)

    def citation(self) -> dict[str, Any]:
        return {
            "document_id": str(self.document_id),
            "revision": self.revision_code,
            "revision_id": str(self.revision_id),
            "page": self.page,
            "section": self.section,
            "chunk_id": str(self.chunk_id),
            "score": round(self.score, 4),
            "retrieval_method": self.retrieval_method,
            "title": self.title,
        }


def hybrid_search(
    session: Session,
    ctx: TenantContext,
    query: str,
    *,
    filters: dict[str, Any] | None = None,
    limit: int = 12,
    include_graph: bool = True,
) -> list[RetrievalHit]:
    filters = filters or {}
    org = ctx.organization_id
    with metrics.retrieval_latency.labels("hybrid").time():
        allowed_doc_ids = _visible_document_ids(session, ctx)
        if allowed_doc_ids is not None and not allowed_doc_ids:
            return []

        keyword_hits = _keyword_search(session, org, query, allowed_doc_ids, filters, limit * 3)
        vector_hits = _vector_search(session, org, query, allowed_doc_ids, filters, limit * 3)
        fused = _rrf([keyword_hits, vector_hits], k=60)

        if include_graph:
            graph_hits = _graph_boost(session, org, query, fused)
            fused = _rrf([fused, graph_hits], k=60) if graph_hits else fused

        fused = [h for h in fused if h.revision_id]  # revision always present
        docs = [h.text for h in fused]
        if docs:
            ranking = get_reranker().rerank(query, docs, top_k=limit)
            reranked = []
            for idx, score in ranking:
                hit = fused[idx]
                hit.score = 0.6 * hit.score + 0.4 * score
                hit.retrieval_method = f"{hit.retrieval_method}+rerank"
                reranked.append(hit)
            fused = reranked
        return fused[:limit]


def _visible_document_ids(session: Session, ctx: TenantContext) -> set[UUID] | None:
    """None means all org documents (user has documents.read and no ACLs restricting)."""
    if not ctx.has("documents.read") and not ctx.has("search.read"):
        return set()
    stmt = select(Document.id).where(Document.organization_id == ctx.organization_id)
    all_ids = set(session.execute(stmt).scalars().all())
    acl_rows = session.execute(
        select(DocumentPermission).where(DocumentPermission.organization_id == ctx.organization_id)
    ).scalars().all()
    if not acl_rows:
        return all_ids
    restricted = {r.document_id for r in acl_rows}
    allowed = all_ids - restricted
    for row in acl_rows:
        if not row.can_read:
            continue
        if row.principal_type == "org":
            allowed.add(row.document_id)
        elif row.principal_type == "user" and row.principal_id == ctx.user_id:
            allowed.add(row.document_id)
        elif row.principal_type == "role" and row.principal_id is None:
            continue
    return allowed


def _base_chunk_query(org: UUID, allowed: set[UUID] | None, filters: dict[str, Any]):
    stmt = (
        select(DocumentChunk, Document, DocumentRevision)
        .join(Document, Document.id == DocumentChunk.document_id)
        .join(DocumentRevision, DocumentRevision.id == DocumentChunk.revision_id)
        .where(
            DocumentChunk.organization_id == org,
            Document.organization_id == org,
            DocumentRevision.status.in_(["PROCESSED", "APPROVED", "RELEASED"]),
        )
    )
    # Prefer current revision unless a specific revision is requested
    if filters.get("revision_id"):
        stmt = stmt.where(DocumentChunk.revision_id == filters["revision_id"])
    else:
        stmt = stmt.where(Document.current_revision_id == DocumentChunk.revision_id)
    if allowed is not None:
        stmt = stmt.where(DocumentChunk.document_id.in_(allowed))
    if filters.get("product_id"):
        stmt = stmt.where(Document.product_id == filters["product_id"])
    if filters.get("classification"):
        stmt = stmt.where(Document.classification == filters["classification"])
    if filters.get("project_id"):
        stmt = stmt.where(Document.project_id == filters["project_id"])
    return stmt


def _keyword_search(
    session: Session, org: UUID, query: str, allowed: set[UUID] | None, filters: dict[str, Any], limit: int
) -> list[RetrievalHit]:
    tokens = [t for t in query.lower().split() if len(t) > 1][:12]
    if not tokens:
        return []
    stmt = _base_chunk_query(org, allowed, filters)
    clauses = [DocumentChunk.search_vector.ilike(f"%{t}%") for t in tokens]
    clauses.append(DocumentChunk.text.ilike(f"%{query}%"))
    stmt = stmt.where(or_(*clauses)).limit(limit)
    rows = session.execute(stmt).all()
    hits = []
    qset = set(tokens)
    for chunk, doc, rev in rows:
        words = set((chunk.search_vector or chunk.text.lower()).split())
        overlap = len(qset.intersection(words)) / max(1, len(qset))
        hits.append(_hit(chunk, doc, rev, overlap, "keyword"))
    return hits


def _vector_search(
    session: Session, org: UUID, query: str, allowed: set[UUID] | None, filters: dict[str, Any], limit: int
) -> list[RetrievalHit]:
    try:
        qvec = get_embedding_provider().embed([query])[0]
    except Exception:
        return []
    stmt = _base_chunk_query(org, allowed, filters).limit(200)
    rows = session.execute(stmt).all()
    scored: list[RetrievalHit] = []
    for chunk, doc, rev in rows:
        if not chunk.embedding:
            continue
        scored.append(_hit(chunk, doc, rev, _cosine(qvec, chunk.embedding), "vector"))
    scored.sort(key=lambda h: h.score, reverse=True)
    return scored[:limit]


def _graph_boost(session: Session, org: UUID, query: str, existing: list[RetrievalHit]) -> list[RetrievalHit]:
    store = PostgresGraphStore(session)
    nodes = store.search(org, query, limit=15)
    if not nodes:
        return []
    # Boost chunks that mention entity codes
    codes = {n.code.lower() for n in nodes}
    boosted = []
    for hit in existing:
        if any(c in hit.text.lower() for c in codes):
            clone = RetrievalHit(**{**hit.__dict__})
            clone.score = min(1.0, hit.score + 0.15)
            clone.retrieval_method = f"{hit.retrieval_method}+graph"
            clone.entity_refs = [{"type": n.entity_type, "code": n.code, "id": str(n.source_id)} for n in nodes[:8]]
            boosted.append(clone)
    return boosted


def _rrf(lists: list[list[RetrievalHit]], k: int = 60) -> list[RetrievalHit]:
    scores: dict[UUID, float] = {}
    best: dict[UUID, RetrievalHit] = {}
    for result_list in lists:
        for rank, hit in enumerate(result_list, start=1):
            scores[hit.chunk_id] = scores.get(hit.chunk_id, 0.0) + 1.0 / (k + rank)
            prev = best.get(hit.chunk_id)
            if prev is None or hit.score > prev.score:
                best[hit.chunk_id] = hit
    ordered = sorted(best.values(), key=lambda h: scores.get(h.chunk_id, 0.0), reverse=True)
    for h in ordered:
        h.score = scores.get(h.chunk_id, h.score)
        methods = {lst_hit.retrieval_method.split("+")[0] for lst in lists for lst_hit in lst if lst_hit.chunk_id == h.chunk_id}
        if len(methods) > 1:
            h.retrieval_method = "hybrid"
    return ordered


def _cosine(a: list[float], b: list[float]) -> float:
    n = min(len(a), len(b))
    if n == 0:
        return 0.0
    dot = sum(a[i] * b[i] for i in range(n))
    na = math.sqrt(sum(a[i] * a[i] for i in range(n))) or 1.0
    nb = math.sqrt(sum(b[i] * b[i] for i in range(n))) or 1.0
    return max(0.0, dot / (na * nb))


def _hit(chunk: DocumentChunk, doc: Document, rev: DocumentRevision, score: float, method: str) -> RetrievalHit:
    return RetrievalHit(
        document_id=doc.id,
        revision_id=rev.id,
        revision_code=rev.revision_code,
        chunk_id=chunk.id,
        text=chunk.text,
        page=chunk.page_number,
        section=chunk.section,
        score=float(score),
        retrieval_method=method,
        entity_refs=chunk.entity_refs or [],
        title=doc.title,
        classification=doc.classification,
        permissions={"read": True},
    )
