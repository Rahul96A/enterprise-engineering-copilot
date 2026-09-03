"""OIDC authorization-code flow. SAML is architected but not implemented without an IdP."""

from __future__ import annotations

from typing import Any
from urllib.parse import urlencode

import httpx

from engineering_copilot.config import get_settings
from engineering_copilot.shared.errors import AuthenticationError, ValidationError


class OIDCProvider:
    def __init__(self) -> None:
        s = get_settings()
        self.issuer = s.auth_oidc_issuer.rstrip("/")
        self.client_id = s.auth_oidc_client_id
        self.client_secret = s.auth_oidc_client_secret
        self.redirect_uri = s.auth_oidc_redirect_uri
        self._discovery: dict[str, Any] | None = None

    def enabled(self) -> bool:
        s = get_settings()
        return s.auth_oidc_enabled and bool(self.issuer and self.client_id)

    async def discovery(self) -> dict[str, Any]:
        if self._discovery:
            return self._discovery
        url = f"{self.issuer}/.well-known/openid-configuration"
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.get(url)
            resp.raise_for_status()
            self._discovery = resp.json()
        return self._discovery

    async def authorization_url(self, *, state: str, nonce: str, pkce_challenge: str) -> str:
        meta = await self.discovery()
        params = {
            "response_type": "code",
            "client_id": self.client_id,
            "redirect_uri": self.redirect_uri,
            "scope": "openid email profile",
            "state": state,
            "nonce": nonce,
            "code_challenge": pkce_challenge,
            "code_challenge_method": "S256",
        }
        return f"{meta['authorization_endpoint']}?{urlencode(params)}"

    async def exchange_code(self, *, code: str, code_verifier: str) -> dict[str, Any]:
        meta = await self.discovery()
        data = {
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": self.redirect_uri,
            "client_id": self.client_id,
            "client_secret": self.client_secret,
            "code_verifier": code_verifier,
        }
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.post(meta["token_endpoint"], data=data)
            if resp.status_code >= 400:
                raise AuthenticationError("OIDC token exchange failed")
            return resp.json()


class SAMLArchitecture:
    """SAML-ready interface. Production wiring requires an IdP metadata URL and ACS endpoint.

    Implement `authenticate_response` with python3-saml when SAML_ENABLED is true.
    Do not claim SAML works until that adapter is configured.
    """

    def enabled(self) -> bool:
        return get_settings().auth_saml_enabled

    def metadata_placeholder(self) -> dict[str, str]:
        if not self.enabled():
            raise ValidationError("SAML is not enabled")
        return {
            "status": "not_configured",
            "required": ["idp_metadata_url", "sp_entity_id", "acs_url", "certificate"],
            "note": "SAML adapter is architected. Configure IdP metadata to activate.",
        }
