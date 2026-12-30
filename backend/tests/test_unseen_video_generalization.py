"""Test 5: Unseen video generalization (no hardcoded scenario IDs)."""

from __future__ import annotations

import asyncio
from pathlib import Path

from app.db.repository import Repository
from app.ingestion import frame_extractor
from app.perception.pipeline import AnalysisPipeline
from app.rules.engine import RuleEngine


class TestUnseenVideoGeneralization:
    def test_pipeline_runs_end_to_end_on_brand_new_clip_and_watch_spot(
        self,
        tmp_path: Path,
        tmp_db_url: str,
        make_synthetic_video,
    ) -> None:
        # Use a completely novel video_id that cannot exist in any hardcoded lookup
        video_id = "unseen_loading_dock_99"
        video_path = make_synthetic_video(
            tmp_path / f"{video_id}.mp4",
            duration_sec=5,
            width=640,
            height=360,
            fps=8,
            with_moving_box=True,
        )
        frames_dir = tmp_path / "frames" / video_id
        extracted = frame_extractor.extract_frames(video_path, frames_dir, fps=1.0)
        assert len(extracted) >= 4

        repo = Repository(tmp_db_url)
        repo.init_db()
        repo.create_video(
            {
                "id": video_id,
                "title": "Blind Test Dock Camera",
                "source_path": str(video_path),
                "duration_sec": 5.0,
                "width": 640,
                "height": 360,
                "fps": 1.0,
            }
        )
        spot = repo.create_watch_spot(
            video_id,
            {
                "name": "dock_doorway_custom",
                "monitoring_intent": "Watch the loading dock doorway for carts, vehicles, or unattended boxes",
                "polygon": [[0.5, 0.3], [0.95, 0.3], [0.95, 0.92], [0.5, 0.92]],
                "baseline_frame_sec": 0,
            },
        )
        session = repo.create_session(
            {
                "video_id": video_id,
                "mode": "hybrid",
                "monitoring_intent": "Generalization test on unseen clip",
            }
        )

        engine = RuleEngine(rules=[])
        pipeline = AnalysisPipeline(repo=repo, rule_engine=engine)
        result = asyncio.run(
            pipeline.run(
                video_id=video_id,
                session_id=session["id"],
                frame_paths=[f.jpeg_path for f in extracted],
                mode="hybrid",
            )
        )

        assert result["metrics"]["total_frames"] == len(extracted)
        indexed_frames = repo.query_frames(session_id=session["id"])
        assert len(indexed_frames) == len(extracted)

        # Ensure spot state tracks our dynamically defined watch spot
        assert any(
            any(s.get("spot_name") == "dock_doorway_custom" for s in (f.get("spot_states") or []))
            for f in indexed_frames
        )

        # Moving box entered mid-clip, so SSIM diff must rise above baseline on at least one frame
        max_diff = max(
            (
                s.get("ssim_diff", 0.0)
                for f in indexed_frames
                for s in (f.get("spot_states") or [])
            ),
            default=0.0,
        )
        assert max_diff > 0.05
