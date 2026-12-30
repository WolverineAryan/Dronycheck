"""Test 4: Hybrid indexing queries (time range, object class, watch spot, OCR keyword, semantic vector)."""

from __future__ import annotations

import pytest

from app.db.repository import Repository
from app.perception.embeddings import LocalHashEmbedder

embedder = LocalHashEmbedder(dim=512)


@pytest.fixture()
def seeded_repo(tmp_db_url: str) -> Repository:
    repo = Repository(tmp_db_url)
    repo.init_db()

    video = repo.create_video(
        {
            "id": "vid-idx-test",
            "title": "Indexing Test Video",
            "source_path": "data/raw_videos/idx.mp4",
            "duration_sec": 60,
            "width": 960,
            "height": 540,
            "fps": 1.0,
        }
    )
    session = repo.create_session(
        {
            "video_id": video["id"],
            "mode": "hybrid",
            "monitoring_intent": "Test hybrid indexing across time, class, OCR, and semantics",
        }
    )

    samples = [
        {
            "sec": 5,
            "clock_time": "12:00",
            "timestamp_iso": "2026-12-30T12:00:05",
            "caption": "Empty main gate driveway in bright daylight",
            "spot_ids": ["spot-gate"],
            "object_classes": [],
            "ocr_text": "12:00:05 MAIN_GATE",
        },
        {
            "sec": 15,
            "clock_time": "12:00",
            "timestamp_iso": "2026-12-30T12:00:15",
            "caption": "Blue Ford F150 pickup truck entering garage bay",
            "spot_ids": ["spot-garage"],
            "object_classes": ["truck"],
            "ocr_text": "12:00:15 GARAGE PLATE ABC1234",
        },
        {
            "sec": 30,
            "clock_time": "12:00",
            "timestamp_iso": "2026-12-30T12:00:30",
            "caption": "White delivery van stopped near loading bay with plate XYZ789",
            "spot_ids": ["spot-bay"],
            "object_classes": ["van", "truck"],
            "ocr_text": "12:00:30 LOADING_BAY XYZ789",
        },
        {
            "sec": 50,
            "clock_time": "00:01",
            "timestamp_iso": "2026-12-30T00:01:20",
            "caption": "Person loitering beside main gate fence after midnight",
            "spot_ids": ["spot-gate"],
            "object_classes": ["person"],
            "ocr_text": "00:01:20 MAIN_GATE ALERT",
        },
    ]

    for item in samples:
        emb = embedder.embed_frame(
            caption=item["caption"],
            ocr_text=item["ocr_text"],
            spot_names=[s.replace("spot-", "") for s in item["spot_ids"]],
            object_labels=item["object_classes"],
        )
        repo.save_frame(
            {
                "session_id": session["id"],
                "video_id": video["id"],
                "frame_idx": item["sec"],
                "sec": item["sec"],
                "clock_time": item["clock_time"],
                "timestamp_iso": item["timestamp_iso"],
                "image_url": f"/static/frames/idx/frame_{item['sec']:05d}.jpg",
                "caption": item["caption"],
                "ocr_text": item["ocr_text"],
                "ocr_hits": [
                    {
                        "text": item["ocr_text"],
                        "confidence": 0.92,
                        "bbox": [0.0, 0.0, 0.3, 0.1],
                        "source": "hud",
                    }
                ],
                "detections": [
                    {
                        "track_id": f"trk-{item['sec']}-{cls}",
                        "label": cls,
                        "confidence": 0.9,
                        "bbox": [0.2, 0.2, 0.6, 0.7],
                    }
                    for cls in item["object_classes"]
                ],
                "spot_states": [
                    {
                        "spot_id": sid,
                        "spot_name": sid.replace("spot-", ""),
                        "status": "OCCUPIED" if item["object_classes"] else "EMPTY",
                        "ssim_diff": 0.3 if item["object_classes"] else 0.01,
                        "dwell_sec": 5,
                        "entry_count": 1 if item["object_classes"] else 0,
                        "object_labels": item["object_classes"],
                    }
                    for sid in item["spot_ids"]
                ],
                "embedding": emb,
            }
        )

    return repo


class TestHybridIndexing:
    def test_time_range_filter(self, seeded_repo: Repository) -> None:
        rows = seeded_repo.query_frames(video_id="vid-idx-test", start_sec=10, end_sec=35)
        secs = [r["sec"] for r in rows]
        assert secs == [15, 30]

    def test_object_class_filter_truck(self, seeded_repo: Repository) -> None:
        rows = seeded_repo.query_frames(video_id="vid-idx-test", object_class="truck")
        secs = sorted(r["sec"] for r in rows)
        assert secs == [15, 30]

    def test_watch_spot_filter(self, seeded_repo: Repository) -> None:
        rows = seeded_repo.query_frames(video_id="vid-idx-test", spot_id="spot-gate")
        secs = sorted(r["sec"] for r in rows)
        assert secs == [5, 50]

    def test_ocr_keyword_filter(self, seeded_repo: Repository) -> None:
        rows = seeded_repo.query_frames(video_id="vid-idx-test", ocr_q="XYZ789")
        secs = [r["sec"] for r in rows]
        assert secs == [30]

    def test_semantic_vector_query_ranks_best_match_first(self, seeded_repo: Repository) -> None:
        q_emb = embedder.embed("blue pickup truck entering the garage")
        rows = seeded_repo.query_frames(
            video_id="vid-idx-test",
            query_embedding=q_emb,
            limit=4,
        )
        assert len(rows) >= 1
        assert rows[0]["sec"] == 15
        assert rows[0]["similarity_score"] is not None

    def test_combined_filters_exact_frame(self, seeded_repo: Repository) -> None:
        rows = seeded_repo.query_frames(
            video_id="vid-idx-test",
            spot_id="spot-gate",
            object_class="person",
            start_sec=40,
            end_sec=60,
        )
        assert [r["sec"] for r in rows] == [50]
