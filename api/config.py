from __future__ import annotations

import os
import json
from dataclasses import dataclass
from pathlib import Path

from coletor.ambiente import carregar_ambiente

PROJECT_ROOT = Path(__file__).resolve().parents[1]
carregar_ambiente()


def _scheduled_owner_email() -> str:
    configured = os.getenv("SCHEDULED_OWNER_EMAIL", "").strip().lower()
    if configured:
        return configured
    local_file = PROJECT_ROOT / "scheduled_owner.local.json"
    if local_file.exists():
        return str(json.loads(local_file.read_text(encoding="utf-8"))["email"]).strip().lower()
    return ""


def _csv(name: str, default: str) -> tuple[str, ...]:
    return tuple(
        value.strip() for value in os.getenv(name, default).split(",") if value.strip()
    )


@dataclass(frozen=True)
class Settings:
    database_url: str = os.getenv("DATABASE_URL", "")
    redis_url: str = os.getenv("REDIS_URL", "redis://localhost:6379/0")
    jwt_secret: str = os.getenv("JWT_SECRET_KEY", "")
    jwt_issuer: str = os.getenv("JWT_ISSUER", "simetrio-api")
    jwt_audience: str = os.getenv("JWT_AUDIENCE", "simetrio-client")
    jwt_access_minutes: int = int(os.getenv("JWT_ACCESS_MINUTES", "15"))
    refresh_days: int = int(os.getenv("JWT_REFRESH_DAYS", "30"))
    bcrypt_rounds: int = int(os.getenv("BCRYPT_ROUNDS", "12"))
    token_encryption_key: str = os.getenv("TOKEN_ENCRYPTION_KEY", "")
    microsoft_client_id: str = os.getenv("MICROSOFT_CLIENT_ID", "")
    microsoft_client_secret: str = os.getenv("MICROSOFT_CLIENT_SECRET", "")
    microsoft_authority: str = os.getenv("MICROSOFT_AUTHORITY", "common")
    microsoft_redirect_uri: str = os.getenv(
        "MICROSOFT_REDIRECT_URI", "http://localhost:8000/api/v1/microsoft/callback"
    )
    microsoft_scopes: tuple[str, ...] = _csv(
        "MICROSOFT_GRAPH_SCOPES",
        "openid,profile,offline_access,User.Read,Files.ReadWrite,Mail.Send",
    )
    cors_origins: tuple[str, ...] = _csv(
        "API_CORS_ORIGINS", "http://localhost:3000,http://localhost:5173"
    )
    runs_dir: Path = Path(
        os.getenv("API_RUNS_DIR", str(PROJECT_ROOT / "output" / "jobs"))
    )
    pipeline_config: Path = Path(
        os.getenv("PIPELINE_CONFIG", str(PROJECT_ROOT / "pipeline.json"))
    )
    max_run_seconds: int = int(os.getenv("API_MAX_RUN_SECONDS", "7200"))
    max_active_runs_per_user: int = int(os.getenv("API_MAX_ACTIVE_RUNS_PER_USER", "1"))
    scheduled_owner_email: str = _scheduled_owner_email()
    public_registration: bool = (
        os.getenv("API_PUBLIC_REGISTRATION", "true").casefold() == "true"
    )


settings = Settings()


def require_database() -> None:
    if not settings.database_url:
        raise RuntimeError("DATABASE_URL precisa estar configurada no .env")


def require_jwt_secret() -> None:
    if len(settings.jwt_secret.encode("utf-8")) < 32:
        raise RuntimeError("JWT_SECRET_KEY precisa ter ao menos 32 bytes aleatórios")
