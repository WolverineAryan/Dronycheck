"""Test 1: 1-FPS frame extraction accuracy and Tesseract OCR parsing / fallback."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import cv2
import pytest

from app.ingestion import frame_extractor
from app.perception.ocr_tesseract import TesseractOcrEngine, parse_structured_tokens


class TestFrameExtraction:
    def test_probe_and_extract_1fps_matches_duration(
        self,
        tmp_path: Path,
        make_synthetic_video,
    ) -> None:
        duration_sec = 5
        video_path = make_synthetic_video(
            tmp_path / "sample_gate.mp4",
            duration_sec=duration_sec,
            width=640,
            height=360,
            fps=10,
        )
        out_dir = tmp_path / "frames" / "sample_gate"

        meta = frame_extractor.probe_video(video_path)
        assert meta.duration_sec == pytest.approx(duration_sec, abs=0.6)
        assert meta.width == 640
        assert meta.height == 360
        assert meta.fps >= 1.0

        frames = frame_extractor.extract_frames(video_path, out_dir, fps=1.0, make_thumbnails=True)
        assert len(frames) in (duration_sec, duration_sec + 1)

        # Verify each extracted frame and WebP thumbnail exist on disk and are non-empty
        for f in frames:
            assert f.jpeg_path.exists()
            assert f.jpeg_path.stat().st_size > 500
            assert f.thumbnail_path is not None
            assert f.thumbnail_path.exists()
            assert f.thumbnail_path.stat().st_size > 100


class TestOcrParsingAndFallback:
    def test_parse_hud_timestamp_gps_alt_and_plate_tokens(self) -> None:
        raw_text = (
            "2026-12-30 00:01:45 ALT: 42.5m GPS 37.7749, -122.4194 "
            "ZONE: MAIN_GATE PLATE CA7TRK942"
        )
        parsed = parse_structured_tokens(raw_text)
        assert parsed["timestamps"], "Expected HH:MM:SS timestamp token to be extracted"
        assert any("00:01:45" in t for t in parsed["timestamps"])
        assert parsed["dates"], "Expected YYYY-MM-DD date token to be extracted"
        assert parsed["gps_tokens"], "Expected GPS decimal coordinate token"
        assert parsed["altitude_tokens"], "Expected altitude token"
        assert any("42.5" in a for a in parsed["altitude_tokens"])
        assert parsed["plate_candidates"], "Expected plate-like token to be extracted"
        assert any("CA7TRK942" in p for p in parsed["plate_candidates"])

    def test_missing_tesseract_binary_graceful_fallback(
        self,
        tmp_path: Path,
        make_frame_image,
    ) -> None:
        frame_path = make_frame_image(
            tmp_path / "hud.jpg",
            text="00:01:12 MAIN_GATE ABC1234",
        )
        with patch("app.perception.ocr_tesseract.resolve_tesseract_cmd", return_value=None):
            engine = TesseractOcrEngine(tesseract_cmd="nonexistent-tesseract-bin")
            assert engine.available is False
            result = engine.extract_from_image(cv2.imread(str(frame_path)))

        assert result.ocr_available is False
        assert result.hits == []
        assert result.warning

    def test_ocr_on_hud_frame_when_tesseract_installed(
        self,
        tmp_path: Path,
        make_frame_image,
    ) -> None:
        engine = TesseractOcrEngine()
        if not engine.available:
            pytest.skip("Tesseract OCR binary not installed in this environment")

        frame_path = make_frame_image(
            tmp_path / "ocr_live.jpg",
            width=800,
            height=200,
            text="00:01:45 ABC1234 ALT:42m",
            bg=15,
        )
        result = engine.extract_from_image(cv2.imread(str(frame_path)), scan_full_frame=True)
        assert result.ocr_available is True
        joined = " ".join(h.text for h in result.hits).upper()
        assert len(result.hits) >= 1
        assert any(tok in joined for tok in ("00:01", "ABC", "ALT", "42"))
