"""REST and SSE API routes under /api/v1."""

from __future__ import annotations

import asyncio
import json
import logging
import re
import shutil
import subprocess
import uuid
from pathlib import Path
from typing import Any, Optional

import cv2
from fastapi import APIRouter, BackgroundTasks, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import StreamingResponse

from app.config import settings
from app.perception.ocr_tesseract import TesseractOcrEngine
from app.schemas import (
    AlertOut,
    AlertRuleCreate,
    AlertRuleOut,
    AlertRuleUpdate,
    AlertUpdate,
    AnalyzeRequest,
    BenchmarkEntryOut,
    ChatRequest,
    EventOut,
    FrameOut,
    PipelineMetricsOut,
    SessionOut,
    SessionSummaryOut,
    TrackOut,
    VideoOut,
    WatchSpotCreate,
    WatchSpotOut,
    WatchSpotUpdate,
)

from .deps import get_agent, get_embedder, get_ocr_engine, get_pipeline, get_repository, get_vlm_client
from .sse import event_bus

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1", tags=["dronycheck"])


def _safe_slug(raw: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", (raw or "").strip().lower()).strip("_")
    return slug[:48] or f"vid_{uuid.uuid4().hex[:8]}"


def _probe_and_extract_video(video_path: Path, out_dir: Path) -> dict[str, Any]:
    """Probe metadata via ffprobe (or OpenCV fallback) and extract 1-FPS JPEG + WebP thumbnails."""
    out_dir.mkdir(parents=True, exist_ok=True)
    meta: dict[str, Any] = {"duration_sec": 0.0, "width": 0, "height": 0, "fps": 1.0, "codec": "unknown", "frame_count": 0}

    # Use backend-core frame_extractor directly
    try:
        from app.ingestion.frame_extractor import extract_frames, probe_video

        info = probe_video(video_path)
        frames = extract_frames(video_path, out_dir, fps=1.0, max_width=960, jpeg_quality=4, make_thumbnails=True)
        meta["duration_sec"] = float(info.duration_sec or 0.0)
        meta["width"] = int(info.width or 0)
        meta["height"] = int(info.height or 0)
        meta["fps"] = float(info.fps or 1.0)
        meta["codec"] = str(info.codec or "unknown")
        meta["frame_count"] = len(frames)
        return meta
    except Exception as exc:
        logger.warning("backend-core frame_extractor failed, using local fallback: %s", exc)

    ffprobe = settings.resolved_ffprobe_cmd
    ffmpeg = settings.resolved_ffmpeg_cmd

    if ffprobe:
        try:
            res = subprocess.run(
                [ffprobe, "-v", "quiet", "-print_format", "json", "-show_format", "-show_streams", str(video_path)],
                capture_output=True,
                text=True,
                timeout=30,
                check=True,
            )
            parsed = json.loads(res.stdout)
            vstream = next((s for s in parsed.get("streams", []) if s.get("codec_type") == "video"), {})
            fmt = parsed.get("format", {})
            meta["width"] = int(vstream.get("width") or 0)
            meta["height"] = int(vstream.get("height") or 0)
            meta["codec"] = str(vstream.get("codec_name") or "unknown")
            meta["duration_sec"] = float(fmt.get("duration") or vstream.get("duration") or 0.0)
            rfr = str(vstream.get("r_frame_rate") or "1/1")
            if "/" in rfr:
                num, den = rfr.split("/", 1)
                meta["fps"] = round(float(num) / max(1.0, float(den)), 2)
        except Exception as exc:
            logger.warning("ffprobe fallback failed: %s", exc)

    if ffmpeg:
        try:
            subprocess.run(
                [
                    ffmpeg,
                    "-y",
                    "-i",
                    str(video_path),
                    "-vf",
                    "fps=1,scale='min(960,iw)':-2",
                    "-q:v",
                    "4",
                    str(out_dir / "frame_%05d.jpg"),
                ],
                capture_output=True,
                timeout=180,
                check=True,
            )
        except Exception as exc:
            logger.warning("ffmpeg 1-FPS extraction failed, trying OpenCV fallback: %s", exc)

    jpgs = sorted(out_dir.glob("frame_*.jpg"))
    if not jpgs:
        cap = cv2.VideoCapture(str(video_path))
        if cap.isOpened():
            src_fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
            total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
            meta["fps"] = round(float(src_fps), 2)
            meta["width"] = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
            meta["height"] = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
            meta["duration_sec"] = round(total / max(1.0, src_fps), 2)
            step = max(1, int(round(src_fps)))
            frame_idx = 0
            saved = 0
            while True:
                ok, frame = cap.read()
                if not ok:
                    break
                if frame_idx % step == 0:
                    saved += 1
                    cv2.imwrite(str(out_dir / f"frame_{saved:05d}.jpg"), frame, [int(cv2.IMWRITE_JPEG_QUALITY), 85])
                frame_idx += 1
            cap.release()
            jpgs = sorted(out_dir.glob("frame_*.jpg"))

    meta["frame_count"] = len(jpgs)
    if meta["duration_sec"] <= 0 and jpgs:
        meta["duration_sec"] = float(len(jpgs))
    return meta


def _load_telemetry_by_sec(telemetry_path: str | None) -> dict[int, dict[str, Any]]:
    if not telemetry_path:
        return {}
    path = Path(telemetry_path)
    if not path.is_absolute():
        path = settings.data_path / telemetry_path
    if not path.is_file():
        return {}
    out: dict[int, dict[str, Any]] = {}
    for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            pkt = json.loads(line)
            if isinstance(pkt, dict) and "sec" in pkt:
                out[int(float(pkt["sec"]))] = pkt
        except Exception:
            continue
    return out


# ── Health ──────────────────────────────────────────────────────────────────

@router.get("/health")
def health_check() -> dict[str, Any]:
    repo = get_repository()
    ocr = get_ocr_engine()
    vlm = get_vlm_client()
    return {
        "status": "ok",
        "tesseract_available": ocr.available,
        "llm_configured": vlm.is_configured,
        "video_count": repo.count_videos(),
        "frame_count": repo.count_frames(),
    }


# ── Videos ──────────────────────────────────────────────────────────────────

@router.get("/videos", response_model=list[VideoOut])
def list_videos() -> list[dict[str, Any]]:
    return get_repository().list_videos()


@router.get("/videos/{video_id}", response_model=VideoOut)
def get_video(video_id: str) -> dict[str, Any]:
    video = get_repository().get_video(video_id)
    if not video:
        raise HTTPException(status_code=404, detail=f"Video '{video_id}' not found")
    return video


@router.get("/videos/{video_id}/preview-frames")
def get_video_preview_frames(video_id: str, limit: int = Query(default=120, ge=1, le=500)) -> list[dict[str, Any]]:
    repo = get_repository()
    if not repo.get_video(video_id):
        raise HTTPException(status_code=404, detail=f"Video '{video_id}' not found")
    frames_dir = (settings.frames_path / video_id).resolve()
    if not frames_dir.is_relative_to(settings.frames_path.resolve()) or not frames_dir.is_dir():
        return []
    jpgs = sorted(frames_dir.glob("frame_*.jpg"))[:limit]
    return [
        {
            "id": f"preview_{video_id}_{idx}",
            "video_id": video_id,
            "frame_idx": idx,
            "sec": idx,
            "image_url": f"/static/frames/{video_id}/{jpg.name}",
            "thumbnail_url": f"/static/frames/{video_id}/{jpg.with_suffix('.webp').name}"
            if jpg.with_suffix(".webp").is_file()
            else f"/static/frames/{video_id}/{jpg.name}",
        }
        for idx, jpg in enumerate(jpgs)
    ]


MAX_UPLOAD_BYTES = 100 * 1024 * 1024
ALLOWED_VIDEO_EXTENSIONS = {".mp4", ".mov", ".avi", ".mkv", ".webm"}
UPLOAD_CHUNK_BYTES = 1024 * 1024


@router.post("/videos/upload", response_model=VideoOut)
async def upload_video(
    file: UploadFile = File(...),
    title: Optional[str] = Form(default=None),
) -> dict[str, Any]:
    raw_name = Path(file.filename or "upload.mp4").name
    suffix = Path(raw_name).suffix.lower() or ".mp4"
    if suffix not in ALLOWED_VIDEO_EXTENSIONS:
        raise HTTPException(status_code=400, detail=f"Unsupported video format: {suffix}")

    vid_id = f"{_safe_slug(Path(raw_name).stem)}_{uuid.uuid4().hex[:6]}"
    base_dir = settings.raw_videos_path.resolve()
    base_dir.mkdir(parents=True, exist_ok=True)
    dest = (base_dir / f"{vid_id}{suffix}").resolve()
    if not dest.is_relative_to(base_dir):
        raise HTTPException(status_code=400, detail="Invalid upload filename")

    total_written = 0
    try:
        with dest.open("wb") as out:
            while True:
                chunk = await file.read(UPLOAD_CHUNK_BYTES)
                if not chunk:
                    break
                total_written += len(chunk)
                if total_written > MAX_UPLOAD_BYTES:
                    raise HTTPException(status_code=413, detail="Video exceeds 100 MB upload limit")
                out.write(chunk)
    except HTTPException:
        dest.unlink(missing_ok=True)
        raise
    finally:
        await file.close()

    if total_written == 0:
        dest.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail="Uploaded file is empty")

    frames_dir = (settings.frames_path / vid_id).resolve()
    if not frames_dir.is_relative_to(settings.frames_path.resolve()):
        dest.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail="Invalid target path")

    meta = await asyncio.to_thread(_probe_and_extract_video, dest, frames_dir)
    repo = get_repository()
    video = repo.create_video(
        {
            "id": vid_id,
            "title": (title or Path(raw_name).stem).strip()[:120],
            "source_path": str(dest),
            "license": "user_upload",
            "duration_sec": meta["duration_sec"],
            "width": meta["width"],
            "height": meta["height"],
            "fps": meta["fps"],
            "codec": meta["codec"],
            "frame_count": meta["frame_count"],
            "status": "ready",
            "metadata_json": {"uploaded": True, "size_bytes": total_written},
        }
    )
    return video


# ── Watch Spots ─────────────────────────────────────────────────────────────

@router.get("/videos/{video_id}/watch-spots", response_model=list[WatchSpotOut])
def list_watch_spots(video_id: str) -> list[dict[str, Any]]:
    repo = get_repository()
    if not repo.get_video(video_id):
        raise HTTPException(status_code=404, detail=f"Video '{video_id}' not found")
    return repo.list_watch_spots(video_id=video_id)


@router.post("/videos/{video_id}/watch-spots", response_model=WatchSpotOut)
def create_watch_spot(video_id: str, payload: WatchSpotCreate) -> dict[str, Any]:
    repo = get_repository()
    if not repo.get_video(video_id):
        raise HTTPException(status_code=404, detail=f"Video '{video_id}' not found")
    return repo.create_watch_spot(video_id, payload.model_dump())


@router.patch("/watch-spots/{spot_id}", response_model=WatchSpotOut)
def update_watch_spot(spot_id: str, payload: WatchSpotUpdate) -> dict[str, Any]:
    updated = get_repository().update_watch_spot(spot_id, payload.model_dump(exclude_unset=True))
    if not updated:
        raise HTTPException(status_code=404, detail=f"Watch spot '{spot_id}' not found")
    return updated


@router.delete("/watch-spots/{spot_id}")
def delete_watch_spot(spot_id: str) -> dict[str, Any]:
    deleted = get_repository().delete_watch_spot(spot_id)
    if not deleted:
        raise HTTPException(status_code=404, detail=f"Watch spot '{spot_id}' not found")
    return {"deleted": True, "spot_id": spot_id}


# ── Analysis & Sessions ─────────────────────────────────────────────────────

async def _run_analysis_job(
    video_id: str,
    session_id: str,
    mode: str,
    monitoring_intent: str | None,
    use_vlm: bool,
    max_frames: int | None,
) -> None:
    repo = get_repository()
    video = repo.get_video(video_id)
    if not video:
        return
    pipeline = get_pipeline()
    meta = video.get("metadata_json") or {}
    scenario_path = meta.get("scenario_path")
    scenario_frames = None
    if scenario_path:
        p = Path(scenario_path)
        if not p.is_absolute():
            p = settings.data_path / scenario_path
        if p.is_file():
            sc = json.loads(p.read_text(encoding="utf-8"))
            scenario_frames = sc.get("frames")

    telemetry_by_sec = _load_telemetry_by_sec(video.get("telemetry_path"))

    async def _cb(ev_type: str, payload: dict[str, Any]) -> None:
        await event_bus.publish(ev_type, payload)

    try:
        await pipeline.run(
            video_id=video_id,
            session_id=session_id,
            mode=mode,
            monitoring_intent=monitoring_intent,
            use_vlm=use_vlm,
            max_frames=max_frames,
            scenario_frames=scenario_frames,
            telemetry_by_sec=telemetry_by_sec,
            event_callback=_cb,
        )
    except Exception as exc:
        logger.exception("Analysis session %s failed: %s", session_id, exc)
        repo.update_session(session_id, {"status": "failed", "one_sentence_summary": f"Analysis failed: {exc}"})
        await event_bus.publish("session_complete", {"session_id": session_id, "video_id": video_id, "status": "failed", "error": str(exc)})


@router.post("/videos/{video_id}/analyze")
async def analyze_video(
    video_id: str,
    payload: AnalyzeRequest | None = None,
    background_tasks: BackgroundTasks = None,  # type: ignore[assignment]
) -> dict[str, Any]:
    repo = get_repository()
    video = repo.get_video(video_id)
    if not video:
        raise HTTPException(status_code=404, detail=f"Video '{video_id}' not found")
    req = payload or AnalyzeRequest()
    session = repo.create_session(
        {
            "video_id": video_id,
            "mode": req.mode,
            "status": "running",
            "monitoring_intent": req.monitoring_intent
            or (video.get("metadata_json") or {}).get("monitoring_purpose")
            or "Monitor watch spots for anomalies, entries, and loitering.",
        }
    )
    if background_tasks is not None:
        background_tasks.add_task(
            _run_analysis_job,
            video_id,
            session["id"],
            req.mode,
            req.monitoring_intent,
            req.use_vlm,
            req.max_frames,
        )
    else:
        asyncio.create_task(
            _run_analysis_job(
                video_id,
                session["id"],
                req.mode,
                req.monitoring_intent,
                req.use_vlm,
                req.max_frames,
            )
        )
    return {
        "session_id": session["id"],
        "video_id": video_id,
        "status": "running",
        "mode": req.mode,
        "stream_url": "/api/v1/stream/events",
    }


@router.get("/sessions", response_model=list[SessionOut])
def list_sessions(video_id: Optional[str] = Query(default=None)) -> list[dict[str, Any]]:
    return get_repository().list_sessions(video_id=video_id)


@router.get("/sessions/{session_id}/metrics", response_model=PipelineMetricsOut)
def get_session_metrics(session_id: str) -> dict[str, Any]:
    repo = get_repository()
    m = repo.get_metrics(session_id)
    if not m:
        raise HTTPException(status_code=404, detail=f"Metrics for session '{session_id}' not found")
    return m


@router.get("/sessions/{session_id}/summary", response_model=SessionSummaryOut)
def get_session_summary(session_id: str) -> dict[str, Any]:
    repo = get_repository()
    session = repo.get_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail=f"Session '{session_id}' not found")
    video = repo.get_video(session["video_id"])
    spots = repo.list_watch_spots(video_id=session["video_id"])
    metrics = repo.get_metrics(session_id)
    open_alerts = repo.query_alerts(session_id=session_id, status="OPEN", limit=500)
    all_alerts = repo.query_alerts(session_id=session_id, limit=500)
    highlights = [f"[{a['severity']}] {a['title']} — {a['summary']}" for a in all_alerts[:5]]
    return {
        "session_id": session_id,
        "video_id": session["video_id"],
        "video_title": video["title"] if video else session["video_id"],
        "mode": session["mode"],
        "status": session["status"],
        "one_sentence_summary": session.get("one_sentence_summary") or "",
        "total_frames": session.get("frame_count") or (metrics["total_frames"] if metrics else 0),
        "watch_spot_count": len(spots),
        "ocr_hit_count": metrics["ocr_hit_count"] if metrics else 0,
        "event_count": session.get("event_count") or (metrics["event_count"] if metrics else 0),
        "alert_count": session.get("alert_count") or len(all_alerts),
        "open_alert_count": len(open_alerts),
        "vlm_saved_pct": metrics["vlm_saved_pct"] if metrics else 0.0,
        "highlights": highlights,
        "metrics": metrics,
    }


# ── Benchmarks ──────────────────────────────────────────────────────────────

@router.get("/benchmarks", response_model=list[BenchmarkEntryOut])
def get_benchmarks(
    video_id: Optional[str] = Query(default=None),
    strategy: Optional[str] = Query(default=None),
) -> list[dict[str, Any]]:
    return get_repository().get_benchmarks(video_id=video_id, strategy=strategy)


# ── Frames, Events & Tracks ─────────────────────────────────────────────────

@router.get("/frames", response_model=list[FrameOut])
def list_frames(
    session_id: Optional[str] = Query(default=None),
    video_id: Optional[str] = Query(default=None),
    spot_id: Optional[str] = Query(default=None),
    object_class: Optional[str] = Query(default=None),
    ocr_q: Optional[str] = Query(default=None),
    start_sec: Optional[int] = Query(default=None),
    end_sec: Optional[int] = Query(default=None),
    q: Optional[str] = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
) -> list[dict[str, Any]]:
    repo = get_repository()
    q_emb = get_embedder().embed(q) if q and q.strip() else None
    return repo.query_frames(
        session_id=session_id,
        video_id=video_id,
        spot_id=spot_id,
        object_class=object_class,
        ocr_q=ocr_q,
        start_sec=start_sec,
        end_sec=end_sec,
        query_embedding=q_emb,
        text_q=q,
        limit=limit,
        offset=offset,
    )


@router.get("/frames/{frame_id}", response_model=FrameOut)
def get_frame(frame_id: str) -> dict[str, Any]:
    frame = get_repository().get_frame(frame_id)
    if not frame:
        raise HTTPException(status_code=404, detail=f"Frame '{frame_id}' not found")
    return frame


@router.get("/events", response_model=list[EventOut])
def list_events(
    session_id: Optional[str] = Query(default=None),
    video_id: Optional[str] = Query(default=None),
    spot_id: Optional[str] = Query(default=None),
    event_type: Optional[str] = Query(default=None),
    severity: Optional[str] = Query(default=None),
    object_class: Optional[str] = Query(default=None),
    start_sec: Optional[int] = Query(default=None),
    end_sec: Optional[int] = Query(default=None),
    q: Optional[str] = Query(default=None),
    limit: int = Query(default=200, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
) -> list[dict[str, Any]]:
    return get_repository().query_events(
        session_id=session_id,
        video_id=video_id,
        spot_id=spot_id,
        event_type=event_type,
        severity=severity,
        object_class=object_class,
        start_sec=start_sec,
        end_sec=end_sec,
        text_q=q,
        limit=limit,
        offset=offset,
    )


@router.get("/tracks", response_model=list[TrackOut])
def list_tracks(
    session_id: Optional[str] = Query(default=None),
    video_id: Optional[str] = Query(default=None),
    label: Optional[str] = Query(default=None),
    min_entries: Optional[int] = Query(default=None, ge=1),
    limit: int = Query(default=200, ge=1, le=1000),
) -> list[dict[str, Any]]:
    return get_repository().query_tracks(
        session_id=session_id,
        video_id=video_id,
        label=label,
        min_entries=min_entries,
        limit=limit,
    )


# ── Alerts ──────────────────────────────────────────────────────────────────

@router.get("/alerts", response_model=list[AlertOut])
def list_alerts(
    session_id: Optional[str] = Query(default=None),
    video_id: Optional[str] = Query(default=None),
    severity: Optional[str] = Query(default=None),
    status: Optional[str] = Query(default=None),
    spot_id: Optional[str] = Query(default=None),
    limit: int = Query(default=200, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
) -> list[dict[str, Any]]:
    return get_repository().query_alerts(
        session_id=session_id,
        video_id=video_id,
        severity=severity,
        status=status,
        spot_id=spot_id,
        limit=limit,
        offset=offset,
    )


@router.patch("/alerts/{alert_id}", response_model=AlertOut)
def update_alert(alert_id: str, payload: AlertUpdate) -> dict[str, Any]:
    updated = get_repository().update_alert(alert_id, payload.status, note=payload.note)
    if not updated:
        raise HTTPException(status_code=404, detail=f"Alert '{alert_id}' not found")
    return updated


# ── Rules ───────────────────────────────────────────────────────────────────

@router.get("/rules", response_model=list[AlertRuleOut])
def list_rules(enabled_only: bool = Query(default=False)) -> list[dict[str, Any]]:
    return get_repository().list_rules(enabled_only=enabled_only)


@router.post("/rules", response_model=AlertRuleOut)
def create_rule(payload: AlertRuleCreate) -> dict[str, Any]:
    return get_repository().create_rule(payload.model_dump())


@router.patch("/rules/{rule_id}", response_model=AlertRuleOut)
def update_rule(rule_id: str, payload: AlertRuleUpdate) -> dict[str, Any]:
    updated = get_repository().update_rule(rule_id, payload.model_dump(exclude_unset=True))
    if not updated:
        raise HTTPException(status_code=404, detail=f"Rule '{rule_id}' not found")
    return updated


@router.delete("/rules/{rule_id}")
def delete_rule(rule_id: str) -> dict[str, Any]:
    deleted = get_repository().delete_rule(rule_id)
    if not deleted:
        raise HTTPException(status_code=404, detail=f"Rule '{rule_id}' not found")
    return {"deleted": True, "rule_id": rule_id}


# ── Live SSE Stream ─────────────────────────────────────────────────────────

@router.get("/stream/events")
async def stream_events() -> StreamingResponse:
    return StreamingResponse(
        event_bus.subscribe(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


# ── Grounded Investigator Chat (SSE) ────────────────────────────────────────

@router.post("/chat")
async def chat_investigator(payload: ChatRequest) -> StreamingResponse:
    agent = get_agent()
    history = [m.model_dump() for m in payload.history]

    async def _gen():
        try:
            async for event in agent.stream_answer(
                payload.message,
                session_id=payload.session_id,
                video_id=payload.video_id,
                history=history,
            ):
                yield f"data: {json.dumps(event, default=str)}\n\n"
        except Exception as exc:
            logger.exception("Chat streaming error: %s", exc)
            err_ev = {"type": "error", "content": str(exc), "grounded": False}
            yield f"data: {json.dumps(err_ev)}\n\n"

    return StreamingResponse(
        _gen(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
