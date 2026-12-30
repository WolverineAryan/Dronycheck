"""Watch-Spot (ROI) schemas with normalized 0..1 polygon validation."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


def _validate_normalized_polygon(points: list[list[float]]) -> list[list[float]]:
    if len(points) < 3:
        raise ValueError("polygon must contain at least 3 [x, y] points")
    validated: list[list[float]] = []
    for pt in points:
        if len(pt) != 2:
            raise ValueError("each polygon point must have exactly 2 coordinates [x, y]")
        x, y = float(pt[0]), float(pt[1])
        if not (0.0 <= x <= 1.0 and 0.0 <= y <= 1.0):
            raise ValueError(f"polygon coordinates must be normalized in [0.0, 1.0], got [{x}, {y}]")
        validated.append([round(x, 6), round(y, 6)])
    return validated


class WatchSpotCreate(BaseModel):
    """Create a fixed watch-spot polygon on a video."""

    name: str = Field(..., min_length=1, max_length=120)
    monitoring_intent: str = Field(
        default="Monitor for unauthorized entries, loitering, or unattended objects."
    )
    polygon: list[list[float]] = Field(..., description="Normalized [[x, y], ...] coordinates in 0..1")
    baseline_frame_sec: int = Field(default=0, ge=0)
    zone_id: Optional[str] = None
    restricted: bool = False
    enabled: bool = True
    metadata_json: dict[str, Any] = Field(default_factory=dict)

    @field_validator("polygon")
    @classmethod
    def check_polygon(cls, v: list[list[float]]) -> list[list[float]]:
        return _validate_normalized_polygon(v)


class WatchSpotUpdate(BaseModel):
    """Partial update for an existing watch-spot."""

    name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    monitoring_intent: Optional[str] = None
    polygon: Optional[list[list[float]]] = None
    baseline_frame_sec: Optional[int] = Field(default=None, ge=0)
    zone_id: Optional[str] = None
    restricted: Optional[bool] = None
    enabled: Optional[bool] = None
    baseline_crop_url: Optional[str] = None
    metadata_json: Optional[dict[str, Any]] = None

    @field_validator("polygon")
    @classmethod
    def check_polygon(cls, v: Optional[list[list[float]]]) -> Optional[list[list[float]]]:
        if v is None:
            return None
        return _validate_normalized_polygon(v)


class WatchSpotOut(BaseModel):
    """Serialized watch-spot returned by the API."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    video_id: str
    name: str
    monitoring_intent: str
    polygon: list[list[float]]
    baseline_frame_sec: int = 0
    zone_id: Optional[str] = None
    restricted: bool = False
    enabled: bool = True
    baseline_crop_url: Optional[str] = None
    metadata_json: dict[str, Any] = Field(default_factory=dict)
    created_at: Optional[datetime] = None
