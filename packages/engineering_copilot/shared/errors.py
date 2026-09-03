"""Structured application errors. Never leak internals to clients."""

from __future__ import annotations

from typing import Any


class AppError(Exception):
    status_code = 500
    code = "internal_error"

    def __init__(self, message: str, *, details: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details or {}

    def to_dict(self, request_id: str | None = None) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "error": {
                "code": self.code,
                "message": self.message,
                "details": self.details,
            }
        }
        if request_id:
            payload["request_id"] = request_id
        return payload


class ValidationError(AppError):
    status_code = 422
    code = "validation_error"


class AuthenticationError(AppError):
    status_code = 401
    code = "unauthenticated"


class PermissionDenied(AppError):
    status_code = 403
    code = "permission_denied"


class NotFound(AppError):
    status_code = 404
    code = "not_found"


class Conflict(AppError):
    status_code = 409
    code = "conflict"


class RateLimited(AppError):
    status_code = 429
    code = "rate_limited"


class QuotaExceeded(AppError):
    status_code = 429
    code = "quota_exceeded"


class TenantIsolationError(AppError):
    status_code = 403
    code = "tenant_isolation_violation"


class InsufficientEvidence(AppError):
    status_code = 422
    code = "insufficient_evidence"


class WorkflowError(AppError):
    status_code = 409
    code = "workflow_error"


class DocumentProcessingError(AppError):
    status_code = 422
    code = "document_processing_error"


class ProviderUnavailable(AppError):
    status_code = 503
    code = "provider_unavailable"


class ApprovalRequired(AppError):
    status_code = 409
    code = "approval_required"
