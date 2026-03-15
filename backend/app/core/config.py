"""Application configuration via Pydantic-Settings."""
from __future__ import annotations

import json
from typing import Any

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Server
    env: str = "development"
    port: int = 4000
    workers: int = 4

    # CORS – accepts JSON array or comma-separated string
    cors_origins: list[str] = Field(
        default=[
            "http://localhost:3000",
            "http://localhost:3001",
            "http://127.0.0.1:3000",
            "http://127.0.0.1:3001",
            "https://canvasos.app",
        ]
    )

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _parse_cors(cls, v: Any) -> list[str]:
        if isinstance(v, list):
            return v
        if isinstance(v, str):
            v = v.strip()
            if v.startswith("["):
                return json.loads(v)
            return [o.strip() for o in v.split(",") if o.strip()]
        return v

    # TimescaleDB
    timescale_dsn: str = Field(
        default="postgresql://canvasos:canvasos_secret@timescaledb:5432/timeseries_db"
    )

    # Redis
    redis_url: str = Field(default="redis://redis:6379/0")

    # Cloudflare R2
    r2_endpoint_url: str = Field(default="https://<account>.r2.cloudflarestorage.com")
    r2_access_key_id: str = Field(default="")
    r2_secret_access_key: str = Field(default="")
    r2_bucket: str = Field(default="canvasos-assets")

    # Turso / LibSQL
    turso_url: str = Field(default="libsql://canvasos.turso.io")
    turso_auth_token: str = Field(default="")

    # TimeGPT / Nixtla
    nixtla_api_key: str = Field(default="")

    # Analytics
    default_confidence_level: float = 0.95
    max_rows_per_ingest: int = 250_000


settings = Settings()
