"""Video metadata schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field


class VideoCreate(BaseModel):
    """Input payload for registering a video record."""

    id: Optional[str] = None
    title: str
    source_path: Optional[str] = None
    source_url: Optional[str] = None
    license: Optional[str] = None
    duration_sec: float = 0.0
    width: int = 0
    height: int = 0
    fps: float = 1.0
    codec: Optional[str] = None
    frame_count: int = 0
    telemetry_path: Optional[str] = None
    status: str = "ready"
    metadata_json: dict[str, Any] = Field(default_factory=dict)


class VideoOut(BaseModel):
    """Serialized video metadata returned by the API."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    source_path: Optional[str] = None
    source_url: Optional[str] = None
    license: Optional[str] = None
    duration_sec: float = 0.0
    width: int = 0
    height: int = 0
    fps: float = 1.0
    codec: Optional[str] = None
    frame_count: int = 0
    telemetry_path: Optional[str] = None
    status: str = "ready"
    metadata_json: dict[str, Any] = Field(default_factory=dict)
    created_at: Optional[datetime] = None
