"""Password hashing and JWT primitives.

Passwords are never stored or returned in plaintext. Direct bcrypt verification
accepts modular crypt format hashes ($2b$, $2y$).
"""

from datetime import datetime, timedelta, timezone

import bcrypt
from jose import JWTError, jwt

from app.core.config import get_settings


class SecurityConfigurationError(RuntimeError):
    """Raised when token signing is attempted without a configured secret."""


def hash_password(password: str) -> str:
    """Hash a password using bcrypt and return its UTF-8 encoded string."""
    if not password:
        raise ValueError("Password must not be empty")
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(plain_password: str, stored_hash: str) -> bool:
    """Verify bcrypt hashes across standard modular crypt format prefixes ($2b$, $2y$)."""
    if not plain_password or not stored_hash:
        return False
    compatible_hash = stored_hash
    if stored_hash.startswith("$2y$"):
        compatible_hash = "$2b$" + stored_hash[4:]
    try:
        return bcrypt.checkpw(
            plain_password.encode("utf-8"), compatible_hash.encode("utf-8")
        )
    except (ValueError, TypeError):
        return False


def create_access_token(subject: str, role: str, expires_delta: timedelta | None = None) -> str:
    """Create a signed JWT containing the user id and role claims."""
    settings = get_settings()
    if not settings.jwt_secret:
        raise SecurityConfigurationError("JWT_SECRET is not configured")
    now = datetime.now(timezone.utc)
    expires = now + (expires_delta or timedelta(minutes=settings.access_token_expire_minutes))
    payload = {"sub": subject, "role": role, "iat": now, "exp": expires}
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> dict:
    """Validate a JWT signature and expiry, returning its claims."""
    settings = get_settings()
    if not settings.jwt_secret:
        raise SecurityConfigurationError("JWT_SECRET is not configured")
    try:
        return jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
    except JWTError as exc:
        raise ValueError("Invalid or expired access token") from exc
