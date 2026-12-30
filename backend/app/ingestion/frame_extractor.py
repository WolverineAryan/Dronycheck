"""Video probing and 1-FPS frame extraction using ffmpeg/ffprobe with OpenCV fallback."""

from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import cv2
from PIL import Image

from ..config import settings


@dataclass
class VideoMetadata:
    """Probed video stream metadata."""

    path: str
    duration_sec: float = 0.0
    width: int = 0
    height: int = 0
    fps: float = 0.0
    codec: str = ""
    raw_info: dict = field(default_factory=dict)


@dataclass
class ExtractedFrame:
    """Single extracted frame artifact."""

    frame_idx: int
    sec: int
    jpeg_path: Path
    thumbnail_path: Optional[Path] = None
    width: int = 0
    height: int = 0


def _parse_rate(rate_str: str | None) -> float:
    if not rate_str or rate_str in ("0/0", "N/A"):
        return 0.0
    if "/" in rate_str:
        num, den = rate_str.split("/", 1)
        try:
            d = float(den)
            return float(num) / d if d else 0.0
        except ValueError:
            return 0.0
    try:
        return float(rate_str)
    except ValueError:
        return 0.0


def probe_video(video_path: str | Path) -> VideoMetadata:
    """Probe video metadata via ffprobe, falling back to OpenCV if unavailable."""
    vpath = Path(video_path).resolve()
    if not vpath.is_file():
        raise FileNotFoundError(f"Video file not found: {vpath}")

    ffprobe = settings.resolved_ffprobe_cmd
    if ffprobe:
        try:
            cmd = [
                ffprobe,
                "-v",
                "error",
                "-print_format",
                "json",
                "-show_format",
                "-show_streams",
                str(vpath),
            ]
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                check=True,
                timeout=30,
            )
            info = json.loads(proc.stdout or "{}")
            fmt = info.get("format") or {}
            streams = info.get("streams") or []
            vstream = next((s for s in streams if s.get("codec_type") == "video"), {})
            duration = float(fmt.get("duration") or vstream.get("duration") or 0.0)
            fps = _parse_rate(vstream.get("avg_frame_rate") or vstream.get("r_frame_rate"))
            return VideoMetadata(
                path=str(vpath),
                duration_sec=round(duration, 3),
                width=int(vstream.get("width") or 0),
                height=int(vstream.get("height") or 0),
                fps=round(fps, 3),
                codec=str(vstream.get("codec_name") or ""),
                raw_info=info,
            )
        except Exception:
            pass

    # Fallback to OpenCV
    cap = cv2.VideoCapture(str(vpath))
    if not cap.isOpened():
        raise RuntimeError(f"Unable to open video file for probing: {vpath}")
    try:
        fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
        total_frames = float(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0.0)
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
        duration = (total_frames / fps) if fps > 0 else 0.0
        return VideoMetadata(
            path=str(vpath),
            duration_sec=round(duration, 3),
            width=width,
            height=height,
            fps=round(fps, 3),
            codec="opencv_fallback",
        )
    finally:
        cap.release()


def generate_thumbnail(
    jpeg_path: str | Path,
    thumb_path: Optional[str | Path] = None,
    max_width: int = 320,
    quality: int = 72,
) -> Path:
    """Create a lightweight WebP thumbnail alongside a JPEG frame."""
    src = Path(jpeg_path)
    dst = Path(thumb_path) if thumb_path else src.with_suffix(".webp")
    dst.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(src) as img:
        img = img.convert("RGB")
        if img.width > max_width:
            ratio = max_width / float(img.width)
            new_size = (max_width, max(1, int(round(img.height * ratio))))
            img = img.resize(new_size, Image.Resampling.LANCZOS)
        img.save(dst, format="WEBP", quality=quality)
    return dst


def extract_frames(
    video_path: str | Path,
    output_dir: str | Path,
    fps: float = 1.0,
    max_width: int = 960,
    jpeg_quality: int = 4,
    make_thumbnails: bool = True,
    thumb_width: int = 320,
) -> list[ExtractedFrame]:
    """Extract frames at `fps` (default 1 FPS) as JPEGs + optional WebP thumbnails.

    Uses ffmpeg for speed/accuracy and falls back to OpenCV if ffmpeg is unavailable or fails.
    """
    vpath = Path(video_path).resolve()
    out_dir = Path(output_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    if not vpath.is_file():
        raise FileNotFoundError(f"Video file not found: {vpath}")

    # Clean stale frame images only inside this dedicated output directory
    for stale in out_dir.glob("frame_*.jpg"):
        try:
            stale.unlink()
        except OSError:
            pass
    for stale in out_dir.glob("frame_*.webp"):
        try:
            stale.unlink()
        except OSError:
            pass

    ffmpeg = settings.resolved_ffmpeg_cmd
    used_ffmpeg = False
    if ffmpeg:
        pattern = str(out_dir / "frame_%05d.jpg")
        vf = f"fps={fps},scale='min({max_width},iw)':-2"
        cmd = [
            ffmpeg,
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-i",
            str(vpath),
            "-vf",
            vf,
            "-q:v",
            str(jpeg_quality),
            "-start_number",
            "1",
            pattern,
        ]
        try:
            subprocess.run(cmd, check=True, capture_output=True, text=True, timeout=300)
            if list(out_dir.glob("frame_*.jpg")):
                used_ffmpeg = True
        except Exception:
            used_ffmpeg = False

    if not used_ffmpeg:
        _extract_frames_opencv(vpath, out_dir, fps=fps, max_width=max_width)

    jpegs = sorted(out_dir.glob("frame_*.jpg"))
    results: list[ExtractedFrame] = []
    for idx, jpg in enumerate(jpegs, start=1):
        sec = int(round((idx - 1) / fps)) if fps > 0 else idx - 1
        with Image.open(jpg) as img:
            w, h = img.size
        thumb_path: Optional[Path] = None
        if make_thumbnails:
            thumb_path = generate_thumbnail(jpg, max_width=thumb_width)
        results.append(
            ExtractedFrame(
                frame_idx=idx,
                sec=sec,
                jpeg_path=jpg,
                thumbnail_path=thumb_path,
                width=w,
                height=h,
            )
        )
    return results


def _extract_frames_opencv(
    vpath: Path, out_dir: Path, fps: float = 1.0, max_width: int = 960
) -> None:
    cap = cv2.VideoCapture(str(vpath))
    if not cap.isOpened():
        raise RuntimeError(f"OpenCV failed to open video: {vpath}")
    try:
        src_fps = float(cap.get(cv2.CAP_PROP_FPS) or 25.0)
        if src_fps <= 0:
            src_fps = 25.0
        step = max(1.0, src_fps / max(fps, 0.1))
        target_frame = 0.0
        frame_num = 0
        out_idx = 0
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            if frame_num + 0.5 >= target_frame:
                out_idx += 1
                h, w = frame.shape[:2]
                if w > max_width:
                    ratio = max_width / float(w)
                    frame = cv2.resize(frame, (max_width, max(2, int(round(h * ratio)))))
                cv2.imwrite(
                    str(out_dir / f"frame_{out_idx:05d}.jpg"),
                    frame,
                    [int(cv2.IMWRITE_JPEG_QUALITY), 88],
                )
                target_frame += step
            frame_num += 1
    finally:
        cap.release()


def list_existing_frames(frames_dir: str | Path) -> list[ExtractedFrame]:
    """Enumerate already-extracted `frame_*.jpg` files in a directory."""
    d = Path(frames_dir)
    if not d.is_dir():
        return []
    jpegs = sorted(d.glob("frame_*.jpg"))
    out: list[ExtractedFrame] = []
    for idx, jpg in enumerate(jpegs, start=1):
        thumb = jpg.with_suffix(".webp")
        w, h = 0, 0
        try:
            with Image.open(jpg) as img:
                w, h = img.size
        except Exception:
            pass
        out.append(
            ExtractedFrame(
                frame_idx=idx,
                sec=idx - 1,
                jpeg_path=jpg,
                thumbnail_path=thumb if thumb.is_file() else None,
                width=w,
                height=h,
            )
        )
    return out
