"""Test 2: Watch-Spot ROI cropping, SSIM diff scoring, and continuity state machine."""

from __future__ import annotations

from pathlib import Path

import cv2

from app.ingestion import watch_spots
from app.perception.continuity import (
    STATUS_CLEARED,
    STATUS_DWELLING,
    STATUS_EMPTY,
    STATUS_EXTRA_OBJECT,
    STATUS_OCCUPIED,
    ContinuityTracker,
)
from app.perception.detector import DetectionItem


class TestWatchSpotCroppingAndSSIM:
    def test_roi_crop_and_ssim_diff_scores(
        self,
        tmp_path: Path,
        make_frame_image,
    ) -> None:
        polygon = [[0.5, 0.25], [0.95, 0.25], [0.95, 0.9], [0.5, 0.9]]
        baseline_path = make_frame_image(tmp_path / "base.jpg", rect=None)
        same_path = make_frame_image(tmp_path / "same.jpg", rect=None)
        occupied_path = make_frame_image(
            tmp_path / "occupied.jpg",
            rect=(0.55, 0.35, 0.9, 0.85),
            color=(20, 180, 250),
        )

        res_same = watch_spots.compare_watch_spot_files(
            baseline_path,
            same_path,
            polygon,
            out_dir=tmp_path / "crops_same",
            spot_id="garage",
            sec=0,
            save_images=True,
        )
        res_occ = watch_spots.compare_watch_spot_files(
            baseline_path,
            occupied_path,
            polygon,
            out_dir=tmp_path / "crops_occ",
            spot_id="garage",
            sec=1,
            save_images=True,
        )

        assert res_same.baseline_crop_path is not None and res_same.baseline_crop_path.exists()
        assert res_occ.current_crop_path is not None and res_occ.current_crop_path.exists()
        assert res_occ.diff_image_path is not None and res_occ.diff_image_path.exists()
        assert res_occ.diff_image_path.stat().st_size > 200

        assert res_same.ssim_diff < 0.05
        assert res_occ.ssim_diff > 0.15
        assert res_occ.ssim_diff > res_same.ssim_diff


class TestContinuityStateMachine:
    def test_full_lifecycle_transitions_dwell_and_repeat_count(self) -> None:
        tracker = ContinuityTracker(
            dwell_threshold_sec=3.0,
            ssim_extra_threshold=0.20,
            cleared_hold_frames=1,
        )
        tracker.register_spot(
            spot_id="spot-garage-1",
            spot_name="garage",
            polygon=[[0.5, 0.25], [0.95, 0.25], [0.95, 0.9], [0.5, 0.9]],
        )

        # 0s: EMPTY baseline
        u0 = tracker.update(
            frame_sec=0,
            timestamp_str="12:00:00",
            detections=[],
            spot_ssim_diffs={"spot-garage-1": 0.01},
            frame_idx=1,
        )
        assert u0.spot_states[0]["status"] == STATUS_EMPTY
        assert u0.events == []

        truck_det = [
            DetectionItem(
                track_id="trk-1",
                label="truck",
                confidence=0.94,
                bbox=[0.55, 0.35, 0.9, 0.85],
                attributes={"color": "blue", "make_model": "Ford F150"},
            )
        ]

        # 1s: OCCUPIED (entry event emitted)
        u1 = tracker.update(
            frame_sec=1,
            timestamp_str="12:00:01",
            detections=truck_det,
            spot_ssim_diffs={"spot-garage-1": 0.32},
            frame_idx=2,
        )
        assert u1.spot_states[0]["status"] == STATUS_OCCUPIED
        assert u1.spot_states[0]["entry_count"] == 1
        assert u1.new_entry is True
        assert any(ev["event_type"] == "ENTRY" for ev in u1.events)

        # 2s..4s: dwell reaches threshold -> DWELLING
        tracker.update(2, "12:00:02", truck_det, {"spot-garage-1": 0.32}, frame_idx=3)
        tracker.update(3, "12:00:03", truck_det, {"spot-garage-1": 0.32}, frame_idx=4)
        u4 = tracker.update(4, "12:00:04", truck_det, {"spot-garage-1": 0.33}, frame_idx=5)
        assert u4.spot_states[0]["status"] == STATUS_DWELLING
        assert u4.spot_states[0]["dwell_sec"] >= 3.0

        # 5s: truck exits, SSIM stays high -> EXTRA_OBJECT (unattended item left behind)
        u5 = tracker.update(5, "12:00:05", [], {"spot-garage-1": 0.45}, frame_idx=6)
        assert u5.spot_states[0]["status"] == STATUS_EXTRA_OBJECT
        assert u5.extra_object_detected is True
        assert any(ev["event_type"] in ("EXIT", "EXTRA_OBJECT") for ev in u5.events)

        # 6s..7s: spot returns to baseline -> CLEARED
        u6 = tracker.update(6, "12:00:06", [], {"spot-garage-1": 0.02}, frame_idx=7)
        assert u6.spot_states[0]["status"] == STATUS_CLEARED
        assert any(ev["event_type"] in ("CLEARED", "EXIT") for ev in u6.events)

        # 10s: Same Blue Ford F150 re-enters -> repeat-entry counter == 2
        truck_return = [
            DetectionItem(
                track_id="trk-2",
                label="truck",
                confidence=0.95,
                bbox=[0.55, 0.35, 0.9, 0.85],
                attributes={"color": "blue", "make_model": "Ford F150"},
            )
        ]
        u10 = tracker.update(10, "15:40:00", truck_return, {"spot-garage-1": 0.34}, frame_idx=8)
        assert u10.spot_states[0]["status"] == STATUS_OCCUPIED
        assert u10.spot_states[0]["entry_count"] == 2
        assert u10.spot_states[0]["repeat_count"] == 2
        assert u10.repeat_entry_detected is True
        assert any(ev["event_type"] == "ENTRY" for ev in u10.events)
