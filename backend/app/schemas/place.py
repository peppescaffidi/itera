import math
import re
import unicodedata
import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator


def slugify_place_name(name: str) -> str:
    """Convert a place name into a URL/quick-add safe lowercase ASCII slug."""
    normalized = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-z0-9]+", "-", normalized.lower()).strip("-")
    slug = slug[:100].strip("-")
    return slug or "luogo"


def derive_monogram(name: str) -> str:
    """Derive a clean 1-char uppercase GTA-style monogram from a place name."""
    normalized = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode("ascii")
    for ch in normalized:
        if ch.isalpha():
            return ch.upper()
    for ch in normalized:
        if ch.isdigit():
            return ch
    return "L"


def _strip_or_none(value: str | None) -> str | None:
    if value is None:
        return None
    stripped = value.strip()
    return stripped or None


def _validate_finite(value: float | None) -> float | None:
    if value is not None and not math.isfinite(value):
        raise ValueError("Coordinate must be a finite number")
    return value


class PlaceCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    slug: str | None = Field(default=None, max_length=100)
    address: str | None = Field(default=None, max_length=500)
    latitude: float = Field(..., ge=-90, le=90)
    longitude: float = Field(..., ge=-180, le=180)
    radius_meters: int = Field(default=150, ge=30, le=2000)
    monogram: str | None = Field(default=None, max_length=2)
    color: str | None = Field(default=None, max_length=20)
    area_id: uuid.UUID | None = None
    external_place_id: str | None = Field(default=None, max_length=255)

    @field_validator("name")
    @classmethod
    def name_must_not_be_blank(cls, v: str) -> str:
        stripped = v.strip()
        if not stripped:
            raise ValueError("Place name cannot be empty")
        return stripped

    @field_validator("slug", "address", "monogram", "color", "external_place_id", mode="before")
    @classmethod
    def blank_strings_to_none(cls, v: str | None) -> str | None:
        if isinstance(v, str):
            return _strip_or_none(v)
        return v

    @field_validator("latitude", "longitude")
    @classmethod
    def coords_must_be_finite(cls, v: float) -> float:
        assert _validate_finite(v) is not None
        return v


class PlaceUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    slug: str | None = Field(default=None, max_length=100)
    address: str | None = Field(default=None, max_length=500)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    radius_meters: int | None = Field(default=None, ge=30, le=2000)
    monogram: str | None = Field(default=None, max_length=2)
    color: str | None = Field(default=None, max_length=20)
    area_id: uuid.UUID | None = None
    external_place_id: str | None = Field(default=None, max_length=255)
    is_archived: bool | None = None

    @field_validator("name")
    @classmethod
    def name_must_not_be_blank(cls, v: str | None) -> str | None:
        if v is None:
            return None
        stripped = v.strip()
        if not stripped:
            raise ValueError("Place name cannot be empty")
        return stripped

    @field_validator("slug", "address", "monogram", "color", "external_place_id", mode="before")
    @classmethod
    def blank_strings_to_none(cls, v: str | None) -> str | None:
        if isinstance(v, str):
            return _strip_or_none(v)
        return v

    @field_validator("latitude", "longitude")
    @classmethod
    def coords_must_be_finite(cls, v: float | None) -> float | None:
        return _validate_finite(v)


class PlaceSummaryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    slug: str
    address: str | None = None
    latitude: float
    longitude: float
    radius_meters: int
    monogram: str
    color: str | None = None
    area_id: uuid.UUID | None = None
    area_name: str | None = None


class PlaceOut(PlaceSummaryOut):
    external_place_id: str | None = None
    is_archived: bool
    open_task_count: int = 0
    created_at: datetime
    updated_at: datetime
