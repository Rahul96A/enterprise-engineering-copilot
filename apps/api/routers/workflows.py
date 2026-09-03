from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from apps.api.deps import get_sync_db, require_permission
from apps.api.schemas import ApprovalDecision, TaskCreate, WorkflowStart, WorkflowTransition
from engineering_copilot.auth.context import TenantContext
from engineering_copilot.models import Approval, Task, WorkflowDefinition, WorkflowInstance, WorkflowVersion
from engineering_copilot.shared.errors import NotFound
from engineering_copilot.shared.ids import new_id
from engineering_copilot.workflow.engine import decide_approval, start_instance, transition

router = APIRouter(tags=["workflows"])


@router.get("/workflows")
def list_workflows(
    ctx: Annotated[TenantContext, Depends(require_permission("workflows.read"))],
    session: Annotated[Session, Depends(get_sync_db)],
):
    rows = (
        session.query(WorkflowDefinition)
        .filter(WorkflowDefinition.organization_id == ctx.organization_id)
        .all()
    )
    out = []
    for w in rows:
        ver = session.get(WorkflowVersion, w.current_version_id) if w.current_version_id else None
        out.append(
            {
                "id": str(w.id),
                "slug": w.slug,
                "name": w.name,
                "description": w.description,
                "version": ver.version if ver else None,
                "states": ver.states if ver else [],
                "transitions": ver.transitions if ver else [],
            }
        )
    return out


@router.get("/workflows/instances")
def list_instances(
    ctx: Annotated[TenantContext, Depends(require_permission("workflows.read"))],
    session: Annotated[Session, Depends(get_sync_db)],
):
    rows = (
        session.query(WorkflowInstance)
        .filter(WorkflowInstance.organization_id == ctx.organization_id)
        .order_by(WorkflowInstance.updated_at.desc())
        .all()
    )
    return [
        {
            "id": str(i.id),
            "title": i.title,
            "current_state": i.current_state,
            "status": i.status,
            "history": i.history,
            "product_id": str(i.product_id) if i.product_id else None,
        }
        for i in rows
    ]


@router.post("/workflows/instances", status_code=201)
def create_instance(
    body: WorkflowStart,
    ctx: Annotated[TenantContext, Depends(require_permission("workflows.execute"))],
    session: Annotated[Session, Depends(get_sync_db)],
):
    inst = start_instance(
        session, ctx, workflow_slug=body.workflow_slug, title=body.title, product_id=body.product_id, project_id=body.project_id
    )
    return {"id": str(inst.id), "current_state": inst.current_state, "title": inst.title}


@router.post("/workflows/instances/{instance_id}/transition")
def do_transition(
    instance_id: UUID,
    body: WorkflowTransition,
    ctx: Annotated[TenantContext, Depends(require_permission("workflows.execute"))],
    session: Annotated[Session, Depends(get_sync_db)],
):
    inst = transition(
        session, ctx, instance_id, body.target_state, comment=body.comment, approval_id=body.approval_id
    )
    return {"id": str(inst.id), "current_state": inst.current_state, "history": inst.history}


@router.get("/tasks")
def list_tasks(
    ctx: Annotated[TenantContext, Depends(require_permission("tasks.read"))],
    session: Annotated[Session, Depends(get_sync_db)],
    status: str | None = None,
):
    q = session.query(Task).filter(Task.organization_id == ctx.organization_id)
    if status:
        q = q.filter(Task.status == status)
    rows = q.order_by(Task.created_at.desc()).limit(200).all()
    return [
        {
            "id": str(t.id),
            "title": t.title,
            "description": t.description,
            "status": t.status,
            "priority": t.priority,
            "assignee_id": str(t.assignee_id) if t.assignee_id else None,
            "entity_type": t.entity_type,
            "entity_id": str(t.entity_id) if t.entity_id else None,
            "created_at": t.created_at.isoformat(),
        }
        for t in rows
    ]


@router.post("/tasks", status_code=201)
def create_task(
    body: TaskCreate,
    ctx: Annotated[TenantContext, Depends(require_permission("tasks.write"))],
    session: Annotated[Session, Depends(get_sync_db)],
):
    t = Task(
        id=new_id(),
        organization_id=ctx.organization_id,
        title=body.title,
        description=body.description,
        priority=body.priority,
        assignee_id=body.assignee_id,
        created_by_id=ctx.user_id,
        entity_type=body.entity_type,
        entity_id=body.entity_id,
    )
    session.add(t)
    session.flush()
    return {"id": str(t.id), "title": t.title, "status": t.status}


@router.post("/tasks/{task_id}/complete")
def complete_task(
    task_id: UUID,
    ctx: Annotated[TenantContext, Depends(require_permission("tasks.write"))],
    session: Annotated[Session, Depends(get_sync_db)],
):
    t = session.get(Task, task_id)
    if t is None or t.organization_id != ctx.organization_id:
        raise NotFound("Task not found")
    t.status = "done"
    session.flush()
    return {"id": str(t.id), "status": t.status}


@router.get("/approvals")
def list_approvals(
    ctx: Annotated[TenantContext, Depends(require_permission("workflows.execute"))],
    session: Annotated[Session, Depends(get_sync_db)],
    status: str = "pending",
):
    rows = (
        session.query(Approval)
        .filter(Approval.organization_id == ctx.organization_id, Approval.status == status)
        .order_by(Approval.created_at.desc())
        .all()
    )
    return [
        {
            "id": str(a.id),
            "resource_type": a.resource_type,
            "resource_id": str(a.resource_id),
            "action": a.action,
            "status": a.status,
            "payload": a.payload,
            "created_at": a.created_at.isoformat(),
        }
        for a in rows
    ]


@router.post("/approvals/{approval_id}/decide")
def decide(
    approval_id: UUID,
    body: ApprovalDecision,
    ctx: Annotated[TenantContext, Depends(require_permission("workflows.execute"))],
    session: Annotated[Session, Depends(get_sync_db)],
):
    rec = decide_approval(session, ctx, approval_id, decision=body.decision, comment=body.comment)
    return {"id": str(rec.id), "status": rec.status, "decided_at": rec.decided_at.isoformat() if rec.decided_at else None}
