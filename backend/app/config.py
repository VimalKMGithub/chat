"""Application configuration loaded from environment / .env."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


def _resolve_env_file() -> str | None:
    root_env = Path(__file__).resolve().parents[2] / ".env"
    if root_env.exists():
        return str(root_env)
    for candidate in (Path(".env"), Path("../.env")):
        if candidate.exists():
            return str(candidate)
    return None


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=_resolve_env_file(),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = "postgresql://store_admin:store_dev_password@postgres:5432/store_analytics"
    readonly_database_url: str = (
        "postgresql://chat_agent_ro:chat_ro_password@postgres:5432/store_analytics"
    )
    postgrest_url: str = "http://postgrest:3000"
    pgrest_jwt_secret: str = "dev_only_super_secret_jwt_key_min_32_chars_long"

    db_mode: Literal["postgrest", "postgres"] = "postgrest"
    default_store_id: int = 1
    enable_adhoc_sql: bool = True

    llm_provider: Literal["gemini", "openai", "ollama"] = "gemini"
    llm_model: str = "gemini-3.5-flash-lite"
    gemini_api_key: str = ""
    openai_api_key: str = ""
    ollama_base_url: str = "http://host.docker.internal:11434"

    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def has_llm_credentials(self) -> bool:
        if self.llm_provider == "ollama":
            return True
        if self.llm_provider == "gemini":
            return bool(self.gemini_api_key.strip())
        if self.llm_provider == "openai":
            return bool(self.openai_api_key.strip())
        return False


@lru_cache
def get_settings() -> Settings:
    return Settings()
