import uuid

from pydantic import BaseModel


class ResolvedLocationOut(BaseModel):
    label: str
    address: str | None = None
    latitude: float
    longitude: float
    radius_meters: int
    monogram: str
    color: str | None = None
    place_id: uuid.UUID | None = None
    is_saved_place: bool
