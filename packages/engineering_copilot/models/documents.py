from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    Index,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import JSON, Float

from engineering_copilot.db.base import Base
from engineering_copilot.db.mixins import (
    AuditUserMixin,
    TenantMixin,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
    WorkspaceMixin,
)

JSONType = JSON().with_variant(JSONB, "postgresql")


class Document(UUIDPrimaryKeyMixin, TenantMixin, WorkspaceMixin, TimestampMixin, AuditUserMixin, Base):
    __tablename__ = "documents"
    __table_args__ = (Index("ix_documents_org_status", "organization_id", "status"),)

    title: Mapped[str] = mapped_column(String(512), nullable=False)
    filename: Mapped[str] = mapped_column(String(512), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(128), nullable=False)
    classification: Mapped[str | None] = mapped_column(String(64), index=True)
    status: Mapped[str] = mapped_column(String(32), default="UPLOADED", nullable=False, index=True)
    current_revision_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("document_revisions.id", ondelete="SET NULL", use_alter=True)
    )
    project_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("projects.id", ondelete="SET NULL"))
    product_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("products.id", ondelete="SET NULL"))
    source: Mapped[str] = mapped_column(String(64), default="upload", nullable=False)
    sensitivity: Mapped[str] = mapped_column(String(32), default="internal", nullable=False)
    extra: Mapped[dict] = mapped_column("metadata", JSONType, default=dict)


class DocumentRevision(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, AuditUserMixin, Base):
    __tablename__ = "document_revisions"
    __table_args__ = (
        UniqueConstraint("document_id", "version_number", name="uq_doc_rev_version"),
        Index("ix_docrev_org_status", "organization_id", "status"),
    )

    document_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("documents.id", ondelete="CASCADE"), index=True, nullable=False
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    revision_code: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="UPLOADED", nullable=False)
    effective_date: Mapped[date | None] = mapped_column(Date)
    supersedes_revision_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("document_revisions.id", ondelete="SET NULL")
    )
    checksum_sha256: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    byte_size: Mapped[int] = mapped_column(BigInteger, nullable=False)
    storage_key: Mapped[str] = mapped_column(String(1024), nullable=False)
    storage_bucket: Mapped[str] = mapped_column(String(128), nullable=False)
    page_count: Mapped[int | None] = mapped_column(Integer)
    language: Mapped[str | None] = mapped_column(String(16))
    extracted_text: Mapped[str | None] = mapped_column(Text)
    extraction_error: Mapped[str | None] = mapped_column(Text)
    approved_by_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id", ondelete="SET NULL"))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    processing_started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    processing_finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    extra: Mapped[dict] = mapped_column("metadata", JSONType, default=dict)
    classification: Mapped[str | None] = mapped_column(String(64))
    summary: Mapped[str | None] = mapped_column(Text)


class DocumentPage(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "document_pages"
    __table_args__ = (UniqueConstraint("revision_id", "page_number", name="uq_page_rev_num"),)

    revision_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("document_revisions.id", ondelete="CASCADE"), index=True, nullable=False
    )
    document_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("documents.id", ondelete="CASCADE"), index=True)
    page_number: Mapped[int] = mapped_column(Integer, nullable=False)
    text: Mapped[str] = mapped_column(Text, default="", nullable=False)
    width: Mapped[float | None] = mapped_column(Float)
    height: Mapped[float | None] = mapped_column(Float)
    image_storage_key: Mapped[str | None] = mapped_column(String(1024))


class DocumentChunk(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "document_chunks"
    __table_args__ = (
        Index("ix_chunk_org_rev", "organization_id", "revision_id"),
        Index("ix_chunk_fts", "organization_id"),
    )

    document_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("documents.id", ondelete="CASCADE"), index=True)
    revision_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("document_revisions.id", ondelete="CASCADE"), index=True, nullable=False
    )
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    page_number: Mapped[int | None] = mapped_column(Integer)
    section: Mapped[str | None] = mapped_column(String(255))
    token_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    # Stored as JSON array so SQLite tests work; pgvector used in retrieval SQL for Postgres.
    embedding: Mapped[list | None] = mapped_column(JSONType, nullable=True)
    search_vector: Mapped[str | None] = mapped_column(Text)
    entity_refs: Mapped[list] = mapped_column(JSONType, default=list)
    extra: Mapped[dict] = mapped_column("metadata", JSONType, default=dict)


class DocumentPermission(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "document_permissions"
    __table_args__ = (
        UniqueConstraint("document_id", "principal_type", "principal_id", name="uq_doc_perm"),
    )

    document_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("documents.id", ondelete="CASCADE"), index=True)
    principal_type: Mapped[str] = mapped_column(String(32), nullable=False)  # user, team, role, org
    principal_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    can_read: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    can_write: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    can_approve: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    can_download: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class ProcessingJob(UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "processing_jobs"

    document_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("documents.id", ondelete="CASCADE"), index=True)
    revision_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("document_revisions.id", ondelete="CASCADE"))
    job_type: Mapped[str] = mapped_column(String(64), default="ingest", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="QUEUED", nullable=False, index=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    max_attempts: Mapped[int] = mapped_column(Integer, default=3, nullable=False)
    last_error: Mapped[str | None] = mapped_column(Text)
    celery_task_id: Mapped[str | None] = mapped_column(String(128))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    stages: Mapped[dict] = mapped_column(JSONType, default=dict)
