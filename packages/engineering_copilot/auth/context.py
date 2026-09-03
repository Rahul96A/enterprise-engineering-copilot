from __future__ import annotations

from dataclasses import dataclass, field
from uuid import UUID


@dataclass
class TenantContext:
    """Resolved from the authenticated principal. Never from client-supplied tenant IDs."""

    user_id: UUID
    organization_id: UUID
    email: str
    full_name: str
    permissions: set[str]
    is_super_admin: bool = False
    role_codes: list[str] = field(default_factory=list)
    workspace_id: UUID | None = None
    ip_address: str | None = None
    user_agent: str | None = None
    request_id: str | None = None

    def has(self, permission: str) -> bool:
        if self.is_super_admin:
            return True
        return permission in self.permissions

    def require(self, permission: str) -> None:
        from engineering_copilot.shared.errors import PermissionDenied

        if not self.has(permission):
            raise PermissionDenied(f"Missing permission: {permission}")
