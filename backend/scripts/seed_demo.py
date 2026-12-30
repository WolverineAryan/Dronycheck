"""Seed flagship scenarios + emergency breach + real downloaded videos/frames into Dronycheck DB."""

from __future__ import annotations

import asyncio
import json
import logging
import sys
from pathlib import Path
from typing import Any

# Allow running directly via `uv run python scripts/seed_demo.py`
BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import settings
from app.db.repository import Repository
from app.perception.pipeline import AnalysisPipeline

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)


def _ensure_rules(repo: Repository) -> None:
    if repo.list_rules():
        return
    try:
        from app.rules.engine import load_rules_yaml

        rules = load_rules_yaml(settings.resolved_rules_yaml_path)
        if rules:
            repo.seed_default_rules(rules)
            return
    except Exception:
        pass
    repo.seed_default_rules(
        [
            {
                "name": "After-Hours Loitering",
                "description": "Person dwelling >=30s between 22:00 and 05:00.",
                "severity": "HIGH",
                "object_classes": ["person"],
                "time_window_start": "22:00",
                "time_window_end": "05:00",
                "min_dwell_sec": 30,
                "cooldown_sec": 60,
                "recommended_action": "Dispatch guard to verify authorization and inspect main gate.",
            },
            {
                "name": "Repeat Vehicle Entry",
                "description": "Same vehicle enters a monitored watch spot >=2 times.",
                "severity": "MEDIUM",
                "object_classes": ["truck", "car", "vehicle", "van"],
                "min_repeats": 2,
                "cooldown_sec": 30,
                "recommended_action": "Verify vehicle authorization against visitor log.",
            },
            {
                "name": "Unattended / Extra Object",
                "description": "Unexpected object persisting >=10s compared to watch-spot baseline.",
                "severity": "HIGH",
                "extra_object_flag": True,
                "min_dwell_sec": 10,
                "cooldown_sec": 45,
                "recommended_action": "Inspect unattended item immediately following safety protocol.",
            },
            {
                "name": "Restricted Perimeter Breach",
                "description": "Person detected in perimeter_north restricted zone.",
                "severity": "CRITICAL",
                "zone_ids": ["perimeter_north"],
                "object_classes": ["person"],
                "cooldown_sec": 30,
                "recommended_action": "Trigger immediate perimeter breach response.",
            },
            {
                "name": "OCR Watchlist Keyword",
                "description": "OCR detected restricted/security watchlist token.",
                "severity": "MEDIUM",
                "ocr_keywords": ["RESTRICTED", "UNAUTHORIZED", "ALERT", "TRESPASS"],
                "cooldown_sec": 60,
                "recommended_action": "Inspect frame HUD and verify zone access.",
            },
        ]
    )


def _load_telemetry_map(telemetry_path: Path | None) -> dict[int, dict[str, Any]]:
    if not telemetry_path or not telemetry_path.is_file():
        return {}
    out: dict[int, dict[str, Any]] = {}
    for line in telemetry_path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            pkt = json.loads(line)
            if isinstance(pkt, dict) and "sec" in pkt:
                out[int(float(pkt["sec"]))] = pkt
        except Exception:
            continue
    return out


async def _seed_scenario(repo: Repository, pipeline: AnalysisPipeline, scenario_file: Path) -> dict[str, Any] | None:
    if not scenario_file.is_file():
        logger.warning("Scenario file missing: %s", scenario_file)
        return None
    sc = json.loads(scenario_file.read_text(encoding="utf-8"))
    video_id = str(sc.get("video_id") or scenario_file.stem)
    rel_scenario = str(scenario_file.relative_to(settings.data_path)).replace("\\", "/")

    repo.create_video(
        {
            "id": video_id,
            "title": sc.get("title", video_id),
            "source_path": str(scenario_file),
            "license": "synthetic_scenario",
            "duration_sec": float(sc.get("duration_sec") or len(sc.get("frames", []))),
            "width": int(sc.get("width") or 960),
            "height": int(sc.get("height") or 540),
            "fps": float(sc.get("fps") or 1.0),
            "codec": "scenario_json",
            "frame_count": len(sc.get("frames", [])),
            "status": "ready",
            "metadata_json": {
                "is_synthetic_scenario": True,
                "scenario_path": rel_scenario,
                "monitoring_purpose": sc.get("monitoring_purpose", ""),
                "description": sc.get("description", ""),
                "expected_highlights": sc.get("expected_highlights", {}),
            },
        }
    )

    existing_spots = {s["name"]: s for s in repo.list_watch_spots(video_id=video_id)}
    for sp in sc.get("watch_spots", []):
        sp_name = str(sp.get("name") or sp.get("zone_id") or "watch_spot")
        if sp_name in existing_spots:
            continue
        restricted = sp.get("zone_id") == "perimeter_north" or "restricted" in str(sp.get("monitoring_intent", "")).lower()
        repo.create_watch_spot(
            video_id,
            {
                "name": sp_name,
                "zone_id": sp.get("zone_id"),
                "monitoring_intent": sp.get("monitoring_intent") or sc.get("monitoring_purpose", ""),
                "polygon": sp.get("polygon_norm") or sp.get("polygon") or [[0.1, 0.25], [0.9, 0.25], [0.9, 0.85], [0.1, 0.85]],
                "baseline_frame_sec": int(sp.get("baseline_frame_sec") or 0),
                "restricted": restricted,
                "metadata_json": {"scenario_spot_id": sp.get("spot_id")},
            },
        )

    existing_sessions = repo.list_sessions(video_id=video_id)
    if existing_sessions:
        logger.info("Scenario '%s' already seeded with %d session(s); skipping re-run.", video_id, len(existing_sessions))
        return {"video_id": video_id, "session_id": existing_sessions[0]["id"], "skipped": True}

    result = await pipeline.run(
        video_id=video_id,
        mode="hybrid",
        monitoring_intent=sc.get("monitoring_purpose"),
        use_vlm=True,
        scenario_frames=sc.get("frames", []),
    )
    logger.info(
        "Seeded scenario '%s': %d frames, %d events, %d alerts, %.1f%% VLM saved",
        video_id,
        result["metrics"]["total_frames"],
        result["events_count"],
        result["alerts_count"],
        result["metrics"]["vlm_saved_pct"],
    )
    return {"video_id": video_id, "session_id": result["session"]["id"], "metrics": result["metrics"]}


TARGET_REAL_VIDEO_IDS = (
    "wiki_parking_cctv",
    "wiki_uav_drone",
    "intel_worker_zone",
    "intel_person_bicycle_car",
    "intel_car_detection",
)


def _discover_real_videos() -> list[dict[str, Any]]:
    manifest_path = settings.data_path / "manifest.json"
    entries_by_id: dict[str, dict[str, Any]] = {}

    if manifest_path.is_file():
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            raw_list = manifest.get("videos", manifest) if isinstance(manifest, dict) else manifest
            for item in raw_list:
                if not isinstance(item, dict):
                    continue
                vid_id = str(item.get("video_id") or item.get("id") or "").strip()
                if vid_id not in TARGET_REAL_VIDEO_IDS:
                    continue
                frames_dir = settings.frames_path / vid_id
                if not frames_dir.is_dir() or not list(frames_dir.glob("frame_*.jpg")):
                    continue
                entries_by_id[vid_id] = item
        except Exception as exc:
            logger.warning("Could not parse manifest.json: %s", exc)

    return [entries_by_id[vid] for vid in TARGET_REAL_VIDEO_IDS if vid in entries_by_id]


async def _seed_real_video(repo: Repository, pipeline: AnalysisPipeline, entry: dict[str, Any], max_frames: int | None = None) -> dict[str, Any]:
    video_id = str(entry.get("video_id") or entry.get("id"))
    frames_dir = settings.frames_path / video_id
    all_frame_paths = sorted(frames_dir.glob("frame_*.jpg"))
    frame_paths = all_frame_paths[:max_frames] if max_frames else all_frame_paths
    tel_path = settings.telemetry_path / f"{video_id}.jsonl"
    telemetry_by_sec = _load_telemetry_map(tel_path if tel_path.is_file() else None)

    purpose = str(
        entry.get("monitoring_intent")
        or entry.get("monitoring_purpose")
        or f"Monitor {entry.get('title', video_id)} for vehicles, people, dwell times, and HUD/OCR text."
    )

    repo.create_video(
        {
            "id": video_id,
            "title": str(entry.get("title") or video_id.replace("_", " ").title()),
            "source_path": str(entry.get("raw_path") or entry.get("local_path") or (settings.raw_videos_path / f"{video_id}.mp4")),
            "source_url": entry.get("source_url") or entry.get("url"),
            "license": entry.get("license") or "open_license",
            "duration_sec": float(entry.get("duration_sec") or len(list(frames_dir.glob("frame_*.jpg")))),
            "width": int(entry.get("width") or 960),
            "height": int(entry.get("height") or 540),
            "fps": float(entry.get("fps") or 1.0),
            "codec": str(entry.get("codec") or "h264"),
            "frame_count": int(entry.get("extracted_frame_count") or len(list(frames_dir.glob("frame_*.jpg")))),
            "telemetry_path": str(tel_path.relative_to(settings.data_path)).replace("\\", "/") if tel_path.is_file() else None,
            "status": "ready",
            "metadata_json": {
                "is_real_video": not bool(entry.get("is_synthetic", False)),
                "is_synthetic": bool(entry.get("is_synthetic", False)),
                "category": entry.get("category", "real"),
                "source": entry.get("source", ""),
                "monitoring_purpose": purpose,
                "ocr_notes": entry.get("ocr_notes", ""),
                "thumbs_dir": entry.get("thumbs_dir", ""),
            },
        }
    )

    existing_spots = repo.list_watch_spots(video_id=video_id)
    if not existing_spots:
        raw_spots = entry.get("recommended_watch_spots") or entry.get("watch_spots") or [
            {
                "name": "Primary Watch Zone",
                "zone_id": entry.get("default_zone_id") or "main_gate",
                "polygon_norm": [[0.10, 0.22], [0.90, 0.22], [0.90, 0.88], [0.10, 0.88]],
                "baseline_frame_sec": 0,
                "monitoring_intent": purpose,
            }
        ]
        for sp in raw_spots:
            repo.create_watch_spot(
                video_id,
                {
                    "name": str(sp.get("name") or "Primary Watch Zone"),
                    "zone_id": sp.get("zone_id") or entry.get("default_zone_id") or "main_gate",
                    "monitoring_intent": str(sp.get("monitoring_intent") or purpose),
                    "polygon": sp.get("polygon_norm") or sp.get("polygon") or [[0.10, 0.22], [0.90, 0.22], [0.90, 0.88], [0.10, 0.88]],
                    "baseline_frame_sec": int(sp.get("baseline_frame_sec") or 0),
                },
            )

    existing_sessions = repo.list_sessions(video_id=video_id)
    if existing_sessions:
        logger.info("Real video '%s' already seeded; skipping.", video_id)
        return {"video_id": video_id, "session_id": existing_sessions[0]["id"], "skipped": True}

    result = await pipeline.run(
        video_id=video_id,
        mode="hybrid",
        monitoring_intent=purpose,
        use_vlm=False,  # Keep startup seeding fast and offline-deterministic; live Analyze calls VLM when key is set
        frame_paths=frame_paths,
        telemetry_by_sec=telemetry_by_sec,
    )
    logger.info(
        "Seeded real video '%s': %d frames, %d events, %d alerts, %d OCR hits",
        video_id,
        result["metrics"]["total_frames"],
        result["events_count"],
        result["alerts_count"],
        result["metrics"]["ocr_hit_count"],
    )
    return {"video_id": video_id, "session_id": result["session"]["id"], "metrics": result["metrics"]}


async def seed_all(repo: Repository | None = None) -> dict[str, Any]:
    repo = repo or Repository(database_url=settings.resolved_database_url)
    repo.init_db()
    _ensure_rules(repo)

    from app.rules.engine import RuleEngine

    rule_engine = RuleEngine(repo=repo, yaml_path=settings.resolved_rules_yaml_path)
    pipeline = AnalysisPipeline(repo=repo, settings=settings, rule_engine=rule_engine)
    summary: dict[str, Any] = {"real_videos": []}

    for entry in _discover_real_videos():
        try:
            res = await _seed_real_video(repo, pipeline, entry)
            summary["real_videos"].append(res)
        except Exception as exc:
            logger.warning("Failed seeding real video '%s': %s", entry.get("video_id"), exc)

    # Also ensure benchmark table is populated if empty
    if not repo.get_benchmarks():
        try:
            from scripts.benchmark_experiments import run_benchmarks

            await run_benchmarks(repo=repo)
        except Exception as exc:
            logger.warning("Benchmark seeding skipped: %s", exc)

    return summary


if __name__ == "__main__":
    out = asyncio.run(seed_all())
    print(json.dumps(out, indent=2, default=str))
