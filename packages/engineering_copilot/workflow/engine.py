"""Server-side workflow engine. Transitions are validated; agents cannot skip guards."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session

from engineering_copilot.auth.context import TenantContext
from engineering_copilot.models import Approval, Task, WorkflowDefinition, WorkflowInstance, WorkflowVersion
from engineering_copilot.shared.errors import WorkflowError
from engineering_copilot.shared.ids import new_id
from engineering_copilot.shared.time import utcnow

ENGINEERING_LIFECYCLE: dict[str, Any] = {
    "slug": "engineering-lifecycle",
    "name": "Engineering Lifecycle",
    "description": "RFQ through support, with review gates.",
    "version": "1.0.0",
    "initial_state": "RFQ",
    "states": [
        {"id": "RFQ", "label": "RFQ"},
        {"id": "DISCOVERY", "label": "Discovery"},
        {"id": "REQUIREMENTS", "label": "Requirements"},
        {"id": "REQUIREMENT_REVIEW", "label": "Requirement Review", "requires_approval": True},
        {"id": "DESIGN", "label": "Design"},
        {"id": "DESIGN_REVIEW", "label": "Design Review", "requires_approval": True},
        {"id": "VALIDATION", "label": "Validation"},
        {"id": "RELEASE", "label": "Release", "requires_approval": True},
        {"id": "SUPPORT", "label": "Support"},
        {"id": "CLOSED", "label": "Closed"},
    ],
    "transitions": [
        {"from": "RFQ", "to": "DISCOVERY", "permission": "workflows.execute"},
        {"from": "DISCOVERY", "to": "REQUIREMENTS", "permission": "workflows.execute"},
        {"from": "REQUIREMENTS", "to": "REQUIREMENT_REVIEW", "permission": "workflows.execute"},
        {"from": "REQUIREMENT_REVIEW", "to": "DESIGN", "permission": "workflows.execute", "requires_approval": True},
        {"from": "REQUIREMENT_REVIEW", "to": "REQUIREMENTS", "permission": "workflows.execute"},
        {"from": "DESIGN", "to": "DESIGN_REVIEW", "permission": "workflows.execute"},
        {"from": "DESIGN_REVIEW", "to": "VALIDATION", "permission": "workflows.execute", "requires_approval": True},
        {"from": "DESIGN_REVIEW", "to": "DESIGN", "permission": "workflows.execute"},
        {"from": "VALIDATION", "to": "RELEASE", "permission": "workflows.execute"},
        {"from": "RELEASE", "to": "SUPPORT", "permission": "engineering_changes.approve", "requires_approval": True},
        {"from": "SUPPORT", "to": "CLOSED", "permission": "workflows.execute"},
    ],
    "approval_requirements": {
        "REQUIREMENT_REVIEW->DESIGN": "ENGINEERING_MANAGER",
        "DESIGN_REVIEW->VALIDATION": "ENGINEERING_MANAGER",
        "RELEASE->SUPPORT": "ENGINEERING_MANAGER",
    },
}


def start_instance(
    session: Session,
    ctx: TenantContext,
    *,
    workflow_slug: str,
    title: str,
    product_id: UUID | None = None,
    project_id: UUID | None = None,
    entity_type: str | None = None,
    entity_id: UUID | None = None,
) -> WorkflowInstance:
    ctx.require("workflows.execute")
    wf = (
        session.query(WorkflowDefinition)
        .filter(
            WorkflowDefinition.organization_id == ctx.organization_id,
            WorkflowDefinition.slug == workflow_slug,
            WorkflowDefinition.enabled.is_(True),
        )
        .first()
    )
    if wf is None:
        raise WorkflowError(f"Unknown workflow: {workflow_slug}")
    version = session.get(WorkflowVersion, wf.current_version_id) if wf.current_version_id else None
    if version is None:
        version = (
            session.query(WorkflowVersion)
            .filter(WorkflowVersion.workflow_id == wf.id)
            .order_by(WorkflowVersion.created_at.desc())
            .first()
        )
    if version is None:
        raise WorkflowError("Workflow version missing")
    inst = WorkflowInstance(
        id=new_id(),
        organization_id=ctx.organization_id,
        workflow_id=wf.id,
        workflow_version_id=version.id,
        title=title,
        current_state=version.initial_state,
        product_id=product_id,
        project_id=project_id,
        entity_type=entity_type,
        entity_id=entity_id,
        owner_id=ctx.user_id,
        history=[{"state": version.initial_state, "at": utcnow().isoformat(), "actor": str(ctx.user_id)}],
        status="open",
    )
    session.add(inst)
    session.flush()
    return inst


def transition(
    session: Session,
    ctx: TenantContext,
    instance_id: UUID,
    target_state: str,
    *,
    comment: str | None = None,
    approval_id: UUID | None = None,
) -> WorkflowInstance:
    ctx.require("workflows.execute")
    inst = session.get(WorkflowInstance, instance_id)
    if inst is None or inst.organization_id != ctx.organization_id:
        raise WorkflowError("Workflow instance not found")
    version = session.get(WorkflowVersion, inst.workflow_version_id)
    if version is None:
        raise WorkflowError("Workflow version missing")
    allowed = [
        t
        for t in (version.transitions or [])
        if t.get("from") == inst.current_state and t.get("to") == target_state
    ]
    if not allowed:
        raise WorkflowError(f"Transition {inst.current_state} → {target_state} is not allowed")
    spec = allowed[0]
    perm = spec.get("permission")
    if perm:
        ctx.require(perm)
    if spec.get("requires_approval"):
        if approval_id:
            rec = session.get(Approval, approval_id)
            if rec is None or rec.status != "approved" or rec.organization_id != ctx.organization_id:
                raise WorkflowError("Valid approval is required for this transition")
        else:
            rec = Approval(
                id=new_id(),
                organization_id=ctx.organization_id,
                resource_type="workflow_instance",
                resource_id=inst.id,
                action=f"{inst.current_state}->{target_state}",
                status="pending",
                requested_by_id=ctx.user_id,
                workflow_instance_id=inst.id,
                payload={"comment": comment},
            )
            session.add(rec)
            session.add(
                Task(
                    organization_id=ctx.organization_id,
                    title=f"Approve transition to {target_state}",
                    description=comment or "",
                    status="open",
                    priority="high",
                    created_by_id=ctx.user_id,
                    workflow_instance_id=inst.id,
                    extra={"approval_id": str(rec.id)},
                )
            )
            session.flush()
            raise WorkflowError("Approval required", details={"approval_id": str(rec.id), "status": "pending"})
    from_state = inst.current_state
    inst.current_state = target_state
    hist = list(inst.history or [])
    hist.append(
        {
            "from": from_state,
            "to": target_state,
            "at": utcnow().isoformat(),
            "actor": str(ctx.user_id),
            "comment": comment,
        }
    )
    inst.history = hist
    if target_state == "CLOSED":
        inst.status = "closed"
    session.flush()
    return inst


def decide_approval(
    session: Session,
    ctx: TenantContext,
    approval_id: UUID,
    *,
    decision: str,
    comment: str | None = None,
) -> Approval:
    if decision not in {"approved", "rejected", "escalated"}:
        raise WorkflowError("Decision must be approved, rejected, or escalated")
    rec = session.get(Approval, approval_id)
    if rec is None or rec.organization_id != ctx.organization_id:
        raise WorkflowError("Approval not found")
    # Approving released-data mutations requires manager-level permission
    if rec.action.endswith("RELEASE->SUPPORT") or rec.resource_type in {"eco", "document_revision"}:
        ctx.require("engineering_changes.approve")
    elif not (ctx.has("workflows.execute") or ctx.has("admin.manage")):
        ctx.require("workflows.execute")
    rec.status = decision
    rec.decided_by_id = ctx.user_id
    rec.decided_at = utcnow()
    rec.comment = comment
    session.flush()
    from engineering_copilot.observability.metrics import metrics

    metrics.human_approvals.labels(decision).inc()
    if decision == "approved" and rec.workflow_instance_id and "->" in rec.action:
        target = rec.action.split("->", 1)[1]
        try:
            transition(session, ctx, rec.workflow_instance_id, target, comment=comment, approval_id=rec.id)
        except WorkflowError:
            pass
    return rec
