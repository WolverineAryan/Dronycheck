"""Unified repository layer over SQLAlchemy 2.0 (SQLite + Postgres ready)."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Optional, Sequence

import numpy as np
from sqlalchemy import create_engine, delete, event, func, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from ..config import settings
from .models import (
    AlertRow,
    AlertRuleRow,
    Base,
    BenchmarkRow,
    EventRow,
    FrameRow,
    PatrolSessionRow,
    PipelineMetricsRow,
    TrackRow,
    VideoRow,
    WatchSpotRow,
)


def _new_id(prefix: str = "") -> str:
    uid = uuid.uuid4().hex[:12]
    return f"{prefix}_{uid}" if prefix else uid


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _cosine_similarity(query_vec: np.ndarray, doc_vec: np.ndarray) -> float:
    if query_vec.size == 0 or doc_vec.size == 0 or query_vec.shape != doc_vec.shape:
        return 0.0
    q_norm = float(np.linalg.norm(query_vec))
    d_norm = float(np.linalg.norm(doc_vec))
    if q_norm == 0.0 or d_norm == 0.0:
        return 0.0
    return float(np.dot(query_vec, doc_vec) / (q_norm * d_norm))


def _row_to_video(r: VideoRow) -> dict[str, Any]:
    return {
        "id": r.id,
        "title": r.title,
        "source_path": r.source_path,
        "source_url": r.source_url,
        "license": r.license,
        "duration_sec": r.duration_sec,
        "width": r.width,
        "height": r.height,
        "fps": r.fps,
        "codec": r.codec,
        "frame_count": r.frame_count,
        "telemetry_path": r.telemetry_path,
        "status": r.status,
        "metadata_json": r.metadata_json or {},
        "created_at": r.created_at,
    }


def _row_to_spot(r: WatchSpotRow) -> dict[str, Any]:
    return {
        "id": r.id,
        "video_id": r.video_id,
        "name": r.name,
        "monitoring_intent": r.monitoring_intent,
        "polygon": r.polygon or [],
        "baseline_frame_sec": r.baseline_frame_sec,
        "zone_id": r.zone_id,
        "restricted": bool(r.restricted),
        "enabled": bool(r.enabled),
        "baseline_crop_url": r.baseline_crop_url,
        "metadata_json": r.metadata_json or {},
        "created_at": r.created_at,
    }


def _row_to_session(r: PatrolSessionRow) -> dict[str, Any]:
    return {
        "id": r.id,
        "video_id": r.video_id,
        "mode": r.mode,
        "status": r.status,
        "monitoring_intent": r.monitoring_intent,
        "one_sentence_summary": r.one_sentence_summary or "",
        "frame_count": r.frame_count,
        "event_count": r.event_count,
        "alert_count": r.alert_count,
        "started_at": r.started_at,
        "completed_at": r.completed_at,
        "metadata_json": r.metadata_json or {},
    }


def _row_to_frame(r: FrameRow, similarity_score: Optional[float] = None) -> dict[str, Any]:
    return {
        "id": r.id,
        "session_id": r.session_id,
        "video_id": r.video_id,
        "frame_idx": r.frame_idx,
        "sec": r.sec,
        "timestamp_iso": r.timestamp_iso,
        "clock_time": r.clock_time,
        "image_url": r.image_url,
        "thumbnail_url": r.thumbnail_url,
        "zone_id": r.zone_id,
        "telemetry": r.telemetry or {},
        "ocr_text": r.ocr_text or "",
        "ocr_hits": r.ocr_hits or [],
        "detections": r.detections or [],
        "spot_states": r.spot_states or [],
        "caption": r.caption or "",
        "tags": r.tags or [],
        "vlm_called": bool(r.vlm_called),
        "trigger_reason": r.trigger_reason,
        "similarity_score": round(similarity_score, 4) if similarity_score is not None else None,
        "created_at": r.created_at,
    }


def _row_to_event(r: EventRow) -> dict[str, Any]:
    return {
        "id": r.id,
        "session_id": r.session_id,
        "video_id": r.video_id,
        "frame_id": r.frame_id,
        "frame_idx": r.frame_idx,
        "sec": r.sec,
        "timestamp_iso": r.timestamp_iso,
        "event_type": r.event_type,
        "spot_id": r.spot_id,
        "spot_name": r.spot_name,
        "zone_id": r.zone_id,
        "track_id": r.track_id,
        "object_label": r.object_label,
        "severity": r.severity,
        "summary": r.summary,
        "evidence_json": r.evidence_json or {},
        "created_at": r.created_at,
    }


def _row_to_track(r: TrackRow) -> dict[str, Any]:
    return {
        "id": r.id,
        "session_id": r.session_id,
        "video_id": r.video_id,
        "track_id": r.track_id,
        "label": r.label,
        "attributes": r.attributes or {},
        "first_seen_sec": r.first_seen_sec,
        "last_seen_sec": r.last_seen_sec,
        "total_dwell_sec": r.total_dwell_sec,
        "entry_count": r.entry_count,
        "spot_ids": r.spot_ids or [],
        "zone_ids": r.zone_ids or [],
        "signature": r.signature,
        "updated_at": r.updated_at,
    }


def _row_to_alert(r: AlertRow) -> dict[str, Any]:
    return {
        "id": r.id,
        "session_id": r.session_id,
        "video_id": r.video_id,
        "rule_id": r.rule_id,
        "rule_name": r.rule_name,
        "frame_id": r.frame_id,
        "frame_idx": r.frame_idx,
        "sec": r.sec,
        "timestamp_iso": r.timestamp_iso,
        "zone_id": r.zone_id,
        "spot_id": r.spot_id,
        "spot_name": r.spot_name,
        "track_id": r.track_id,
        "severity": r.severity,
        "status": r.status,
        "title": r.title,
        "summary": r.summary,
        "recommended_action": r.recommended_action or "",
        "evidence_json": r.evidence_json or {},
        "notification_payload": r.notification_payload or {},
        "acknowledged_at": r.acknowledged_at,
        "resolved_at": r.resolved_at,
        "created_at": r.created_at,
    }


def _row_to_rule(r: AlertRuleRow) -> dict[str, Any]:
    return {
        "id": r.id,
        "name": r.name,
        "description": r.description or "",
        "enabled": bool(r.enabled),
        "severity": r.severity,
        "zone_ids": r.zone_ids or [],
        "spot_names": r.spot_names or [],
        "object_classes": r.object_classes or [],
        "time_window_start": r.time_window_start,
        "time_window_end": r.time_window_end,
        "min_dwell_sec": r.min_dwell_sec,
        "min_repeats": r.min_repeats,
        "extra_object_flag": bool(r.extra_object_flag),
        "restricted_zone_only": bool(r.restricted_zone_only),
        "ocr_keywords": r.ocr_keywords or [],
        "cooldown_sec": r.cooldown_sec,
        "recommended_action": r.recommended_action or "",
        "notification_channels": r.notification_channels or ["email", "slack"],
        "source": r.source or "db",
        "created_at": r.created_at,
        "updated_at": r.updated_at,
    }


def _row_to_metrics(r: PipelineMetricsRow) -> dict[str, Any]:
    return {
        "id": r.id,
        "session_id": r.session_id,
        "video_id": r.video_id,
        "strategy": r.strategy,
        "total_frames": r.total_frames,
        "vlm_calls_made": r.vlm_calls_made,
        "vlm_calls_skipped": r.vlm_calls_skipped,
        "vlm_saved_pct": r.vlm_saved_pct,
        "ocr_hit_count": r.ocr_hit_count,
        "ocr_frames_with_hits": r.ocr_frames_with_hits,
        "event_count": r.event_count,
        "alert_count": r.alert_count,
        "avg_frame_latency_ms": r.avg_frame_latency_ms,
        "total_latency_ms": r.total_latency_ms,
        "est_cost_usd": r.est_cost_usd,
        "recorded_at": r.recorded_at,
    }


def _row_to_benchmark(r: BenchmarkRow) -> dict[str, Any]:
    return {
        "id": r.id,
        "strategy": r.strategy,
        "video_id": r.video_id,
        "event_recall": r.event_recall,
        "alert_recall": r.alert_recall,
        "false_positive_rate": r.false_positive_rate,
        "ocr_hit_rate": r.ocr_hit_rate,
        "vlm_calls": r.vlm_calls,
        "vlm_saved_pct": r.vlm_saved_pct,
        "est_cost_usd": r.est_cost_usd,
        "avg_latency_ms": r.avg_latency_ms,
        "details_json": r.details_json or {},
        "created_at": r.created_at,
    }


def _make_engine(database_url: str) -> Engine:
    if database_url.startswith("sqlite"):
        kwargs: dict[str, Any] = {"connect_args": {"check_same_thread": False}}
        if ":memory:" in database_url:
            kwargs["poolclass"] = StaticPool
        engine = create_engine(database_url, **kwargs)

        @event.listens_for(engine, "connect")
        def _set_sqlite_pragma(dbapi_connection: Any, _connection_record: Any) -> None:
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

        return engine
    return create_engine(database_url, pool_pre_ping=True)


class Repository:
    """Unified persistence and hybrid search repository."""

    def __init__(
        self,
        database_url: Optional[str] = None,
        session_factory: Optional[sessionmaker[Session]] = None,
    ) -> None:
        if session_factory is not None:
            self._session_factory = session_factory
            self._engine = session_factory.kw.get("bind")
            self.database_url = str(self._engine.url) if self._engine is not None else "custom"
        else:
            self.database_url = database_url or settings.resolved_database_url
            self._engine = _make_engine(self.database_url)
            self._session_factory = sessionmaker(bind=self._engine, expire_on_commit=False)

    @property
    def engine(self) -> Optional[Engine]:
        return self._engine

    def init_db(self) -> None:
        """Create all tables if they do not yet exist."""
        if self._engine is not None:
            Base.metadata.create_all(self._engine)

    def _session(self) -> Session:
        return self._session_factory()

    # ── Videos ──────────────────────────────────────────────────────────────

    def create_video(self, data: dict[str, Any]) -> dict[str, Any]:
        video_id = data.get("id") or _new_id("vid")
        with self._session() as s:
            existing = s.get(VideoRow, video_id)
            if existing is not None:
                for key in (
                    "title",
                    "source_path",
                    "source_url",
                    "license",
                    "duration_sec",
                    "width",
                    "height",
                    "fps",
                    "codec",
                    "frame_count",
                    "telemetry_path",
                    "status",
                    "metadata_json",
                ):
                    if key in data and data[key] is not None:
                        setattr(existing, key, data[key])
                s.commit()
                s.refresh(existing)
                return _row_to_video(existing)

            row = VideoRow(
                id=video_id,
                title=data["title"],
                source_path=data.get("source_path"),
                source_url=data.get("source_url"),
                license=data.get("license"),
                duration_sec=float(data.get("duration_sec") or 0.0),
                width=int(data.get("width") or 0),
                height=int(data.get("height") or 0),
                fps=float(data.get("fps") or 1.0),
                codec=data.get("codec"),
                frame_count=int(data.get("frame_count") or 0),
                telemetry_path=data.get("telemetry_path"),
                status=data.get("status") or "ready",
                metadata_json=data.get("metadata_json") or {},
            )
            s.add(row)
            s.commit()
            s.refresh(row)
            return _row_to_video(row)

    def get_video(self, video_id: str) -> Optional[dict[str, Any]]:
        with self._session() as s:
            row = s.get(VideoRow, video_id)
            return _row_to_video(row) if row else None

    def list_videos(self) -> list[dict[str, Any]]:
        with self._session() as s:
            rows = s.scalars(select(VideoRow).order_by(VideoRow.created_at.desc())).all()
            return [_row_to_video(r) for r in rows]

    def delete_video(self, video_id: str) -> bool:
        with self._session() as s:
            row = s.get(VideoRow, video_id)
            if not row:
                return False
            s.delete(row)
            s.commit()
            return True

    def count_videos(self) -> int:
        with self._session() as s:
            return int(s.scalar(select(func.count(VideoRow.id))) or 0)

    # ── Watch Spots ─────────────────────────────────────────────────────────

    def create_watch_spot(self, video_id: str, data: dict[str, Any]) -> dict[str, Any]:
        spot_id = data.get("id") or _new_id("spot")
        with self._session() as s:
            row = WatchSpotRow(
                id=spot_id,
                video_id=video_id,
                name=data["name"],
                monitoring_intent=data.get("monitoring_intent")
                or "Monitor for unauthorized entries, loitering, or unattended objects.",
                polygon=data["polygon"],
                baseline_frame_sec=int(data.get("baseline_frame_sec") or 0),
                zone_id=data.get("zone_id"),
                restricted=bool(data.get("restricted", False)),
                enabled=bool(data.get("enabled", True)),
                baseline_crop_url=data.get("baseline_crop_url"),
                metadata_json=data.get("metadata_json") or {},
            )
            s.add(row)
            s.commit()
            s.refresh(row)
            return _row_to_spot(row)

    def get_watch_spot(self, spot_id: str) -> Optional[dict[str, Any]]:
        with self._session() as s:
            row = s.get(WatchSpotRow, spot_id)
            return _row_to_spot(row) if row else None

    def list_watch_spots(
        self, video_id: Optional[str] = None, enabled_only: bool = False
    ) -> list[dict[str, Any]]:
        with self._session() as s:
            stmt = select(WatchSpotRow)
            if video_id is not None:
                stmt = stmt.where(WatchSpotRow.video_id == video_id)
            if enabled_only:
                stmt = stmt.where(WatchSpotRow.enabled.is_(True))
            stmt = stmt.order_by(WatchSpotRow.created_at.asc())
            return [_row_to_spot(r) for r in s.scalars(stmt).all()]

    def update_watch_spot(self, spot_id: str, updates: dict[str, Any]) -> Optional[dict[str, Any]]:
        with self._session() as s:
            row = s.get(WatchSpotRow, spot_id)
            if not row:
                return None
            for key in (
                "name",
                "monitoring_intent",
                "polygon",
                "baseline_frame_sec",
                "zone_id",
                "restricted",
                "enabled",
                "baseline_crop_url",
                "metadata_json",
            ):
                if key in updates and updates[key] is not None:
                    setattr(row, key, updates[key])
            s.commit()
            s.refresh(row)
            return _row_to_spot(row)

    def delete_watch_spot(self, spot_id: str) -> bool:
        with self._session() as s:
            row = s.get(WatchSpotRow, spot_id)
            if not row:
                return False
            s.delete(row)
            s.commit()
            return True

    # ── Patrol Sessions ─────────────────────────────────────────────────────

    def create_session(self, data: dict[str, Any]) -> dict[str, Any]:
        session_id = data.get("id") or _new_id("sess")
        with self._session() as s:
            row = PatrolSessionRow(
                id=session_id,
                video_id=data["video_id"],
                mode=data.get("mode") or "hybrid",
                status=data.get("status") or "running",
                monitoring_intent=data.get("monitoring_intent"),
                one_sentence_summary=data.get("one_sentence_summary") or "",
                frame_count=int(data.get("frame_count") or 0),
                event_count=int(data.get("event_count") or 0),
                alert_count=int(data.get("alert_count") or 0),
                started_at=data.get("started_at") or _utcnow(),
                completed_at=data.get("completed_at"),
                metadata_json=data.get("metadata_json") or {},
            )
            s.add(row)
            s.commit()
            s.refresh(row)
            return _row_to_session(row)

    def get_session(self, session_id: str) -> Optional[dict[str, Any]]:
        with self._session() as s:
            row = s.get(PatrolSessionRow, session_id)
            return _row_to_session(row) if row else None

    def list_sessions(self, video_id: Optional[str] = None) -> list[dict[str, Any]]:
        with self._session() as s:
            stmt = select(PatrolSessionRow)
            if video_id is not None:
                stmt = stmt.where(PatrolSessionRow.video_id == video_id)
            stmt = stmt.order_by(PatrolSessionRow.started_at.desc())
            return [_row_to_session(r) for r in s.scalars(stmt).all()]

    def update_session(self, session_id: str, updates: dict[str, Any]) -> Optional[dict[str, Any]]:
        with self._session() as s:
            row = s.get(PatrolSessionRow, session_id)
            if not row:
                return None
            for key in (
                "mode",
                "status",
                "monitoring_intent",
                "one_sentence_summary",
                "frame_count",
                "event_count",
                "alert_count",
                "completed_at",
                "metadata_json",
            ):
                if key in updates and updates[key] is not None:
                    setattr(row, key, updates[key])
            s.commit()
            s.refresh(row)
            return _row_to_session(row)

    # ── Frames ──────────────────────────────────────────────────────────────

    def save_frame(self, data: dict[str, Any]) -> dict[str, Any]:
        frame_id = data.get("id") or _new_id("frm")
        emb = data.get("embedding") or data.get("embedding_json")
        if isinstance(emb, np.ndarray):
            emb = [float(x) for x in emb.tolist()]
        with self._session() as s:
            existing = s.get(FrameRow, frame_id)
            if existing is not None:
                row = existing
            else:
                row = FrameRow(
                    id=frame_id,
                    session_id=data["session_id"],
                    video_id=data["video_id"],
                    frame_idx=int(data.get("frame_idx") or 0),
                    sec=int(data.get("sec") or 0),
                )
                s.add(row)
            row.frame_idx = int(data.get("frame_idx", row.frame_idx))
            row.sec = int(data.get("sec", row.sec))
            row.timestamp_iso = data.get("timestamp_iso")
            row.clock_time = data.get("clock_time")
            row.image_url = data.get("image_url")
            row.thumbnail_url = data.get("thumbnail_url")
            row.zone_id = data.get("zone_id")
            row.telemetry = data.get("telemetry") or {}
            row.ocr_text = data.get("ocr_text") or ""
            row.ocr_hits = data.get("ocr_hits") or []
            row.detections = data.get("detections") or []
            row.spot_states = data.get("spot_states") or []
            row.caption = data.get("caption") or ""
            row.tags = data.get("tags") or []
            row.vlm_called = bool(data.get("vlm_called", False))
            row.trigger_reason = data.get("trigger_reason")
            if emb is not None:
                row.embedding_json = emb
            s.commit()
            s.refresh(row)
            return _row_to_frame(row)

    def get_frame(self, frame_id: str) -> Optional[dict[str, Any]]:
        with self._session() as s:
            row = s.get(FrameRow, frame_id)
            return _row_to_frame(row) if row else None

    def get_frame_by_sec(self, session_id: str, sec: int) -> Optional[dict[str, Any]]:
        with self._session() as s:
            row = s.scalars(
                select(FrameRow).where(FrameRow.session_id == session_id, FrameRow.sec == sec)
            ).first()
            return _row_to_frame(row) if row else None

    def count_frames(
        self, session_id: Optional[str] = None, video_id: Optional[str] = None
    ) -> int:
        with self._session() as s:
            stmt = select(func.count(FrameRow.id))
            if session_id is not None:
                stmt = stmt.where(FrameRow.session_id == session_id)
            if video_id is not None:
                stmt = stmt.where(FrameRow.video_id == video_id)
            return int(s.scalar(stmt) or 0)

    def query_frames(
        self,
        session_id: Optional[str] = None,
        video_id: Optional[str] = None,
        spot_id: Optional[str] = None,
        object_class: Optional[str] = None,
        ocr_q: Optional[str] = None,
        start_sec: Optional[int] = None,
        end_sec: Optional[int] = None,
        query_embedding: Optional[Sequence[float] | np.ndarray] = None,
        text_q: Optional[str] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[dict[str, Any]]:
        """Hybrid SQL + JSON + NumPy cosine-similarity frame query."""
        with self._session() as s:
            stmt = select(FrameRow)
            if session_id is not None:
                stmt = stmt.where(FrameRow.session_id == session_id)
            if video_id is not None:
                stmt = stmt.where(FrameRow.video_id == video_id)
            if start_sec is not None:
                stmt = stmt.where(FrameRow.sec >= start_sec)
            if end_sec is not None:
                stmt = stmt.where(FrameRow.sec <= end_sec)
            stmt = stmt.order_by(FrameRow.sec.asc(), FrameRow.frame_idx.asc())
            rows = s.scalars(stmt).all()

        spot_q = spot_id.strip().lower() if spot_id else None
        obj_q = object_class.strip().lower() if object_class else None
        ocr_term = ocr_q.strip().lower() if ocr_q else None
        text_terms = [t for t in (text_q or "").strip().lower().split() if t]

        q_vec: Optional[np.ndarray] = None
        if query_embedding is not None and len(query_embedding) > 0:
            q_vec = np.asarray(query_embedding, dtype=np.float32)

        scored: list[tuple[float, int, int, dict[str, Any]]] = []
        for r in rows:
            # 1. Spot filter (matches spot_id OR spot_name OR zone_id)
            if spot_q:
                states = r.spot_states or []
                matched_spot = False
                if r.zone_id and r.zone_id.lower() == spot_q:
                    matched_spot = True
                for st in states:
                    sid = str(st.get("spot_id") or "").lower()
                    sname = str(st.get("spot_name") or "").lower()
                    if spot_q in (sid, sname) or spot_q in sname:
                        matched_spot = True
                        break
                if not matched_spot:
                    continue

            # 2. Object class filter
            if obj_q:
                dets = r.detections or []
                tags = [str(t).lower() for t in (r.tags or [])]
                states = r.spot_states or []
                matched_obj = False
                for d in dets:
                    lbl = str(d.get("label") or "").lower()
                    attrs_str = " ".join(str(v).lower() for v in (d.get("attributes") or {}).values())
                    if obj_q in lbl or obj_q in attrs_str:
                        matched_obj = True
                        break
                if not matched_obj:
                    for t in tags:
                        if obj_q in t:
                            matched_obj = True
                            break
                if not matched_obj:
                    for st in states:
                        if any(obj_q in str(ol).lower() for ol in (st.get("object_labels") or [])):
                            matched_obj = True
                            break
                if not matched_obj:
                    continue

            # 3. OCR keyword filter
            if ocr_term:
                ocr_blob = (r.ocr_text or "").lower()
                if ocr_term not in ocr_blob:
                    hits_blob = " ".join(str(h.get("text") or "").lower() for h in (r.ocr_hits or []))
                    if ocr_term not in hits_blob:
                        continue

            # 4. Lexical + vector hybrid scoring
            haystack_parts = [
                r.caption or "",
                r.ocr_text or "",
                " ".join(str(t) for t in (r.tags or [])),
                r.zone_id or "",
            ]
            for d in r.detections or []:
                haystack_parts.append(str(d.get("label") or ""))
                haystack_parts.extend(str(v) for v in (d.get("attributes") or {}).values())
            for st in r.spot_states or []:
                haystack_parts.append(str(st.get("spot_name") or ""))
                haystack_parts.append(str(st.get("status") or ""))
                haystack_parts.append(str(st.get("note") or ""))
                haystack_parts.extend(str(x) for x in (st.get("object_labels") or []))
            haystack = " ".join(haystack_parts).lower()

            lexical_score = 0.0
            if text_terms:
                matched_terms = sum(1 for t in text_terms if t in haystack)
                lexical_score = matched_terms / len(text_terms)

            vec_score = 0.0
            if q_vec is not None and r.embedding_json:
                d_vec = np.asarray(r.embedding_json, dtype=np.float32)
                vec_score = _cosine_similarity(q_vec, d_vec)

            if text_terms and q_vec is not None:
                combined = 0.6 * vec_score + 0.4 * lexical_score
                if matched_terms == 0 and vec_score < 0.08:
                    continue
                scored.append((combined, r.sec, r.frame_idx, _row_to_frame(r, combined)))
            elif q_vec is not None:
                scored.append((vec_score, r.sec, r.frame_idx, _row_to_frame(r, vec_score)))
            elif text_terms:
                if lexical_score == 0.0:
                    continue
                scored.append((lexical_score, r.sec, r.frame_idx, _row_to_frame(r, lexical_score)))
            else:
                scored.append((0.0, r.sec, r.frame_idx, _row_to_frame(r)))

        if q_vec is not None or text_terms:
            scored.sort(key=lambda item: (-item[0], item[1], item[2]))
        else:
            scored.sort(key=lambda item: (item[1], item[2]))

        sliced = scored[offset : offset + limit] if limit is not None else scored[offset:]
        return [item[3] for item in sliced]

    # ── Tracks ──────────────────────────────────────────────────────────────

    def upsert_track(self, data: dict[str, Any]) -> dict[str, Any]:
        session_id = data["session_id"]
        track_id = data["track_id"]
        with self._session() as s:
            existing = s.scalars(
                select(TrackRow).where(
                    TrackRow.session_id == session_id, TrackRow.track_id == track_id
                )
            ).first()
            if existing is None:
                row = TrackRow(
                    id=data.get("id") or _new_id("trk"),
                    session_id=session_id,
                    video_id=data["video_id"],
                    track_id=track_id,
                    label=data["label"],
                    attributes=data.get("attributes") or {},
                    first_seen_sec=int(data.get("first_seen_sec") or 0),
                    last_seen_sec=int(data.get("last_seen_sec") or 0),
                    total_dwell_sec=int(data.get("total_dwell_sec") or 0),
                    entry_count=int(data.get("entry_count") or 1),
                    spot_ids=list(data.get("spot_ids") or []),
                    zone_ids=list(data.get("zone_ids") or []),
                    signature=data.get("signature"),
                    updated_at=_utcnow(),
                )
                s.add(row)
                s.commit()
                s.refresh(row)
                return _row_to_track(row)

            existing.label = data.get("label", existing.label)
            if data.get("attributes"):
                merged = dict(existing.attributes or {})
                merged.update(data["attributes"])
                existing.attributes = merged
            first_seen = data.get("first_seen_sec")
            if first_seen is not None:
                existing.first_seen_sec = min(existing.first_seen_sec, int(first_seen))
            last_seen = data.get("last_seen_sec")
            if last_seen is not None:
                existing.last_seen_sec = max(existing.last_seen_sec, int(last_seen))
            if data.get("total_dwell_sec") is not None:
                existing.total_dwell_sec = max(existing.total_dwell_sec, int(data["total_dwell_sec"]))
            if data.get("entry_count") is not None:
                existing.entry_count = max(existing.entry_count, int(data["entry_count"]))
            if data.get("spot_ids"):
                existing.spot_ids = sorted(set(existing.spot_ids or []) | set(data["spot_ids"]))
            if data.get("zone_ids"):
                existing.zone_ids = sorted(set(existing.zone_ids or []) | set(data["zone_ids"]))
            if data.get("signature"):
                existing.signature = data["signature"]
            existing.updated_at = _utcnow()
            s.commit()
            s.refresh(existing)
            return _row_to_track(existing)

    def query_tracks(
        self,
        session_id: Optional[str] = None,
        video_id: Optional[str] = None,
        label: Optional[str] = None,
        min_entries: Optional[int] = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        with self._session() as s:
            stmt = select(TrackRow)
            if session_id is not None:
                stmt = stmt.where(TrackRow.session_id == session_id)
            if video_id is not None:
                stmt = stmt.where(TrackRow.video_id == video_id)
            if min_entries is not None:
                stmt = stmt.where(TrackRow.entry_count >= min_entries)
            stmt = stmt.order_by(TrackRow.first_seen_sec.asc())
            rows = s.scalars(stmt).all()
        if label:
            lq = label.strip().lower()
            rows = [
                r
                for r in rows
                if lq in r.label.lower()
                or lq in " ".join(str(v).lower() for v in (r.attributes or {}).values())
            ]
        return [_row_to_track(r) for r in rows[:limit]]

    # ── Events ──────────────────────────────────────────────────────────────

    def save_event(self, data: dict[str, Any]) -> dict[str, Any]:
        event_id = data.get("id") or _new_id("evt")
        with self._session() as s:
            row = EventRow(
                id=event_id,
                session_id=data["session_id"],
                video_id=data["video_id"],
                frame_id=data.get("frame_id"),
                frame_idx=data.get("frame_idx"),
                sec=int(data.get("sec") or 0),
                timestamp_iso=data.get("timestamp_iso"),
                event_type=data["event_type"],
                spot_id=data.get("spot_id"),
                spot_name=data.get("spot_name"),
                zone_id=data.get("zone_id"),
                track_id=data.get("track_id"),
                object_label=data.get("object_label"),
                severity=data.get("severity") or "INFO",
                summary=data["summary"],
                evidence_json=data.get("evidence_json") or {},
            )
            s.add(row)
            s.commit()
            s.refresh(row)
            return _row_to_event(row)

    def query_events(
        self,
        session_id: Optional[str] = None,
        video_id: Optional[str] = None,
        spot_id: Optional[str] = None,
        event_type: Optional[str] = None,
        severity: Optional[str] = None,
        object_class: Optional[str] = None,
        start_sec: Optional[int] = None,
        end_sec: Optional[int] = None,
        text_q: Optional[str] = None,
        limit: int = 200,
        offset: int = 0,
    ) -> list[dict[str, Any]]:
        with self._session() as s:
            stmt = select(EventRow)
            if session_id is not None:
                stmt = stmt.where(EventRow.session_id == session_id)
            if video_id is not None:
                stmt = stmt.where(EventRow.video_id == video_id)
            if event_type is not None:
                stmt = stmt.where(EventRow.event_type == event_type)
            if severity is not None:
                stmt = stmt.where(EventRow.severity == severity.upper())
            if start_sec is not None:
                stmt = stmt.where(EventRow.sec >= start_sec)
            if end_sec is not None:
                stmt = stmt.where(EventRow.sec <= end_sec)
            stmt = stmt.order_by(EventRow.sec.asc(), EventRow.created_at.asc())
            rows = s.scalars(stmt).all()

        spot_q = spot_id.strip().lower() if spot_id else None
        obj_q = object_class.strip().lower() if object_class else None
        tq = text_q.strip().lower() if text_q else None

        result: list[dict[str, Any]] = []
        for r in rows:
            if spot_q:
                sid = (r.spot_id or "").lower()
                sname = (r.spot_name or "").lower()
                zid = (r.zone_id or "").lower()
                if spot_q not in (sid, sname, zid) and spot_q not in sname:
                    continue
            if obj_q:
                blob = f"{r.object_label or ''} {r.summary}".lower()
                if obj_q not in blob:
                    continue
            if tq:
                blob = f"{r.event_type} {r.spot_name or ''} {r.zone_id or ''} {r.object_label or ''} {r.summary}".lower()
                if not all(term in blob for term in tq.split()):
                    continue
            result.append(_row_to_event(r))
        return result[offset : offset + limit] if limit is not None else result[offset:]

    # ── Alert Rules ─────────────────────────────────────────────────────────

    def create_rule(self, data: dict[str, Any]) -> dict[str, Any]:
        rule_id = data.get("id") or _new_id("rule")
        with self._session() as s:
            existing = s.scalars(
                select(AlertRuleRow).where(AlertRuleRow.name == data["name"])
            ).first()
            if existing is not None:
                return _row_to_rule(existing)
            row = AlertRuleRow(
                id=rule_id,
                name=data["name"],
                description=data.get("description") or "",
                enabled=bool(data.get("enabled", True)),
                severity=(data.get("severity") or "HIGH").upper(),
                zone_ids=list(data.get("zone_ids") or []),
                spot_names=list(data.get("spot_names") or []),
                object_classes=list(data.get("object_classes") or []),
                time_window_start=data.get("time_window_start"),
                time_window_end=data.get("time_window_end"),
                min_dwell_sec=data.get("min_dwell_sec"),
                min_repeats=data.get("min_repeats"),
                extra_object_flag=bool(data.get("extra_object_flag", False)),
                restricted_zone_only=bool(data.get("restricted_zone_only", False)),
                ocr_keywords=list(data.get("ocr_keywords") or []),
                cooldown_sec=int(data.get("cooldown_sec", 30)),
                recommended_action=data.get("recommended_action") or "",
                notification_channels=list(data.get("notification_channels") or ["email", "slack"]),
                source=data.get("source") or "db",
            )
            s.add(row)
            s.commit()
            s.refresh(row)
            return _row_to_rule(row)

    def get_rule(self, rule_id: str) -> Optional[dict[str, Any]]:
        with self._session() as s:
            row = s.get(AlertRuleRow, rule_id)
            return _row_to_rule(row) if row else None

    def list_rules(self, enabled_only: bool = False) -> list[dict[str, Any]]:
        with self._session() as s:
            stmt = select(AlertRuleRow)
            if enabled_only:
                stmt = stmt.where(AlertRuleRow.enabled.is_(True))
            stmt = stmt.order_by(AlertRuleRow.created_at.asc())
            return [_row_to_rule(r) for r in s.scalars(stmt).all()]

    def update_rule(self, rule_id: str, updates: dict[str, Any]) -> Optional[dict[str, Any]]:
        with self._session() as s:
            row = s.get(AlertRuleRow, rule_id)
            if not row:
                return None
            fields = (
                "name",
                "description",
                "enabled",
                "severity",
                "zone_ids",
                "spot_names",
                "object_classes",
                "time_window_start",
                "time_window_end",
                "min_dwell_sec",
                "min_repeats",
                "extra_object_flag",
                "restricted_zone_only",
                "ocr_keywords",
                "cooldown_sec",
                "recommended_action",
                "notification_channels",
            )
            for key in fields:
                if key in updates and updates[key] is not None:
                    val = updates[key].upper() if key == "severity" else updates[key]
                    setattr(row, key, val)
            row.updated_at = _utcnow()
            s.commit()
            s.refresh(row)
            return _row_to_rule(row)

    def delete_rule(self, rule_id: str) -> bool:
        with self._session() as s:
            row = s.get(AlertRuleRow, rule_id)
            if not row:
                return False
            s.delete(row)
            s.commit()
            return True

    def seed_default_rules(self, rules: list[dict[str, Any]]) -> list[dict[str, Any]]:
        seeded: list[dict[str, Any]] = []
        for rule in rules:
            r = dict(rule)
            r.setdefault("source", "yaml")
            seeded.append(self.create_rule(r))
        return seeded

    # ── Alerts ──────────────────────────────────────────────────────────────

    def save_alert(self, data: dict[str, Any]) -> dict[str, Any]:
        alert_id = data.get("id") or _new_id("alrt")
        with self._session() as s:
            row = AlertRow(
                id=alert_id,
                session_id=data["session_id"],
                video_id=data["video_id"],
                rule_id=data.get("rule_id"),
                rule_name=data.get("rule_name"),
                frame_id=data.get("frame_id"),
                frame_idx=data.get("frame_idx"),
                sec=int(data.get("sec") or 0),
                timestamp_iso=data.get("timestamp_iso"),
                zone_id=data.get("zone_id"),
                spot_id=data.get("spot_id"),
                spot_name=data.get("spot_name"),
                track_id=data.get("track_id"),
                severity=(data.get("severity") or "MEDIUM").upper(),
                status=(data.get("status") or "OPEN").upper(),
                title=data["title"],
                summary=data["summary"],
                recommended_action=data.get("recommended_action") or "",
                evidence_json=data.get("evidence_json") or {},
                notification_payload=data.get("notification_payload") or {},
            )
            s.add(row)
            s.commit()
            s.refresh(row)
            return _row_to_alert(row)

    def get_alert(self, alert_id: str) -> Optional[dict[str, Any]]:
        with self._session() as s:
            row = s.get(AlertRow, alert_id)
            return _row_to_alert(row) if row else None

    def query_alerts(
        self,
        session_id: Optional[str] = None,
        video_id: Optional[str] = None,
        severity: Optional[str] = None,
        status: Optional[str] = None,
        spot_id: Optional[str] = None,
        limit: int = 200,
        offset: int = 0,
    ) -> list[dict[str, Any]]:
        with self._session() as s:
            stmt = select(AlertRow)
            if session_id is not None:
                stmt = stmt.where(AlertRow.session_id == session_id)
            if video_id is not None:
                stmt = stmt.where(AlertRow.video_id == video_id)
            if severity is not None:
                stmt = stmt.where(AlertRow.severity == severity.upper())
            if status is not None:
                stmt = stmt.where(AlertRow.status == status.upper())
            stmt = stmt.order_by(AlertRow.created_at.desc(), AlertRow.sec.asc())
            rows = s.scalars(stmt).all()

        spot_q = spot_id.strip().lower() if spot_id else None
        out: list[dict[str, Any]] = []
        for r in rows:
            if spot_q:
                sid = (r.spot_id or "").lower()
                sname = (r.spot_name or "").lower()
                zid = (r.zone_id or "").lower()
                if spot_q not in (sid, sname, zid) and spot_q not in sname:
                    continue
            out.append(_row_to_alert(r))
        return out[offset : offset + limit] if limit is not None else out[offset:]

    def update_alert(
        self, alert_id: str, status: str, note: Optional[str] = None
    ) -> Optional[dict[str, Any]]:
        new_status = status.upper()
        with self._session() as s:
            row = s.get(AlertRow, alert_id)
            if not row:
                return None
            row.status = new_status
            now = _utcnow()
            if new_status == "ACKNOWLEDGED":
                row.acknowledged_at = now
            elif new_status == "RESOLVED":
                if row.acknowledged_at is None:
                    row.acknowledged_at = now
                row.resolved_at = now
            if note:
                ev = dict(row.evidence_json or {})
                ev["operator_note"] = note
                row.evidence_json = ev
            s.commit()
            s.refresh(row)
            return _row_to_alert(row)

    # ── Metrics & Benchmarks ────────────────────────────────────────────────

    def save_metrics(self, data: dict[str, Any]) -> dict[str, Any]:
        session_id = data["session_id"]
        with self._session() as s:
            existing = s.scalars(
                select(PipelineMetricsRow).where(PipelineMetricsRow.session_id == session_id)
            ).first()
            if existing is None:
                row = PipelineMetricsRow(
                    id=data.get("id") or _new_id("met"),
                    session_id=session_id,
                    video_id=data["video_id"],
                )
                s.add(row)
            else:
                row = existing
            row.strategy = data.get("strategy") or "hybrid"
            row.total_frames = int(data.get("total_frames") or 0)
            row.vlm_calls_made = int(data.get("vlm_calls_made") or 0)
            row.vlm_calls_skipped = int(data.get("vlm_calls_skipped") or 0)
            row.vlm_saved_pct = float(data.get("vlm_saved_pct") or 0.0)
            row.ocr_hit_count = int(data.get("ocr_hit_count") or 0)
            row.ocr_frames_with_hits = int(data.get("ocr_frames_with_hits") or 0)
            row.event_count = int(data.get("event_count") or 0)
            row.alert_count = int(data.get("alert_count") or 0)
            row.avg_frame_latency_ms = float(data.get("avg_frame_latency_ms") or 0.0)
            row.total_latency_ms = float(data.get("total_latency_ms") or 0.0)
            row.est_cost_usd = float(data.get("est_cost_usd") or 0.0)
            row.recorded_at = _utcnow()
            s.commit()
            s.refresh(row)
            return _row_to_metrics(row)

    def get_metrics(self, session_id: str) -> Optional[dict[str, Any]]:
        with self._session() as s:
            row = s.scalars(
                select(PipelineMetricsRow).where(PipelineMetricsRow.session_id == session_id)
            ).first()
            return _row_to_metrics(row) if row else None

    def save_benchmark(self, data: dict[str, Any]) -> dict[str, Any]:
        with self._session() as s:
            existing = s.scalars(
                select(BenchmarkRow).where(
                    BenchmarkRow.strategy == data["strategy"],
                    BenchmarkRow.video_id == data["video_id"],
                )
            ).first()
            if existing is None:
                row = BenchmarkRow(
                    id=data.get("id") or _new_id("bmk"),
                    strategy=data["strategy"],
                    video_id=data["video_id"],
                )
                s.add(row)
            else:
                row = existing
            row.event_recall = float(data.get("event_recall") or 0.0)
            row.alert_recall = float(data.get("alert_recall") or 0.0)
            row.false_positive_rate = float(data.get("false_positive_rate") or 0.0)
            row.ocr_hit_rate = float(data.get("ocr_hit_rate") or 0.0)
            row.vlm_calls = int(data.get("vlm_calls") or 0)
            row.vlm_saved_pct = float(data.get("vlm_saved_pct") or 0.0)
            row.est_cost_usd = float(data.get("est_cost_usd") or 0.0)
            row.avg_latency_ms = float(data.get("avg_latency_ms") or 0.0)
            row.details_json = data.get("details_json") or {}
            row.created_at = _utcnow()
            s.commit()
            s.refresh(row)
            return _row_to_benchmark(row)

    def get_benchmarks(
        self, video_id: Optional[str] = None, strategy: Optional[str] = None
    ) -> list[dict[str, Any]]:
        with self._session() as s:
            stmt = select(BenchmarkRow)
            if video_id is not None:
                stmt = stmt.where(BenchmarkRow.video_id == video_id)
            if strategy is not None:
                stmt = stmt.where(BenchmarkRow.strategy == strategy)
            stmt = stmt.order_by(BenchmarkRow.video_id.asc(), BenchmarkRow.strategy.asc())
            return [_row_to_benchmark(r) for r in s.scalars(stmt).all()]

    def clear_benchmarks(self) -> int:
        with self._session() as s:
            res = s.execute(delete(BenchmarkRow))
            s.commit()
            return int(res.rowcount or 0)
