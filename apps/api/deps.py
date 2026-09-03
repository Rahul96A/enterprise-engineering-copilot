from __future__ import annotations

from collections.abc import AsyncIterator, Iterator
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Header, Request
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session

from engineering_copilot.auth.context import TenantContext
from engineering_copilot.auth.service import load_permissions
from engineering_copilot.auth.tokens import decode_token
from engineering_copilot.db.session import get_async_session_factory, get_sync_session_factory
from engineering_copilot.models import User
from engineering_copilot.shared.errors import AuthenticationError, PermissionDenied


async def get_db() -> AsyncIterator[AsyncSession]:
    factory = get_async_session_factory()
    async with factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


def get_sync_db() -> Iterator[Session]:
    factory = get_sync_session_factory()
    session = factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


async def get_current_user(
    request: Request,
    session: Annotated[AsyncSession, Depends(get_db)],
    authorization: Annotated[str | None, Header()] = None,
) -> TenantContext:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise AuthenticationError("Missing bearer token")
    token = authorization.split(" ", 1)[1]
    payload = decode_token(token, expected_type="access")
    user = await session.get(User, UUID(payload["sub"]))
    if user is None or user.status != "active":
        raise AuthenticationError("User disabled")
    # Tenant always comes from the token, never from the client body.
    if str(user.organization_id) != str(payload.get("org")):
        raise PermissionDenied("Tenant mismatch")
    perms, roles = await load_permissions(session, user)
    return TenantContext(
        user_id=user.id,
        organization_id=user.organization_id,
        email=user.email,
        full_name=user.full_name,
        permissions=set(perms),
        is_super_admin=user.is_super_admin,
        role_codes=roles,
        ip_address=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
        request_id=getattr(request.state, "request_id", None),
    )


def require_permission(*codes: str):
    async def _inner(ctx: Annotated[TenantContext, Depends(get_current_user)]) -> TenantContext:
        for code in codes:
            ctx.require(code)
        return ctx

    return _inner
