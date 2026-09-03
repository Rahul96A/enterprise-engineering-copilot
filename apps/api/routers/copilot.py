from __future__ import annotations

import json
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session

from apps.api.deps import get_db, get_sync_db, require_permission
from apps.api.schemas import AgentRunRequest, ConversationCreate, MessageCreate
from engineering_copilot.agents.runtime import append_conversation_turn, run_agent, stream_agent
from engineering_copilot.auth.context import TenantContext
from engineering_copilot.models import AgentDefinition, AgentRun, AgentVersion, Conversation, ConversationMessage
from engineering_copilot.shared.errors import NotFound
from engineering_copilot.shared.ids import new_id

router = APIRouter(tags=["copilot"])


@router.get("/agents")
async def list_agents(
    ctx: Annotated[TenantContext, Depends(require_permission("agents.execute"))],
    session: Annotated[AsyncSession, Depends(get_db)],
):
    rows = (
        await session.execute(
            select(AgentDefinition).where(
                AgentDefinition.organization_id == ctx.organization_id, AgentDefinition.enabled.is_(True)
            )
        )
    ).scalars().all()
    out = []
    for a in rows:
        version = await session.get(AgentVersion, a.current_version_id) if a.current_version_id else None
        out.append(
            {
                "id": str(a.id),
                "slug": a.slug,
                "name": a.name,
                "description": a.description,
                "icon": a.icon,
                "version": version.version if version else None,
                "tools": version.tools if version else [],
            }
        )
    return out


@router.post("/agent-runs")
def create_run(
    body: AgentRunRequest,
    ctx: Annotated[TenantContext, Depends(require_permission("agents.execute"))],
    session: Annotated[Session, Depends(get_sync_db)],
):
    filters = {"product_id": body.product_id} if body.product_id else None
    run = run_agent(
        session,
        ctx,
        agent_slug=body.agent_slug,
        user_text=body.input,
        conversation_id=body.conversation_id,
        filters=filters,
    )
    return _run_out(run, session)


@router.get("/agent-runs/{run_id}")
def get_run(
    run_id: UUID,
    ctx: Annotated[TenantContext, Depends(require_permission("agents.execute"))],
    session: Annotated[Session, Depends(get_sync_db)],
):
    run = session.get(AgentRun, run_id)
    if run is None or run.organization_id != ctx.organization_id:
        raise NotFound("Run not found")
    return _run_out(run, session)


@router.get("/conversations")
def list_conversations(
    ctx: Annotated[TenantContext, Depends(require_permission("conversations.read"))],
    session: Annotated[Session, Depends(get_sync_db)],
):
    rows = (
        session.query(Conversation)
        .filter(Conversation.organization_id == ctx.organization_id, Conversation.user_id == ctx.user_id)
        .order_by(Conversation.updated_at.desc())
        .limit(50)
        .all()
    )
    return [
        {
            "id": str(c.id),
            "title": c.title,
            "agent_id": str(c.agent_id) if c.agent_id else None,
            "status": c.status,
            "updated_at": c.updated_at.isoformat(),
        }
        for c in rows
    ]


@router.post("/conversations", status_code=201)
def create_conversation(
    body: ConversationCreate,
    ctx: Annotated[TenantContext, Depends(require_permission("conversations.write"))],
    session: Annotated[Session, Depends(get_sync_db)],
):
    agent = (
        session.query(AgentDefinition)
        .filter(AgentDefinition.organization_id == ctx.organization_id, AgentDefinition.slug == body.agent_slug)
        .first()
    )
    conv = Conversation(
        id=new_id(),
        organization_id=ctx.organization_id,
        user_id=ctx.user_id,
        agent_id=agent.id if agent else None,
        agent_version_id=agent.current_version_id if agent else None,
        title=body.title or "New conversation",
        product_id=body.product_id,
        project_id=body.project_id,
        entity_type=body.entity_type,
        entity_id=body.entity_id,
    )
    session.add(conv)
    session.flush()
    return {"id": str(conv.id), "title": conv.title, "agent_slug": body.agent_slug}


@router.get("/conversations/{conversation_id}")
def conversation_detail(
    conversation_id: UUID,
    ctx: Annotated[TenantContext, Depends(require_permission("conversations.read"))],
    session: Annotated[Session, Depends(get_sync_db)],
):
    conv = session.get(Conversation, conversation_id)
    if conv is None or conv.organization_id != ctx.organization_id or conv.user_id != ctx.user_id:
        raise NotFound("Conversation not found")
    msgs = (
        session.query(ConversationMessage)
        .filter(ConversationMessage.conversation_id == conv.id)
        .order_by(ConversationMessage.created_at.asc())
        .all()
    )
    return {
        "id": str(conv.id),
        "title": conv.title,
        "messages": [
            {
                "id": str(m.id),
                "role": m.role,
                "content": m.content,
                "created_at": m.created_at.isoformat(),
                "extra": m.extra,
                "feedback": m.feedback,
            }
            for m in msgs
        ],
    }


@router.post("/conversations/{conversation_id}/messages")
def send_message(
    conversation_id: UUID,
    body: MessageCreate,
    ctx: Annotated[TenantContext, Depends(require_permission("conversations.write"))],
    session: Annotated[Session, Depends(get_sync_db)],
):
    conv = session.get(Conversation, conversation_id)
    if conv is None or conv.organization_id != ctx.organization_id or conv.user_id != ctx.user_id:
        raise NotFound("Conversation not found")
    slug = body.agent_slug
    if not slug and conv.agent_id:
        agent = session.get(AgentDefinition, conv.agent_id)
        slug = agent.slug if agent else "document-intelligence"
    slug = slug or "document-intelligence"
    run = run_agent(session, ctx, agent_slug=slug, user_text=body.content, conversation_id=conv.id)
    append_conversation_turn(session, ctx, conv, body.content, run)
    session.flush()
    return {"run": _run_out(run, session)}


@router.post("/conversations/{conversation_id}/stream")
def stream_message(
    conversation_id: UUID,
    body: MessageCreate,
    ctx: Annotated[TenantContext, Depends(require_permission("conversations.write"))],
    session: Annotated[Session, Depends(get_sync_db)],
):
    conv = session.get(Conversation, conversation_id)
    if conv is None or conv.organization_id != ctx.organization_id:
        raise NotFound("Conversation not found")
    slug = body.agent_slug or "document-intelligence"

    def gen():
        for event in stream_agent(session, ctx, agent_slug=slug, user_text=body.content, conversation_id=conv.id):
            yield f"event: {event['event']}\ndata: {json.dumps(event['data'])}\n\n"

    return StreamingResponse(gen(), media_type="text/event-stream")


@router.post("/conversations/{conversation_id}/messages/{message_id}/feedback")
def feedback(
    conversation_id: UUID,
    message_id: UUID,
    ctx: Annotated[TenantContext, Depends(require_permission("conversations.write"))],
    session: Annotated[Session, Depends(get_sync_db)],
    rating: str = "up",
):
    msg = session.get(ConversationMessage, message_id)
    if msg is None or msg.organization_id != ctx.organization_id:
        raise NotFound("Message not found")
    if rating not in {"up", "down"}:
        rating = "up"
    msg.feedback = rating
    session.flush()
    return {"ok": True, "feedback": rating}


@router.get("/conversations/{conversation_id}/export")
def export_conversation(
    conversation_id: UUID,
    ctx: Annotated[TenantContext, Depends(require_permission("conversations.read"))],
    session: Annotated[Session, Depends(get_sync_db)],
):
    return conversation_detail(conversation_id, ctx, session)


def _run_out(run: AgentRun, session: Session) -> dict:
    from engineering_copilot.models import ToolCallRecord

    tools = (
        session.query(ToolCallRecord)
        .filter(ToolCallRecord.agent_run_id == run.id)
        .order_by(ToolCallRecord.created_at.asc())
        .all()
    )
    return {
        "id": str(run.id),
        "status": run.status,
        "input": run.input_text,
        "output_text": run.output_text,
        "output": run.output_json,
        "sources": run.retrieved_sources,
        "citation_coverage": run.citation_coverage,
        "model": run.model,
        "latency_ms": run.latency_ms,
        "approval_state": run.approval_state,
        "error": run.error,
        "agent_version": run.prompt_version,
        "tools": [
            {
                "name": t.tool_name,
                "status": t.status,
                "arguments": t.arguments,
                "result": t.result,
                "latency_ms": t.latency_ms,
                "authorized": t.authorized,
            }
            for t in tools
        ],
    }
