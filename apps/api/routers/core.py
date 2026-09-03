from __future__ import annotations

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from apps.api.deps import get_current_user, get_db, require_permission
from engineering_copilot.auth.context import TenantContext
from engineering_copilot.models import (
    AgentRun,
    AuditEvent,
    Customer,
    CustomerTicket,
    Document,
    ECO,
    FeatureFlag,
    Integration,
    NCR,
    Organization,
    ProcessingJob,
    Product,
    Project,
    Requirement,
    Task,
    User,
    UserRole,
    WorkflowInstance,
)
from engineering_copilot.shared.errors import NotFound

router = APIRouter(tags=["core"])


def _page(items: list[Any], total: int, page: int, page_size: int) -> dict[str, Any]:
    return {"items": items, "total": total, "page": page, "page_size": page_size}


@router.get("/dashboard")
async def dashboard(
    ctx: Annotated[TenantContext, Depends(require_permission("search.read"))],
    session: Annotated[AsyncSession, Depends(get_db)],
):
    org = ctx.organization_id

    async def count(model: type, **filters: Any) -> int:
        stmt = select(func.count()).select_from(model).where(model.organization_id == org)
        for k, v in filters.items():
            stmt = stmt.where(getattr(model, k) == v)
        return int((await session.execute(stmt)).scalar_one())

    processed = await count(Document, status="PROCESSED")
    failed = await count(Document, status="FAILED")
    open_wf = await count(WorkflowInstance, status="open")
    open_tasks = await count(Task, status="open")
    agent_runs = await count(AgentRun)
    ncrs = await count(NCR)
    tickets = await count(CustomerTicket)
    products = await count(Product)
    reqs = await count(Requirement)
    jobs_failed = await count(ProcessingJob, status="FAILED")

    recent_audit = (
        await session.execute(
            select(AuditEvent)
            .where(AuditEvent.organization_id == org)
            .order_by(AuditEvent.created_at.desc())
            .limit(15)
        )
    ).scalars().all()
    recent_runs = (
        await session.execute(
            select(AgentRun).where(AgentRun.organization_id == org).order_by(AgentRun.created_at.desc()).limit(8)
        )
    ).scalars().all()

    return {
        "documents_processed": processed,
        "processing_failures": failed + jobs_failed,
        "active_workflows": open_wf,
        "open_reviews": open_tasks,
        "agent_activity": agent_runs,
        "open_ncrs": ncrs,
        "open_tickets": tickets,
        "products": products,
        "requirements": reqs,
        "knowledge_coverage": {
            "products": products,
            "requirements": reqs,
            "documents": processed,
            "quality_records": ncrs,
        },
        "recent_activity": [
            {
                "id": str(a.id),
                "action": a.action,
                "resource_type": a.resource_type,
                "result": a.result,
                "at": a.created_at.isoformat(),
            }
            for a in recent_audit
        ],
        "recent_agent_runs": [
            {
                "id": str(r.id),
                "status": r.status,
                "input": r.input_text[:120],
                "citation_coverage": r.citation_coverage,
                "at": r.created_at.isoformat(),
            }
            for r in recent_runs
        ],
    }


@router.get("/organizations")
async def organizations(
    ctx: Annotated[TenantContext, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db)],
):
    if ctx.is_super_admin:
        rows = (await session.execute(select(Organization))).scalars().all()
    else:
        org = await session.get(Organization, ctx.organization_id)
        rows = [org] if org else []
    return [
        {"id": str(o.id), "name": o.name, "slug": o.slug, "status": o.status}
        for o in rows
        if o
    ]


@router.get("/users")
async def users(
    ctx: Annotated[TenantContext, Depends(require_permission("admin.manage"))],
    session: Annotated[AsyncSession, Depends(get_db)],
):
    rows = (
        await session.execute(select(User).where(User.organization_id == ctx.organization_id))
    ).scalars().all()
    return [
        {
            "id": str(u.id),
            "email": u.email,
            "full_name": u.full_name,
            "status": u.status,
            "is_super_admin": u.is_super_admin,
        }
        for u in rows
    ]


@router.get("/projects")
async def projects(
    ctx: Annotated[TenantContext, Depends(require_permission("projects.read"))],
    session: Annotated[AsyncSession, Depends(get_db)],
    page: int = 1,
    page_size: int = 25,
):
    stmt = select(Project).where(Project.organization_id == ctx.organization_id)
    total = int((await session.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one())
    rows = (await session.execute(stmt.offset((page - 1) * page_size).limit(page_size))).scalars().all()
    return _page([_eng(r) for r in rows], total, page, page_size)


@router.get("/projects/{project_id}")
async def project_detail(
    project_id: UUID,
    ctx: Annotated[TenantContext, Depends(require_permission("projects.read"))],
    session: Annotated[AsyncSession, Depends(get_db)],
):
    row = await session.get(Project, project_id)
    if row is None or row.organization_id != ctx.organization_id:
        raise NotFound("Project not found")
    return _eng(row)


@router.get("/products")
async def products(
    ctx: Annotated[TenantContext, Depends(require_permission("products.read"))],
    session: Annotated[AsyncSession, Depends(get_db)],
    page: int = 1,
    page_size: int = 25,
):
    stmt = select(Product).where(Product.organization_id == ctx.organization_id)
    total = int((await session.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one())
    rows = (await session.execute(stmt.offset((page - 1) * page_size).limit(page_size))).scalars().all()
    return _page([_eng(r) for r in rows], total, page, page_size)


@router.get("/products/{product_id}")
async def product_detail(
    product_id: UUID,
    ctx: Annotated[TenantContext, Depends(require_permission("products.read"))],
    session: Annotated[AsyncSession, Depends(get_db)],
):
    row = await session.get(Product, product_id)
    if row is None or row.organization_id != ctx.organization_id:
        raise NotFound("Product not found")
    from engineering_copilot.knowledge.service import timeline_events, trace
    from engineering_copilot.db.session import get_sync_session_factory

    with get_sync_session_factory()() as sync:
        graph = trace(sync, ctx.organization_id, code=row.code, entity_type="product", depth=3)
        timeline = timeline_events(sync, ctx.organization_id, row.code, depth=4)
    return {**_eng(row), "graph": graph, "timeline": timeline}


@router.get("/requirements")
async def requirements(
    ctx: Annotated[TenantContext, Depends(require_permission("requirements.read"))],
    session: Annotated[AsyncSession, Depends(get_db)],
    product_id: UUID | None = None,
    page: int = 1,
    page_size: int = 50,
):
    stmt = select(Requirement).where(Requirement.organization_id == ctx.organization_id)
    if product_id:
        stmt = stmt.where(Requirement.product_id == product_id)
    total = int((await session.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one())
    rows = (await session.execute(stmt.offset((page - 1) * page_size).limit(page_size))).scalars().all()
    return _page(
        [
            {
                **_eng(r),
                "statement": r.statement,
                "requirement_type": r.requirement_type,
                "priority": r.priority,
                "acceptance_criteria": r.acceptance_criteria,
                "ambiguity_flags": r.ambiguity_flags,
                "product_id": str(r.product_id) if r.product_id else None,
            }
            for r in rows
        ],
        total,
        page,
        page_size,
    )


@router.get("/quality/ncrs")
async def ncrs(
    ctx: Annotated[TenantContext, Depends(require_permission("quality.read"))],
    session: Annotated[AsyncSession, Depends(get_db)],
):
    rows = (await session.execute(select(NCR).where(NCR.organization_id == ctx.organization_id))).scalars().all()
    return [_eng(r) | {"summary": r.summary, "severity": r.severity} for r in rows]


@router.get("/quality/ecos")
async def ecos(
    ctx: Annotated[TenantContext, Depends(require_permission("engineering_changes.read"))],
    session: Annotated[AsyncSession, Depends(get_db)],
):
    rows = (await session.execute(select(ECO).where(ECO.organization_id == ctx.organization_id))).scalars().all()
    return [
        _eng(r)
        | {"reason": r.reason, "proposed_change": r.proposed_change, "impact_summary": r.impact_summary}
        for r in rows
    ]


@router.get("/support/tickets")
async def tickets(
    ctx: Annotated[TenantContext, Depends(require_permission("support.read"))],
    session: Annotated[AsyncSession, Depends(get_db)],
):
    rows = (
        await session.execute(select(CustomerTicket).where(CustomerTicket.organization_id == ctx.organization_id))
    ).scalars().all()
    return [_eng(r) | {"body": r.body, "severity": r.severity} for r in rows]


@router.get("/customers")
async def customers(
    ctx: Annotated[TenantContext, Depends(require_permission("products.read"))],
    session: Annotated[AsyncSession, Depends(get_db)],
):
    rows = (await session.execute(select(Customer).where(Customer.organization_id == ctx.organization_id))).scalars().all()
    return [_eng(r) | {"industry": r.industry, "region": r.region} for r in rows]


@router.get("/audit")
async def audit(
    ctx: Annotated[TenantContext, Depends(require_permission("audit.read"))],
    session: Annotated[AsyncSession, Depends(get_db)],
    page: int = 1,
    page_size: int = 50,
    action: str | None = None,
):
    stmt = select(AuditEvent).where(AuditEvent.organization_id == ctx.organization_id)
    if action:
        stmt = stmt.where(AuditEvent.action == action)
    stmt = stmt.order_by(AuditEvent.created_at.desc())
    total = int((await session.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one())
    rows = (await session.execute(stmt.offset((page - 1) * page_size).limit(page_size))).scalars().all()
    return _page(
        [
            {
                "id": str(a.id),
                "action": a.action,
                "resource_type": a.resource_type,
                "resource_id": str(a.resource_id) if a.resource_id else None,
                "result": a.result,
                "actor_id": str(a.actor_id) if a.actor_id else None,
                "created_at": a.created_at.isoformat(),
                "agent_id": str(a.agent_id) if a.agent_id else None,
                "model": a.model,
                "approval_state": a.approval_state,
            }
            for a in rows
        ],
        total,
        page,
        page_size,
    )


@router.get("/admin/feature-flags")
async def flags(
    ctx: Annotated[TenantContext, Depends(require_permission("admin.manage"))],
    session: Annotated[AsyncSession, Depends(get_db)],
):
    rows = (
        await session.execute(select(FeatureFlag).where(FeatureFlag.organization_id == ctx.organization_id))
    ).scalars().all()
    return [{"key": f.key, "enabled": f.enabled, "payload": f.payload} for f in rows]


@router.get("/integrations")
async def integrations(
    ctx: Annotated[TenantContext, Depends(require_permission("integrations.manage"))],
    session: Annotated[AsyncSession, Depends(get_db)],
):
    rows = (
        await session.execute(select(Integration).where(Integration.organization_id == ctx.organization_id))
    ).scalars().all()
    return [
        {
            "id": str(i.id),
            "connector_type": i.connector_type,
            "name": i.name,
            "status": i.status,
            "enabled": i.enabled,
            "last_sync_at": i.last_sync_at.isoformat() if i.last_sync_at else None,
            "last_error": i.last_error,
        }
        for i in rows
    ]


@router.get("/admin/health")
async def admin_health(ctx: Annotated[TenantContext, Depends(require_permission("admin.manage"))]):
    from engineering_copilot.config import get_settings

    s = get_settings()
    return {
        "env": s.app_env,
        "llm_provider": s.llm_provider,
        "embedding_provider": s.embedding_provider,
        "object_storage": s.object_storage_provider,
        "oidc_enabled": s.auth_oidc_enabled,
        "saml_enabled": s.auth_saml_enabled,
    }


def _eng(row: Any) -> dict[str, Any]:
    return {
        "id": str(row.id),
        "code": getattr(row, "code", None),
        "name": getattr(row, "name", None),
        "status": getattr(row, "status", None),
        "description": getattr(row, "description", None),
        "created_at": row.created_at.isoformat() if getattr(row, "created_at", None) else None,
    }
