from __future__ import annotations

import uuid

from sqlalchemy import Float, ForeignKey, Integer, String, Text, UniqueConstraint, Uuid, Index
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import JSON

from engineering_copilot.db.base import Base
from engineering_copilot.db.mixins import TenantMixin, TimestampMixin, UUIDPrimaryKeyMixin, WorkspaceMixin

JSONType = JSON().with_variant(JSONB, "postgresql")


# Canonical relationship types. Extensible — unknown types are stored as-is.
RELATIONSHIP_TYPES = [
    "CUSTOMER_HAS_OPPORTUNITY",
    "OPPORTUNITY_FOR_PRODUCT",
    "PRODUCT_HAS_VERSION",
    "PRODUCT_HAS_REQUIREMENT",
    "PRODUCT_HAS_SYSTEM",
    "SYSTEM_HAS_SUBSYSTEM",
    "SYSTEM_HAS_COMPONENT",
    "SUBSYSTEM_HAS_COMPONENT",
    "COMPONENT_HAS_PART",
    "COMPONENT_HAS_DRAWING",
    "DRAWING_HAS_REVISION",
    "REVISION_SUPERSEDES_REVISION",
    "PRODUCT_HAS_BOM",
    "BOM_CONTAINS_COMPONENT",
    "REQUIREMENT_VALIDATED_BY_TEST",
    "REQUIREMENT_AFFECTED_BY_CHANGE",
    "TEST_HAS_RESULT",
    "COMPONENT_HAS_FAILURE",
    "FAILURE_RELATED_TO_NCR",
    "NCR_RESULTED_IN_ECO",
    "NCR_HAS_CAPA",
    "ECO_CHANGED_REVISION",
    "ECO_AFFECTS_PRODUCT",
    "ECO_AFFECTS_COMPONENT",
    "ECO_AFFECTS_REQUIREMENT",
    "ECO_AFFECTS_TEST",
    "ECO_AFFECTS_SOP",
    "ECO_AFFECTS_SUPPLIER",
    "ECO_AFFECTS_RELEASE",
    "PRODUCT_HAS_SOP",
    "CUSTOMER_HAS_TICKET",
    "TICKET_RELATES_TO_PRODUCT",
    "TICKET_RELATES_TO_FAILURE",
    "TICKET_RELATES_TO_COMPONENT",
    "DOCUMENT_DESCRIBES_ENTITY",
    "DOCUMENT_REFERENCES_ENTITY",
    "ENGINEER_MADE_DECISION",
    "DECISION_RELATES_TO_PRODUCT",
    "DECISION_RELATES_TO_REQUIREMENT",
    "DECISION_RELATES_TO_COMPONENT",
    "PROJECT_FOR_PRODUCT",
    "PROJECT_FOR_CUSTOMER",
    "MEETING_ABOUT_PRODUCT",
    "RELEASE_OF_PRODUCT",
    "SPECIFICATION_FOR_PRODUCT",
    "DESIGN_FOR_COMPONENT",
]


class KnowledgeEntity(UUIDPrimaryKeyMixin, TenantMixin, WorkspaceMixin, TimestampMixin, Base):
    """Generic graph node. Mirrors typed engineering rows so agents can traverse uniformly."""

    __tablename__ = "knowledge_entities"
    __table_args__ = (
        UniqueConstraint("organization_id", "entity_type", "source_id", name="uq_ke_org_type_source"),
        Index("ix_ke_org_type", "organization_id", "entity_type"),
        Index("ix_ke_code", "organization_id", "code"),
    )

    entity_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    source_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False, index=True)
    code: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="active", nullable=False)
    summary: Mapped[str | None] = mapped_column(Text)
    properties: Mapped[dict] = mapped_column(JSONType, default=dict)
    search_text: Mapped[str | None] = mapped_column(Text)


class KnowledgeRelationship(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "knowledge_relationships"
    __table_args__ = (
        UniqueConstraint(
            "organization_id",
            "from_entity_id",
            "to_entity_id",
            "relationship_type",
            name="uq_kr_edge",
        ),
        Index("ix_kr_from", "from_entity_id"),
        Index("ix_kr_to", "to_entity_id"),
        Index("ix_kr_type", "organization_id", "relationship_type"),
    )

    from_entity_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("knowledge_entities.id", ondelete="CASCADE"), nullable=False
    )
    to_entity_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("knowledge_entities.id", ondelete="CASCADE"), nullable=False
    )
    relationship_type: Mapped[str] = mapped_column(String(64), nullable=False)
    weight: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    properties: Mapped[dict] = mapped_column(JSONType, default=dict)
    valid_from: Mapped[str | None] = mapped_column(String(32))
    valid_to: Mapped[str | None] = mapped_column(String(32))
    hops_hint: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
