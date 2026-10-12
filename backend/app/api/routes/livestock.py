import os
from datetime import datetime, timezone
from math import ceil
from uuid import uuid4

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import and_, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user, require_permission
from app.core.config import get_settings
from app.database.models import Farm, Livestock, User
from app.database.session import get_db
from app.schemas.livestock import (
    LivestockCreate,
    LivestockListResponse,
    LivestockResponse,
    LivestockUpdate,
    PhotoUploadResponse,
)

router = APIRouter(prefix="/livestock", tags=["livestock"])
settings = get_settings()
RESTRICTED_FARM_ROLES = {"farm_admin", "farm_worker"}


def _scoped_conditions(current_user: User, farm_id: int | None = None) -> list:
    """Return legacy-compatible visibility conditions for a user."""
    conditions = []
    if current_user.role in RESTRICTED_FARM_ROLES and current_user.farm_id:
        conditions.append(Livestock.farm_id == current_user.farm_id)
    if farm_id is not None:
        conditions.append(Livestock.farm_id == farm_id)
    return conditions


def _get_visible_livestock(db: Session, livestock_id: int, current_user: User) -> Livestock:
    conditions = [Livestock.id == livestock_id, *_scoped_conditions(current_user)]
    animal = db.scalar(select(Livestock).where(and_(*conditions)))
    if animal is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Livestock record not found")
    return animal


def _get_active_farm(db: Session, farm_id: int) -> Farm:
    farm = db.get(Farm, farm_id)
    if farm is None or not farm.is_active:
        raise HTTPException(status_code=422, detail="Farm does not exist or is inactive")
    return farm


def _validate_farm_scope(current_user: User, farm_id: int) -> None:
    if current_user.role in RESTRICTED_FARM_ROLES and current_user.farm_id and current_user.farm_id != farm_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You may only manage livestock in your assigned farm")


def _validate_owner(db: Session, owner_id: int) -> User:
    owner = db.get(User, owner_id)
    if owner is None or not owner.is_active:
        raise HTTPException(status_code=422, detail="Owner does not exist or is inactive")
    return owner


def _generate_animal_id(db: Session, species: str) -> str:
    prefix = f"SL-{species[:2].upper()}-"
    for _ in range(10):
        candidate = f"{prefix}{datetime.now(timezone.utc).year}-{uuid4().hex[:8].upper()}"
        if db.scalar(select(Livestock.id).where(Livestock.animal_id == candidate)) is None:
            return candidate
    raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Could not generate a unique livestock identifier")


@router.get("", response_model=LivestockListResponse, summary="List and search livestock")
def list_livestock(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=15, ge=1, le=100),
    q: str | None = Query(default=None, max_length=160),
    species: str | None = Query(default=None, max_length=30),
    breed: str | None = Query(default=None, max_length=80),
    risk: str | None = Query(default=None, alias="risk", max_length=20),
    health_status: str | None = Query(default=None, alias="status", max_length=20),
    farm_id: int | None = Query(default=None, gt=0),
    owner_id: int | None = Query(default=None, gt=0),
    active_only: bool = Query(default=True),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> LivestockListResponse:
    """List visible livestock with legacy search and filter fields."""
    conditions = _scoped_conditions(current_user, farm_id)
    if active_only:
        conditions.append(Livestock.is_active.is_(True))
    if q:
        pattern = f"%{q.strip()}%"
        conditions.append(or_(
            Livestock.animal_id.ilike(pattern), Livestock.rfid_number.ilike(pattern),
            Livestock.qr_code.ilike(pattern), Livestock.name.ilike(pattern),
            Livestock.breed.ilike(pattern), Livestock.species.ilike(pattern),
        ))
    if species:
        conditions.append(Livestock.species == species)
    if breed:
        conditions.append(Livestock.breed == breed)
    if risk:
        conditions.append(Livestock.risk_level == risk)
    if health_status:
        conditions.append(Livestock.health_status == health_status)
    if owner_id:
        conditions.append(Livestock.owner_id == owner_id)

    base = select(Livestock).where(and_(*conditions))
    total = db.scalar(select(func.count()).select_from(base.subquery())) or 0
    order = [Livestock.risk_score.desc(), Livestock.created_at.desc()]
    animals = list(db.scalars(base.order_by(*order).offset((page - 1) * page_size).limit(page_size)))
    return LivestockListResponse(
        items=animals, total=total, page=page, page_size=page_size,
        pages=ceil(total / page_size) if total else 0,
    )


@router.get("/{livestock_id}", response_model=LivestockResponse, summary="View livestock profile")
def get_livestock(
    livestock_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Livestock:
    """Return one visible livestock profile."""
    return _get_visible_livestock(db, livestock_id, current_user)


@router.post("", response_model=LivestockResponse, status_code=status.HTTP_201_CREATED, summary="Register livestock")
def create_livestock(
    payload: LivestockCreate,
    current_user: User = Depends(require_permission("livestock", "can_create")),
    db: Session = Depends(get_db),
) -> Livestock:
    """Register livestock while preserving farm and owner integrity."""
    _validate_farm_scope(current_user, payload.farm_id)
    _get_active_farm(db, payload.farm_id)
    owner_id = payload.owner_id or current_user.id
    _validate_owner(db, owner_id)
    values = payload.model_dump()
    values["owner_id"] = owner_id
    values["animal_id"] = values["animal_id"] or _generate_animal_id(db, payload.species)
    values["risk_level"] = "low"
    values["risk_score"] = 0
    values["is_active"] = True
    model_fields = {c.name for c in Livestock.__table__.columns}
    if "color_markings" in values and not values.get("body_color"):
        values["body_color"] = values.get("color_markings")
    animal_data = {k: v for k, v in values.items() if k in model_fields}
    try:
        animal = Livestock(**animal_data)
        db.add(animal)
        db.commit()
        db.refresh(animal)
        return animal
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Animal ID, RFID, QR code, or another unique identifier already exists") from exc


@router.patch("/{livestock_id}", response_model=LivestockResponse, summary="Update livestock")
def update_livestock(
    livestock_id: int,
    payload: LivestockUpdate,
    current_user: User = Depends(require_permission("livestock", "can_edit")),
    db: Session = Depends(get_db),
) -> Livestock:
    """Update an existing visible livestock profile."""
    animal = _get_visible_livestock(db, livestock_id, current_user)
    changes = payload.model_dump(exclude_unset=True)
    target_farm_id = changes.get("farm_id", animal.farm_id)
    _validate_farm_scope(current_user, target_farm_id)
    if "farm_id" in changes:
        _get_active_farm(db, target_farm_id)
    if "owner_id" in changes:
        _validate_owner(db, changes["owner_id"])
    if changes.get("dam_id") == animal.id or changes.get("sire_id") == animal.id:
        raise HTTPException(status_code=422, detail="An animal cannot be its own parent")
    model_fields = {c.name for c in Livestock.__table__.columns}
    for field, value in changes.items():
        if field in model_fields:
            setattr(animal, field, value)
        elif field == "color_markings":
            animal.body_color = value
    animal.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
    try:
        db.commit()
        db.refresh(animal)
        return animal
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Animal ID, RFID, QR code, or another unique identifier already exists") from exc


@router.get(
    "/{livestock_id}/photo",
    summary="Retrieve animal photo securely",
)
def get_livestock_photo(
    livestock_id: int,
    current_user: User = Depends(require_permission("livestock", "can_view")),
    db: Session = Depends(get_db),
) -> FileResponse:
    """Retrieve an animal's photo with JWT authentication and farm isolation."""
    animal = _get_visible_livestock(db, livestock_id, current_user)
    _validate_farm_scope(current_user, animal.farm_id)

    if not animal.photo:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Livestock does not have an attached photo",
        )

    base_upload_dir = os.path.abspath(settings.upload_dir)
    photo_rel = animal.photo.replace("\\", "/")
    if photo_rel.startswith("uploads/"):
        photo_rel = photo_rel[len("uploads/") :]
    resolved_path = os.path.abspath(os.path.join(base_upload_dir, photo_rel))

    # Path traversal protection
    if not (resolved_path.startswith(base_upload_dir + os.sep) or resolved_path == base_upload_dir):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access to specified file path is forbidden",
        )

    if not os.path.isfile(resolved_path):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Photo file does not exist on disk",
        )

    ext = os.path.splitext(resolved_path)[1].lower()
    media_type_map = {
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".png": "image/png",
        ".webp": "image/webp",
    }
    media_type = media_type_map.get(ext, "application/octet-stream")

    return FileResponse(
        path=resolved_path,
        media_type=media_type,
        filename=os.path.basename(resolved_path),
    )


@router.post(
    "/{livestock_id}/photo",
    response_model=PhotoUploadResponse,
    summary="Upload animal photo",
)
async def upload_livestock_photo(
    livestock_id: int,
    file: UploadFile = File(...),
    current_user: User = Depends(require_permission("livestock", "can_edit")),
    db: Session = Depends(get_db),
) -> PhotoUploadResponse:
    """Upload and attach a photo to an existing livestock animal with orphan cleanup."""
    animal = _get_visible_livestock(db, livestock_id, current_user)
    _validate_farm_scope(current_user, animal.farm_id)

    raw_ext = os.path.splitext(file.filename or "")[1].lower()
    if raw_ext not in {".jpg", ".jpeg", ".png", ".webp"}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid image extension. Only JPG, JPEG, PNG, and WebP are allowed.",
        )

    # Read leading bytes for magic number validation
    header = await file.read(512)
    if not header:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty.",
        )

    if raw_ext in {".jpg", ".jpeg"} and not header.startswith(b"\xff\xd8\xff"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File content does not match valid JPEG image format.",
        )
    elif raw_ext == ".png" and not header.startswith(b"\x89PNG\r\n\x1a\n"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File content does not match valid PNG image format.",
        )
    elif raw_ext == ".webp" and not (header[:4] == b"RIFF" and header[8:12] == b"WEBP"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File content does not match valid WebP image format.",
        )

    # Read remainder and enforce file size constraint
    remainder = await file.read(settings.upload_max_size_bytes - len(header) + 1)
    full_data = header + remainder
    if len(full_data) > settings.upload_max_size_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Photo size exceeds maximum allowed limit of {settings.upload_max_size_bytes // (1024 * 1024)}MB.",
        )

    safe_filename = f"animal_{animal.id}_{uuid4().hex[:12]}{raw_ext}"
    base_upload_dir = os.path.abspath(settings.upload_dir)
    target_dir = os.path.join(base_upload_dir, "animals")
    os.makedirs(target_dir, exist_ok=True)
    target_path = os.path.join(target_dir, safe_filename)

    with open(target_path, "wb") as f_out:
        f_out.write(full_data)

    old_photo = animal.photo

    try:
        animal.photo = f"uploads/animals/{safe_filename}"
        animal.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
        db.commit()
        db.refresh(animal)
    except Exception:
        db.rollback()
        # Clean up newly written file if database transaction fails
        if os.path.exists(target_path):
            try:
                os.remove(target_path)
            except OSError:
                pass
        raise

    # Clean up old photo on successful replacement, provided no other record shares it
    if old_photo and old_photo != animal.photo:
        other_refs = (
            db.scalar(
                select(func.count(Livestock.id)).where(
                    Livestock.photo == old_photo,
                    Livestock.id != animal.id,
                )
            )
            or 0
        )
        if other_refs == 0:
            old_rel = old_photo.replace("\\", "/")
            if old_rel.startswith("uploads/"):
                old_rel = old_rel[len("uploads/") :]
            old_path = os.path.abspath(os.path.join(base_upload_dir, old_rel))
            if (
                old_path.startswith(base_upload_dir + os.sep) or old_path == base_upload_dir
            ) and os.path.isfile(old_path):
                try:
                    os.remove(old_path)
                except OSError:
                    pass

    return PhotoUploadResponse(
        livestock_id=animal.id,
        photo_url=f"/livestock/{animal.id}/photo",
        filename=safe_filename,
        size_bytes=len(full_data),
    )

