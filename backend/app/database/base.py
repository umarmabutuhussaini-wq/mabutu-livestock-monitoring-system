"""Declarative base and model registry for the legacy-compatible schema."""

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Base class shared by every mapped legacy table."""


# Importing models registers all tables on Base.metadata.
def import_models() -> None:
    """Import model modules explicitly when metadata inspection is required."""
    from app.database import models  # noqa: F401
