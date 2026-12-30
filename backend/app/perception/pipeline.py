"""End-to-end 1-FPS adaptive hybrid analysis pipeline orchestrating Layers A, B, Rules, Trigger Gate, and C."""

from __future__ import annotations

import logging
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from app.agent.summarizer import generate_one_sentence_summary
from app.config import Settings, settings as default_settings
from app.perception.continuity import ContinuityTracker
from app.perception.detector import (
    BaseDetector,
    DetectionItem,
    MotionContourDetector,
    SimpleTracker,
    SimulatedDetector,
    YoloDetector,
)
from app.perception.embeddings import EmbeddingProvider, LocalHashEmbedder
from app.perception.ocr_tesseract import TesseractOcrEngine, parse_structured_tokens
from app.perception.vlm_client import VlmClient, VlmContextRequest

logger = logging.getLogger(__name__)

# Estimated blended cost per VLM call (Groq free tier is $0; we track equivalent commercial API $/call for comparison).
EST_COST_PER_VLM_CALL_USD = 0.0025

EventCallback = Callable[[str, dict[str, Any]], Awaitable[None]]


@dataclass
class PipelineMetrics:
    session_id: str
    video_id: str
    strategy: str = "hybrid"
    total_frames: int = 0
    vlm_calls_made: int = 0
    vlm_calls_skipped: int = 0
    ocr_hit_count: int = 0
    ocr_frames_with_hits: int = 0
    event_count: int = 0
    alert_count: int = 0
    total_latency_ms: float = 0.0

    @property
    def vlm_saved_pct(self) -> float:
        if self.total_frames <= 0:
            return 0.0
        return round((self.vlm_calls_skipped / self.total_frames) * 100.0, 2)

    @property
    def avg_frame_latency_ms(self) -> float:
        if self.total_frames <= 0:
            return 0.0
        return round(self.total_latency_ms / self.total_frames, 2)

    @property
    def est_cost_usd(self) -> float:
        return round(self.vlm_calls_made * EST_COST_PER_VLM_CALL_USD, 5)

    def to_dict(self) -> dict[str, Any]:
        return {
            "session_id": self.session_id,
            "video_id": self.video_id,
            "strategy": self.strategy,
            "total_frames": self.total_frames,
            "vlm_calls_made": self.vlm_calls_made,
            "vlm_calls_skipped": self.vlm_calls_skipped,
            "vlm_saved_pct": self.vlm_saved_pct,
            "ocr_hit_count": self.ocr_hit_count,
            "ocr_frames_with_hits": self.ocr_frames_with_hits,
            "event_count": self.event_count,
            "alert_count": self.alert_count,
            "avg_frame_latency_ms": self.avg_frame_latency_ms,
            "total_latency_ms": round(self.total_latency_ms, 2),
            "est_cost_usd": self.est_cost_usd,
        }


def _compute_crop_ssim(baseline_bgr: np.ndarray | None, current_bgr: np.ndarray | None) -> float:
    """Compute SSIM diff score in [0, 1] (0 = identical, 1 = completely different)."""
    if baseline_bgr is None or current_bgr is None or baseline_bgr.size == 0 or current_bgr.size == 0:
        return 0.0
    try:
        from skimage.metrics import structural_similarity as ssim  # type: ignore

        b_gray = cv2.cvtColor(baseline_bgr, cv2.COLOR_BGR2GRAY) if len(baseline_bgr.shape) == 3 else baseline_bgr
        c_gray = cv2.cvtColor(current_bgr, cv2.COLOR_BGR2GRAY) if len(current_bgr.shape) == 3 else current_bgr
        th, tw = min(b_gray.shape[0], c_gray.shape[0], 180), min(b_gray.shape[1], c_gray.shape[1], 320)
        if th < 8 or tw < 8:
            return 0.0
        b_res = cv2.resize(b_gray, (tw, th))
        c_res = cv2.resize(c_gray, (tw, th))
        score = float(ssim(b_res, c_res))
        return max(0.0, min(1.0, 1.0 - score))
    except Exception:
        # Lightweight L1 fallback if skimage unavailable
        b_res = cv2.resize(baseline_bgr, (160, 90))
        c_res = cv2.resize(current_bgr, (160, 90))
        diff = float(np.mean(np.abs(b_res.astype(np.float32) - c_res.astype(np.float32)))) / 255.0
        return max(0.0, min(1.0, diff))


def _polygon_to_pixel_bbox(polygon: list[list[float]], width: int, height: int) -> tuple[int, int, int, int]:
    if not polygon:
        return (0, 0, width, height)
    xs = [max(0.0, min(1.0, float(p[0]))) * width for p in polygon]
    ys = [max(0.0, min(1.0, float(p[1]))) * height for p in polygon]
    x1, x2 = int(min(xs)), int(max(xs))
    y1, y2 = int(min(ys)), int(max(ys))
    if x2 <= x1 + 4:
        x2 = min(width, x1 + 16)
    if y2 <= y1 + 4:
        y2 = min(height, y1 + 16)
    return (x1, y1, x2, y2)


def _format_mmss(sec: int) -> str:
    mm, ss = divmod(max(0, int(sec)), 60)
    return f"{mm:02d}:{ss:02d}"


def _parse_hhmm_to_min(hhmm: str | None) -> int | None:
    if not hhmm:
        return None
    try:
        parts = hhmm.strip().split(":")
        return int(parts[0]) * 60 + int(parts[1])
    except Exception:
        return None


def _in_time_window(clock_time: str | None, start_hhmm: str | None, end_hhmm: str | None) -> bool:
    s_min = _parse_hhmm_to_min(start_hhmm)
    e_min = _parse_hhmm_to_min(end_hhmm)
    if s_min is None or e_min is None:
        return True
    cur_min = _parse_hhmm_to_min(clock_time)
    if cur_min is None:
        return False
    if s_min <= e_min:
        return s_min <= cur_min <= e_min
    # Midnight wrap-around (e.g. 22:00 - 05:00)
    return cur_min >= s_min or cur_min <= e_min


def _build_default_detector(use_simulated: bool, prefer_yolo: bool = False) -> BaseDetector:
    if use_simulated:
        return SimulatedDetector()
    if prefer_yolo:
        return YoloDetector()
    return MotionContourDetector()


def _save_crop_image(crop_bgr: np.ndarray, out_path: Path) -> bool:
    try:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        return bool(cv2.imwrite(str(out_path), crop_bgr, [int(cv2.IMWRITE_JPEG_QUALITY), 82]))
    except Exception:
        return False


def _save_side_by_side_diff(baseline_bgr: np.ndarray, current_bgr: np.ndarray, out_path: Path) -> bool:
    try:
        th = max(64, min(220, baseline_bgr.shape[0], current_bgr.shape[0]))
        bw = max(64, int(baseline_bgr.shape[1] * (th / max(1, baseline_bgr.shape[0]))))
        cw = max(64, int(current_bgr.shape[1] * (th / max(1, current_bgr.shape[0]))))
        b_img = cv2.resize(baseline_bgr, (bw, th))
        c_img = cv2.resize(current_bgr, (cw, th))
        cv2.putText(b_img, "BASELINE", (8, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (16, 185, 129), 2)
        cv2.putText(c_img, "CURRENT", (8, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (245, 158, 11), 2)
        sep = np.full((th, 4, 3), (30, 41, 59), dtype=np.uint8)
        canvas = np.hstack([b_img, sep, c_img])
        out_path.parent.mkdir(parents=True, exist_ok=True)
        return bool(cv2.imwrite(str(out_path), canvas, [int(cv2.IMWRITE_JPEG_QUALITY), 82]))
    except Exception:
        return False


class AnalysisPipeline:
    """Orchestrates adaptive 1-FPS ingestion → OCR → CV/Continuity → Rules → Trigger Gate → VLM → DB."""

    def __init__(
        self,
        repo: Any,
        *,
        settings: Settings | None = None,
        ocr_engine: TesseractOcrEngine | None = None,
        vlm_client: VlmClient | None = None,
        embedder: EmbeddingProvider | None = None,
        rule_engine: Any | None = None,
    ):
        self.repo = repo
        self.settings = settings or default_settings
        self.ocr_engine = ocr_engine or TesseractOcrEngine(tesseract_cmd=self.settings.resolved_tesseract_cmd)
        self.vlm_client = vlm_client or VlmClient(
            base_url=self.settings.llm_base_url,
            api_key=self.settings.llm_api_key,
            llm_model=self.settings.llm_model,
            vlm_model=self.settings.vlm_model,
        )
        self.embedder = embedder or LocalHashEmbedder(dim=self.settings.embedding_dim)
        self.rule_engine = rule_engine

    def _evaluate_rules_fallback(
        self,
        *,
        frame_sec: int,
        clock_time: str | None,
        zone_id: str | None,
        ocr_text: str,
        spot_state: dict[str, Any],
        detections: list[DetectionItem],
        restricted: bool,
        last_fired: dict[tuple[str, str], int],
    ) -> list[dict[str, Any]]:
        """Built-in rule evaluation fallback if external RuleEngine is not injected."""
        rules = self.repo.list_rules(enabled_only=True)
        alerts: list[dict[str, Any]] = []
        spot_id = spot_state.get("spot_id", "")
        spot_name = spot_state.get("spot_name", "")
        dwell_sec = int(spot_state.get("dwell_sec") or 0)
        repeat_count = int(spot_state.get("repeat_count") or (1 if detections else 0))
        extra_flag = bool(spot_state.get("extra_object_flag") or spot_state.get("status") == "EXTRA_OBJECT")
        labels = {d.label.lower() for d in detections}
        ocr_low = (ocr_text or "").lower()

        for rule in rules:
            r_id = rule["id"]
            cooldown = int(rule.get("cooldown_sec", 30))
            key = (r_id, spot_id or zone_id or "global")
            if key in last_fired and (frame_sec - last_fired[key]) < cooldown:
                # Allow repeat/dwell alerts only if outside cooldown
                continue

            if not _in_time_window(clock_time, rule.get("time_window_start"), rule.get("time_window_end")):
                continue

            r_zones = [z.lower() for z in (rule.get("zone_ids") or [])]
            if r_zones and (not zone_id or zone_id.lower() not in r_zones):
                continue

            r_spots = [s.lower() for s in (rule.get("spot_names") or [])]
            if r_spots and spot_name.lower() not in r_spots:
                continue

            if rule.get("restricted_zone_only") and not restricted:
                continue

            r_classes = [c.lower() for c in (rule.get("object_classes") or [])]
            if r_classes and not (labels & set(r_classes)):
                continue

            if rule.get("extra_object_flag") and not extra_flag:
                continue

            min_dwell = rule.get("min_dwell_sec")
            if min_dwell is not None and dwell_sec < int(min_dwell):
                continue

            min_repeats = rule.get("min_repeats")
            if min_repeats is not None and repeat_count < int(min_repeats):
                continue

            ocr_kws = [k.lower() for k in (rule.get("ocr_keywords") or [])]
            matched_kw = None
            if ocr_kws:
                matched_kw = next((k for k in ocr_kws if k in ocr_low), None)
                if not matched_kw:
                    continue

            # Must have at least one positive condition satisfied
            has_activity = bool(labels or extra_flag or matched_kw)
            if not has_activity:
                continue

            last_fired[key] = frame_sec
            summary_bits = [f"Rule '{rule['name']}' matched at {spot_name or zone_id or 'frame'}"]
            if clock_time:
                summary_bits.append(f"at {clock_time}")
            if dwell_sec:
                summary_bits.append(f"(dwell {dwell_sec}s)")
            if matched_kw:
                summary_bits.append(f"(OCR '{matched_kw}')")
            if repeat_count >= 2:
                summary_bits.append(f"(entry count {repeat_count})")
            if extra_flag:
                summary_bits.append("(unattended/extra object)")

            alerts.append(
                {
                    "rule_id": r_id,
                    "rule_name": rule["name"],
                    "severity": rule.get("severity", "HIGH"),
                    "title": rule["name"],
                    "summary": " ".join(summary_bits) + ".",
                    "recommended_action": rule.get("recommended_action") or "Review frame evidence.",
                    "zone_id": zone_id,
                    "spot_id": spot_id,
                    "spot_name": spot_name,
                    "track_id": detections[0].track_id if detections else None,
                    "notification_payload": {
                        "channels": rule.get("notification_channels") or ["email", "slack"],
                        "subject": f"[{rule.get('severity', 'HIGH')}] {rule['name']} — {spot_name or zone_id}",
                        "preview": " ".join(summary_bits),
                        "simulated": True,
                    },
                }
            )
        return alerts

    def _call_rule_engine(
        self,
        *,
        frame_sec: int,
        clock_time: str | None,
        zone_id: str | None,
        ocr_text: str,
        spot_state: dict[str, Any],
        detections: list[DetectionItem],
        restricted: bool,
        last_fired: dict[tuple[str, str], int],
        timestamp_iso: str | None,
    ) -> list[dict[str, Any]]:
        if self.rule_engine is not None and hasattr(self.rule_engine, "evaluate"):
            try:
                ctx = {
                    "sec": frame_sec,
                    "clock_time": clock_time,
                    "timestamp_iso": timestamp_iso,
                    "zone_id": zone_id,
                    "spot_id": spot_state.get("spot_id"),
                    "spot_name": spot_state.get("spot_name"),
                    "spot_status": spot_state.get("status"),
                    "dwell_sec": spot_state.get("dwell_sec", 0),
                    "entry_count": int(spot_state.get("repeat_count") or (1 if detections else 0)),
                    "extra_object": bool(spot_state.get("extra_object_flag") or spot_state.get("status") == "EXTRA_OBJECT"),
                    "restricted": restricted,
                    "ocr_text": ocr_text,
                    "detections": [d.to_dict() for d in detections],
                    "object_labels": [d.label for d in detections],
                    "track_id": detections[0].track_id if detections else None,
                }
                res = self.rule_engine.evaluate(ctx)
                if isinstance(res, list):
                    return res
            except Exception as exc:
                logger.warning("RuleEngine.evaluate failed; falling back to built-in evaluator: %s", exc)
        return self._evaluate_rules_fallback(
            frame_sec=frame_sec,
            clock_time=clock_time,
            zone_id=zone_id,
            ocr_text=ocr_text,
            spot_state=spot_state,
            detections=detections,
            restricted=restricted,
            last_fired=last_fired,
        )

    async def run(
        self,
        video_id: str,
        *,
        session_id: str | None = None,
        mode: str = "hybrid",
        monitoring_intent: str | None = None,
        use_vlm: bool = True,
        max_frames: int | None = None,
        scenario_frames: list[dict[str, Any]] | None = None,
        frame_paths: list[Path] | None = None,
        telemetry_by_sec: dict[int, dict[str, Any]] | None = None,
        event_callback: EventCallback | None = None,
        detector: BaseDetector | None = None,
    ) -> dict[str, Any]:
        """Run full 1-FPS analysis on either curated scenario keyframes or extracted disk frames."""
        video = self.repo.get_video(video_id)
        if not video:
            raise ValueError(f"Video not found: {video_id}")

        spots = self.repo.list_watch_spots(video_id=video_id, enabled_only=True)
        intent = (
            monitoring_intent
            or (video.get("metadata_json") or {}).get("monitoring_purpose")
            or (spots[0]["monitoring_intent"] if spots else "Monitor property for unauthorized entries, loitering, and unattended objects.")
        )

        # Create or reuse session
        if session_id:
            session = self.repo.get_session(session_id) or self.repo.create_session(
                {"id": session_id, "video_id": video_id, "mode": mode, "status": "running", "monitoring_intent": intent}
            )
        else:
            session = self.repo.create_session(
                {"video_id": video_id, "mode": mode, "status": "running", "monitoring_intent": intent}
            )
        sid = session["id"]

        # Build frame inputs
        is_scenario = scenario_frames is not None
        if not is_scenario and frame_paths is None:
            frames_dir = self.settings.frames_path / video_id
            if frames_dir.is_dir():
                frame_paths = sorted(frames_dir.glob("frame_*.jpg"))
            else:
                frame_paths = []

        if is_scenario:
            items: list[dict[str, Any]] = list(scenario_frames or [])
        else:
            items = [{"sec": idx, "image_path": p} for idx, p in enumerate(frame_paths or [])]

        if max_frames is not None:
            items = items[:max_frames]

        # Prepare continuity tracker, detector, tracker, baseline crops
        active_detector = detector or _build_default_detector(use_simulated=is_scenario)
        tracker = SimpleTracker()
        continuity = ContinuityTracker(
            dwell_threshold_sec=15.0,
            ssim_extra_threshold=max(0.18, self.settings.ssim_change_threshold * 1.8),
        )
        spot_lookup: dict[str, dict[str, Any]] = {}
        for sp in spots:
            continuity.register_spot(sp["id"], sp["name"], sp.get("polygon"))
            spot_lookup[sp["id"]] = sp

        # If no watch spots defined yet, synthesize a full-frame default watch spot so continuity still works
        if not spots:
            default_sp = self.repo.create_watch_spot(
                video_id,
                {
                    "name": "full_frame",
                    "monitoring_intent": intent,
                    "polygon": [[0.05, 0.12], [0.95, 0.12], [0.95, 0.90], [0.05, 0.90]],
                    "baseline_frame_sec": 0,
                    "zone_id": "primary_zone",
                },
            )
            spots = [default_sp]
            continuity.register_spot(default_sp["id"], default_sp["name"], default_sp["polygon"])
            spot_lookup[default_sp["id"]] = default_sp

        # Preload baseline images for real-video watch-spot SSIM comparison
        baseline_crops_bgr: dict[str, np.ndarray] = {}
        baseline_crop_paths: dict[str, Path] = {}
        baseline_crop_urls: dict[str, str] = {}
        spots_out_dir = self.settings.spots_path / sid
        if not is_scenario and frame_paths:
            for sp in spots:
                b_sec = min(max(0, int(sp.get("baseline_frame_sec") or 0)), len(frame_paths) - 1)
                b_img = cv2.imread(str(frame_paths[b_sec]))
                if b_img is None:
                    continue
                bh, bw = b_img.shape[:2]
                x1, y1, x2, y2 = _polygon_to_pixel_bbox(sp.get("polygon") or [], bw, bh)
                b_crop = b_img[y1:y2, x1:x2]
                if b_crop.size == 0:
                    continue
                baseline_crops_bgr[sp["id"]] = b_crop
                out_path = spots_out_dir / f"{sp['id']}_baseline.jpg"
                if _save_crop_image(b_crop, out_path):
                    baseline_crop_paths[sp["id"]] = out_path
                    baseline_crop_urls[sp["id"]] = f"/static/frames/_spots/{sid}/{out_path.name}"
                    self.repo.update_watch_spot(sp["id"], {"baseline_crop_url": baseline_crop_urls[sp["id"]]})

        metrics = PipelineMetrics(session_id=sid, video_id=video_id, strategy=mode)
        last_fired_rules: dict[tuple[str, str], int] = {}
        all_events_saved: list[dict[str, Any]] = []
        all_alerts_saved: list[dict[str, Any]] = []
        last_vlm_sec = -9999
        scenario_spot_start_wall: dict[str, int] = {}

        for idx, item in enumerate(items):
            t0 = time.perf_counter()
            sec = int(item.get("sec", idx))
            img_path: Path | None = item.get("image_path")
            image_bgr: np.ndarray | None = None
            image_url: str | None = None
            thumbnail_url: str | None = None

            if img_path and Path(img_path).is_file():
                image_bgr = cv2.imread(str(img_path))
                image_url = f"/static/frames/{video_id}/{Path(img_path).name}"
                thumb_same_dir = Path(img_path).with_suffix(".webp")
                thumb_sub_dir = Path(img_path).parent / "thumbs" / Path(img_path).with_suffix(".webp").name
                if thumb_sub_dir.is_file():
                    thumbnail_url = f"/static/frames/{video_id}/thumbs/{thumb_sub_dir.name}"
                elif thumb_same_dir.is_file():
                    thumbnail_url = f"/static/frames/{video_id}/{thumb_same_dir.name}"
            elif item.get("image_url"):
                image_url = str(item["image_url"])

            # Telemetry alignment (prefer inline scenario telemetry or lookup dict)
            tel: dict[str, Any] = {}
            if isinstance(item.get("telemetry"), dict):
                tel = dict(item["telemetry"])
            elif telemetry_by_sec and sec in telemetry_by_sec:
                tel = dict(telemetry_by_sec[sec])
            elif item.get("telemetry_raw_malformed"):
                tel = {"warning": "Malformed telemetry packet skipped"}

            clock_time = str(item.get("wall_clock") or tel.get("timestamp") or _format_mmss(sec))
            if "T" in clock_time:
                clock_time = clock_time.split("T", 1)[1][:8]
            elif len(clock_time) > 8 and " " in clock_time:
                clock_time = clock_time.split(" ", 1)[1][:8]
            zone_id = str(item.get("zone_id") or tel.get("zone_id") or (spots[0].get("zone_id") if spots else "primary_zone"))
            timestamp_iso = str(tel.get("timestamp") or f"2026-12-30T{clock_time}" if ":" in clock_time else "")

            # Watch-spot cropping & SSIM diff
            spot_ssim_diffs: dict[str, float] = {}
            spot_current_paths: dict[str, Path] = {}
            spot_current_urls: dict[str, str] = {}
            spot_diff_urls: dict[str, str] = {}
            spot_regions: list[tuple[str, tuple[int, int, int, int]]] = []

            if image_bgr is not None and image_bgr.size > 0:
                fh, fw = image_bgr.shape[:2]
                for sp in spots:
                    sp_id = sp["id"]
                    x1, y1, x2, y2 = _polygon_to_pixel_bbox(sp.get("polygon") or [], fw, fh)
                    spot_regions.append((sp["name"], (x1, y1, x2, y2)))
                    cur_crop = image_bgr[y1:y2, x1:x2]
                    base_crop = baseline_crops_bgr.get(sp_id)
                    diff_val = _compute_crop_ssim(base_crop, cur_crop)
                    spot_ssim_diffs[sp_id] = diff_val
                    # Persist current/diff images on notable changes or every 5s to keep disk lean
                    if diff_val >= self.settings.ssim_change_threshold or sec == 0 or sec % 5 == 0:
                        cur_path = spots_out_dir / f"{sp_id}_f{sec:05d}_cur.jpg"
                        if _save_crop_image(cur_crop, cur_path):
                            spot_current_paths[sp_id] = cur_path
                            spot_current_urls[sp_id] = f"/static/frames/_spots/{sid}/{cur_path.name}"
                        if base_crop is not None:
                            diff_path = spots_out_dir / f"{sp_id}_f{sec:05d}_diff.jpg"
                            if _save_side_by_side_diff(base_crop, cur_crop, diff_path):
                                spot_diff_urls[sp_id] = f"/static/frames/_spots/{sid}/{diff_path.name}"

            # Layer A: Tesseract OCR (or curated scenario OCR tokens)
            ocr_hits: list[dict[str, Any]] = []
            ocr_text = ""
            if is_scenario and (item.get("ocr_tokens") or item.get("hud_text")):
                tokens = list(item.get("ocr_tokens") or [])
                ocr_text = str(item.get("hud_text") or " ".join(tokens))
                for tok_idx, tok in enumerate(tokens):
                    parsed = parse_structured_tokens(str(tok))
                    cat = "text"
                    if parsed["timestamps"]:
                        cat = "timestamp"
                    elif parsed["altitude_tokens"]:
                        cat = "altitude"
                    elif parsed["plate_candidates"]:
                        cat = "plate"
                    ocr_hits.append(
                        {
                            "text": str(tok),
                            "confidence": 0.96,
                            "bbox": [0.02 + min(0.8, tok_idx * 0.14), 0.02, 0.14 + min(0.82, tok_idx * 0.14), 0.08],
                            "source": "scenario",
                            "category": cat,
                        }
                    )
            elif image_bgr is not None:
                ocr_res = self.ocr_engine.extract_from_image(
                    image_bgr, spot_regions=spot_regions, scan_full_frame=(mode == "ocr_only")
                )
                ocr_hits = ocr_res.to_hit_dicts()
                ocr_text = ocr_res.raw_text

            if ocr_hits:
                metrics.ocr_hit_count += len(ocr_hits)
                metrics.ocr_frames_with_hits += 1

            # Layer B: Detection + Tracking + Continuity
            detections: list[DetectionItem] = []
            if mode != "ocr_only":
                raw_dets = active_detector.detect(image_bgr, float(sec), metadata=item if is_scenario else None)
                detections = tracker.update(raw_dets, float(sec))

            # Map explicit scenario spot_id hints onto detections so continuity matches accurately
            if is_scenario and item.get("spot_id"):
                sc_spot_id = str(item["spot_id"])
                for d in detections:
                    if not d.attributes.get("spot_id"):
                        # Match against DB spot by id, metadata scenario_spot_id, or zone_id
                        for sp in spots:
                            meta = sp.get("metadata_json") or {}
                            if sp["id"] == sc_spot_id or meta.get("scenario_spot_id") == sc_spot_id or sp.get("zone_id") == zone_id:
                                d.attributes["spot_id"] = sp["id"]
                                break

            # Track realistic wall-clock dwell for sparse scenario keyframes whose wall_clock jumps >1s/frame
            dwell_overrides: dict[str, float] = {}
            if is_scenario and ":" in clock_time:
                try:
                    parts = [int(x) for x in clock_time.split(":")[:3]]
                    cur_wall_sec = parts[0] * 3600 + parts[1] * 60 + (parts[2] if len(parts) > 2 else 0)
                    for sp in spots:
                        sp_id = sp["id"]
                        has_sp_det = any(d.attributes.get("spot_id") == sp_id for d in detections)
                        if has_sp_det:
                            if sp_id not in scenario_spot_start_wall:
                                scenario_spot_start_wall[sp_id] = cur_wall_sec
                            delta = cur_wall_sec - scenario_spot_start_wall[sp_id]
                            if delta >= 0:
                                dwell_overrides[sp_id] = float(delta)
                        else:
                            scenario_spot_start_wall.pop(sp_id, None)
                except Exception:
                    pass

            cont_update = continuity.update(
                frame_sec=float(sec),
                timestamp_str=clock_time,
                detections=detections,
                spot_ssim_diffs=spot_ssim_diffs,
                frame_idx=idx,
                dwell_override_by_spot=dwell_overrides,
            )

            # Enrich spot_states with crop URLs
            spot_states = cont_update.spot_states
            for st in spot_states:
                sp_id = st["spot_id"]
                if sp_id in baseline_crop_urls:
                    st["baseline_crop_url"] = baseline_crop_urls[sp_id]
                if sp_id in spot_current_urls:
                    st["current_crop_url"] = spot_current_urls[sp_id]
                if sp_id in spot_diff_urls:
                    st["diff_image_url"] = spot_diff_urls[sp_id]

            # Deterministic Rules evaluation
            frame_alerts: list[dict[str, Any]] = []
            for st in spot_states:
                sp_meta = spot_lookup.get(st["spot_id"], {})
                # Evaluate against spot's zone if active, or frame's zone
                eval_zone = zone_id if (not sp_meta.get("zone_id") or sp_meta.get("zone_id") == zone_id) else sp_meta.get("zone_id")
                sp_dets = [
                    d for d in detections
                    if d.attributes.get("spot_id") in (None, st["spot_id"])
                    and (not st.get("object_labels") or d.label in st["object_labels"])
                ] or (detections if eval_zone == zone_id else [])
                # Only evaluate rules for this spot if it has activity, OCR hit, or extra object
                if not sp_dets and not st.get("extra_object_flag") and st.get("status") == "EMPTY" and not ocr_text:
                    continue
                if is_scenario and sp_meta.get("zone_id") and sp_meta.get("zone_id") != zone_id:
                    continue
                fired = self._call_rule_engine(
                    frame_sec=sec,
                    clock_time=clock_time,
                    zone_id=eval_zone,
                    ocr_text=ocr_text,
                    spot_state=st,
                    detections=sp_dets,
                    restricted=bool(sp_meta.get("restricted", False)),
                    last_fired=last_fired_rules,
                    timestamp_iso=timestamp_iso,
                )
                frame_alerts.extend(fired)

            # Trigger Gate: Decide whether to invoke Layer C VLM contextualizer
            trigger_reason: str | None = None
            if mode == "hybrid" and use_vlm:
                if frame_alerts:
                    trigger_reason = "alert_fired"
                elif cont_update.extra_object_detected:
                    trigger_reason = "extra_object"
                elif cont_update.repeat_entry_detected:
                    trigger_reason = "repeat_entry"
                elif cont_update.new_entry:
                    trigger_reason = "new_track"
                elif cont_update.state_changed:
                    trigger_reason = "spot_state_change"
                elif (sec - last_vlm_sec) >= self.settings.vlm_heartbeat_sec:
                    trigger_reason = "periodic_heartbeat"

            primary_spot_state = next(
                (s for s in spot_states if spot_lookup.get(s["spot_id"], {}).get("zone_id") == zone_id),
                spot_states[0] if spot_states else {"spot_id": "", "spot_name": zone_id, "status": "EMPTY", "ssim_diff": 0.0, "dwell_sec": 0, "entry_count": 0},
            )

            vlm_called = False
            caption = str(item.get("caption") or "").strip()
            tags: list[str] = [zone_id.lower()] if zone_id else []
            for d in detections:
                tags.append(d.label.lower())
                if d.attributes.get("color"):
                    tags.append(str(d.attributes["color"]).lower())

            if trigger_reason is not None:
                vlm_called = True
                last_vlm_sec = sec
                metrics.vlm_calls_made += 1
                vlm_req = VlmContextRequest(
                    frame_sec=float(sec),
                    timestamp_str=clock_time,
                    monitoring_purpose=intent,
                    spot_name=str(primary_spot_state.get("spot_name") or zone_id),
                    spot_status=str(primary_spot_state.get("status") or "EMPTY"),
                    dwell_sec=float(primary_spot_state.get("dwell_sec") or 0.0),
                    entry_count=int(primary_spot_state.get("entry_count") or 0),
                    ocr_text=ocr_text,
                    detected_objects=[d.to_dict() for d in detections],
                    ssim_diff=float(primary_spot_state.get("ssim_diff") or 0.0),
                    baseline_image_path=str(baseline_crop_paths.get(primary_spot_state.get("spot_id", ""), "")) or None,
                    current_image_path=str(spot_current_paths.get(primary_spot_state.get("spot_id", ""), "")) or None,
                    full_frame_path=str(img_path) if img_path else None,
                    alerts_triggered=[a["title"] for a in frame_alerts],
                    repeat_signature=primary_spot_state.get("repeat_signature"),
                    repeat_count=int(primary_spot_state.get("repeat_count") or 0),
                )
                vlm_resp = await self.vlm_client.contextualize_frame(vlm_req)
                # Preserve curated scenario caption if VLM ran in deterministic fallback mode
                if vlm_resp.used_llm or not caption:
                    caption = vlm_resp.caption
                tags.extend(vlm_resp.tags)
            else:
                metrics.vlm_calls_skipped += 1
                if not caption:
                    if detections:
                        lbls = ", ".join(sorted({d.label for d in detections}))
                        caption = f"{lbls} observed in {zone_id} at {clock_time}."
                    else:
                        caption = f"Baseline clear state at {zone_id} ({clock_time})."

            if ocr_hits:
                tags.append("ocr_hit")
            if frame_alerts:
                tags.append("alert")
            tags = list(dict.fromkeys(t for t in tags if t))

            # Build normalized 512-dim embedding for hybrid search
            embedding = self.embedder.embed_frame(
                caption=caption,
                ocr_text=ocr_text,
                tags=tags,
                spot_names=[s.get("spot_name", "") for s in spot_states],
                object_labels=[d.label for d in detections],
            )

            frame_row = self.repo.save_frame(
                {
                    "session_id": sid,
                    "video_id": video_id,
                    "frame_idx": idx,
                    "sec": sec,
                    "timestamp_iso": timestamp_iso,
                    "clock_time": clock_time,
                    "image_url": image_url,
                    "thumbnail_url": thumbnail_url,
                    "zone_id": zone_id,
                    "telemetry": tel,
                    "ocr_text": ocr_text,
                    "ocr_hits": ocr_hits,
                    "detections": [d.to_dict() for d in detections],
                    "spot_states": spot_states,
                    "caption": caption,
                    "tags": tags,
                    "vlm_called": vlm_called,
                    "trigger_reason": trigger_reason,
                    "embedding_json": embedding,
                }
            )

            # Upsert tracks
            for d in detections:
                if d.track_id:
                    sig = d.attributes.get("plate") or d.attributes.get("make_model") or f"{d.attributes.get('color', '')} {d.label}".strip()
                    self.repo.upsert_track(
                        {
                            "session_id": sid,
                            "video_id": video_id,
                            "track_id": d.track_id,
                            "label": d.label,
                            "attributes": d.attributes,
                            "first_seen_sec": sec,
                            "last_seen_sec": sec,
                            "total_dwell_sec": int(primary_spot_state.get("dwell_sec") or 0),
                            "entry_count": max(1, int(primary_spot_state.get("repeat_count") or d.attributes.get("visit_number") or 1)),
                            "spot_ids": [primary_spot_state["spot_id"]] if primary_spot_state.get("spot_id") else [],
                            "zone_ids": [zone_id] if zone_id else [],
                            "signature": str(sig) if sig else None,
                        }
                    )

            # Save continuity events
            for ev in cont_update.events:
                ev_row = self.repo.save_event(
                    {
                        "session_id": sid,
                        "video_id": video_id,
                        "frame_id": frame_row["id"],
                        "frame_idx": idx,
                        "sec": sec,
                        "timestamp_iso": timestamp_iso,
                        "event_type": ev["event_type"],
                        "spot_id": ev.get("spot_id"),
                        "spot_name": ev.get("spot_name"),
                        "zone_id": zone_id,
                        "track_id": ev.get("track_id"),
                        "object_label": ev.get("label"),
                        "severity": "HIGH" if ev["event_type"] == "EXTRA_OBJECT" else "INFO",
                        "summary": ev["summary"],
                        "evidence_json": {
                            "clock_time": clock_time,
                            "dwell_sec": ev.get("dwell_sec", 0),
                            "repeat_count": ev.get("repeat_count", 1),
                            "attributes": ev.get("attributes", {}),
                        },
                    }
                )
                all_events_saved.append(ev_row)
                metrics.event_count += 1
                if event_callback:
                    await event_callback("event_logged", ev_row)

            # Save alerts (guard rule_id FK so YAML/in-memory rules never crash under PRAGMA foreign_keys=ON)
            for al in frame_alerts:
                raw_rule_id = al.get("rule_id")
                valid_rule_id: str | None = None
                if raw_rule_id:
                    try:
                        if self.repo.get_rule(str(raw_rule_id)) is not None:
                            valid_rule_id = str(raw_rule_id)
                    except Exception:
                        valid_rule_id = None
                evidence = {
                    "clock_time": clock_time,
                    "ocr_text": ocr_text,
                    "caption": caption,
                    "spot_status": primary_spot_state.get("status"),
                    "dwell_sec": primary_spot_state.get("dwell_sec", 0),
                    "ssim_diff": primary_spot_state.get("ssim_diff", 0.0),
                    "image_url": image_url,
                    "baseline_crop_url": primary_spot_state.get("baseline_crop_url"),
                    "current_crop_url": primary_spot_state.get("current_crop_url"),
                    "diff_image_url": primary_spot_state.get("diff_image_url"),
                }
                al_row = self.repo.save_alert(
                    {
                        "session_id": sid,
                        "video_id": video_id,
                        "rule_id": valid_rule_id,
                        "rule_name": al.get("rule_name"),
                        "frame_id": frame_row["id"],
                        "frame_idx": idx,
                        "sec": sec,
                        "timestamp_iso": timestamp_iso,
                        "zone_id": al.get("zone_id") or zone_id,
                        "spot_id": al.get("spot_id") or primary_spot_state.get("spot_id"),
                        "spot_name": al.get("spot_name") or primary_spot_state.get("spot_name"),
                        "track_id": al.get("track_id"),
                        "severity": al.get("severity", "HIGH"),
                        "status": "OPEN",
                        "title": al["title"],
                        "summary": al["summary"],
                        "recommended_action": al.get("recommended_action", ""),
                        "evidence_json": evidence,
                        "notification_payload": al.get("notification_payload", {}),
                    }
                )
                all_alerts_saved.append(al_row)
                metrics.alert_count += 1
                if event_callback:
                    await event_callback("alert_raised", al_row)

            metrics.total_frames += 1
            metrics.total_latency_ms += (time.perf_counter() - t0) * 1000.0

            if event_callback:
                await event_callback(
                    "frame_processed",
                    {
                        "session_id": sid,
                        "video_id": video_id,
                        "frame_idx": idx,
                        "sec": sec,
                        "total_expected": len(items),
                        "zone_id": zone_id,
                        "vlm_called": vlm_called,
                        "trigger_reason": trigger_reason,
                        "ocr_hits": len(ocr_hits),
                        "alert_count": len(frame_alerts),
                    },
                )

        # Save metrics & generate crisp one-sentence AI summary
        metrics_row = self.repo.save_metrics(metrics.to_dict())
        one_sentence = await generate_one_sentence_summary(
            video_title=video["title"],
            monitoring_intent=intent,
            frame_count=metrics.total_frames,
            events=all_events_saved,
            alerts=all_alerts_saved,
            ocr_hit_count=metrics.ocr_hit_count,
            vlm_saved_pct=metrics.vlm_saved_pct,
            vlm_client=self.vlm_client,
        )
        completed_session = self.repo.update_session(
            sid,
            {
                "status": "completed",
                "one_sentence_summary": one_sentence,
                "frame_count": metrics.total_frames,
                "event_count": metrics.event_count,
                "alert_count": metrics.alert_count,
                "completed_at": datetime.now(timezone.utc),
            },
        )
        if event_callback:
            await event_callback(
                "session_complete",
                {
                    "session_id": sid,
                    "video_id": video_id,
                    "summary": one_sentence,
                    "metrics": metrics.to_dict(),
                },
            )

        return {
            "session": completed_session,
            "metrics": metrics_row,
            "summary": one_sentence,
            "events_count": len(all_events_saved),
            "alerts_count": len(all_alerts_saved),
        }
