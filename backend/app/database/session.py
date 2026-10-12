"""SQLAlchemy engine and session factory.

The engine is created lazily from environment configuration. Importing this
module does not connect to MySQL or create tables.
"""

from collections.abc import Generator
from functools import lru_cache

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings


@lru_cache
def get_engine() -> Engine:
    """Create and cache the configured SQLAlchemy engine."""
    settings = get_settings()
    connect_args = {}
    if settings.database_url.startswith("sqlite"):
        connect_args["check_same_thread"] = False
    return create_engine(
        settings.database_url,
        echo=settings.database_echo,
        pool_pre_ping=True,
        connect_args=connect_args,
    )


@lru_cache
def get_session_factory() -> sessionmaker[Session]:
    """Create and cache the session factory."""
    return sessionmaker(bind=get_engine(), autoflush=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    """Yield a request-scoped session for future FastAPI dependencies."""
    session = get_session_factory()()
    try:
        yield session
    finally:
        session.close()


def initialize_database(engine: Engine | None = None) -> None:
    """Create missing tables explicitly when requested in a controlled context.

    This utility is intended for isolated development/test databases. It is
    deliberately not called during FastAPI startup and does not run migrations.
    Existing production databases must be changed through reviewed Alembic
    migrations instead.
    """
    from app.database.base import Base

    Base.metadata.create_all(bind=engine or get_engine())
