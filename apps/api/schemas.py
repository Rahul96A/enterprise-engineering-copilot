from __future__ import annotations

from datetime import datetime
from typing import Any, Generic, TypeVar
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field

T = TypeVar("T")


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=10)
    organization_slug: str | None = None


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
    user: dict[str, Any]


class RefreshRequest(BaseModel):
    refresh_token: str


class UserOut(ORMModel):
    id: UUID
    email: str
    full_name: str
    status: str
    organization_id: UUID
    is_super_admin: bool


class OrganizationOut(ORMModel):
    id: UUID
    name: str
    slug: str
    status: str


class EntityOut(BaseModel):
    id: UUID
    code: str
    name: str
    status: str | None = None
    extra: dict[str, Any] | None = None
    model_config = ConfigDict(from_attributes=True)


class DocumentOut(ORMModel):
    id: UUID
    title: str
    filename: str
    mime_type: str
    status: str
    classification: str | None
    current_revision_id: UUID | None
    product_id: UUID | None
    created_at: datetime


class RevisionOut(ORMModel):
    id: UUID
    document_id: UUID
    version_number: int
    revision_code: str
    status: str
    checksum_sha256: str
    page_count: int | None
    summary: str | None
    classification: str | None
    supersedes_revision_id: UUID | None
    created_at: datetime


class SearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=2000)
    product_id: UUID | None = None
    classification: str | None = None
    limit: int = Field(default=12, ge=1, le=50)


class ConversationCreate(BaseModel):
    agent_slug: str
    title: str | None = None
    product_id: UUID | None = None
    project_id: UUID | None = None
    entity_type: str | None = None
    entity_id: UUID | None = None


class MessageCreate(BaseModel):
    content: str = Field(min_length=1, max_length=20000)
    agent_slug: str | None = None


class WorkflowStart(BaseModel):
    workflow_slug: str = "engineering-lifecycle"
    title: str
    product_id: UUID | None = None
    project_id: UUID | None = None


class WorkflowTransition(BaseModel):
    target_state: str
    comment: str | None = None
    approval_id: UUID | None = None


class ApprovalDecision(BaseModel):
    decision: str
    comment: str | None = None


class TaskCreate(BaseModel):
    title: str
    description: str = ""
    priority: str = "medium"
    assignee_id: UUID | None = None
    entity_type: str | None = None
    entity_id: UUID | None = None


class AgentRunRequest(BaseModel):
    agent_slug: str
    input: str = Field(min_length=1, max_length=20000)
    conversation_id: UUID | None = None
    product_id: UUID | None = None
