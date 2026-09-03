from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Date, DateTime, ForeignKey, Numeric, String, Text, UniqueConstraint, Uuid
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import JSON

from engineering_copilot.db.base import Base
from engineering_copilot.db.mixins import (
    AuditUserMixin,
    NamedMixin,
    TenantMixin,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
    WorkspaceMixin,
)

JSONType = JSON().with_variant(JSONB, "postgresql")


class _EngineeringBase(UUIDPrimaryKeyMixin, TenantMixin, WorkspaceMixin, TimestampMixin, AuditUserMixin, Base):
    __abstract__ = True
    code: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(32), default="active", nullable=False)
    extra: Mapped[dict] = mapped_column("metadata", JSONType, default=dict)


class Customer(_EngineeringBase, NamedMixin):
    __tablename__ = "customers"
    __table_args__ = (UniqueConstraint("organization_id", "code", name="uq_customer_org_code"),)
    industry: Mapped[str | None] = mapped_column(String(128))
    region: Mapped[str | None] = mapped_column(String(128))
    account_owner: Mapped[str | None] = mapped_column(String(255))


class Opportunity(_EngineeringBase, NamedMixin):
    __tablename__ = "opportunities"
    __table_args__ = (UniqueConstraint("organization_id", "code", name="uq_opportunity_org_code"),)
    customer_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("customers.id", ondelete="SET NULL"))
    product_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("products.id", ondelete="SET NULL"))
    stage: Mapped[str] = mapped_column(String(64), default="discovery", nullable=False)
    value_usd: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    close_date: Mapped[date | None] = mapped_column(Date)


class Product(_EngineeringBase, NamedMixin):
    __tablename__ = "products"
    __table_args__ = (UniqueConstraint("organization_id", "code", name="uq_product_org_code"),)
    family: Mapped[str | None] = mapped_column(String(128))
    lifecycle_state: Mapped[str] = mapped_column(String(32), default="development", nullable=False)
    owner_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id", ondelete="SET NULL"))


class ProductVersion(_EngineeringBase, NamedMixin):
    __tablename__ = "product_versions"
    product_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("products.id", ondelete="CASCADE"), index=True)
    version_label: Mapped[str] = mapped_column(String(64), nullable=False)
    released_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class System(_EngineeringBase, NamedMixin):
    __tablename__ = "systems"
    product_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("products.id", ondelete="CASCADE"), index=True)


class Subsystem(_EngineeringBase, NamedMixin):
    __tablename__ = "subsystems"
    system_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("systems.id", ondelete="CASCADE"), index=True)


class Component(_EngineeringBase, NamedMixin):
    __tablename__ = "components"
    product_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("products.id", ondelete="SET NULL"), index=True)
    system_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("systems.id", ondelete="SET NULL"))
    subsystem_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("subsystems.id", ondelete="SET NULL"))
    part_number: Mapped[str | None] = mapped_column(String(64), index=True)
    material: Mapped[str | None] = mapped_column(String(255))
    criticality: Mapped[str] = mapped_column(String(32), default="standard", nullable=False)


class Part(_EngineeringBase, NamedMixin):
    __tablename__ = "parts"
    component_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("components.id", ondelete="SET NULL"))
    part_number: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    revision: Mapped[str] = mapped_column(String(32), default="A", nullable=False)
    unit_of_measure: Mapped[str] = mapped_column(String(16), default="EA", nullable=False)
    material: Mapped[str | None] = mapped_column(String(255))
    supplier_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("suppliers.id", ondelete="SET NULL"))


class Requirement(_EngineeringBase, NamedMixin):
    __tablename__ = "requirements"
    __table_args__ = (UniqueConstraint("organization_id", "code", name="uq_requirement_org_code"),)
    product_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("products.id", ondelete="SET NULL"), index=True)
    statement: Mapped[str] = mapped_column(Text, nullable=False)
    requirement_type: Mapped[str] = mapped_column(String(64), default="functional", nullable=False)
    priority: Mapped[str] = mapped_column(String(32), default="must", nullable=False)
    verification_method: Mapped[str | None] = mapped_column(String(64))
    acceptance_criteria: Mapped[str | None] = mapped_column(Text)
    source: Mapped[str | None] = mapped_column(String(255))
    ambiguity_flags: Mapped[list] = mapped_column(JSONType, default=list)


class Specification(_EngineeringBase, NamedMixin):
    __tablename__ = "specifications"
    product_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("products.id", ondelete="SET NULL"))
    spec_type: Mapped[str] = mapped_column(String(64), default="material", nullable=False)
    body: Mapped[str] = mapped_column(Text, default="", nullable=False)


class Design(_EngineeringBase, NamedMixin):
    __tablename__ = "designs"
    product_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("products.id", ondelete="SET NULL"))
    component_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("components.id", ondelete="SET NULL"))
    design_type: Mapped[str] = mapped_column(String(64), default="mechanical", nullable=False)


class Drawing(_EngineeringBase, NamedMixin):
    __tablename__ = "drawings"
    __table_args__ = (UniqueConstraint("organization_id", "code", name="uq_drawing_org_code"),)
    product_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("products.id", ondelete="SET NULL"))
    component_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("components.id", ondelete="SET NULL"))
    drawing_number: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    current_revision_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("drawing_revisions.id", ondelete="SET NULL", use_alter=True))
    drawing_type: Mapped[str] = mapped_column(String(64), default="detail", nullable=False)


class DrawingRevision(_EngineeringBase):
    __tablename__ = "drawing_revisions"
    name: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    description: Mapped[str | None] = mapped_column(String(4000))
    drawing_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("drawings.id", ondelete="CASCADE"), index=True)
    revision_code: Mapped[str] = mapped_column(String(32), nullable=False)
    version_number: Mapped[int] = mapped_column(nullable=False, default=1)
    effective_date: Mapped[date | None] = mapped_column(Date)
    supersedes_revision_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("drawing_revisions.id", ondelete="SET NULL")
    )
    document_revision_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("document_revisions.id", ondelete="SET NULL")
    )
    approved_by_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id", ondelete="SET NULL"))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    checksum: Mapped[str | None] = mapped_column(String(128))
    change_summary: Mapped[str | None] = mapped_column(Text)


class BOM(_EngineeringBase, NamedMixin):
    __tablename__ = "boms"
    product_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("products.id", ondelete="CASCADE"), index=True)
    product_version_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("product_versions.id", ondelete="SET NULL"))
    revision_code: Mapped[str] = mapped_column(String(32), default="A", nullable=False)


class BOMItem(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "bom_items"
    bom_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("boms.id", ondelete="CASCADE"), index=True)
    component_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("components.id", ondelete="SET NULL"))
    part_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("parts.id", ondelete="SET NULL"))
    quantity: Mapped[Decimal] = mapped_column(Numeric(14, 4), default=1, nullable=False)
    find_number: Mapped[str | None] = mapped_column(String(32))
    notes: Mapped[str | None] = mapped_column(String(1000))


class Test(_EngineeringBase, NamedMixin):
    __tablename__ = "tests"
    product_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("products.id", ondelete="SET NULL"))
    requirement_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("requirements.id", ondelete="SET NULL"))
    test_type: Mapped[str] = mapped_column(String(64), default="validation", nullable=False)
    procedure: Mapped[str | None] = mapped_column(Text)


class TestResult(_EngineeringBase, NamedMixin):
    __tablename__ = "test_results"
    test_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("tests.id", ondelete="CASCADE"), index=True)
    outcome: Mapped[str] = mapped_column(String(32), nullable=False)  # pass, fail, conditional
    executed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    summary: Mapped[str | None] = mapped_column(Text)
    measured_value: Mapped[str | None] = mapped_column(String(255))
    drawing_revision_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("drawing_revisions.id", ondelete="SET NULL"))


class Validation(_EngineeringBase, NamedMixin):
    __tablename__ = "validations"
    product_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("products.id", ondelete="SET NULL"))
    requirement_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("requirements.id", ondelete="SET NULL"))
    method: Mapped[str] = mapped_column(String(64), default="test", nullable=False)
    result: Mapped[str] = mapped_column(String(32), default="pending", nullable=False)


class Failure(_EngineeringBase, NamedMixin):
    __tablename__ = "failures"
    product_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("products.id", ondelete="SET NULL"), index=True)
    component_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("components.id", ondelete="SET NULL"), index=True)
    failure_mode: Mapped[str] = mapped_column(String(255), nullable=False)
    severity: Mapped[str] = mapped_column(String(32), default="major", nullable=False)
    occurred_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    root_cause: Mapped[str | None] = mapped_column(Text)
    customer_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("customers.id", ondelete="SET NULL"))


class NCR(_EngineeringBase, NamedMixin):
    __tablename__ = "ncrs"
    __table_args__ = (UniqueConstraint("organization_id", "code", name="uq_ncr_org_code"),)
    product_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("products.id", ondelete="SET NULL"))
    component_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("components.id", ondelete="SET NULL"))
    failure_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("failures.id", ondelete="SET NULL"))
    severity: Mapped[str] = mapped_column(String(32), default="major", nullable=False)
    disposition: Mapped[str | None] = mapped_column(String(64))
    opened_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    summary: Mapped[str] = mapped_column(Text, default="", nullable=False)


class CAPA(_EngineeringBase, NamedMixin):
    __tablename__ = "capas"
    ncr_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("ncrs.id", ondelete="SET NULL"))
    action_type: Mapped[str] = mapped_column(String(32), default="corrective", nullable=False)
    action: Mapped[str] = mapped_column(Text, nullable=False)
    owner_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id", ondelete="SET NULL"))
    due_date: Mapped[date | None] = mapped_column(Date)
    effectiveness_check: Mapped[str | None] = mapped_column(Text)


class ECO(_EngineeringBase, NamedMixin):
    __tablename__ = "ecos"
    __table_args__ = (UniqueConstraint("organization_id", "code", name="uq_eco_org_code"),)
    product_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("products.id", ondelete="SET NULL"), index=True)
    change_type: Mapped[str] = mapped_column(String(64), default="design", nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    proposed_change: Mapped[str] = mapped_column(Text, nullable=False)
    impact_summary: Mapped[str | None] = mapped_column(Text)
    approved_by_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id", ondelete="SET NULL"))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    implemented_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ncr_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("ncrs.id", ondelete="SET NULL"))


class ChangeRequest(_EngineeringBase, NamedMixin):
    __tablename__ = "change_requests"
    product_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("products.id", ondelete="SET NULL"))
    requested_by_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id", ondelete="SET NULL"))
    justification: Mapped[str] = mapped_column(Text, nullable=False)
    eco_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("ecos.id", ondelete="SET NULL"))


class SOP(_EngineeringBase, NamedMixin):
    __tablename__ = "sops"
    product_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("products.id", ondelete="SET NULL"))
    process_area: Mapped[str] = mapped_column(String(128), default="manufacturing", nullable=False)
    body: Mapped[str] = mapped_column(Text, default="", nullable=False)
    revision_code: Mapped[str] = mapped_column(String(32), default="A", nullable=False)


class WorkInstruction(_EngineeringBase, NamedMixin):
    __tablename__ = "work_instructions"
    sop_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("sops.id", ondelete="SET NULL"))
    steps: Mapped[list] = mapped_column(JSONType, default=list)


class Supplier(_EngineeringBase, NamedMixin):
    __tablename__ = "suppliers"
    category: Mapped[str | None] = mapped_column(String(128))
    approved: Mapped[bool] = mapped_column(default=True, nullable=False)
    country: Mapped[str | None] = mapped_column(String(64))


class ManufacturingProcess(_EngineeringBase, NamedMixin):
    __tablename__ = "manufacturing_processes"
    product_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("products.id", ondelete="SET NULL"))
    process_type: Mapped[str] = mapped_column(String(64), default="assembly", nullable=False)


class Release(_EngineeringBase, NamedMixin):
    __tablename__ = "releases"
    product_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("products.id", ondelete="CASCADE"), index=True)
    product_version_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("product_versions.id", ondelete="SET NULL"))
    released_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    release_type: Mapped[str] = mapped_column(String(32), default="production", nullable=False)


class CustomerTicket(_EngineeringBase, NamedMixin):
    __tablename__ = "customer_tickets"
    __table_args__ = (UniqueConstraint("organization_id", "code", name="uq_ticket_org_code"),)
    customer_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("customers.id", ondelete="SET NULL"), index=True)
    product_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("products.id", ondelete="SET NULL"), index=True)
    component_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("components.id", ondelete="SET NULL"))
    failure_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("failures.id", ondelete="SET NULL"))
    severity: Mapped[str] = mapped_column(String(32), default="high", nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    opened_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    assigned_to_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id", ondelete="SET NULL"))


class EngineeringDecision(_EngineeringBase, NamedMixin):
    __tablename__ = "engineering_decisions"
    product_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("products.id", ondelete="SET NULL"), index=True)
    decision: Mapped[str] = mapped_column(Text, nullable=False)
    context: Mapped[str] = mapped_column(Text, default="", nullable=False)
    alternatives: Mapped[str | None] = mapped_column(Text)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    decision_maker_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id", ondelete="SET NULL"))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Meeting(_EngineeringBase, NamedMixin):
    __tablename__ = "meetings"
    product_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("products.id", ondelete="SET NULL"))
    meeting_type: Mapped[str] = mapped_column(String(64), default="design_review", nullable=False)
    held_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    attendees: Mapped[list] = mapped_column(JSONType, default=list)
    notes: Mapped[str | None] = mapped_column(Text)
    decisions: Mapped[str | None] = mapped_column(Text)


class Project(_EngineeringBase, NamedMixin):
    __tablename__ = "projects"
    __table_args__ = (UniqueConstraint("organization_id", "code", name="uq_project_org_code"),)
    product_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("products.id", ondelete="SET NULL"))
    customer_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("customers.id", ondelete="SET NULL"))
    manager_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id", ondelete="SET NULL"))
    phase: Mapped[str] = mapped_column(String(64), default="requirements", nullable=False)
    start_date: Mapped[date | None] = mapped_column(Date)
    target_date: Mapped[date | None] = mapped_column(Date)


class Tag(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "tags"
    __table_args__ = (UniqueConstraint("organization_id", "name", name="uq_tag_org_name"),)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    color: Mapped[str] = mapped_column(String(16), default="#64748b", nullable=False)


class EntityTag(UUIDPrimaryKeyMixin, TenantMixin, Base):
    __tablename__ = "entity_tags"
    __table_args__ = (UniqueConstraint("tag_id", "entity_type", "entity_id", name="uq_entity_tag"),)
    tag_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("tags.id", ondelete="CASCADE"))
    entity_type: Mapped[str] = mapped_column(String(64), nullable=False)
    entity_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False, index=True)
