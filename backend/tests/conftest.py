"""Shared fixtures for Dronycheck QA & integration tests."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Callable

import cv2
import numpy as np
import pytest

LOCAL_BIN = Path(r"C:\Users\Pranav Thormise\.local\bin")


def find_ffmpeg() -> str | None:
    """Locate ffmpeg binary including the local user bin directory."""
    found = shutil.which("ffmpeg")
    if found:
        return found
    candidate = LOCAL_BIN / "ffmpeg.exe"
    return str(candidate) if candidate.exists() else None


def find_ffprobe() -> str | None:
    """Locate ffprobe binary including the local user bin directory."""
    found = shutil.which("ffprobe")
    if found:
        return found
    candidate = LOCAL_BIN / "ffprobe.exe"
    return str(candidate) if candidate.exists() else None


@pytest.fixture(scope="session")
def ffmpeg_bin() -> str:
    path = find_ffmpeg()
    if not path:
        pytest.skip("ffmpeg not available on this machine")
    return path


@pytest.fixture(scope="session")
def ffprobe_bin() -> str:
    path = find_ffprobe()
    if not path:
        pytest.skip("ffprobe not available on this machine")
    return path


@pytest.fixture()
def tmp_db_url(tmp_path: Path) -> str:
    db_path = tmp_path / "test_dronycheck.db"
    return f"sqlite:///{db_path.as_posix()}"


@pytest.fixture()
def make_synthetic_video(ffmpeg_bin: str) -> Callable[..., Path]:
    """Create a real MP4 clip via ffmpeg for frame extraction and unseen-video tests."""

    def _create(
        out_path: Path,
        duration_sec: int = 5,
        width: int = 640,
        height: int = 360,
        fps: int = 10,
        with_moving_box: bool = True,
    ) -> Path:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        # Generate video cleanly using OpenCV writer or ffmpeg testsrc2 so we have crisp moving shapes
        raw_path = out_path.with_suffix(".avi")
        fourcc = cv2.VideoWriter_fourcc(*"MJPG")
        writer = cv2.VideoWriter(str(raw_path), fourcc, float(fps), (width, height))
        try:
            total_frames = duration_sec * fps
            for idx in range(total_frames):
                frame = np.full((height, width, 3), 32, dtype=np.uint8)
                # Static architectural background features (gives SSIM realistic texture)
                cv2.rectangle(frame, (20, 40), (width - 20, height - 20), (58, 64, 72), 2)
                cv2.line(frame, (0, height // 2), (width, height // 2), (70, 75, 84), 2)
                for gx in range(80, width, 120):
                    cv2.line(frame, (gx, 40), (gx, height - 20), (45, 50, 58), 1)

                sec = idx // fps
                # Top HUD banner with readable timestamp & coordinates
                cv2.rectangle(frame, (0, 0), (width, 36), (12, 16, 24), -1)
                hud = f"2026-12-30 14:22:{sec:02d}  ALT:42.5m  GPS:37.7749,-122.4194  ZONE:BAY"
                cv2.putText(
                    frame,
                    hud,
                    (12, 24),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.55,
                    (240, 245, 255),
                    1,
                    cv2.LINE_AA,
                )

                # Moving object enters the right-half watch spot between sec 1..duration-2
                if with_moving_box and 1 <= sec <= max(1, duration_sec - 2):
                    x1 = int(width * 0.55) + ((idx % 12) * 3)
                    y1 = int(height * 0.42)
                    x2 = min(width - 30, x1 + 110)
                    y2 = min(height - 30, y1 + 110)
                    cv2.rectangle(frame, (x1, y1), (x2, y2), (30, 140, 230), -1)
                    cv2.putText(
                        frame,
                        "ABC1234",
                        (x1 + 8, y1 + 58),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.6,
                        (255, 255, 255),
                        2,
                        cv2.LINE_AA,
                    )
                writer.write(frame)
        finally:
            writer.release()

        cmd = [
            ffmpeg_bin,
            "-y",
            "-i",
            str(raw_path),
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            str(out_path),
        ]
        result = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if result.returncode != 0:
            # Fallback if libx264 is unavailable
            cmd_fb = [
                ffmpeg_bin,
                "-y",
                "-i",
                str(raw_path),
                "-c:v",
                "mpeg4",
                str(out_path),
            ]
            subprocess.run(cmd_fb, capture_output=True, text=True, check=True)
        raw_path.unlink(missing_ok=True)
        return out_path

    return _create


@pytest.fixture()
def make_frame_image() -> Callable[..., Path]:
    """Generate a deterministic BGR image file with optional rectangle / text overlay."""

    def _make(
        path: Path,
        width: int = 640,
        height: int = 360,
        rect: tuple[float, float, float, float] | None = None,
        color: tuple[int, int, int] = (40, 160, 240),
        text: str | None = None,
        bg: int = 35,
    ) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        img = np.full((height, width, 3), bg, dtype=np.uint8)
        # Subtle grid texture so SSIM is well-defined
        for x in range(0, width, 64):
            cv2.line(img, (x, 0), (x, height), (bg + 15, bg + 15, bg + 15), 1)
        for y in range(0, height, 64):
            cv2.line(img, (0, y), (width, y), (bg + 15, bg + 15, bg + 15), 1)
        if rect is not None:
            x1, y1, x2, y2 = rect
            cv2.rectangle(
                img,
                (int(x1 * width), int(y1 * height)),
                (int(x2 * width), int(y2 * height)),
                color,
                -1,
            )
        if text:
            cv2.putText(
                img,
                text,
                (16, 40),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.9,
                (250, 250, 250),
                2,
                cv2.LINE_AA,
            )
        cv2.imwrite(str(path), img)
        return path

    return _make


@pytest.fixture()
def write_telemetry_jsonl() -> Callable[[Path, list[dict | str]], Path]:
    """Write companion telemetry lines (including optional malformed raw strings)."""

    def _write(path: Path, rows: list[dict | str]) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8") as fh:
            for row in rows:
                if isinstance(row, str):
                    fh.write(row.rstrip("\n") + "\n")
                else:
                    fh.write(json.dumps(row) + "\n")
        return path

    return _write


@pytest.fixture(autouse=True)
def clear_llm_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Ensure tests run deterministically offline unless a test mocks HTTP calls."""
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.setenv("LLM_API_KEY", "")
