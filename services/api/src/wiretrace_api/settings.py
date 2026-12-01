"""Runtime configuration. Every value comes from the environment; see .env.example."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    wiretrace_mode: Literal["local", "hosted"] = "local"
    database_url: str = "postgresql+psycopg://wiretrace:wiretrace@127.0.0.1:5432/wiretrace"
    app_base_url: str = "http://127.0.0.1:3000"
    api_base_url: str = "http://127.0.0.1:8000"
    allowed_origins: str = "http://127.0.0.1:3000,http://localhost:3000"

    session_secret: str = Field(default="", min_length=0)
    runner_pairing_secret: str = ""
    artifact_signing_secret: str = ""
    artifact_dir: str = "./data/artifacts"

    wiretrace_max_active_jobs: int = Field(default=2, ge=1, le=64)
    wiretrace_max_trial_seconds: int = Field(default=120, ge=5, le=300)
    wiretrace_max_pairs: int = Field(default=24, ge=1, le=60)
    wiretrace_job_lease_seconds: int = Field(default=60, ge=15, le=600)
    wiretrace_retention_hours: int = Field(default=720, ge=1)
    wiretrace_guest_retention_hours: int = Field(default=24, ge=1)
    wiretrace_queue_limit: int = Field(default=20, ge=1)
    wiretrace_scenario_catalog: str = "examples/catalog/scenarios.json"
    source_repo: str = "winsznx/wiretrace"
    source_commit: str = "unknown"

    log_level: str = "INFO"

    @field_validator("session_secret", "runner_pairing_secret", "artifact_signing_secret")
    @classmethod
    def _strong(cls, value: str) -> str:
        if value and len(value) < 32:
            raise ValueError("secrets must be at least 32 characters; generate with `openssl rand -hex 32`")
        return value

    @property
    def origins(self) -> list[str]:
        return [o.strip() for o in self.allowed_origins.split(",") if o.strip() and o.strip() != "*"]

    @property
    def hosted(self) -> bool:
        return self.wiretrace_mode == "hosted"

    @property
    def secure_cookies(self) -> bool:
        return self.app_base_url.startswith("https://")


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    if not settings.session_secret:
        raise RuntimeError("SESSION_SECRET is required. Run scripts/bootstrap to generate local secrets.")
    return settings
