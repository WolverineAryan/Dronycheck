"""Layer A: Tesseract OCR engine with preprocessing and HUD/plate/timestamp parsing."""

from __future__ import annotations

import logging
import os
import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import cv2
import numpy as np

logger = logging.getLogger(__name__)

# Regex extractors for common drone HUD, timestamp, GPS, altitude, and license-plate patterns.
_TIME_RE = re.compile(r"\b(?:[01]\d|2[0-3]):[0-5]\d:[0-5]\d(?:\.\d+)?\b")
_DATE_RE = re.compile(
    r"\b(?:\d{4}[-/]\d{2}[-/]\d{2}|\d{2}[-/]\d{2}[-/]\d{4})\b"
)
_GPS_RE = re.compile(
    r"(?:(?:LAT|LON|GPS)[:\s]*)?[-+]?\d{1,3}\.\d{3,7}\s*[,°]?\s*[NSWE]?",
    re.IGNORECASE,
)
_ALT_RE = re.compile(r"\b(?:ALT[:\s]*)?\d{1,4}(?:\.\d+)?\s*(?:M|FT|AGL|MSL)\b", re.IGNORECASE)
_PLATE_RE = re.compile(
    r"\b(?:"
    r"[A-Z]{2}-\d{2}-[A-Z]{1,2}-\d{3,4}"
    r"|[A-Z]{2}[-\s]?\d[A-Z]{2,3}\d{2,4}"
    r"|\d[A-Z]{2,3}[-\s]?\d{2,4}"
    r"|[A-Z]{2,3}[-\s]?\d{2,4}[-\s]?[A-Z0-9]{0,4}"
    r")\b"
)

_DEFAULT_TESSERACT_CANDIDATES = (
    r"C:\Program Files\Tesseract-OCR\tesseract.exe",
    r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
    "/usr/bin/tesseract",
    "/usr/local/bin/tesseract",
    "/opt/homebrew/bin/tesseract",
)

# Common HUD words that should not be flagged as license plates.
_PLATE_STOPWORDS = {
    "ALT",
    "LAT",
    "LON",
    "GPS",
    "FPS",
    "CAM",
    "BAT",
    "HDG",
    "UTC",
    "REC",
    "SPD",
    "ZONE",
    "GATE",
    "SEC",
    "CAR",
    "VAN",
    "TRUCK",
    "PLATE",
}


@dataclass
class OcrWordHit:
    text: str
    confidence: float
    bbox: list[float]  # Normalized [x1, y1, x2, y2] in 0..1 frame coordinates
    source: str = "hud"  # "hud" | "spot:<name>" | "full" | "simulated"

    def to_dict(self) -> dict[str, Any]:
        return {
            "text": self.text,
            "confidence": round(float(self.confidence), 4),
            "bbox": [round(float(v), 4) for v in self.bbox],
            "source": self.source,
        }


@dataclass
class OcrResult:
    hits: list[OcrWordHit] = field(default_factory=list)
    raw_text: str = ""
    timestamps: list[str] = field(default_factory=list)
    dates: list[str] = field(default_factory=list)
    gps_tokens: list[str] = field(default_factory=list)
    altitude_tokens: list[str] = field(default_factory=list)
    plate_candidates: list[str] = field(default_factory=list)
    ocr_available: bool = True
    warning: str | None = None

    def to_hit_dicts(self) -> list[dict[str, Any]]:
        return [h.to_dict() for h in self.hits]

    def summary_tokens(self) -> dict[str, list[str]]:
        return {
            "timestamps": self.timestamps,
            "dates": self.dates,
            "gps_tokens": self.gps_tokens,
            "altitude_tokens": self.altitude_tokens,
            "plate_candidates": self.plate_candidates,
        }


def resolve_tesseract_cmd(configured_cmd: str | None = None) -> str | None:
    """Resolve Tesseract executable path from config, env, PATH, or standard install paths."""
    candidates: list[str] = []
    if configured_cmd:
        candidates.append(configured_cmd)
    env_cmd = os.environ.get("TESSERACT_CMD", "").strip()
    if env_cmd:
        candidates.append(env_cmd)
    which_cmd = shutil.which("tesseract")
    if which_cmd:
        candidates.append(which_cmd)
    candidates.extend(_DEFAULT_TESSERACT_CANDIDATES)

    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return str(Path(candidate))
    return None


def parse_structured_tokens(text: str) -> dict[str, list[str]]:
    """Extract timestamps, dates, GPS coordinates, altitude tokens, and license plates."""
    upper = text.upper()
    timestamps = _dedupe(_TIME_RE.findall(upper))
    dates = _dedupe(_DATE_RE.findall(upper))

    gps_tokens: list[str] = []
    for match in _GPS_RE.findall(upper):
        cleaned = match.strip(" ,")
        # Require a decimal coordinate value like 18.5204 rather than bare numbers
        if "." in cleaned and any(ch.isdigit() for ch in cleaned):
            gps_tokens.append(cleaned)
    gps_tokens = _dedupe(gps_tokens)

    altitude_tokens = _dedupe([m.strip() for m in _ALT_RE.findall(upper)])

    plates: list[str] = []
    for match in _PLATE_RE.findall(upper):
        token = match.strip()
        prefix = re.split(r"[-\s\d]", token, maxsplit=1)[0]
        if prefix in _PLATE_STOPWORDS:
            continue
        # Must contain at least 2 letters and 2 digits and length 5..12
        letters = sum(ch.isalpha() for ch in token)
        digits = sum(ch.isdigit() for ch in token)
        compact_len = len(token.replace("-", "").replace(" ", ""))
        if letters >= 2 and digits >= 2 and 5 <= compact_len <= 12:
            plates.append(token)
    plate_candidates = _dedupe(plates)

    return {
        "timestamps": timestamps,
        "dates": dates,
        "gps_tokens": gps_tokens,
        "altitude_tokens": altitude_tokens,
        "plate_candidates": plate_candidates,
    }


def _dedupe(items: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        if item and item not in seen:
            seen.add(item)
            out.append(item)
    return out


class TesseractOcrEngine:
    """Runs preprocessed Tesseract OCR over HUD bands and watch-spot crops."""

    def __init__(self, tesseract_cmd: str | None = None, min_confidence: float = 35.0):
        self.min_confidence = min_confidence
        self.tesseract_cmd = resolve_tesseract_cmd(tesseract_cmd)
        self._pytesseract = None
        self.available = False
        self.init_warning: str | None = None
        self._init_backend()

    def _init_backend(self) -> None:
        if not self.tesseract_cmd:
            self.available = False
            self.init_warning = "Tesseract binary not found; OCR running in graceful disabled mode."
            logger.warning(self.init_warning)
            return
        try:
            import pytesseract  # type: ignore

            pytesseract.pytesseract.tesseract_cmd = self.tesseract_cmd
            self._pytesseract = pytesseract
            self.available = True
            self.init_warning = None
        except Exception as exc:
            self.available = False
            self.init_warning = f"pytesseract unavailable: {exc}"
            logger.warning(self.init_warning)

    @staticmethod
    def preprocess_crop(image_bgr: np.ndarray, scale: float = 2.0) -> np.ndarray:
        """2× upscale → grayscale → CLAHE contrast boost → adaptive threshold."""
        if image_bgr.size == 0:
            return image_bgr
        h, w = image_bgr.shape[:2]
        if scale > 1.0 and max(h, w) < 2400:
            upscaled = cv2.resize(
                image_bgr,
                (max(1, int(w * scale)), max(1, int(h * scale))),
                interpolation=cv2.INTER_CUBIC,
            )
        else:
            upscaled = image_bgr

        if len(upscaled.shape) == 3:
            gray = cv2.cvtColor(upscaled, cv2.COLOR_BGR2GRAY)
        else:
            gray = upscaled

        clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
        enhanced = clahe.apply(gray)

        # Pick dark-on-light or invert if the HUD band is mostly dark (white text on black overlay)
        if float(np.mean(enhanced)) < 95.0:
            enhanced = cv2.bitwise_not(enhanced)

        binary = cv2.adaptiveThreshold(
            enhanced,
            255,
            cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
            cv2.THRESH_BINARY,
            31,
            11,
        )
        return binary

    def _run_region(
        self,
        crop_bgr: np.ndarray,
        origin_xy: tuple[int, int],
        full_wh: tuple[int, int],
        source: str,
        psm: int = 6,
    ) -> list[OcrWordHit]:
        if not self.available or self._pytesseract is None or crop_bgr.size == 0:
            return []

        crop_h, crop_w = crop_bgr.shape[:2]
        if crop_h < 8 or crop_w < 8:
            return []

        scale = 2.0 if max(crop_h, crop_w) < 1100 else 1.0
        proc = self.preprocess_crop(crop_bgr, scale=scale)
        proc_h, proc_w = proc.shape[:2]
        full_w, full_h = max(1, full_wh[0]), max(1, full_wh[1])
        ox, oy = origin_xy

        try:
            data = self._pytesseract.image_to_data(
                proc,
                config=f"--oem 3 --psm {psm}",
                output_type=self._pytesseract.Output.DICT,
            )
        except Exception as exc:
            logger.debug("Tesseract region OCR failed (%s): %s", source, exc)
            return []

        hits: list[OcrWordHit] = []
        n = len(data.get("text", []))
        for idx in range(n):
            raw = (data["text"][idx] or "").strip()
            if not raw or not any(ch.isalnum() for ch in raw):
                continue
            try:
                conf = float(data["conf"][idx])
            except (TypeError, ValueError):
                conf = -1.0
            if conf < self.min_confidence:
                continue

            left = float(data["left"][idx]) / max(1.0, proc_w / crop_w)
            top = float(data["top"][idx]) / max(1.0, proc_h / crop_h)
            width = float(data["width"][idx]) / max(1.0, proc_w / crop_w)
            height = float(data["height"][idx]) / max(1.0, proc_h / crop_h)

            x1 = max(0.0, min(1.0, (ox + left) / full_w))
            y1 = max(0.0, min(1.0, (oy + top) / full_h))
            x2 = max(x1, min(1.0, (ox + left + width) / full_w))
            y2 = max(y1, min(1.0, (oy + top + height) / full_h))

            hits.append(
                OcrWordHit(
                    text=raw,
                    confidence=conf / 100.0,
                    bbox=[x1, y1, x2, y2],
                    source=source,
                )
            )
        return hits

    def extract_from_image(
        self,
        image_bgr: np.ndarray | None,
        spot_regions: list[tuple[str, tuple[int, int, int, int]]] | None = None,
        scan_full_frame: bool = False,
    ) -> OcrResult:
        """Extract OCR hits from top/bottom HUD bands and optional watch-spot pixel boxes.

        Args:
            image_bgr: Full frame BGR array.
            spot_regions: List of `(spot_name, (x1, y1, x2, y2))` pixel rectangles.
            scan_full_frame: If True, also run sparse-text `--psm 11` over the whole frame.
        """
        if not self.available:
            return OcrResult(
                ocr_available=False,
                warning=self.init_warning or "Tesseract binary is missing.",
            )
        if image_bgr is None or image_bgr.size == 0:
            return OcrResult(
                ocr_available=True,
                warning="Empty or unreadable image supplied to OCR.",
            )

        h, w = image_bgr.shape[:2]
        hits: list[OcrWordHit] = []

        # Top HUD band (top 14%) and bottom overlay band (bottom 12%)
        top_h = max(24, int(h * 0.14))
        bot_y = min(h - 1, int(h * 0.88))

        hits.extend(
            self._run_region(image_bgr[0:top_h, 0:w], (0, 0), (w, h), source="hud_top", psm=6)
        )
        if bot_y < h - 8:
            hits.extend(
                self._run_region(image_bgr[bot_y:h, 0:w], (0, bot_y), (w, h), source="hud_bottom", psm=6)
            )

        for spot_name, (x1, y1, x2, y2) in spot_regions or []:
            cx1 = max(0, min(w - 1, int(x1)))
            cy1 = max(0, min(h - 1, int(y1)))
            cx2 = max(cx1 + 1, min(w, int(x2)))
            cy2 = max(cy1 + 1, min(h, int(y2)))
            crop = image_bgr[cy1:cy2, cx1:cx2]
            hits.extend(
                self._run_region(crop, (cx1, cy1), (w, h), source=f"spot:{spot_name}", psm=11)
            )

        if scan_full_frame:
            hits.extend(
                self._run_region(image_bgr, (0, 0), (w, h), source="full", psm=11)
            )

        # Deduplicate overlapping identical word tokens from HUD vs spot scans
        deduped: list[OcrWordHit] = []
        seen_keys: set[tuple[str, int, int]] = set()
        for hit in hits:
            key = (hit.text.upper(), int(hit.bbox[0] * 20), int(hit.bbox[1] * 20))
            if key not in seen_keys:
                seen_keys.add(key)
                deduped.append(hit)

        raw_text = " ".join(h.text for h in deduped)
        tokens = parse_structured_tokens(raw_text)

        return OcrResult(
            hits=deduped,
            raw_text=raw_text,
            timestamps=tokens["timestamps"],
            dates=tokens["dates"],
            gps_tokens=tokens["gps_tokens"],
            altitude_tokens=tokens["altitude_tokens"],
            plate_candidates=tokens["plate_candidates"],
            ocr_available=True,
            warning=None,
        )

    def extract_from_path(
        self,
        image_path: str | Path,
        spot_regions: list[tuple[str, tuple[int, int, int, int]]] | None = None,
        scan_full_frame: bool = False,
    ) -> OcrResult:
        """Load frame image from disk and run OCR safely."""
        if not self.available:
            return OcrResult(
                ocr_available=False,
                warning=self.init_warning or "Tesseract binary is missing.",
            )
        path = Path(image_path)
        if not path.is_file():
            return OcrResult(ocr_available=True, warning=f"Frame file not found: {path}")
        image = cv2.imread(str(path))
        if image is None:
            return OcrResult(ocr_available=True, warning=f"Could not decode frame image: {path}")
        return self.extract_from_image(image, spot_regions=spot_regions, scan_full_frame=scan_full_frame)
