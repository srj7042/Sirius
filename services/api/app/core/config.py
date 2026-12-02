import logging
import os
import secrets
from functools import lru_cache
from pathlib import Path
from typing import List

from cryptography.fernet import Fernet
from pydantic_settings import BaseSettings, SettingsConfigDict

logger = logging.getLogger("sirius.config")


def _resolve_secret(env_var: str, local_filename: str, is_fernet: bool = False) -> str:
    """Resolve secret from environment, local dev file, or ephemeral RNG (never hardcoded)."""
    val = os.getenv(env_var, "").strip()
    if val:
        return val

    app_env = os.getenv("APP_ENV", "development").lower()
    if app_env == "production":
        raise RuntimeError(f"CRITICAL: {env_var} must be set in production environment.")

    local_path = Path(local_filename)
    if local_path.exists():
        content = local_path.read_text(encoding="utf-8").strip()
        if content:
            return content

    logger.warning(
        "Generating ephemeral %s for local/test sandbox. Instance-isolated; set %s in .env for persistence.",
        env_var,
        env_var,
    )
    return Fernet.generate_key().decode("utf-8") if is_fernet else secrets.token_hex(32)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=("../../.env", ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "SIRIUS"
    APP_ENV: str = "development"
    APP_URL: str = "http://localhost:3000"
    API_URL: str = "http://127.0.0.1:8000"
    CORS_ORIGINS: str = "http://localhost:3000,http://127.0.0.1:3000"

    JWT_SECRET_KEY: str = ""
    ENCRYPTION_KEY: str = ""
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    DATABASE_URL: str = "postgresql+asyncpg://sirius_app:sirius_local_dev@127.0.0.1:5432/sirius"
    DATABASE_SYNC_URL: str = "postgresql://sirius_app:sirius_local_dev@127.0.0.1:5432/sirius"
    TEST_DATABASE_URL: str = "postgresql+asyncpg://sirius_app:sirius_local_dev@127.0.0.1:5432/sirius_test"

    SUPABASE_URL: str = ""
    SUPABASE_ANON_KEY: str = ""
    SUPABASE_SERVICE_ROLE_KEY: str = ""
    SUPABASE_JWT_SECRET: str = ""

    REDIS_URL: str = "redis://127.0.0.1:6379/0"
    CELERY_BROKER_URL: str = "redis://127.0.0.1:6379/1"
    CELERY_RESULT_BACKEND: str = "redis://127.0.0.1:6379/2"

    AI_PROVIDER: str = "heuristic"
    AI_MODEL: str = "gpt-4o-mini"
    OPENAI_API_KEY: str = ""
    ANTHROPIC_API_KEY: str = ""
    GEMINI_API_KEY: str = ""
    OLLAMA_BASE_URL: str = "http://127.0.0.1:11434"

    GITHUB_CLIENT_ID: str = ""
    GITHUB_CLIENT_SECRET: str = ""
    GITHUB_REDIRECT_URI: str = "http://localhost:3000/api/auth/github/callback"
    GITHUB_PUBLIC_TOKEN: str = ""

    TELEGRAM_BOT_TOKEN: str = ""
    TELEGRAM_BOT_USERNAME: str = ""
    TELEGRAM_WEBHOOK_SECRET: str = ""
    TELEGRAM_WEBHOOK_URL: str = ""

    @property
    def cors_origins_list(self) -> List[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

    @property
    def is_production(self) -> bool:
        return self.APP_ENV.lower() == "production"

    def resolved_jwt_secret(self) -> str:
        if not self.JWT_SECRET_KEY:
            self.JWT_SECRET_KEY = _resolve_secret("JWT_SECRET_KEY", "jwt_secret.txt", is_fernet=False)
        return self.JWT_SECRET_KEY

    def resolved_encryption_key(self) -> str:
        if not self.ENCRYPTION_KEY:
            self.ENCRYPTION_KEY = _resolve_secret("ENCRYPTION_KEY", "encryption_key.txt", is_fernet=True)
        return self.ENCRYPTION_KEY


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    s.resolved_jwt_secret()
    s.resolved_encryption_key()
    return s
