"""Idempotent permission/role bootstrap used by migrations and seed."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from engineering_copilot.agents.definitions import BUILTIN_AGENTS, OUTPUT_SCHEMA
from engineering_copilot.auth.permissions import PERMISSIONS, SYSTEM_ROLES
from engineering_copilot.models import (
    AgentDefinition,
    AgentVersion,
    Permission,
    Role,
    RolePermission,
    WorkflowDefinition,
    WorkflowVersion,
)
from engineering_copilot.shared.ids import new_id
from engineering_copilot.workflow.engine import ENGINEERING_LIFECYCLE


def seed_permissions(session: Session) -> dict[str, Permission]:
    existing = {p.code: p for p in session.execute(select(Permission)).scalars().all()}
    for code, resource, action, description in PERMISSIONS:
        if code not in existing:
            p = Permission(id=new_id(), code=code, resource=resource, action=action, description=description)
            session.add(p)
            existing[code] = p
    session.flush()
    return existing


def seed_system_roles(session: Session, organization_id: UUID | None = None) -> dict[str, Role]:
    perms = seed_permissions(session)
    roles: dict[str, Role] = {}
    for code, perm_codes in SYSTEM_ROLES.items():
        stmt = select(Role).where(Role.code == code)
        if organization_id is None:
            stmt = stmt.where(Role.organization_id.is_(None))
        else:
            stmt = stmt.where(Role.organization_id == organization_id)
        role = session.execute(stmt).scalars().first()
        if role is None:
            role = Role(
                id=new_id(),
                organization_id=organization_id,
                code=code,
                name=code.replace("_", " ").title(),
                is_system=True,
                description=f"System role {code}",
            )
            session.add(role)
            session.flush()
        roles[code] = role
        have = {
            rp.permission_id
            for rp in session.execute(select(RolePermission).where(RolePermission.role_id == role.id)).scalars().all()
        }
        for pc in perm_codes:
            perm = perms.get(pc)
            if perm and perm.id not in have:
                session.add(RolePermission(id=new_id(), role_id=role.id, permission_id=perm.id))
    session.flush()
    return roles


def seed_agents(session: Session, organization_id: UUID) -> None:
    for spec in BUILTIN_AGENTS:
        agent = session.execute(
            select(AgentDefinition).where(
                AgentDefinition.organization_id == organization_id, AgentDefinition.slug == spec["slug"]
            )
        ).scalars().first()
        if agent is None:
            agent = AgentDefinition(
                id=new_id(),
                organization_id=organization_id,
                slug=spec["slug"],
                name=spec["name"],
                description=spec["description"],
                icon=spec.get("icon", "bot"),
                enabled=True,
                is_system=True,
            )
            session.add(agent)
            session.flush()
        version = session.execute(
            select(AgentVersion).where(AgentVersion.agent_id == agent.id, AgentVersion.version == spec["version"])
        ).scalars().first()
        if version is None:
            version = AgentVersion(
                id=new_id(),
                organization_id=organization_id,
                agent_id=agent.id,
                version=spec["version"],
                system_prompt=spec["system_prompt"],
                tools=spec["tools"],
                knowledge_scopes=spec.get("knowledge_scopes", []),
                allowed_sources=["documents", "knowledge_graph"],
                output_schema=OUTPUT_SCHEMA,
                policies={"citations_required": True, "untrusted_documents": True},
                permissions=["agents.execute"],
                approval_requirements=["released_data_mutation"],
                evaluation_suite=spec["slug"],
                published=True,
                changelog="Initial production version",
            )
            session.add(version)
            session.flush()
        agent.current_version_id = version.id
    session.flush()


def seed_lifecycle_workflow(session: Session, organization_id: UUID) -> None:
    spec = ENGINEERING_LIFECYCLE
    wf = session.execute(
        select(WorkflowDefinition).where(
            WorkflowDefinition.organization_id == organization_id, WorkflowDefinition.slug == spec["slug"]
        )
    ).scalars().first()
    if wf is None:
        wf = WorkflowDefinition(
            id=new_id(),
            organization_id=organization_id,
            slug=spec["slug"],
            name=spec["name"],
            description=spec["description"],
            enabled=True,
            is_system=True,
        )
        session.add(wf)
        session.flush()
    ver = session.execute(
        select(WorkflowVersion).where(WorkflowVersion.workflow_id == wf.id, WorkflowVersion.version == spec["version"])
    ).scalars().first()
    if ver is None:
        ver = WorkflowVersion(
            id=new_id(),
            organization_id=organization_id,
            workflow_id=wf.id,
            version=spec["version"],
            states=spec["states"],
            transitions=spec["transitions"],
            guards={},
            actions={},
            approval_requirements=spec["approval_requirements"],
            initial_state=spec["initial_state"],
            published=True,
        )
        session.add(ver)
        session.flush()
    wf.current_version_id = ver.id
    session.flush()
