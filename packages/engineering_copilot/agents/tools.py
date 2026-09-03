"""Authorized, logged, validated agent tools. LLM never grants its own permissions."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Callable
from uuid import UUID

from sqlalchemy.orm import Session

from engineering_copilot.auth.context import TenantContext
from engineering_copilot.knowledge.service import timeline_events, trace
from engineering_copilot.models import (
    Approval,
    CustomerTicket,
    Document,
    DocumentRevision,
    ECO,
    Failure,
    NCR,
    Requirement,
    Task,
)
from engineering_copilot.retrieval.hybrid import hybrid_search
from engineering_copilot.shared.errors import PermissionDenied, ValidationError
from engineering_copilot.shared.ids import new_id
from engineering_copilot.shared.time import utcnow


@dataclass
class Tool:
    name: str
    description: str
    parameters: dict[str, Any]
    permission: str | None
    mutating: bool
    requires_approval: bool
    handler: Callable[..., dict[str, Any]]

    def spec(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "parameters": self.parameters,
        }


def _str(params: dict[str, Any], key: str, default: str | None = None) -> str | None:
    val = params.get(key, default)
    return str(val) if val is not None else default


def search_documents(session: Session, ctx: TenantContext, params: dict[str, Any]) -> dict[str, Any]:
    ctx.require("search.read")
    query = _str(params, "query") or ""
    if not query.strip():
        raise ValidationError("query is required")
    hits = hybrid_search(session, ctx, query, limit=int(params.get("limit", 8)))
    return {"hits": [h.citation() | {"text": h.text[:1200]} for h in hits]}


def get_document(session: Session, ctx: TenantContext, params: dict[str, Any]) -> dict[str, Any]:
    ctx.require("documents.read")
    doc_id = UUID(str(params["document_id"]))
    doc = session.get(Document, doc_id)
    if doc is None or doc.organization_id != ctx.organization_id:
        raise PermissionDenied("Document not found")
    rev = session.get(DocumentRevision, doc.current_revision_id) if doc.current_revision_id else None
    return {
        "id": str(doc.id),
        "title": doc.title,
        "status": doc.status,
        "classification": doc.classification,
        "revision": None
        if rev is None
        else {
            "id": str(rev.id),
            "revision_code": rev.revision_code,
            "version_number": rev.version_number,
            "status": rev.status,
            "summary": rev.summary,
            "page_count": rev.page_count,
        },
    }


def get_document_revision(session: Session, ctx: TenantContext, params: dict[str, Any]) -> dict[str, Any]:
    ctx.require("documents.read")
    rev = session.get(DocumentRevision, UUID(str(params["revision_id"])))
    if rev is None or rev.organization_id != ctx.organization_id:
        raise PermissionDenied("Revision not found")
    return {
        "id": str(rev.id),
        "document_id": str(rev.document_id),
        "revision_code": rev.revision_code,
        "version_number": rev.version_number,
        "status": rev.status,
        "summary": rev.summary,
        "extracted_text": (rev.extracted_text or "")[:8000],
        "checksum": rev.checksum_sha256,
        "supersedes_revision_id": str(rev.supersedes_revision_id) if rev.supersedes_revision_id else None,
    }


def compare_revisions(session: Session, ctx: TenantContext, params: dict[str, Any]) -> dict[str, Any]:
    ctx.require("documents.read")
    a = session.get(DocumentRevision, UUID(str(params["revision_a_id"])))
    b = session.get(DocumentRevision, UUID(str(params["revision_b_id"])))
    if not a or not b or a.organization_id != ctx.organization_id or b.organization_id != ctx.organization_id:
        raise PermissionDenied("Revision not found")
    text_a = (a.extracted_text or "").splitlines()
    text_b = (b.extracted_text or "").splitlines()
    sa, sb = set(text_a), set(text_b)
    added = list(sb - sa)[:40]
    removed = list(sa - sb)[:40]
    return {
        "revision_a": {"id": str(a.id), "code": a.revision_code, "checksum": a.checksum_sha256},
        "revision_b": {"id": str(b.id), "code": b.revision_code, "checksum": b.checksum_sha256},
        "added_lines": added,
        "removed_lines": removed,
        "note": "Textual/metadata comparison only. No CAD geometric analysis was performed.",
    }


def search_entities(session: Session, ctx: TenantContext, params: dict[str, Any]) -> dict[str, Any]:
    ctx.require("knowledge.read")
    from engineering_copilot.knowledge.graph import PostgresGraphStore

    store = PostgresGraphStore(session)
    types = params.get("entity_types")
    nodes = store.search(ctx.organization_id, str(params.get("query", "")), entity_types=types, limit=20)
    return {
        "entities": [
            {"id": str(n.id), "type": n.entity_type, "code": n.code, "name": n.name, "status": n.status, "summary": n.summary}
            for n in nodes
        ]
    }


def get_entity(session: Session, ctx: TenantContext, params: dict[str, Any]) -> dict[str, Any]:
    ctx.require("knowledge.read")
    payload = trace(
        session,
        ctx.organization_id,
        code=params.get("code"),
        entity_id=UUID(params["entity_id"]) if params.get("entity_id") else None,
        entity_type=params.get("entity_type"),
        depth=int(params.get("depth", 2)),
    )
    return payload


def get_relationships(session: Session, ctx: TenantContext, params: dict[str, Any]) -> dict[str, Any]:
    return get_entity(session, ctx, {**params, "depth": int(params.get("depth", 1))})


def _trace_typed(session: Session, ctx: TenantContext, params: dict[str, Any], depth: int = 3) -> dict[str, Any]:
    ctx.require("knowledge.read")
    code = params.get("code") or params.get("query")
    return trace(session, ctx.organization_id, code=code, entity_type=params.get("entity_type"), depth=depth)


def trace_requirement(session: Session, ctx: TenantContext, params: dict[str, Any]) -> dict[str, Any]:
    return _trace_typed(session, ctx, {**params, "entity_type": params.get("entity_type", "requirement")}, 4)


def trace_component(session: Session, ctx: TenantContext, params: dict[str, Any]) -> dict[str, Any]:
    return _trace_typed(session, ctx, {**params, "entity_type": "component"}, 3)


def trace_product(session: Session, ctx: TenantContext, params: dict[str, Any]) -> dict[str, Any]:
    return _trace_typed(session, ctx, {**params, "entity_type": "product"}, 3)


def find_affected_requirements(session: Session, ctx: TenantContext, params: dict[str, Any]) -> dict[str, Any]:
    payload = _trace_typed(session, ctx, params, 5)
    reqs = [n for n in payload.get("nodes", []) if n.get("entity_type") == "requirement"]
    return {"requirements": reqs, "origin": payload.get("origin")}


def find_related_failures(session: Session, ctx: TenantContext, params: dict[str, Any]) -> dict[str, Any]:
    payload = _trace_typed(session, ctx, params, 4)
    return {"failures": [n for n in payload.get("nodes", []) if n.get("entity_type") == "failure"]}


def find_related_NCRs(session: Session, ctx: TenantContext, params: dict[str, Any]) -> dict[str, Any]:
    payload = _trace_typed(session, ctx, params, 4)
    return {"ncrs": [n for n in payload.get("nodes", []) if n.get("entity_type") == "ncr"]}


def find_related_ECOs(session: Session, ctx: TenantContext, params: dict[str, Any]) -> dict[str, Any]:
    payload = _trace_typed(session, ctx, params, 4)
    return {"ecos": [n for n in payload.get("nodes", []) if n.get("entity_type") == "eco"]}


def find_customer_tickets(session: Session, ctx: TenantContext, params: dict[str, Any]) -> dict[str, Any]:
    ctx.require("support.read")
    payload = _trace_typed(session, ctx, params, 4)
    return {"tickets": [n for n in payload.get("nodes", []) if n.get("entity_type") == "customer_ticket"]}


def find_related_documents(session: Session, ctx: TenantContext, params: dict[str, Any]) -> dict[str, Any]:
    payload = _trace_typed(session, ctx, params, 3)
    return {"documents": [n for n in payload.get("nodes", []) if n.get("entity_type") == "document"]}


def find_customer_history(session: Session, ctx: TenantContext, params: dict[str, Any]) -> dict[str, Any]:
    payload = _trace_typed(session, ctx, {**params, "entity_type": "customer"}, 4)
    return payload


def find_revision_history(session: Session, ctx: TenantContext, params: dict[str, Any]) -> dict[str, Any]:
    payload = _trace_typed(session, ctx, params, 3)
    revs = [n for n in payload.get("nodes", []) if n.get("entity_type") in {"drawing_revision", "document"}]
    return {"revisions": revs, "timeline": timeline_events(session, ctx.organization_id, str(params.get("code", "")))}


def create_task(session: Session, ctx: TenantContext, params: dict[str, Any]) -> dict[str, Any]:
    ctx.require("tasks.write")
    task = Task(
        id=new_id(),
        organization_id=ctx.organization_id,
        title=str(params.get("title") or "Agent task")[:255],
        description=str(params.get("description") or ""),
        status="open",
        priority=str(params.get("priority") or "medium"),
        created_by_id=ctx.user_id,
        entity_type=params.get("entity_type"),
        entity_id=UUID(params["entity_id"]) if params.get("entity_id") else None,
    )
    session.add(task)
    session.flush()
    return {"task_id": str(task.id), "status": task.status, "title": task.title}


def create_review(session: Session, ctx: TenantContext, params: dict[str, Any]) -> dict[str, Any]:
    ctx.require("tasks.write")
    task = Task(
        id=new_id(),
        organization_id=ctx.organization_id,
        title=f"Review: {params.get('title', 'engineering finding')}"[:255],
        description=str(params.get("description") or ""),
        status="open",
        priority="high",
        created_by_id=ctx.user_id,
        extra={"kind": "review", "findings": params.get("findings")},
    )
    session.add(task)
    session.flush()
    return {"task_id": str(task.id), "kind": "review"}


def request_approval(session: Session, ctx: TenantContext, params: dict[str, Any]) -> dict[str, Any]:
    ctx.require("tasks.write")
    approval = Approval(
        id=new_id(),
        organization_id=ctx.organization_id,
        resource_type=str(params.get("resource_type") or "agent_action"),
        resource_id=UUID(params["resource_id"]) if params.get("resource_id") else new_id(),
        action=str(params.get("action") or "execute"),
        status="pending",
        requested_by_id=ctx.user_id,
        payload={"rationale": params.get("rationale"), "details": params.get("details")},
    )
    session.add(approval)
    session.flush()
    return {"approval_id": str(approval.id), "status": "pending"}


def update_workflow(session: Session, ctx: TenantContext, params: dict[str, Any]) -> dict[str, Any]:
    ctx.require("workflows.execute")
    from engineering_copilot.workflow.engine import transition

    instance_id = UUID(str(params["instance_id"]))
    target = str(params["target_state"])
    inst = transition(session, ctx, instance_id, target, comment=params.get("comment"))
    return {"instance_id": str(inst.id), "current_state": inst.current_state}


def list_requirements(session: Session, ctx: TenantContext, params: dict[str, Any]) -> dict[str, Any]:
    ctx.require("requirements.read")
    q = session.query(Requirement).filter(Requirement.organization_id == ctx.organization_id)
    if params.get("product_id"):
        q = q.filter(Requirement.product_id == UUID(str(params["product_id"])))
    rows = q.limit(50).all()
    return {
        "requirements": [
            {
                "id": str(r.id),
                "code": r.code,
                "name": r.name,
                "statement": r.statement,
                "status": r.status,
                "priority": r.priority,
                "ambiguity_flags": r.ambiguity_flags,
            }
            for r in rows
        ]
    }


def list_ncrs(session: Session, ctx: TenantContext, params: dict[str, Any]) -> dict[str, Any]:
    ctx.require("quality.read")
    q = session.query(NCR).filter(NCR.organization_id == ctx.organization_id)
    if params.get("code"):
        q = q.filter(NCR.code == str(params["code"]))
    rows = q.limit(50).all()
    return {
        "ncrs": [
            {
                "id": str(n.id),
                "code": n.code,
                "name": n.name,
                "summary": n.summary,
                "severity": n.severity,
                "status": n.status,
            }
            for n in rows
        ]
    }


def get_eco(session: Session, ctx: TenantContext, params: dict[str, Any]) -> dict[str, Any]:
    ctx.require("engineering_changes.read")
    q = session.query(ECO).filter(ECO.organization_id == ctx.organization_id)
    if params.get("code"):
        q = q.filter(ECO.code == str(params["code"]))
    eco = q.first()
    if not eco:
        return {"eco": None}
    return {
        "eco": {
            "id": str(eco.id),
            "code": eco.code,
            "name": eco.name,
            "reason": eco.reason,
            "proposed_change": eco.proposed_change,
            "impact_summary": eco.impact_summary,
            "status": eco.status,
        }
    }


def get_ticket(session: Session, ctx: TenantContext, params: dict[str, Any]) -> dict[str, Any]:
    ctx.require("support.read")
    q = session.query(CustomerTicket).filter(CustomerTicket.organization_id == ctx.organization_id)
    if params.get("code"):
        q = q.filter(CustomerTicket.code == str(params["code"]))
    t = q.first()
    if not t:
        return {"ticket": None}
    return {
        "ticket": {
            "id": str(t.id),
            "code": t.code,
            "name": t.name,
            "body": t.body,
            "severity": t.severity,
            "status": t.status,
        }
    }


TOOL_HANDLERS: dict[str, Callable[..., dict[str, Any]]] = {
    "search_documents": search_documents,
    "get_document": get_document,
    "get_document_revision": get_document_revision,
    "compare_revisions": compare_revisions,
    "search_entities": search_entities,
    "get_entity": get_entity,
    "get_relationships": get_relationships,
    "trace_requirement": trace_requirement,
    "trace_component": trace_component,
    "trace_product": trace_product,
    "find_affected_requirements": find_affected_requirements,
    "find_related_failures": find_related_failures,
    "find_related_NCRs": find_related_NCRs,
    "find_related_ECOs": find_related_ECOs,
    "find_customer_tickets": find_customer_tickets,
    "find_related_documents": find_related_documents,
    "find_customer_history": find_customer_history,
    "find_revision_history": find_revision_history,
    "create_task": create_task,
    "create_review": create_review,
    "request_approval": request_approval,
    "update_workflow": update_workflow,
    "list_requirements": list_requirements,
    "list_ncrs": list_ncrs,
    "get_eco": get_eco,
    "get_ticket": get_ticket,
}


TOOL_META: dict[str, dict[str, Any]] = {
    "search_documents": {"permission": "search.read", "mutating": False, "approval": False},
    "get_document": {"permission": "documents.read", "mutating": False, "approval": False},
    "get_document_revision": {"permission": "documents.read", "mutating": False, "approval": False},
    "compare_revisions": {"permission": "documents.read", "mutating": False, "approval": False},
    "search_entities": {"permission": "knowledge.read", "mutating": False, "approval": False},
    "get_entity": {"permission": "knowledge.read", "mutating": False, "approval": False},
    "get_relationships": {"permission": "knowledge.read", "mutating": False, "approval": False},
    "trace_requirement": {"permission": "knowledge.read", "mutating": False, "approval": False},
    "trace_component": {"permission": "knowledge.read", "mutating": False, "approval": False},
    "trace_product": {"permission": "knowledge.read", "mutating": False, "approval": False},
    "find_affected_requirements": {"permission": "knowledge.read", "mutating": False, "approval": False},
    "find_related_failures": {"permission": "quality.read", "mutating": False, "approval": False},
    "find_related_NCRs": {"permission": "quality.read", "mutating": False, "approval": False},
    "find_related_ECOs": {"permission": "engineering_changes.read", "mutating": False, "approval": False},
    "find_customer_tickets": {"permission": "support.read", "mutating": False, "approval": False},
    "find_related_documents": {"permission": "documents.read", "mutating": False, "approval": False},
    "find_customer_history": {"permission": "knowledge.read", "mutating": False, "approval": False},
    "find_revision_history": {"permission": "knowledge.read", "mutating": False, "approval": False},
    "create_task": {"permission": "tasks.write", "mutating": True, "approval": False},
    "create_review": {"permission": "tasks.write", "mutating": True, "approval": False},
    "request_approval": {"permission": "tasks.write", "mutating": True, "approval": False},
    "update_workflow": {"permission": "workflows.execute", "mutating": True, "approval": True},
    "list_requirements": {"permission": "requirements.read", "mutating": False, "approval": False},
    "list_ncrs": {"permission": "quality.read", "mutating": False, "approval": False},
    "get_eco": {"permission": "engineering_changes.read", "mutating": False, "approval": False},
    "get_ticket": {"permission": "support.read", "mutating": False, "approval": False},
}


def json_schema_for(name: str) -> dict[str, Any]:
    common = {
        "query": {"type": "string"},
        "code": {"type": "string"},
        "limit": {"type": "integer"},
        "entity_type": {"type": "string"},
        "entity_id": {"type": "string"},
        "depth": {"type": "integer"},
    }
    specific: dict[str, dict[str, Any]] = {
        "get_document": {"document_id": {"type": "string"}},
        "get_document_revision": {"revision_id": {"type": "string"}},
        "compare_revisions": {"revision_a_id": {"type": "string"}, "revision_b_id": {"type": "string"}},
        "create_task": {"title": {"type": "string"}, "description": {"type": "string"}, "priority": {"type": "string"}},
        "create_review": {"title": {"type": "string"}, "description": {"type": "string"}, "findings": {"type": "object"}},
        "request_approval": {
            "resource_type": {"type": "string"},
            "resource_id": {"type": "string"},
            "action": {"type": "string"},
            "rationale": {"type": "string"},
        },
        "update_workflow": {
            "instance_id": {"type": "string"},
            "target_state": {"type": "string"},
            "comment": {"type": "string"},
        },
    }
    props = {**common, **specific.get(name, {})}
    return {"type": "object", "properties": props, "additionalProperties": True}


def tool_specs(names: list[str] | None = None) -> list[dict[str, Any]]:
    selected = names or list(TOOL_HANDLERS)
    out = []
    for name in selected:
        if name not in TOOL_HANDLERS:
            continue
        out.append(
            {
                "name": name,
                "description": TOOL_HANDLERS[name].__doc__ or name.replace("_", " "),
                "parameters": json_schema_for(name),
            }
        )
    return out


def execute_tool(session: Session, ctx: TenantContext, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    if name not in TOOL_HANDLERS:
        raise ValidationError(f"Unknown tool: {name}")
    meta = TOOL_META.get(name, {})
    perm = meta.get("permission")
    if perm:
        ctx.require(perm)
    if meta.get("approval") and meta.get("mutating"):
        # High-impact tools must go through approval unless already approved in arguments
        if arguments.get("_approved") is not True:
            rec = request_approval(
                session,
                ctx,
                {
                    "resource_type": "tool_call",
                    "action": name,
                    "rationale": arguments.get("comment") or "Agent requested workflow mutation",
                    "details": arguments,
                },
            )
            return {"status": "approval_required", "approval": rec, "executed": False}
    result = TOOL_HANDLERS[name](session, ctx, arguments)
    return {"status": "ok", "executed": True, "result": result}
