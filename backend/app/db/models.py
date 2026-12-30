"""SQLAlchemy 2.0 ORM models matching backend/app/db/schema.sql."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy ORM models."""


class VideoRow(Base):
    __tablename__ = "videos"

    id: Mapped[str] = mapped_column(String(128), primary_key=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    source_path: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    source_url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    license: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    duration_sec: Mapped[float] = mapped_column(Float, default=0.0)
    width: Mapped[int] = mapped_column(Integer, default=0)
    height: Mapped[int] = mapped_column(Integer, default=0)
    fps: Mapped[float] = mapped_column(Float, default=1.0)
    codec: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    frame_count: Mapped[int] = mapped_column(Integer, default=0)
    telemetry_path: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="ready")
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class WatchSpotRow(Base):
    __tablename__ = "watch_spots"
    __table_args__ = (Index("idx_watch_spots_video", "video_id"),)

    id: Mapped[str] = mapped_column(String(128), primary_key=True)
    video_id: Mapped[str] = mapped_column(ForeignKey("videos.id", ondelete="CASCADE"), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    monitoring_intent: Mapped[str] = mapped_column(Text, nullable=False, default="")
    polygon: Mapped[list[list[float]]] = mapped_column(JSON, nullable=False)
    baseline_frame_sec: Mapped[int] = mapped_column(Integer, default=0)
    zone_id: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    restricted: Mapped[bool] = mapped_column(Boolean, default=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    baseline_crop_url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class PatrolSessionRow(Base):
    __tablename__ = "patrol_sessions"
    __table_args__ = (Index("idx_sessions_video", "video_id"),)

    id: Mapped[str] = mapped_column(String(128), primary_key=True)
    video_id: Mapped[str] = mapped_column(ForeignKey("videos.id", ondelete="CASCADE"), nullable=False)
    mode: Mapped[str] = mapped_column(String(32), default="hybrid")
    status: Mapped[str] = mapped_column(String(32), default="completed")
    monitoring_intent: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    one_sentence_summary: Mapped[str] = mapped_column(Text, default="")
    frame_count: Mapped[int] = mapped_column(Integer, default=0)
    event_count: Mapped[int] = mapped_column(Integer, default=0)
    alert_count: Mapped[int] = mapped_column(Integer, default=0)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)


class FrameRow(Base):
    __tablename__ = "frames"
    __table_args__ = (
        Index("idx_frames_session_sec", "session_id", "sec"),
        Index("idx_frames_video_sec", "video_id", "sec"),
    )

    id: Mapped[str] = mapped_column(String(128), primary_key=True)
    session_id: Mapped[str] = mapped_column(
        ForeignKey("patrol_sessions.id", ondelete="CASCADE"), nullable=False
    )
    video_id: Mapped[str] = mapped_column(ForeignKey("videos.id", ondelete="CASCADE"), nullable=False)
    frame_idx: Mapped[int] = mapped_column(Integer, nullable=False)
    sec: Mapped[int] = mapped_column(Integer, nullable=False)
    timestamp_iso: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    clock_time: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)
    image_url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    thumbnail_url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    zone_id: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    telemetry: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    ocr_text: Mapped[str] = mapped_column(Text, default="")
    ocr_hits: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    detections: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    spot_states: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    caption: Mapped[str] = mapped_column(Text, default="")
    tags: Mapped[list[str]] = mapped_column(JSON, default=list)
    vlm_called: Mapped[bool] = mapped_column(Boolean, default=False)
    trigger_reason: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    embedding_json: Mapped[Optional[list[float]]] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class TrackRow(Base):
    __tablename__ = "tracks"
    __table_args__ = (
        UniqueConstraint("session_id", "track_id", name="uq_tracks_session_track"),
        Index("idx_tracks_session", "session_id"),
    )

    id: Mapped[str] = mapped_column(String(128), primary_key=True)
    session_id: Mapped[str] = mapped_column(
        ForeignKey("patrol_sessions.id", ondelete="CASCADE"), nullable=False
    )
    video_id: Mapped[str] = mapped_column(ForeignKey("videos.id", ondelete="CASCADE"), nullable=False)
    track_id: Mapped[str] = mapped_column(String(128), nullable=False)
    label: Mapped[str] = mapped_column(String(120), nullable=False)
    attributes: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    first_seen_sec: Mapped[int] = mapped_column(Integer, default=0)
    last_seen_sec: Mapped[int] = mapped_column(Integer, default=0)
    total_dwell_sec: Mapped[int] = mapped_column(Integer, default=0)
    entry_count: Mapped[int] = mapped_column(Integer, default=1)
    spot_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    zone_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    signature: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class EventRow(Base):
    __tablename__ = "events"
    __table_args__ = (
        Index("idx_events_session_sec", "session_id", "sec"),
        Index("idx_events_spot", "spot_id"),
        Index("idx_events_severity", "severity"),
    )

    id: Mapped[str] = mapped_column(String(128), primary_key=True)
    session_id: Mapped[str] = mapped_column(
        ForeignKey("patrol_sessions.id", ondelete="CASCADE"), nullable=False
    )
    video_id: Mapped[str] = mapped_column(ForeignKey("videos.id", ondelete="CASCADE"), nullable=False)
    frame_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("frames.id", ondelete="SET NULL"), nullable=True
    )
    frame_idx: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    sec: Mapped[int] = mapped_column(Integer, nullable=False)
    timestamp_iso: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    spot_id: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    spot_name: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    zone_id: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    track_id: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    object_label: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    severity: Mapped[str] = mapped_column(String(24), default="INFO")
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class AlertRuleRow(Base):
    __tablename__ = "alert_rules"

    id: Mapped[str] = mapped_column(String(128), primary_key=True)
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    severity: Mapped[str] = mapped_column(String(24), default="HIGH")
    zone_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    spot_names: Mapped[list[str]] = mapped_column(JSON, default=list)
    object_classes: Mapped[list[str]] = mapped_column(JSON, default=list)
    time_window_start: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)
    time_window_end: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)
    min_dwell_sec: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    min_repeats: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    extra_object_flag: Mapped[bool] = mapped_column(Boolean, default=False)
    restricted_zone_only: Mapped[bool] = mapped_column(Boolean, default=False)
    ocr_keywords: Mapped[list[str]] = mapped_column(JSON, default=list)
    cooldown_sec: Mapped[int] = mapped_column(Integer, default=30)
    recommended_action: Mapped[str] = mapped_column(Text, default="")
    notification_channels: Mapped[list[str]] = mapped_column(JSON, default=lambda: ["email", "slack"])
    source: Mapped[str] = mapped_column(String(32), default="db")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class AlertRow(Base):
    __tablename__ = "alerts"
    __table_args__ = (
        Index("idx_alerts_session_status", "session_id", "status"),
        Index("idx_alerts_severity", "severity"),
    )

    id: Mapped[str] = mapped_column(String(128), primary_key=True)
    session_id: Mapped[str] = mapped_column(
        ForeignKey("patrol_sessions.id", ondelete="CASCADE"), nullable=False
    )
    video_id: Mapped[str] = mapped_column(ForeignKey("videos.id", ondelete="CASCADE"), nullable=False)
    rule_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("alert_rules.id", ondelete="SET NULL"), nullable=True
    )
    rule_name: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    frame_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("frames.id", ondelete="SET NULL"), nullable=True
    )
    frame_idx: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    sec: Mapped[int] = mapped_column(Integer, nullable=False)
    timestamp_iso: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    zone_id: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    spot_id: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    spot_name: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    track_id: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    severity: Mapped[str] = mapped_column(String(24), default="MEDIUM")
    status: Mapped[str] = mapped_column(String(24), default="OPEN")
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    recommended_action: Mapped[str] = mapped_column(Text, default="")
    evidence_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    notification_payload: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    acknowledged_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    resolved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class PipelineMetricsRow(Base):
    __tablename__ = "pipeline_metrics"

    id: Mapped[str] = mapped_column(String(128), primary_key=True)
    session_id: Mapped[str] = mapped_column(
        ForeignKey("patrol_sessions.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    video_id: Mapped[str] = mapped_column(ForeignKey("videos.id", ondelete="CASCADE"), nullable=False)
    strategy: Mapped[str] = mapped_column(String(64), default="hybrid")
    total_frames: Mapped[int] = mapped_column(Integer, default=0)
    vlm_calls_made: Mapped[int] = mapped_column(Integer, default=0)
    vlm_calls_skipped: Mapped[int] = mapped_column(Integer, default=0)
    vlm_saved_pct: Mapped[float] = mapped_column(Float, default=0.0)
    ocr_hit_count: Mapped[int] = mapped_column(Integer, default=0)
    ocr_frames_with_hits: Mapped[int] = mapped_column(Integer, default=0)
    event_count: Mapped[int] = mapped_column(Integer, default=0)
    alert_count: Mapped[int] = mapped_column(Integer, default=0)
    avg_frame_latency_ms: Mapped[float] = mapped_column(Float, default=0.0)
    total_latency_ms: Mapped[float] = mapped_column(Float, default=0.0)
    est_cost_usd: Mapped[float] = mapped_column(Float, default=0.0)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class BenchmarkRow(Base):
    __tablename__ = "benchmarks"
    __table_args__ = (Index("idx_benchmarks_video", "video_id"),)

    id: Mapped[str] = mapped_column(String(128), primary_key=True)
    strategy: Mapped[str] = mapped_column(String(120), nullable=False)
    video_id: Mapped[str] = mapped_column(String(128), nullable=False)
    event_recall: Mapped[float] = mapped_column(Float, default=0.0)
    alert_recall: Mapped[float] = mapped_column(Float, default=0.0)
    false_positive_rate: Mapped[float] = mapped_column(Float, default=0.0)
    ocr_hit_rate: Mapped[float] = mapped_column(Float, default=0.0)
    vlm_calls: Mapped[int] = mapped_column(Integer, default=0)
    vlm_saved_pct: Mapped[float] = mapped_column(Float, default=0.0)
    est_cost_usd: Mapped[float] = mapped_column(Float, default=0.0)
    avg_latency_ms: Mapped[float] = mapped_column(Float, default=0.0)
    details_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
