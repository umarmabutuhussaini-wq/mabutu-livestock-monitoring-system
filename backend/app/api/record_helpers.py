"""Shared authorization and relationship helpers for animal records."""

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import Livestock, User

RESTRICTED_FARM_ROLES = {"farm_admin", "farm_worker"}


def get_visible_animal(db: Session, livestock_id: int | str, current_user: User) -> Livestock:
    """Load an animal visible to the current user, enforcing multi-tenant farm scope."""
    if isinstance(livestock_id, int) or (isinstance(livestock_id, str) and livestock_id.isdigit()):
        animal = db.scalar(select(Livestock).where(Livestock.id == int(livestock_id)))
    else:
        animal = db.scalar(select(Livestock).where(Livestock.animal_id == livestock_id))
    if animal is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Livestock record not found")
    if current_user.role in RESTRICTED_FARM_ROLES and current_user.farm_id and animal.farm_id != current_user.farm_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Livestock record not found")
    return animal


def validate_related_user(db: Session, user_id: int | None, default_id: int) -> int:
    """Validate an active user reference or use the authenticated user."""
    resolved_id = user_id or default_id
    user = db.get(User, resolved_id)
    if user is None or not user.is_active:
        raise HTTPException(status_code=422, detail="Related user does not exist or is inactive")
    return resolved_id


def validate_same_farm(db: Session, current_user: User, farm_id: int) -> None:
    """Prevent restricted roles from writing records outside their farm."""
    if current_user.role in RESTRICTED_FARM_ROLES and current_user.farm_id and current_user.farm_id != farm_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You may only manage records in your assigned farm")
