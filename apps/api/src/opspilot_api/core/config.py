"""Typed application settings. Environments differ only by environment variables."""

from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="OPSPILOT_", extra="ignore")

    environment: Literal["local", "test", "staging", "production"] = "local"

    # Database: the app connects as a role WITHOUT superuser/BYPASSRLS so that
    # row-level security always applies. Migrations use a separate owner role.
    database_url: str = "postgresql+psycopg://opspilot_app:opspilot_app@localhost:5432/opspilot"
    migration_database_url: str = "postgresql+psycopg://opspilot:opspilot@localhost:5432/opspilot"

    redis_url: str = "redis://localhost:6379/0"
    # When true, Celery runs tasks in-process (local dev / tests without a worker).
    celery_eager: bool = False

    # Sessions
    session_cookie_name: str = "opspilot_session"
    session_ttl_seconds: int = 60 * 60 * 8
    session_store: Literal["redis", "memory"] = "redis"
    cookie_secure: bool = True

    # OIDC (any compliant provider: Keycloak, Entra ID, Auth0, Zitadel ...)
    oidc_issuer: str | None = None
    oidc_client_id: str | None = None
    oidc_client_secret: SecretStr | None = None
    oidc_redirect_uri: str = "http://localhost:3000/api/auth/callback"
    frontend_url: str = "http://localhost:3000"

    # Dev login bypasses OIDC. It is refused outside local/test (see validator).
    dev_login_enabled: bool = False

    # Object storage (S3 API). Empty endpoint = AWS S3.
    storage_backend: Literal["s3", "local"] = "local"
    s3_bucket: str = "opspilot-uploads"
    s3_endpoint_url: str | None = None
    s3_region: str = "us-east-1"
    local_storage_path: str = ".storage"

    # AI. "offline" is a deterministic rule-based model for dev/tests without keys.
    llm_model: str = "offline"
    llm_fallback_model: str | None = None
    ai_daily_request_limit: int = 200
    anthropic_api_key: SecretStr | None = Field(default=None, validation_alias="ANTHROPIC_API_KEY")

    @model_validator(mode="after")
    def _guard_production(self) -> Settings:
        if self.environment in ("staging", "production"):
            if self.dev_login_enabled:
                raise ValueError("dev_login_enabled must be false in staging/production")
            if not self.cookie_secure:
                raise ValueError("cookie_secure must be true in staging/production")
            if self.session_store != "redis":
                raise ValueError("session_store must be redis in staging/production")
            if not (self.oidc_issuer and self.oidc_client_id and self.oidc_client_secret):
                raise ValueError("OIDC settings are required in staging/production")
        return self

    @property
    def oidc_enabled(self) -> bool:
        return bool(self.oidc_issuer and self.oidc_client_id)


@lru_cache
def get_settings() -> Settings:
    return Settings()
