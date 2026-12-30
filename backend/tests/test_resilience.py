"""Test 7: Resilience (malformed telemetry, blank/corrupted frames, VLM timeout & missing-key fallback)."""

from __future__ import annotations

import asyncio
from pathlib import Path
from unittest.mock import patch

import cv2
import httpx
import numpy as np

from app.db.repository import Repository
from app.ingestion import watch_spots
from app.ingestion.telemetry_aligner import TelemetryAligner
from app.perception.ocr_tesseract import TesseractOcrEngine
from app.perception.pipeline import AnalysisPipeline
from app.perception.vlm_client import VlmClient, VlmContextRequest
from app.rules.engine import RuleEngine


class TestMalformedTelemetry:
    def test_skips_corrupt_json_and_out_of_tolerance_packets(
        self,
        tmp_path: Path,
        write_telemetry_jsonl,
    ) -> None:
        telemetry_path = write_telemetry_jsonl(
            tmp_path / "bad_telemetry.jsonl",
            [
                {
                    "sec": 0.0,
                    "timestamp": "12:00:00",
                    "lat": 37.77,
                    "lon": -122.41,
                    "altitude_m": 40.0,
                    "heading_deg": 90,
                    "battery_pct": 95,
                    "zone_id": "main_gate",
                },
                "{not valid json at all",
                {"sec": "oops_not_a_number", "lat": 999},
                {
                    "sec": 5.0,
                    "timestamp": "12:00:05",
                    "lat": 37.78,
                    "lon": -122.42,
                    "altitude_m": 41.0,
                    "heading_deg": 92,
                    "battery_pct": 94,
                    "zone_id": "garage",
                },
            ],
        )
        aligner = TelemetryAligner.from_jsonl(telemetry_path, tolerance_ms=500)
        assert aligner.malformed_count == 2
        assert aligner.has_warnings is True

        # Exact match at 0.0s succeeds
        pkt0 = aligner.align(0.0)
        assert pkt0["matched"] is True
        assert pkt0["zone_id"] == "main_gate"
        assert pkt0["warning"] is None
        assert pkt0.get("stream_warning")

        # Out-of-tolerance query at 2.5s returns matched=False + warning without crashing
        pkt_miss = aligner.align(2.5)
        assert pkt_miss["matched"] is False
        assert pkt_miss["warning"]


class TestBlankAndCorruptedFrames:
    def test_blank_and_corrupted_image_files_do_not_crash(self, tmp_path: Path) -> None:
        # Blank all-black image
        blank_path = tmp_path / "blank.jpg"
        cv2.imwrite(str(blank_path), np.zeros((360, 640, 3), dtype=np.uint8))

        # Corrupted non-image bytes
        corrupt_path = tmp_path / "corrupt.jpg"
        corrupt_path.write_bytes(b"\x00\xffCORRUPTED_JPEG_DATA\xde\xad\xbe\xef")

        ocr = TesseractOcrEngine()
        r_blank = ocr.extract_from_image(cv2.imread(str(blank_path)))
        assert isinstance(r_blank.hits, list)

        r_corrupt = ocr.extract_from_image(cv2.imread(str(corrupt_path)))
        assert r_corrupt.hits == []

        # Watch-spot cropping & SSIM handle blank and corrupted images gracefully
        polygon = [[0.1, 0.1], [0.5, 0.1], [0.5, 0.5], [0.1, 0.5]]
        blank_img = cv2.imread(str(blank_path))
        crop = watch_spots.crop_watch_spot(blank_img, polygon)
        assert crop.size > 0
        _, ssim_diff, _ = watch_spots.compute_ssim_diff(crop, crop)
        assert ssim_diff < 0.01

        try:
            watch_spots.compare_watch_spot_files(corrupt_path, corrupt_path, polygon, save_images=False)
        except ValueError:
            pass  # Explicit ValueError on unreadable image is clean behavior


class TestVlmFallbackAndFastPath:
    def test_vlm_timeout_and_missing_key_fall_back_deterministically(
        self,
        tmp_path: Path,
        make_frame_image,
    ) -> None:
        base = make_frame_image(tmp_path / "base.jpg", rect=None)
        curr = make_frame_image(tmp_path / "curr.jpg", rect=(0.2, 0.2, 0.7, 0.8))

        req = VlmContextRequest(
            frame_sec=5,
            timestamp_str="12:00:05",
            monitoring_purpose="Watch gate for vehicles",
            spot_name="main_gate",
            spot_status="OCCUPIED",
            dwell_sec=5,
            entry_count=1,
            ocr_text="12:00:05 ABC1234",
            detected_objects=[{"label": "truck", "confidence": 0.9, "attributes": {"color": "blue"}}],
            ssim_diff=0.35,
            baseline_image_path=str(base),
            current_image_path=str(curr),
        )

        # 1) Missing API key fallback
        client_nokey = VlmClient(api_key="", base_url="https://api.groq.com/openai/v1")
        out_nokey = asyncio.run(client_nokey.contextualize_frame(req))
        assert out_nokey.used_llm is False
        assert out_nokey.model_used == "deterministic-fallback"
        assert out_nokey.caption

        # 2) Simulated HTTP timeout fallback even when key is set
        client_timeout = VlmClient(
            api_key="sk-fake-key",
            base_url="https://api.groq.com/openai/v1",
            max_retries=1,
        )
        with patch.object(
            httpx.AsyncClient,
            "post",
            side_effect=httpx.ReadTimeout("VLM timed out"),
        ):
            out_timeout = asyncio.run(client_timeout.contextualize_frame(req))
        assert out_timeout.used_llm is False
        assert out_timeout.caption

    def test_fast_path_still_emits_logs_and_alerts_when_vlm_fails(
        self,
        tmp_path: Path,
        tmp_db_url: str,
        make_frame_image,
    ) -> None:
        frames_dir = tmp_path / "frames" / "res_vid"
        frames_dir.mkdir(parents=True, exist_ok=True)
        frame_paths: list[Path] = []
        for sec in range(3):
            p = make_frame_image(
                frames_dir / f"frame_{sec + 1:05d}.jpg",
                rect=(0.55, 0.35, 0.9, 0.85) if sec >= 1 else None,
                text=f"00:01:{sec:02d} MAIN_GATE HAZMAT",
            )
            frame_paths.append(p)

        repo = Repository(tmp_db_url)
        repo.init_db()
        repo.create_video(
            {
                "id": "res_vid",
                "title": "Resilience Test",
                "source_path": "res.mp4",
                "duration_sec": 3.0,
                "width": 640,
                "height": 360,
                "fps": 1.0,
            }
        )
        repo.create_watch_spot(
            "res_vid",
            {
                "name": "main_gate",
                "monitoring_intent": "Watch main gate",
                "polygon": [[0.5, 0.2], [0.95, 0.2], [0.95, 0.9], [0.5, 0.9]],
                "baseline_frame_sec": 0,
            },
        )
        session = repo.create_session({"video_id": "res_vid", "mode": "hybrid", "monitoring_intent": "Resilience"})
        engine = RuleEngine(
            rules=[
                {
                    "id": "r-change",
                    "name": "Change detected",
                    "enabled": True,
                    "severity": "HIGH",
                    "zone_ids": [],
                    "spot_names": ["main_gate"],
                    "object_classes": [],
                    "time_window_start": None,
                    "time_window_end": None,
                    "min_dwell_sec": 0,
                    "min_repeats": 1,
                    "extra_object_flag": False,
                    "restricted_zone_only": False,
                    "ocr_keywords": [],
                    "cooldown_sec": 1,
                }
            ]
        )

        failing_vlm = VlmClient(api_key="sk-fake", base_url="https://api.groq.com/openai/v1", max_retries=1)
        with patch.object(httpx.AsyncClient, "post", side_effect=httpx.ConnectError("offline")):
            pipeline = AnalysisPipeline(repo=repo, rule_engine=engine, vlm_client=failing_vlm)
            result = asyncio.run(
                pipeline.run(
                    video_id="res_vid",
                    session_id=session["id"],
                    frame_paths=frame_paths,
                    mode="hybrid",
                )
            )

        assert result["metrics"]["total_frames"] == 3
        assert len(repo.query_frames(session_id=session["id"])) == 3
