from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from engineering_copilot.knowledge.graph import GraphNode, PostgresGraphStore
from engineering_copilot.models import KnowledgeEntity, KnowledgeRelationship
from engineering_copilot.shared.ids import new_id


def upsert_entity(
    session: Session,
    *,
    organization_id: UUID,
    entity_type: str,
    source_id: UUID,
    code: str,
    name: str,
    status: str = "active",
    summary: str | None = None,
    properties: dict[str, Any] | None = None,
    workspace_id: UUID | None = None,
) -> KnowledgeEntity:
    stmt = select(KnowledgeEntity).where(
        KnowledgeEntity.organization_id == organization_id,
        KnowledgeEntity.entity_type == entity_type,
        KnowledgeEntity.source_id == source_id,
    )
    row = session.execute(stmt).scalars().first()
    search = f"{code} {name} {summary or ''} {entity_type}".lower()
    if row is None:
        row = KnowledgeEntity(
            id=new_id(),
            organization_id=organization_id,
            workspace_id=workspace_id,
            entity_type=entity_type,
            source_id=source_id,
            code=code,
            name=name,
            status=status,
            summary=summary,
            properties=properties or {},
            search_text=search,
        )
        session.add(row)
    else:
        row.code = code
        row.name = name
        row.status = status
        row.summary = summary
        row.properties = properties or row.properties or {}
        row.search_text = search
    session.flush()
    return row


def upsert_relationship(
    session: Session,
    *,
    organization_id: UUID,
    from_entity_id: UUID,
    to_entity_id: UUID,
    relationship_type: str,
    properties: dict[str, Any] | None = None,
) -> KnowledgeRelationship:
    stmt = select(KnowledgeRelationship).where(
        KnowledgeRelationship.organization_id == organization_id,
        KnowledgeRelationship.from_entity_id == from_entity_id,
        KnowledgeRelationship.to_entity_id == to_entity_id,
        KnowledgeRelationship.relationship_type == relationship_type,
    )
    row = session.execute(stmt).scalars().first()
    if row is None:
        row = KnowledgeRelationship(
            id=new_id(),
            organization_id=organization_id,
            from_entity_id=from_entity_id,
            to_entity_id=to_entity_id,
            relationship_type=relationship_type,
            properties=properties or {},
        )
        session.add(row)
        session.flush()
    return row


def trace(
    session: Session,
    organization_id: UUID,
    *,
    code: str | None = None,
    entity_id: UUID | None = None,
    entity_type: str | None = None,
    relationship_types: list[str] | None = None,
    depth: int = 3,
) -> dict[str, Any]:
    store = PostgresGraphStore(session)
    node: GraphNode | None
    if entity_id:
        node = store.get_entity(organization_id, entity_id)
    elif code:
        node = store.find_by_code(organization_id, code, entity_type)
    else:
        return {"nodes": [], "edges": []}
    if node is None:
        return {"nodes": [], "edges": []}
    nodes, edges = store.get_related(
        organization_id, node.id, types=relationship_types, depth=depth
    )
    return {
        "origin": node.__dict__,
        "nodes": [n.__dict__ for n in nodes],
        "edges": [
            {
                "id": str(e.id),
                "type": e.relationship_type,
                "from": str(e.from_id),
                "to": str(e.to_id),
                "properties": e.properties,
            }
            for e in edges
        ],
    }


def find_related_of_type(
    session: Session, organization_id: UUID, origin_code: str, target_type: str, *, depth: int = 4
) -> list[GraphNode]:
    payload = trace(session, organization_id, code=origin_code, depth=depth)
    return [n for n in payload["nodes"] if n.get("entity_type") == target_type]


def timeline_events(session: Session, organization_id: UUID, origin_code: str, *, depth: int = 4) -> list[dict[str, Any]]:
    payload = trace(session, organization_id, code=origin_code, depth=depth)
    events: list[dict[str, Any]] = []
    for n in payload["nodes"]:
        props = n.get("properties") or {}
        events.append(
            {
                "entity_type": n.get("entity_type"),
                "code": n.get("code"),
                "name": n.get("name"),
                "status": n.get("status"),
                "date": props.get("date") or props.get("opened_at") or props.get("decided_at") or props.get("effective_date"),
                "summary": n.get("summary"),
            }
        )
    events.sort(key=lambda e: e.get("date") or "")
    return events
