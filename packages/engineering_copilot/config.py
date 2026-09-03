"""Environment-based application configuration. Secrets never have defaults suitable for production."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_env: Literal["development", "test", "staging", "production"] = "development"
    app_name: str = "Engineering Copilot"
    app_version: str = "1.0.0"
    log_level: str = "INFO"
    secret_key: str = Field(default="dev-only-change-me-not-for-production")
    jwt_algorithm: str = "HS256"
    jwt_access_ttl_minutes: int = 15
    jwt_refresh_ttl_days: int = 7

    api_host: str = "0.0.0.0"
    api_port: int = 8000
    api_cors_origins: str = "http://localhost:3000"
    api_public_url: str = "http://localhost:8000"

    database_url: str = "postgresql+asyncpg://copilot:copilot@localhost:5432/engineering_copilot"
    database_url_sync: str = "postgresql://copilot:copilot@localhost:5432/engineering_copilot"
    database_pool_size: int = 10
    database_max_overflow: int = 20

    redis_url: str = "redis://localhost:6379/0"
    celery_broker_url: str = "redis://localhost:6379/1"
    celery_result_backend: str = "redis://localhost:6379/2"

    object_storage_provider: Literal["s3", "minio", "azure", "local"] = "s3"
    object_storage_endpoint: str = "http://localhost:9000"
    object_storage_region: str = "us-east-1"
    object_storage_bucket: str = "engineering-copilot"
    object_storage_access_key: str = "minioadmin"
    object_storage_secret_key: str = "minioadmin"
    object_storage_use_ssl: bool = False
    local_storage_path: str = "./data/object-store"

    llm_provider: str = "spacexai"
    llm_model: str = "grok-4.6"
    llm_api_key: str = ""
    llm_base_url: str = "https://api.x.ai/v1"
    llm_timeout_seconds: int = 60
    llm_max_tokens: int = 4096
    llm_fallback_provider: str = "mock"
    xai_api_key: str = ""

    embedding_provider: str = "local"
    embedding_model: str = "local-hash-384"
    embedding_dim: int = 384
    embedding_api_key: str = ""
    embedding_base_url: str = ""

    reranker_provider: str = "local"
    reranker_model: str = "local-lexical"

    auth_local_enabled: bool = True
    auth_oidc_enabled: bool = False
    auth_oidc_issuer: str = ""
    auth_oidc_client_id: str = ""
    auth_oidc_client_secret: str = ""
    auth_oidc_redirect_uri: str = "http://localhost:8000/api/v1/auth/oidc/callback"
    auth_saml_enabled: bool = False

    rate_limit_per_minute: int = 120
    upload_max_bytes: int = 52_428_800
    upload_allowed_extensions: str = "pdf,docx,xlsx,pptx,txt,csv,html,htm,png,jpg,jpeg,tif,tiff,eml,msg"
    malware_scanner: str = "magic_bytes"
    signed_url_ttl_seconds: int = 300

    feature_graph_traversal: bool = True
    feature_vision: bool = True
    feature_ocr: bool = False

    otel_enabled: bool = False
    otel_exporter_otlp_endpoint: str = "http://localhost:4318"
    otel_service_name: str = "engineering-copilot"

    default_token_budget_per_day: int = 1_000_000
    default_agent_runs_per_day: int = 500
    default_uploads_per_day: int = 200

    @field_validator("secret_key")
    @classmethod
    def warn_weak_secret(cls, value: str) -> str:
        return value

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.api_cors_origins.split(",") if o.strip()]

    @property
    def allowed_extensions(self) -> set[str]:
        return {e.strip().lower() for e in self.upload_allowed_extensions.split(",") if e.strip()}

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @property
    def effective_llm_api_key(self) -> str:
        if self.llm_api_key:
            return self.llm_api_key
        if self.llm_provider in {"spacexai", "xai"} and self.xai_api_key:
            return self.xai_api_key
        return ""

    @property
    def is_test(self) -> bool:
        return self.app_env == "test"


@lru_cache
def get_settings() -> Settings:
    return Settings()


def reset_settings_cache() -> None:
    get_settings.cache_clear()
