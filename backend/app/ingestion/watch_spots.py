"""Watch-Spot ROI cropping, SSIM + pixel diff scoring, and baseline comparison images."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Sequence

import cv2
import numpy as np
from skimage.metrics import structural_similarity as ssim


@dataclass
class SpotDiffResult:
    """Comparison metrics between baseline and current watch-spot crops."""

    ssim_score: float
    ssim_diff: float
    pixel_diff: float
    baseline_crop_path: Optional[Path] = None
    current_crop_path: Optional[Path] = None
    diff_image_path: Optional[Path] = None


def polygon_to_pixels(
    polygon: Sequence[Sequence[float]], width: int, height: int
) -> np.ndarray:
    """Convert normalized [[x, y], ...] coordinates (0..1) to pixel integer points."""
    pts: list[list[int]] = []
    for x, y in polygon:
        px = int(round(max(0.0, min(1.0, float(x))) * (width - 1)))
        py = int(round(max(0.0, min(1.0, float(y))) * (height - 1)))
        pts.append([px, py])
    return np.array(pts, dtype=np.int32)


def polygon_bbox_normalized(polygon: Sequence[Sequence[float]]) -> list[float]:
    """Return normalized [x1, y1, x2, y2] bounding box for a polygon."""
    xs = [max(0.0, min(1.0, float(p[0]))) for p in polygon]
    ys = [max(0.0, min(1.0, float(p[1]))) for p in polygon]
    return [min(xs), min(ys), max(xs), max(ys)]


def crop_watch_spot(
    image: np.ndarray,
    polygon: Sequence[Sequence[float]],
    apply_mask: bool = True,
    padding_px: int = 0,
) -> np.ndarray:
    """Crop a BGR/RGB numpy image to a normalized polygon ROI with optional polygon masking."""
    if image is None or image.size == 0:
        raise ValueError("Cannot crop an empty image.")
    h, w = image.shape[:2]
    pts = polygon_to_pixels(polygon, w, h)
    x, y, bw, bh = cv2.boundingRect(pts)

    x1 = max(0, x - padding_px)
    y1 = max(0, y - padding_px)
    x2 = min(w, x + bw + padding_px)
    y2 = min(h, y + bh + padding_px)
    if x2 <= x1 or y2 <= y1:
        return image.copy()

    crop = image[y1:y2, x1:x2].copy()
    if apply_mask and len(pts) >= 3:
        mask = np.zeros((y2 - y1, x2 - x1), dtype=np.uint8)
        shifted = pts - np.array([x1, y1], dtype=np.int32)
        cv2.fillPoly(mask, [shifted], 255)
        if crop.ndim == 3:
            crop[mask == 0] = 0
        else:
            crop[mask == 0] = 0
    return crop


def compute_ssim_diff(
    baseline_crop: np.ndarray, current_crop: np.ndarray
) -> tuple[float, float, float]:
    """Compare baseline vs current crop.

    Returns:
        (ssim_score, ssim_diff, pixel_diff) all normalized in [0.0, 1.0].
        `ssim_diff = 1.0 - ssim_score` (0.0 = identical, 1.0 = completely changed).
    """
    if baseline_crop is None or current_crop is None or baseline_crop.size == 0 or current_crop.size == 0:
        return 1.0, 0.0, 0.0

    # Resize current to match baseline if dimensions differ
    bh, bw = baseline_crop.shape[:2]
    if current_crop.shape[:2] != (bh, bw):
        current_crop = cv2.resize(current_crop, (bw, bh), interpolation=cv2.INTER_AREA)

    g_base = cv2.cvtColor(baseline_crop, cv2.COLOR_BGR2GRAY) if baseline_crop.ndim == 3 else baseline_crop
    g_curr = cv2.cvtColor(current_crop, cv2.COLOR_BGR2GRAY) if current_crop.ndim == 3 else current_crop

    # Ensure minimum window size for SSIM
    min_dim = min(g_base.shape[0], g_base.shape[1])
    if min_dim < 7:
        pixel_diff = float(np.mean(np.abs(g_base.astype(np.float32) - g_curr.astype(np.float32))) / 255.0)
        pixel_diff = max(0.0, min(1.0, pixel_diff))
        ssim_score = max(0.0, min(1.0, 1.0 - pixel_diff))
        return ssim_score, 1.0 - ssim_score, pixel_diff

    win_size = min(7, min_dim if min_dim % 2 == 1 else min_dim - 1)
    score = float(ssim(g_base, g_curr, data_range=255, win_size=win_size))
    score = max(0.0, min(1.0, score))
    ssim_diff = max(0.0, min(1.0, 1.0 - score))

    abs_diff = np.abs(g_base.astype(np.float32) - g_curr.astype(np.float32))
    # Combine mean absolute diff and fraction of pixels changed by > 25/255
    mean_norm = float(np.mean(abs_diff) / 255.0)
    changed_ratio = float(np.mean(abs_diff > 25.0))
    pixel_diff = max(0.0, min(1.0, 0.5 * mean_norm + 0.5 * changed_ratio))
    return round(score, 4), round(ssim_diff, 4), round(pixel_diff, 4)


def save_crop(crop: np.ndarray, output_path: str | Path, quality: int = 85) -> Path:
    """Save a watch-spot crop as WebP or JPEG."""
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    ext = out.suffix.lower()
    if ext == ".webp":
        cv2.imwrite(str(out), crop, [int(cv2.IMWRITE_WEBP_QUALITY), quality])
    elif ext in (".jpg", ".jpeg"):
        cv2.imwrite(str(out), crop, [int(cv2.IMWRITE_JPEG_QUALITY), quality])
    else:
        cv2.imwrite(str(out), crop)
    return out


def create_comparison_image(
    baseline_crop: np.ndarray,
    current_crop: np.ndarray,
    output_path: str | Path,
    ssim_diff: Optional[float] = None,
    label: str = "",
) -> Path:
    """Create a side-by-side Baseline | Current | Diff Heatmap comparison image."""
    target_h = max(120, min(320, baseline_crop.shape[0]))
    scale = target_h / float(max(1, baseline_crop.shape[0]))
    target_w = max(120, int(round(baseline_crop.shape[1] * scale)))

    base_r = cv2.resize(baseline_crop, (target_w, target_h))
    curr_r = cv2.resize(current_crop, (target_w, target_h))

    if base_r.ndim == 2:
        base_r = cv2.cvtColor(base_r, cv2.COLOR_GRAY2BGR)
    if curr_r.ndim == 2:
        curr_r = cv2.cvtColor(curr_r, cv2.COLOR_GRAY2BGR)

    diff_gray = cv2.cvtColor(cv2.absdiff(base_r, curr_r), cv2.COLOR_BGR2GRAY)
    heatmap = cv2.applyColorMap(diff_gray, cv2.COLORMAP_INFERNO)

    gap = 4
    header_h = 28
    canvas_w = target_w * 3 + gap * 2
    canvas_h = target_h + header_h
    canvas = np.full((canvas_h, canvas_w, 3), (15, 22, 36), dtype=np.uint8)

    canvas[header_h:, 0:target_w] = base_r
    canvas[header_h:, target_w + gap : target_w * 2 + gap] = curr_r
    canvas[header_h:, target_w * 2 + gap * 2 :] = heatmap

    font = cv2.FONT_HERSHEY_SIMPLEX
    cv2.putText(canvas, "BASELINE", (8, 19), font, 0.48, (148, 163, 184), 1, cv2.LINE_AA)
    cv2.putText(
        canvas, "CURRENT", (target_w + gap + 8, 19), font, 0.48, (56, 189, 248), 1, cv2.LINE_AA
    )
    diff_txt = f"DIFF {ssim_diff:.2f}" if ssim_diff is not None else "DIFF"
    if label:
        diff_txt = f"{diff_txt} ({label[:16]})"
    cv2.putText(
        canvas,
        diff_txt,
        (target_w * 2 + gap * 2 + 8, 19),
        font,
        0.46,
        (251, 146, 60),
        1,
        cv2.LINE_AA,
    )

    return save_crop(canvas, output_path, quality=84)


def compare_watch_spot_files(
    baseline_frame_path: str | Path,
    current_frame_path: str | Path,
    polygon: Sequence[Sequence[float]],
    out_dir: Optional[str | Path] = None,
    spot_id: str = "spot",
    sec: int = 0,
    save_images: bool = True,
) -> SpotDiffResult:
    """Load baseline and current frames, crop the polygon ROI, compute SSIM/pixel diff, and optionally save artifacts."""
    base_img = cv2.imread(str(baseline_frame_path))
    curr_img = cv2.imread(str(current_frame_path))
    if base_img is None or curr_img is None:
        raise ValueError("Failed to read baseline or current frame image.")

    base_crop = crop_watch_spot(base_img, polygon)
    curr_crop = crop_watch_spot(curr_img, polygon)
    score, diff, p_diff = compute_ssim_diff(base_crop, curr_crop)

    res = SpotDiffResult(ssim_score=score, ssim_diff=diff, pixel_diff=p_diff)
    if save_images and out_dir is not None:
        d = Path(out_dir)
        d.mkdir(parents=True, exist_ok=True)
        res.baseline_crop_path = save_crop(base_crop, d / f"{spot_id}_baseline.webp")
        res.current_crop_path = save_crop(curr_crop, d / f"{spot_id}_sec_{sec:05d}.webp")
        res.diff_image_path = create_comparison_image(
            base_crop,
            curr_crop,
            d / f"{spot_id}_diff_{sec:05d}.webp",
            ssim_diff=diff,
        )
    return res
