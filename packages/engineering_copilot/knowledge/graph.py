"""Knowledge graph abstraction. Postgres implementation now; Neo4j can implement GraphStore later."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from engineering_copilot.models import KnowledgeEntity, KnowledgeRelationship


@dataclass
class GraphNode:
    id: UUID
    entity_type: str
    source_id: UUID
    code: str
    name: str
    status: str
    summary: str | None
    properties: dict[str, Any] = field(default_factory=dict)


@dataclass
class GraphEdge:
    id: UUID
    relationship_type: str
    from_id: UUID
    to_id: UUID
    properties: dict[str, Any] = field(default_factory=dict)


class GraphStore(ABC):
    @abstractmethod
    def get_entity(self, organization_id: UUID, entity_id: UUID) -> GraphNode | None: ...

    @abstractmethod
    def get_related(
        self,
        organization_id: UUID,
        entity_id: UUID,
        *,
        types: list[str] | None = None,
        direction: str = "both",
        depth: int = 1,
        limit: int = 200,
    ) -> tuple[list[GraphNode], list[GraphEdge]]: ...

    @abstractmethod
    def find_by_code(self, organization_id: UUID, code: str, entity_type: str | None = None) -> GraphNode | None: ...

    @abstractmethod
    def search(
        self, organization_id: UUID, query: str, *, entity_types: list[str] | None = None, limit: int = 25
    ) -> list[GraphNode]: ...


class PostgresGraphStore(GraphStore):
    def __init__(self, session: Session) -> None:
        self.session = session

    def get_entity(self, organization_id: UUID, entity_id: UUID) -> GraphNode | None:
        row = self.session.get(KnowledgeEntity, entity_id)
        if row is None or row.organization_id != organization_id:
            return None
        return _node(row)

    def find_by_code(self, organization_id: UUID, code: str, entity_type: str | None = None) -> GraphNode | None:
        stmt = select(KnowledgeEntity).where(
            KnowledgeEntity.organization_id == organization_id,
            KnowledgeEntity.code == code,
        )
        if entity_type:
            stmt = stmt.where(KnowledgeEntity.entity_type == entity_type)
        row = self.session.execute(stmt).scalars().first()
        return _node(row) if row else None

    def search(
        self, organization_id: UUID, query: str, *, entity_types: list[str] | None = None, limit: int = 25
    ) -> list[GraphNode]:
        q = f"%{query.lower()}%"
        stmt = select(KnowledgeEntity).where(
            KnowledgeEntity.organization_id == organization_id,
            or_(
                KnowledgeEntity.code.ilike(q),
                KnowledgeEntity.name.ilike(q),
                KnowledgeEntity.search_text.ilike(q),
            ),
        )
        if entity_types:
            stmt = stmt.where(KnowledgeEntity.entity_type.in_(entity_types))
        rows = self.session.execute(stmt.limit(limit)).scalars().all()
        return [_node(r) for r in rows]

    def get_related(
        self,
        organization_id: UUID,
        entity_id: UUID,
        *,
        types: list[str] | None = None,
        direction: str = "both",
        depth: int = 1,
        limit: int = 200,
    ) -> tuple[list[GraphNode], list[GraphEdge]]:
        visited_nodes = {entity_id}
        frontier = {entity_id}
        edges: list[GraphEdge] = []
        for _ in range(max(1, depth)):
            if not frontier:
                break
            stmt = select(KnowledgeRelationship).where(KnowledgeRelationship.organization_id == organization_id)
            if direction == "out":
                stmt = stmt.where(KnowledgeRelationship.from_entity_id.in_(frontier))
            elif direction == "in":
                stmt = stmt.where(KnowledgeRelationship.to_entity_id.in_(frontier))
            else:
                stmt = stmt.where(
                    or_(
                        KnowledgeRelationship.from_entity_id.in_(frontier),
                        KnowledgeRelationship.to_entity_id.in_(frontier),
                    )
                )
            if types:
                stmt = stmt.where(KnowledgeRelationship.relationship_type.in_(types))
            rels = self.session.execute(stmt.limit(limit)).scalars().all()
            next_frontier: set[UUID] = set()
            for rel in rels:
                edges.append(
                    GraphEdge(rel.id, rel.relationship_type, rel.from_entity_id, rel.to_entity_id, rel.properties or {})
                )
                other = rel.to_entity_id if rel.from_entity_id in frontier else rel.from_entity_id
                if other not in visited_nodes:
                    next_frontier.add(other)
                    visited_nodes.add(other)
            frontier = next_frontier
        nodes_stmt = select(KnowledgeEntity).where(
            KnowledgeEntity.organization_id == organization_id,
            KnowledgeEntity.id.in_(visited_nodes),
        )
        nodes = [_node(r) for r in self.session.execute(nodes_stmt).scalars().all()]
        return nodes, edges


def _node(row: KnowledgeEntity) -> GraphNode:
    return GraphNode(
        id=row.id,
        entity_type=row.entity_type,
        source_id=row.source_id,
        code=row.code,
        name=row.name,
        status=row.status,
        summary=row.summary,
        properties=row.properties or {},
    )
