from __future__ import annotations

from datetime import timedelta
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session

from engineering_copilot.auth.context import TenantContext
from engineering_copilot.auth.permissions import SYSTEM_ROLES
from engineering_copilot.auth.security import hash_password, hash_token, new_refresh_token, verify_password
from engineering_copilot.auth.tokens import TokenPair, create_access_token, create_refresh_token, decode_token
from engineering_copilot.config import get_settings
from engineering_copilot.models import Permission, RefreshToken, Role, RolePermission, User, UserRole
from engineering_copilot.shared.errors import AuthenticationError, PermissionDenied
from engineering_copilot.shared.ids import new_id
from engineering_copilot.shared.time import utcnow


async def load_permissions(session: AsyncSession, user: User) -> tuple[list[str], list[str]]:
    if user.is_super_admin:
        rows = (await session.execute(select(Permission.code))).scalars().all()
        return list(rows), ["SUPER_ADMIN"]
    stmt = (
        select(Permission.code, Role.code)
        .join(RolePermission, RolePermission.permission_id == Permission.id)
        .join(Role, Role.id == RolePermission.role_id)
        .join(UserRole, UserRole.role_id == Role.id)
        .where(UserRole.user_id == user.id, UserRole.organization_id == user.organization_id)
    )
    rows = (await session.execute(stmt)).all()
    perms = sorted({r[0] for r in rows})
    roles = sorted({r[1] for r in rows})
    return perms, roles


def load_permissions_sync(session: Session, user: User) -> tuple[list[str], list[str]]:
    if user.is_super_admin:
        rows = session.execute(select(Permission.code)).scalars().all()
        return list(rows), ["SUPER_ADMIN"]
    stmt = (
        select(Permission.code, Role.code)
        .join(RolePermission, RolePermission.permission_id == Permission.id)
        .join(Role, Role.id == RolePermission.role_id)
        .join(UserRole, UserRole.role_id == Role.id)
        .where(UserRole.user_id == user.id, UserRole.organization_id == user.organization_id)
    )
    rows = session.execute(stmt).all()
    perms = sorted({r[0] for r in rows})
    roles = sorted({r[1] for r in rows})
    return perms, roles


async def authenticate_local(
    session: AsyncSession, *, email: str, password: str, organization_slug: str | None = None
) -> User:
    stmt = select(User).where(User.email == email.lower().strip(), User.status == "active")
    if organization_slug:
        from engineering_copilot.models import Organization

        stmt = stmt.join(Organization, Organization.id == User.organization_id).where(
            Organization.slug == organization_slug
        )
    users = (await session.execute(stmt)).scalars().all()
    if not users:
        raise AuthenticationError("Invalid credentials")
    # If email exists in multiple orgs, require slug
    if len(users) > 1 and not organization_slug:
        raise AuthenticationError("Multiple organizations match this email; specify organization")
    user = users[0]
    if not user.password_hash or not verify_password(password, user.password_hash):
        raise AuthenticationError("Invalid credentials")
    user.last_login_at = utcnow()
    return user


async def issue_tokens(
    session: AsyncSession,
    user: User,
    *,
    ip: str | None = None,
    user_agent: str | None = None,
) -> TokenPair:
    perms, _roles = await load_permissions(session, user)
    access = create_access_token(
        user_id=user.id,
        organization_id=user.organization_id,
        email=user.email,
        permissions=perms,
        is_super_admin=user.is_super_admin,
    )
    raw_refresh = new_refresh_token()
    rec = RefreshToken(
        id=new_id(),
        user_id=user.id,
        organization_id=user.organization_id,
        token_hash=hash_token(raw_refresh),
        expires_at=utcnow() + timedelta(days=get_settings().jwt_refresh_ttl_days),
        ip_address=ip,
        user_agent=user_agent,
    )
    session.add(rec)
    jwt_refresh = create_refresh_token(user_id=user.id, organization_id=user.organization_id, jti=str(rec.id))
    return TokenPair(
        access_token=access,
        refresh_token=jwt_refresh,
        expires_in=get_settings().jwt_access_ttl_minutes * 60,
    )


async def rotate_refresh(session: AsyncSession, refresh_token: str) -> TokenPair:
    payload = decode_token(refresh_token, expected_type="refresh")
    rec = await session.get(RefreshToken, UUID(payload["jti"]))
    if rec is None or rec.revoked_at is not None or rec.expires_at < utcnow():
        raise AuthenticationError("Invalid refresh token")
    rec.revoked_at = utcnow()
    user = await session.get(User, rec.user_id)
    if user is None or user.status != "active":
        raise AuthenticationError("User disabled")
    if user.organization_id != rec.organization_id:
        raise AuthenticationError("Tenant mismatch")
    return await issue_tokens(session, user)


async def revoke_refresh(session: AsyncSession, refresh_token: str) -> None:
    try:
        payload = decode_token(refresh_token, expected_type="refresh")
    except AuthenticationError:
        return
    rec = await session.get(RefreshToken, UUID(payload["jti"]))
    if rec and rec.revoked_at is None:
        rec.revoked_at = utcnow()


async def build_context(session: AsyncSession, user: User, **kwargs: object) -> TenantContext:
    perms, roles = await load_permissions(session, user)
    return TenantContext(
        user_id=user.id,
        organization_id=user.organization_id,
        email=user.email,
        full_name=user.full_name,
        permissions=set(perms),
        is_super_admin=user.is_super_admin,
        role_codes=roles,
        **kwargs,  # type: ignore[arg-type]
    )


def ensure_permission(ctx: TenantContext, permission: str) -> None:
    if not ctx.has(permission):
        raise PermissionDenied(f"Missing permission: {permission}")


def hash_local_password(password: str) -> str:
    return hash_password(password)


def known_role(code: str) -> bool:
    return code in SYSTEM_ROLES
