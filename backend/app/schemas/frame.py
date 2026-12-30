"""Frame, OCR, detection, continuity, event, track, session, and pipeline metric schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

SpotStatus = Literal["EMPTY", "OCCUPIED", "DWELLING", "EXTRA_OBJECT", "CLEARED"]
AnalysisMode = Literal["hybrid", "cv_only", "ocr_only"]


class OcrHit(BaseModel):
    """Single OCR token or parsed line extracted from a frame or watch-spot crop."""

    text: str
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    bbox: list[float] = Field(default_factory=list, description="Normalized [x1, y1, x2, y2]")
    source: str = Field(default="frame_hud", description="frame_hud | frame_full | watch_spot | scenario")
    category: Optional[str] = Field(default=None, description="timestamp | gps | altitude | plate | text | alert")


class Detection(BaseModel):
    """Single object detection / tracked entity in normalized coordinates."""

    track_id: Optional[str] = None
    label: str
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    bbox: list[float] = Field(default_factory=list, description="Normalized [x1, y1, x2, y2]")
    attributes: dict[str, Any] = Field(default_factory=dict)


class SpotState(BaseModel):
    """Continuity state of a watch-spot at a specific second."""

    spot_id: str
    spot_name: str
    status: SpotStatus = "EMPTY"
    ssim_diff: float = Field(default=0.0, ge=0.0, le=1.0)
    pixel_diff: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    dwell_sec: int = Field(default=0, ge=0)
    entry_count: int = Field(default=0, ge=0)
    object_labels: list[str] = Field(default_factory=list)
    note: str = ""
    baseline_crop_url: Optional[str] = None
    current_crop_url: Optional[str] = None
    diff_image_url: Optional[str] = None


class TelemetryPacket(BaseModel):
    """Aligned drone telemetry metadata for a single frame."""

    sec: float
    timestamp: Optional[str] = None
    lat: Optional[float] = None
    lon: Optional[float] = None
    altitude_m: Optional[float] = None
    heading_deg: Optional[float] = None
    battery_pct: Optional[float] = None
    zone_id: Optional[str] = None
    warning: Optional[str] = None


class FrameOut(BaseModel):
    """Indexed 1-FPS frame record with OCR, detections, watch-spot states, and VLM caption."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    session_id: str
    video_id: str
    frame_idx: int
    sec: int
    timestamp_iso: Optional[str] = None
    clock_time: Optional[str] = None
    image_url: Optional[str] = None
    thumbnail_url: Optional[str] = None
    zone_id: Optional[str] = None
    telemetry: dict[str, Any] = Field(default_factory=dict)
    ocr_text: str = ""
    ocr_hits: list[OcrHit] = Field(default_factory=list)
    detections: list[Detection] = Field(default_factory=list)
    spot_states: list[SpotState] = Field(default_factory=list)
    caption: str = ""
    tags: list[str] = Field(default_factory=list)
    vlm_called: bool = False
    trigger_reason: Optional[str] = None
    similarity_score: Optional[float] = None
    created_at: Optional[datetime] = None


class EventOut(BaseModel):
    """Chronological security/continuity event derived from frames and tracks."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    session_id: str
    video_id: str
    frame_id: Optional[str] = None
    frame_idx: Optional[int] = None
    sec: int
    timestamp_iso: Optional[str] = None
    event_type: str
    spot_id: Optional[str] = None
    spot_name: Optional[str] = None
    zone_id: Optional[str] = None
    track_id: Optional[str] = None
    object_label: Optional[str] = None
    severity: str = "INFO"
    summary: str
    evidence_json: dict[str, Any] = Field(default_factory=dict)
    created_at: Optional[datetime] = None


class TrackOut(BaseModel):
    """Persistent tracked object across frames in a patrol session."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    session_id: str
    video_id: str
    track_id: str
    label: str
    attributes: dict[str, Any] = Field(default_factory=dict)
    first_seen_sec: int
    last_seen_sec: int
    total_dwell_sec: int = 0
    entry_count: int = 1
    spot_ids: list[str] = Field(default_factory=list)
    zone_ids: list[str] = Field(default_factory=list)
    signature: Optional[str] = None
    updated_at: Optional[datetime] = None


class SessionOut(BaseModel):
    """Patrol analysis session record."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    video_id: str
    mode: str = "hybrid"
    status: str = "completed"
    monitoring_intent: Optional[str] = None
    one_sentence_summary: str = ""
    frame_count: int = 0
    event_count: int = 0
    alert_count: int = 0
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    metadata_json: dict[str, Any] = Field(default_factory=dict)


class PipelineMetricsOut(BaseModel):
    """Cost, efficiency, and throughput metrics for an analysis session."""

    model_config = ConfigDict(from_attributes=True)

    id: Optional[str] = None
    session_id: str
    video_id: str
    strategy: str = "hybrid"
    total_frames: int = 0
    vlm_calls_made: int = 0
    vlm_calls_skipped: int = 0
    vlm_saved_pct: float = 0.0
    ocr_hit_count: int = 0
    ocr_frames_with_hits: int = 0
    event_count: int = 0
    alert_count: int = 0
    avg_frame_latency_ms: float = 0.0
    total_latency_ms: float = 0.0
    est_cost_usd: float = 0.0
    recorded_at: Optional[datetime] = None


class SessionSummaryOut(BaseModel):
    """Compact summary payload for a session overview banner."""

    session_id: str
    video_id: str
    video_title: Optional[str] = None
    mode: str = "hybrid"
    status: str = "completed"
    one_sentence_summary: str
    total_frames: int = 0
    watch_spot_count: int = 0
    ocr_hit_count: int = 0
    event_count: int = 0
    alert_count: int = 0
    open_alert_count: int = 0
    vlm_saved_pct: float = 0.0
    highlights: list[str] = Field(default_factory=list)
    metrics: Optional[PipelineMetricsOut] = None


class AnalyzeRequest(BaseModel):
    """Optional configuration passed to POST /api/v1/videos/{video_id}/analyze."""

    mode: AnalysisMode = "hybrid"
    monitoring_intent: Optional[str] = None
    use_vlm: bool = True
    max_frames: Optional[int] = Field(default=None, ge=1)
