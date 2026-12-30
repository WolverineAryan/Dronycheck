"""4-way benchmark comparison schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field


class BenchmarkEntryOut(BaseModel):
    """Single row in the 4-way pipeline benchmark comparison."""

    model_config = ConfigDict(from_attributes=True)

    id: Optional[str] = None
    strategy: str
    video_id: str
    event_recall: float = Field(default=0.0, ge=0.0, le=1.0)
    alert_recall: float = Field(default=0.0, ge=0.0, le=1.0)
    false_positive_rate: float = Field(default=0.0, ge=0.0, le=1.0)
    ocr_hit_rate: float = Field(default=0.0, ge=0.0, le=1.0)
    vlm_calls: int = Field(default=0, ge=0)
    vlm_saved_pct: float = Field(default=0.0, ge=0.0, le=100.0)
    est_cost_usd: float = Field(default=0.0, ge=0.0)
    avg_latency_ms: float = Field(default=0.0, ge=0.0)
    details_json: dict[str, Any] = Field(default_factory=dict)
    created_at: Optional[datetime] = None
