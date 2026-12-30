"""Ingestion helpers: 1-FPS frame extraction, telemetry alignment, and watch-spot diffing."""

from .frame_extractor import (
    ExtractedFrame,
    VideoMetadata,
    extract_frames,
    generate_thumbnail,
    list_existing_frames,
    probe_video,
)
from .telemetry_aligner import TelemetryAligner
from .watch_spots import (
    SpotDiffResult,
    compare_watch_spot_files,
    compute_ssim_diff,
    create_comparison_image,
    crop_watch_spot,
    polygon_bbox_normalized,
    polygon_to_pixels,
    save_crop,
)

__all__ = [
    "ExtractedFrame",
    "SpotDiffResult",
    "TelemetryAligner",
    "VideoMetadata",
    "compare_watch_spot_files",
    "compute_ssim_diff",
    "create_comparison_image",
    "crop_watch_spot",
    "extract_frames",
    "generate_thumbnail",
    "list_existing_frames",
    "polygon_bbox_normalized",
    "polygon_to_pixels",
    "probe_video",
    "save_crop",
]
