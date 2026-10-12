"""Compatibility wrapper re-exporting canonical authentication service."""

from app.services.auth import (
    INVALID_CREDENTIALS,
    authenticate_user,
    login_user,
)

__all__ = [
    "INVALID_CREDENTIALS",
    "authenticate_user",
    "login_user",
]
