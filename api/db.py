from __future__ import annotations

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from .config import require_database, settings


class Base(DeclarativeBase):
    pass


def make_engine():
    require_database()
    return create_engine(settings.database_url, pool_pre_ping=True, pool_recycle=1800)


engine = (
    create_engine(settings.database_url, pool_pre_ping=True, pool_recycle=1800)
    if settings.database_url
    else None
)
SessionLocal = (
    sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    if engine
    else None
)


def get_db():
    if SessionLocal is None:
        raise RuntimeError("DATABASE_URL precisa estar configurada no .env")
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
