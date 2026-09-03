"""Agent runtime: plan → retrieve → tools → validate → evidence → respond → audit.

The LLM reasons over controlled context and authorized tools. Business rules live in code.
"""

from __future__ import annotations

import json
import time
from typing import Any, Iterator
from uuid import UUID

from sqlalchemy.orm import Session

from engineering_copilot.ai.factory import get_fallback_llm, get_llm_provider
from engineering_copilot.ai.interfaces import ChatMessage, ToolSpec
from engineering_copilot.ai.prompt_layers import layered_messages
from engineering_copilot.agents.tools import TOOL_META, execute_tool, json_schema_for, tool_specs
from engineering_copilot.auth.context import TenantContext
from engineering_copilot.models import (
    AgentDefinition,
    AgentRun,
    AgentVersion,
    AuditEvent,
    Citation,
    Conversation,
    ConversationMessage,
    LLMUsage,
    ToolCallRecord,
)
from engineering_copilot.observability.logging import get_logger
from engineering_copilot.observability.metrics import metrics
from engineering_copilot.retrieval.hybrid import hybrid_search
from engineering_copilot.shared.errors import PermissionDenied, ProviderUnavailable, QuotaExceeded
from engineering_copilot.shared.ids import new_id
from engineering_copilot.shared.time import utcnow

log = get_logger(__name__)

GROUNDED_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "summary": {"type": "string"},
        "claims": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "claim": {"type": "string"},
                    "confidence": {"type": "number"},
                    "insufficient_evidence": {"type": "boolean"},
                    "evidence": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "document_id": {"type": "string"},
                                "revision": {"type": "string"},
                                "page": {"type": "number"},
                                "section": {"type": "string"},
                                "chunk_id": {"type": "string"},
                                "entity_code": {"type": "string"},
                            },
                        },
                    },
                },
                "required": ["claim", "confidence"],
            },
        },
        "entities": {"type": "array"},
        "recommended_actions": {"type": "array", "items": {"type": "string"}},
        "approval_required": {"type": "boolean"},
    },
    "required": ["summary", "claims"],
}


def run_agent(
    session: Session,
    ctx: TenantContext,
    *,
    agent_slug: str,
    user_text: str,
    conversation_id: UUID | None = None,
    filters: dict[str, Any] | None = None,
) -> AgentRun:
    ctx.require("agents.execute")
    agent, version = _load_agent(session, ctx.organization_id, agent_slug)
    _check_quota(session, ctx)
    run = AgentRun(
        id=new_id(),
        organization_id=ctx.organization_id,
        agent_id=agent.id,
        agent_version_id=version.id,
        conversation_id=conversation_id,
        user_id=ctx.user_id,
        status="running",
        input_text=user_text,
        model=version.model_override,
        prompt_version=version.version,
        started_at=utcnow(),
        plan=[{"step": "retrieve"}, {"step": "tools"}, {"step": "generate"}],
    )
    session.add(run)
    session.flush()

    t0 = time.perf_counter()
    retrieved_blobs: list[tuple[str, str]] = []
    allowed_chunk_ids: set[str] = set()
    allowed_entity_codes: set[str] = set()
    try:
        hits = hybrid_search(session, ctx, user_text, filters=filters, limit=8)
        run.retrieved_sources = [h.citation() for h in hits]
        for h in hits:
            retrieved_blobs.append(
                (
                    f"document={h.document_id} rev={h.revision_code} page={h.page} chunk={h.chunk_id}",
                    h.text,
                )
            )
            allowed_chunk_ids.add(str(h.chunk_id))
            allowed_chunk_ids.add(str(h.document_id))
        history = _history(session, conversation_id) if conversation_id else []
        tool_names = list(version.tools or [])
        specs = [
            ToolSpec(name=s["name"], description=s["description"], parameters=s["parameters"])
            for s in tool_specs(tool_names)
        ]

        messages = layered_messages(
            agent_instructions=version.system_prompt,
            user_content=user_text,
            retrieved=retrieved_blobs,
            history=history,
        )
        llm = _llm_or_fallback(version.model_override)
        tool_results: list[tuple[str, str]] = []
        calls = 0
        result = llm.chat(
            messages,
            tools=specs or None,
            json_schema=GROUNDED_SCHEMA,
            temperature=0.1,
            model=version.model_override,
        )
        while result.tool_calls and calls < version.max_tool_calls:
            for tc in result.tool_calls:
                calls += 1
                rec = _invoke_tool(session, ctx, run, tc.name, tc.arguments)
                tool_results.append((tc.name, json.dumps(rec.result or {"error": rec.error})[:6000]))
                _collect_codes(rec.result, allowed_entity_codes)
            messages = layered_messages(
                agent_instructions=version.system_prompt,
                user_content=user_text,
                retrieved=retrieved_blobs,
                tool_results=tool_results,
                history=history,
            )
            result = llm.chat(
                messages,
                tools=specs or None,
                json_schema=GROUNDED_SCHEMA,
                temperature=0.1,
                model=version.model_override,
            )

        parsed = _parse_output(result.text)
        parsed = _validate_citations(parsed, allowed_chunk_ids, allowed_entity_codes, run.retrieved_sources or [])
        run.output_json = parsed
        run.output_text = parsed.get("summary") or result.text
        run.model = result.model
        run.token_input = result.input_tokens
        run.token_output = result.output_tokens
        run.cost_usd = result.cost_usd
        run.latency_ms = int((time.perf_counter() - t0) * 1000)
        run.status = "completed"
        run.finished_at = utcnow()
        run.citation_coverage = _coverage(parsed)
        run.approval_state = "required" if parsed.get("approval_required") else "not_required"
        _persist_citations(session, ctx, run, parsed)
        _usage(session, ctx, run, result.provider)
        _audit(session, ctx, run)
        metrics.agent_runs.labels(agent.slug, "completed").inc()
        if run.citation_coverage is not None:
            metrics.citation_coverage.labels(agent.slug).observe(run.citation_coverage)
        session.flush()
        return run
    except Exception as exc:
        log.exception("agent_run_failed", agent=agent_slug)
        run.status = "failed"
        run.error = str(exc)[:2000]
        run.finished_at = utcnow()
        run.latency_ms = int((time.perf_counter() - t0) * 1000)
        metrics.agent_runs.labels(agent.slug, "failed").inc()
        session.flush()
        raise


def stream_agent(
    session: Session,
    ctx: TenantContext,
    *,
    agent_slug: str,
    user_text: str,
    conversation_id: UUID | None = None,
) -> Iterator[dict[str, Any]]:
    """SSE-friendly event stream. Completes with a persisted AgentRun."""
    yield {"event": "status", "data": {"phase": "retrieve"}}
    run = run_agent(
        session, ctx, agent_slug=agent_slug, user_text=user_text, conversation_id=conversation_id
    )
    yield {"event": "sources", "data": {"sources": run.retrieved_sources}}
    text = run.output_text or ""
    # Stream in chunks so the UI can render incrementally even for extractive fallback.
    for i in range(0, len(text), 80):
        yield {"event": "token", "data": {"text": text[i : i + 80]}}
    yield {
        "event": "done",
        "data": {
            "run_id": str(run.id),
            "output": run.output_json,
            "citation_coverage": run.citation_coverage,
        },
    }


def _load_agent(session: Session, org_id: UUID, slug: str) -> tuple[AgentDefinition, AgentVersion]:
    agent = (
        session.query(AgentDefinition)
        .filter(AgentDefinition.organization_id == org_id, AgentDefinition.slug == slug, AgentDefinition.enabled.is_(True))
        .first()
    )
    if agent is None:
        raise PermissionDenied(f"Agent not available: {slug}")
    version = None
    if agent.current_version_id:
        version = session.get(AgentVersion, agent.current_version_id)
    if version is None:
        version = (
            session.query(AgentVersion)
            .filter(AgentVersion.agent_id == agent.id, AgentVersion.published.is_(True))
            .order_by(AgentVersion.created_at.desc())
            .first()
        )
    if version is None:
        raise PermissionDenied("Agent version missing")
    return agent, version


def _history(session: Session, conversation_id: UUID) -> list[ChatMessage]:
    rows = (
        session.query(ConversationMessage)
        .filter(ConversationMessage.conversation_id == conversation_id)
        .order_by(ConversationMessage.created_at.desc())
        .limit(16)
        .all()
    )
    rows = list(reversed(rows))
    return [ChatMessage(role=r.role, content=r.content) for r in rows if r.role in {"user", "assistant"}]


def _llm_or_fallback(model_override: str | None):
    try:
        return get_llm_provider()
    except Exception:
        return get_fallback_llm()


def _invoke_tool(session: Session, ctx: TenantContext, run: AgentRun, name: str, arguments: dict[str, Any]) -> ToolCallRecord:
    t0 = time.perf_counter()
    rec = ToolCallRecord(
        id=new_id(),
        organization_id=ctx.organization_id,
        agent_run_id=run.id,
        tool_name=name,
        arguments=arguments or {},
        status="ok",
        authorized=True,
    )
    try:
        meta = TOOL_META.get(name, {})
        if meta.get("permission") and not ctx.has(meta["permission"]):
            rec.authorized = False
            rec.status = "denied"
            rec.error = f"missing permission {meta['permission']}"
            metrics.tool_failures.labels(name).inc()
        else:
            rec.result = execute_tool(session, ctx, name, arguments or {})
    except Exception as exc:
        rec.status = "error"
        rec.error = str(exc)[:1000]
        rec.result = {"status": "error", "error": rec.error}
        metrics.tool_failures.labels(name).inc()
    rec.latency_ms = int((time.perf_counter() - t0) * 1000)
    session.add(rec)
    session.flush()
    return rec


def _parse_output(text: str) -> dict[str, Any]:
    text = (text or "").strip()
    if not text:
        return {
            "summary": "Evidence is insufficient to produce a grounded answer.",
            "claims": [{"claim": "No model output.", "confidence": 0.0, "insufficient_evidence": True, "evidence": []}],
            "recommended_actions": [],
            "approval_required": False,
        }
    try:
        start, end = text.find("{"), text.rfind("}")
        if start >= 0 and end > start:
            return json.loads(text[start : end + 1])
    except json.JSONDecodeError:
        pass
    return {
        "summary": text[:4000],
        "claims": [{"claim": text[:1000], "confidence": 0.4, "insufficient_evidence": False, "evidence": []}],
        "recommended_actions": [],
        "approval_required": False,
    }


def _validate_citations(
    parsed: dict[str, Any],
    allowed_chunk_ids: set[str],
    allowed_codes: set[str],
    sources: list[dict[str, Any]],
) -> dict[str, Any]:
    """Drop invented citations. If a claim has no remaining evidence, mark insufficient."""
    source_ids = {str(s.get("chunk_id")) for s in sources} | {str(s.get("document_id")) for s in sources}
    source_revs = {str(s.get("revision")) for s in sources}
    claims = parsed.get("claims") or []
    cleaned = []
    for claim in claims:
        evidence = []
        for ev in claim.get("evidence") or []:
            doc = str(ev.get("document_id") or "")
            chunk = str(ev.get("chunk_id") or "")
            rev = str(ev.get("revision") or "")
            code = str(ev.get("entity_code") or "")
            ok = False
            if chunk and chunk in allowed_chunk_ids | source_ids:
                ok = True
            if doc and doc in allowed_chunk_ids | source_ids:
                ok = True
            if rev and rev in source_revs:
                ok = True
            if code and code in allowed_codes:
                ok = True
            if ok:
                evidence.append(ev)
        if not evidence:
            claim["insufficient_evidence"] = True
            claim["confidence"] = min(float(claim.get("confidence") or 0), 0.3)
            if not claim.get("claim", "").lower().find("insufficient") >= 0 and not evidence:
                pass
        claim["evidence"] = evidence
        cleaned.append(claim)
    if not cleaned:
        cleaned = [
            {
                "claim": parsed.get("summary") or "Evidence is insufficient.",
                "confidence": 0.2,
                "insufficient_evidence": True,
                "evidence": [],
            }
        ]
    parsed["claims"] = cleaned
    return parsed


def _coverage(parsed: dict[str, Any]) -> float:
    claims = parsed.get("claims") or []
    if not claims:
        return 0.0
    grounded = sum(1 for c in claims if c.get("evidence") and not c.get("insufficient_evidence"))
    return grounded / len(claims)


def _persist_citations(session: Session, ctx: TenantContext, run: AgentRun, parsed: dict[str, Any]) -> None:
    for claim in parsed.get("claims") or []:
        evidence = claim.get("evidence") or [None]
        for ev in evidence:
            session.add(
                Citation(
                    organization_id=ctx.organization_id,
                    agent_run_id=run.id,
                    claim=str(claim.get("claim") or "")[:4000],
                    confidence=float(claim.get("confidence") or 0),
                    document_id=_maybe_uuid(ev.get("document_id") if ev else None),
                    chunk_id=_maybe_uuid(ev.get("chunk_id") if ev else None),
                    page=ev.get("page") if ev else None,
                    section=ev.get("section") if ev else None,
                    evidence_text=(ev.get("text") if ev else None),
                )
            )


def _usage(session: Session, ctx: TenantContext, run: AgentRun, provider: str) -> None:
    session.add(
        LLMUsage(
            organization_id=ctx.organization_id,
            user_id=ctx.user_id,
            provider=provider or "unknown",
            model=run.model or "unknown",
            purpose="agent",
            token_input=run.token_input,
            token_output=run.token_output,
            cost_usd=run.cost_usd,
            latency_ms=run.latency_ms,
            agent_run_id=run.id,
            success=run.status == "completed",
        )
    )
    metrics.llm_tokens.labels(provider or "unknown", run.model or "unknown", "input").inc(run.token_input)
    metrics.llm_tokens.labels(provider or "unknown", run.model or "unknown", "output").inc(run.token_output)
    metrics.llm_cost.labels(provider or "unknown", run.model or "unknown").inc(run.cost_usd)


def _audit(session: Session, ctx: TenantContext, run: AgentRun) -> None:
    session.add(
        AuditEvent(
            organization_id=ctx.organization_id,
            actor_id=ctx.user_id,
            action="agent.run",
            resource_type="agent_run",
            resource_id=run.id,
            ip_address=ctx.ip_address,
            user_agent=ctx.user_agent,
            result="success" if run.status == "completed" else "failure",
            agent_id=run.agent_id,
            agent_version=run.prompt_version,
            model=run.model,
            prompt_version=run.prompt_version,
            retrieved_sources=run.retrieved_sources,
            approval_state=run.approval_state,
            execution_result=run.status,
            request_id=ctx.request_id,
        )
    )


def _check_quota(session: Session, ctx: TenantContext) -> None:
    from engineering_copilot.models import Quota

    q = (
        session.query(Quota)
        .filter(Quota.organization_id == ctx.organization_id, Quota.metric == "agent_runs")
        .first()
    )
    if q and q.used >= q.limit_value:
        raise QuotaExceeded("Daily agent run quota exceeded")
    if q:
        q.used += 1


def _maybe_uuid(value: Any) -> UUID | None:
    if not value:
        return None
    try:
        return UUID(str(value))
    except (ValueError, TypeError, AttributeError):
        return None


def _collect_codes(result: dict[str, Any] | None, sink: set[str]) -> None:
    if not result:
        return
    raw = json.dumps(result)
    import re

    for m in re.findall(r"\b(?:ECO|NCR|REQ|TKT|DWG|HV|VS|CAPA|SOP|ED)-[A-Z0-9\-]+\b", raw, re.I):
        sink.add(m.upper())


def append_conversation_turn(
    session: Session,
    ctx: TenantContext,
    conversation: Conversation,
    user_text: str,
    run: AgentRun,
) -> None:
    session.add(
        ConversationMessage(
            organization_id=ctx.organization_id,
            conversation_id=conversation.id,
            role="user",
            content=user_text,
        )
    )
    session.add(
        ConversationMessage(
            organization_id=ctx.organization_id,
            conversation_id=conversation.id,
            role="assistant",
            content=run.output_text or "",
            agent_run_id=run.id,
            extra={"output": run.output_json, "sources": run.retrieved_sources},
        )
    )
    if conversation.title == "New conversation" and user_text:
        conversation.title = user_text[:80]
