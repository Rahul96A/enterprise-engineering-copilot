from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from apps.api.deps import get_current_user, get_db
from apps.api.schemas import LoginRequest, RefreshRequest, TokenResponse
from engineering_copilot.auth.context import TenantContext
from engineering_copilot.auth.oidc import OIDCProvider, SAMLArchitecture
from engineering_copilot.auth.service import authenticate_local, issue_tokens, revoke_refresh, rotate_refresh
from engineering_copilot.models import Organization

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=TokenResponse)
async def login(body: LoginRequest, request: Request, session: Annotated[AsyncSession, Depends(get_db)]):
    user = await authenticate_local(
        session, email=body.email, password=body.password, organization_slug=body.organization_slug
    )
    tokens = await issue_tokens(
        session,
        user,
        ip=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
    )
    org = await session.get(Organization, user.organization_id)
    return TokenResponse(
        access_token=tokens.access_token,
        refresh_token=tokens.refresh_token,
        expires_in=tokens.expires_in,
        user={
            "id": str(user.id),
            "email": user.email,
            "full_name": user.full_name,
            "organization_id": str(user.organization_id),
            "organization_slug": org.slug if org else None,
            "organization_name": org.name if org else None,
            "is_super_admin": user.is_super_admin,
        },
    )


@router.post("/refresh", response_model=TokenResponse)
async def refresh(body: RefreshRequest, session: Annotated[AsyncSession, Depends(get_db)]):
    tokens = await rotate_refresh(session, body.refresh_token)
    return TokenResponse(
        access_token=tokens.access_token,
        refresh_token=tokens.refresh_token,
        expires_in=tokens.expires_in,
        user={},
    )


@router.post("/logout")
async def logout(body: RefreshRequest, session: Annotated[AsyncSession, Depends(get_db)]):
    await revoke_refresh(session, body.refresh_token)
    return {"ok": True}


@router.get("/me")
async def me(ctx: Annotated[TenantContext, Depends(get_current_user)]):
    return {
        "id": str(ctx.user_id),
        "email": ctx.email,
        "full_name": ctx.full_name,
        "organization_id": str(ctx.organization_id),
        "permissions": sorted(ctx.permissions),
        "roles": ctx.role_codes,
        "is_super_admin": ctx.is_super_admin,
    }


@router.get("/oidc/metadata")
async def oidc_metadata():
    provider = OIDCProvider()
    return {"enabled": provider.enabled(), "issuer": provider.issuer or None}


@router.get("/saml/metadata")
async def saml_metadata():
    saml = SAMLArchitecture()
    return {"enabled": saml.enabled(), "architecture": "ready", "configured": False}
