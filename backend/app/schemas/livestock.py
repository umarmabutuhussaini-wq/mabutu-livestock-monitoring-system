"""Pydantic schemas for livestock management endpoints."""

from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

VALID_SPECIES = {"cattle", "pig", "poultry", "goat", "sheep", "horse"}
VALID_SEXES = {"male", "female", "other"}


class LivestockCreate(BaseModel):
    """Payload to register a new livestock animal."""

    model_config = ConfigDict(extra="forbid")

    farm_id: int = Field(gt=0, description="Associated active farm identifier")
    owner_id: int | None = Field(default=None, gt=0, description="Owner identifier; defaults to current user")
    animal_id: str | None = Field(default=None, max_length=50)
    rfid_number: str | None = Field(default=None, max_length=50)
    qr_code: str | None = Field(default=None, max_length=100)
    name: str | None = Field(default=None, max_length=100)
    species: str = Field(min_length=1, max_length=30)
    breed: str = Field(min_length=1, max_length=80)
    sex: str = Field(min_length=1, max_length=10)
    date_of_birth: date | None = None
    weight_kg: Decimal | None = Field(default=None, ge=0)
    height_cm: Decimal | None = Field(default=None, ge=0)
    body_condition: Decimal | None = Field(default=None, ge=1, le=5)
    color_markings: str | None = Field(default=None, max_length=200)
    sire_id: int | None = Field(default=None, gt=0)
    dam_id: int | None = Field(default=None, gt=0)
    location: str | None = Field(default=None, max_length=100)
    pasture: str | None = Field(default=None, max_length=100)
    barn_number: str | None = Field(default=None, max_length=50)
    pen_number: str | None = Field(default=None, max_length=50)
    health_status: str = Field(default="healthy", max_length=20)
    notes: str | None = None

    def model_post_init(self, __context: object) -> None:
        if self.species.lower() not in VALID_SPECIES:
            raise ValueError(f"Invalid species '{self.species}'. Must be one of: {', '.join(sorted(VALID_SPECIES))}")
        if self.sex.lower() not in VALID_SEXES:
            raise ValueError(f"Invalid sex '{self.sex}'. Must be one of: {', '.join(sorted(VALID_SEXES))}")


class LivestockUpdate(BaseModel):
    """Payload to update an existing livestock animal."""

    model_config = ConfigDict(extra="forbid")

    farm_id: int | None = Field(default=None, gt=0)
    owner_id: int | None = Field(default=None, gt=0)
    animal_id: str | None = Field(default=None, min_length=1, max_length=50)
    rfid_number: str | None = Field(default=None, max_length=50)
    qr_code: str | None = Field(default=None, max_length=100)
    name: str | None = Field(default=None, max_length=100)
    species: str | None = Field(default=None, min_length=1, max_length=30)
    breed: str | None = Field(default=None, min_length=1, max_length=80)
    sex: str | None = Field(default=None, min_length=1, max_length=10)
    date_of_birth: date | None = None
    weight_kg: Decimal | None = Field(default=None, ge=0)
    height_cm: Decimal | None = Field(default=None, ge=0)
    body_condition: Decimal | None = Field(default=None, ge=1, le=5)
    color_markings: str | None = Field(default=None, max_length=200)
    sire_id: int | None = Field(default=None, gt=0)
    dam_id: int | None = Field(default=None, gt=0)
    location: str | None = Field(default=None, max_length=100)
    pasture: str | None = Field(default=None, max_length=100)
    barn_number: str | None = Field(default=None, max_length=50)
    pen_number: str | None = Field(default=None, max_length=50)
    health_status: str | None = Field(default=None, max_length=20)
    is_active: bool | None = None
    notes: str | None = None

    def model_post_init(self, __context: object) -> None:
        if self.species is not None and self.species.lower() not in VALID_SPECIES:
            raise ValueError(f"Invalid species '{self.species}'. Must be one of: {', '.join(sorted(VALID_SPECIES))}")
        if self.sex is not None and self.sex.lower() not in VALID_SEXES:
            raise ValueError(f"Invalid sex '{self.sex}'. Must be one of: {', '.join(sorted(VALID_SEXES))}")


class LivestockResponse(BaseModel):
    """Complete livestock profile response."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    animal_id: str
    rfid_number: str | None = None
    qr_code: str | None = None
    name: str | None = None
    species: str
    breed: str
    sex: str
    date_of_birth: date | None = None
    weight_kg: Decimal | None = None
    height_cm: Decimal | None = None
    body_condition: Decimal | None = None
    color_markings: str | None = None
    sire_id: int | None = None
    dam_id: int | None = None
    farm_id: int
    owner_id: int
    location: str | None = None
    pasture: str | None = None
    barn_number: str | None = None
    pen_number: str | None = None
    health_status: str
    risk_level: str
    risk_score: int
    photo: str | None = None
    is_active: bool
    notes: str | None = None
    created_at: datetime
    updated_at: datetime


class PhotoUploadResponse(BaseModel):
    """Response returned upon successful upload of animal photo."""

    livestock_id: int
    photo_url: str
    filename: str
    size_bytes: int


class LivestockListResponse(BaseModel):
    """Paginated list of livestock profiles."""

    items: list[LivestockResponse]
    total: int
    page: int
    page_size: int
    pages: int

