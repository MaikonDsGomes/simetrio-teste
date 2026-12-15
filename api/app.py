from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import inspect, text

from coletor.logs import configure_logging, event

from .config import require_jwt_secret, settings
from .db import engine
from .logging_middleware import RequestLoggingMiddleware
from .routers import auth, microsoft, runs

configure_logging("api")

app = FastAPI(
    title="Simetrio — API de originação",
    description="Autenticação, execução assíncrona do coletor e entrega privada via OneDrive.",
    version="1.0.0",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=list(settings.cors_origins),
    allow_credentials=True,
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["Authorization", "Content-Type", "Idempotency-Key"],
    expose_headers=["X-Request-ID"],
)
app.add_middleware(RequestLoggingMiddleware)
for router in (auth.router, microsoft.router, runs.router):
    app.include_router(router, prefix="/api/v1")


@app.on_event("startup")
def validate_runtime_configuration():
    event("service.starting", outcome="started")
    require_jwt_secret()
    if not settings.database_url:
        raise RuntimeError(
            "Configure DATABASE_URL no .env e aplique as migrações Alembic"
        )
    event("service.ready")


@app.get("/health/live", tags=["saúde"])
def liveness():
    return {"status": "alive"}


@app.get("/health/ready", tags=["saúde"])
def readiness():
    if engine is None:
        raise HTTPException(503, "Banco de dados não configurado")
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        if not inspect(engine).has_table("users"):
            raise RuntimeError("Migrações ainda não foram aplicadas")
        from redis import Redis

        Redis.from_url(settings.redis_url, socket_connect_timeout=2).ping()
    except Exception as exc:
        event(
            "service.dependencies.unavailable",
            level="ERROR",
            outcome="failure",
            error_code="DEPENDENCY_UNAVAILABLE",
        )
        raise HTTPException(503, "Banco de dados ou Redis indisponível") from exc
    return {"status": "ready"}
