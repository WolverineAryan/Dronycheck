"""Layer B: Swappable object detectors and lightweight IoU + centroid multi-frame tracker."""

from __future__ import annotations

import logging
import math
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

import cv2
import numpy as np

logger = logging.getLogger(__name__)


@dataclass
class DetectionItem:
    label: str
    confidence: float
    bbox: list[float]  # Normalized [x1, y1, x2, y2] in 0..1 coordinates
    track_id: str | None = None
    attributes: dict[str, Any] = field(default_factory=dict)

    @property
    def center(self) -> tuple[float, float]:
        return ((self.bbox[0] + self.bbox[2]) / 2.0, (self.bbox[1] + self.bbox[3]) / 2.0)

    def to_dict(self) -> dict[str, Any]:
        return {
            "track_id": self.track_id,
            "label": self.label,
            "confidence": round(float(self.confidence), 4),
            "bbox": [round(float(v), 4) for v in self.bbox],
            "attributes": self.attributes,
        }


def _compute_iou(box_a: list[float], box_b: list[float]) -> float:
    x1 = max(box_a[0], box_b[0])
    y1 = max(box_a[1], box_b[1])
    x2 = min(box_a[2], box_b[2])
    y2 = min(box_a[3], box_b[3])
    inter_w = max(0.0, x2 - x1)
    inter_h = max(0.0, y2 - y1)
    inter = inter_w * inter_h
    if inter <= 0.0:
        return 0.0
    area_a = max(0.0, box_a[2] - box_a[0]) * max(0.0, box_a[3] - box_a[1])
    area_b = max(0.0, box_b[2] - box_b[0]) * max(0.0, box_b[3] - box_b[1])
    union = area_a + area_b - inter
    return inter / union if union > 0.0 else 0.0


def _centroid_distance(box_a: list[float], box_b: list[float]) -> float:
    ax, ay = (box_a[0] + box_a[2]) / 2.0, (box_a[1] + box_a[3]) / 2.0
    bx, by = (box_b[0] + box_b[2]) / 2.0, (box_b[1] + box_b[3]) / 2.0
    return math.hypot(ax - bx, ay - by)


def _clamp_bbox(bbox: list[float]) -> list[float]:
    x1 = max(0.0, min(1.0, float(bbox[0])))
    y1 = max(0.0, min(1.0, float(bbox[1])))
    x2 = max(x1, min(1.0, float(bbox[2])))
    y2 = max(y1, min(1.0, float(bbox[3])))
    return [x1, y1, x2, y2]


class BaseDetector(ABC):
    """Abstract detector interface emitting normalized bounding boxes."""

    name: str = "base"

    @abstractmethod
    def detect(
        self,
        image_bgr: np.ndarray | None,
        frame_sec: float,
        metadata: dict[str, Any] | None = None,
    ) -> list[DetectionItem]:
        """Run detection on one 1-FPS frame."""


class SimulatedDetector(BaseDetector):
    """Reads ground-truth / scenario detection annotations when replaying curated scenarios."""

    name = "simulated"

    def detect(
        self,
        image_bgr: np.ndarray | None,
        frame_sec: float,
        metadata: dict[str, Any] | None = None,
    ) -> list[DetectionItem]:
        del image_bgr, frame_sec
        if not metadata:
            return []
        raw_dets = metadata.get("detections") or []
        results: list[DetectionItem] = []
        for det in raw_dets:
            if not isinstance(det, dict):
                continue
            bbox = det.get("bbox")
            if not bbox or len(bbox) != 4:
                bbox = [0.25, 0.35, 0.55, 0.70]
            results.append(
                DetectionItem(
                    label=str(det.get("label", "object")).lower(),
                    confidence=float(det.get("confidence", 0.92)),
                    bbox=_clamp_bbox([float(v) for v in bbox]),
                    track_id=det.get("track_id"),
                    attributes=dict(det.get("attributes") or {}),
                )
            )
        return results


class MotionContourDetector(BaseDetector):
    """Fast zero-weight OpenCV background-subtraction + contour detector for real video."""

    name = "motion_contour"

    def __init__(
        self,
        min_area_ratio: float = 0.004,
        max_area_ratio: float = 0.55,
        history: int = 30,
        var_threshold: float = 28.0,
    ):
        self.min_area_ratio = min_area_ratio
        self.max_area_ratio = max_area_ratio
        self._bg = cv2.createBackgroundSubtractorMOG2(
            history=history, varThreshold=var_threshold, detectShadows=False
        )
        self._frame_count = 0

    @staticmethod
    def _dominant_color_name(crop_bgr: np.ndarray) -> str:
        if crop_bgr.size == 0:
            return "unknown"
        hsv = cv2.cvtColor(crop_bgr, cv2.COLOR_BGR2HSV)
        h_med = float(np.median(hsv[:, :, 0]))
        s_med = float(np.median(hsv[:, :, 1]))
        v_med = float(np.median(hsv[:, :, 2]))
        if v_med < 55:
            return "black"
        if s_med < 40:
            return "white" if v_med > 185 else "gray"
        if h_med < 10 or h_med >= 165:
            return "red"
        if h_med < 25:
            return "orange"
        if h_med < 36:
            return "yellow"
        if h_med < 85:
            return "green"
        if h_med < 130:
            return "blue"
        return "purple"

    def detect(
        self,
        image_bgr: np.ndarray | None,
        frame_sec: float,
        metadata: dict[str, Any] | None = None,
    ) -> list[DetectionItem]:
        del frame_sec, metadata
        if image_bgr is None or image_bgr.size == 0:
            return []

        h, w = image_bgr.shape[:2]
        frame_area = float(max(1, h * w))
        blurred = cv2.GaussianBlur(image_bgr, (5, 5), 0)
        fg_mask = self._bg.apply(blurred)
        self._frame_count += 1

        # First frame only initializes the background model
        if self._frame_count == 1:
            return []

        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
        cleaned = cv2.morphologyEx(fg_mask, cv2.MORPH_OPEN, kernel, iterations=1)
        cleaned = cv2.dilate(cleaned, kernel, iterations=2)

        contours, _ = cv2.findContours(cleaned, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        detections: list[DetectionItem] = []

        for contour in contours:
            area = cv2.contourArea(contour)
            area_ratio = area / frame_area
            if area_ratio < self.min_area_ratio or area_ratio > self.max_area_ratio:
                continue

            x, y, bw, bh = cv2.boundingRect(contour)
            if bw <= 6 or bh <= 6:
                continue
            aspect = bw / float(max(1, bh))

            # Simple geometric heuristic for drone/security scenes (zero weights required)
            if aspect < 0.72 and area_ratio < 0.08:
                label = "person"
            elif area_ratio >= 0.055 and aspect >= 1.1:
                label = "truck" if area_ratio >= 0.14 else "vehicle"
            elif aspect >= 1.05 and area_ratio >= 0.015:
                label = "car"
            elif area_ratio < 0.015:
                label = "object"
            else:
                label = "person"

            crop = image_bgr[y : y + bh, x : x + bw]
            color = self._dominant_color_name(crop)
            conf = min(0.88, 0.48 + area_ratio * 2.2)

            detections.append(
                DetectionItem(
                    label=label,
                    confidence=conf,
                    bbox=_clamp_bbox([x / w, y / h, (x + bw) / w, (y + bh) / h]),
                    attributes={
                        "color": color,
                        "area_ratio": round(area_ratio, 4),
                        "source": "motion_contour",
                    },
                )
            )

        # Keep top 12 largest detections for clean signal
        detections.sort(key=lambda d: d.attributes.get("area_ratio", 0.0), reverse=True)
        return detections[:12]


class YoloDetector(BaseDetector):
    """Optional YOLOv8/v11 detector via ultralytics; falls back to MotionContourDetector if unavailable."""

    name = "yolo"

    def __init__(self, model_name: str = "yolov8n.pt", conf_threshold: float = 0.30):
        self.model_name = model_name
        self.conf_threshold = conf_threshold
        self._model = None
        self._fallback: MotionContourDetector | None = None
        try:
            from ultralytics import YOLO  # type: ignore

            self._model = YOLO(model_name)
            logger.info("Loaded YOLO model: %s", model_name)
        except Exception as exc:
            logger.info("YOLO unavailable (%s); falling back to MotionContourDetector.", exc)
            self._fallback = MotionContourDetector()
            self.name = "motion_contour_fallback"

    def detect(
        self,
        image_bgr: np.ndarray | None,
        frame_sec: float,
        metadata: dict[str, Any] | None = None,
    ) -> list[DetectionItem]:
        if self._model is None:
            assert self._fallback is not None
            return self._fallback.detect(image_bgr, frame_sec, metadata)
        if image_bgr is None or image_bgr.size == 0:
            return []
        h, w = image_bgr.shape[:2]
        results = self._model.predict(image_bgr, conf=self.conf_threshold, verbose=False)
        items: list[DetectionItem] = []
        for res in results:
            names = res.names or {}
            boxes = res.boxes
            if boxes is None:
                continue
            for box in boxes:
                cls_id = int(box.cls.item())
                label = str(names.get(cls_id, cls_id)).lower()
                conf = float(box.conf.item())
                x1, y1, x2, y2 = [float(v) for v in box.xyxy[0].tolist()]
                items.append(
                    DetectionItem(
                        label=label,
                        confidence=conf,
                        bbox=_clamp_bbox([x1 / w, y1 / h, x2 / w, y2 / h]),
                        attributes={"source": "yolo"},
                    )
                )
        return items


@dataclass
class _TrackRecord:
    track_id: str
    label: str
    bbox: list[float]
    last_seen_sec: float
    missed_frames: int = 0
    attributes: dict[str, Any] = field(default_factory=dict)


class SimpleTracker:
    """Lightweight IoU + centroid multi-frame tracker for 1-FPS drone feeds."""

    def __init__(
        self,
        iou_threshold: float = 0.25,
        max_centroid_dist: float = 0.16,
        max_missed_frames: int = 3,
    ):
        self.iou_threshold = iou_threshold
        self.max_centroid_dist = max_centroid_dist
        self.max_missed_frames = max_missed_frames
        self._next_id = 1
        self._tracks: dict[str, _TrackRecord] = {}

    def reset(self) -> None:
        self._next_id = 1
        self._tracks.clear()

    def _new_track_id(self, label: str) -> str:
        prefix = label[:3].lower() if label else "obj"
        tid = f"{prefix}_{self._next_id:03d}"
        self._next_id += 1
        return tid

    def update(self, detections: list[DetectionItem], frame_sec: float) -> list[DetectionItem]:
        """Assign persistent `track_id`s across consecutive 1-FPS frames."""
        matched_track_ids: set[str] = set()
        updated: list[DetectionItem] = []

        for det in detections:
            # Respect explicit track IDs coming from curated scenario annotations
            if det.track_id:
                self._tracks[det.track_id] = _TrackRecord(
                    track_id=det.track_id,
                    label=det.label,
                    bbox=list(det.bbox),
                    last_seen_sec=frame_sec,
                    missed_frames=0,
                    attributes=dict(det.attributes),
                )
                matched_track_ids.add(det.track_id)
                updated.append(det)
                continue

            best_id: str | None = None
            best_score = -1.0
            for tid, trk in self._tracks.items():
                if tid in matched_track_ids:
                    continue
                if trk.label != det.label and not (
                    trk.label in {"car", "truck", "vehicle"} and det.label in {"car", "truck", "vehicle"}
                ):
                    continue
                iou = _compute_iou(trk.bbox, det.bbox)
                dist = _centroid_distance(trk.bbox, det.bbox)
                if iou >= self.iou_threshold or dist <= self.max_centroid_dist:
                    score = iou + max(0.0, self.max_centroid_dist - dist)
                    if score > best_score:
                        best_score = score
                        best_id = tid

            if best_id is None:
                best_id = self._new_track_id(det.label)

            det.track_id = best_id
            self._tracks[best_id] = _TrackRecord(
                track_id=best_id,
                label=det.label,
                bbox=list(det.bbox),
                last_seen_sec=frame_sec,
                missed_frames=0,
                attributes=dict(det.attributes),
            )
            matched_track_ids.add(best_id)
            updated.append(det)

        # Age unmatched tracks
        expired: list[str] = []
        for tid, trk in self._tracks.items():
            if tid not in matched_track_ids:
                trk.missed_frames += 1
                if trk.missed_frames > self.max_missed_frames:
                    expired.append(tid)
        for tid in expired:
            del self._tracks[tid]

        return updated
