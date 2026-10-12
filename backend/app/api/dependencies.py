"""Reusable authentication and authorization dependencies."""

from collections.abc import Callable, Generator
from datetime import datetime, timezone

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import SecurityConfigurationError, decode_access_token
from app.database.models import Permission, User
from app.database.session import get_db


oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")


def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
) -> User:
    """Decode the bearer token and load an active, approved user."""
    try:
        claims = decode_access_token(token)
        user_id = int(claims.get("sub", ""))
        token_role = claims.get("role")
        if not user_id or not token_role:
            raise ValueError("Missing token claims")
    except SecurityConfigurationError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication service is not configured",
        )
    except (ValueError, TypeError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User is not active")
    if not user.is_approved:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is pending approval")
    if user.is_suspended:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is suspended")
    if user.role != token_role:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token role is no longer valid")
    return user


def require_roles(*allowed_roles: str) -> Callable:
    """Return a dependency allowing only the specified legacy roles."""

    def dependency(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient role for this resource",
            )
        return current_user

    return dependency


def require_permission(module: str, action: str = "can_view") -> Callable:
    """Return a dependency using the legacy permissions matrix.

    Super administrators retain the legacy unconditional full-access behavior.
    Other roles are checked against the `permissions` table at request time.
    """
    valid_actions = {"can_view", "can_create", "can_edit", "can_delete"}
    if action not in valid_actions:
        raise ValueError(f"Unsupported permission action: {action}")

    def dependency(
        current_user: User = Depends(get_current_user),
        db: Session = Depends(get_db),
    ) -> User:
        if current_user.role == "super_admin":
            return current_user
        permission = db.scalar(
            select(Permission).where(
                Permission.role == current_user.role,
                Permission.module == module,
            )
        )
        if permission is None or not getattr(permission, action):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Missing {action.removeprefix('can_')} permission for module '{module}'",
            )
        return current_user

    return dependency
