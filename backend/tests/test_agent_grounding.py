"""Test 6: Agent grounding, one-sentence summary, inline citations, and anti-hallucination refusal."""

from __future__ import annotations

import asyncio
import re

import pytest

from app.agent.graph import AgentOrchestrator
from app.agent.summarizer import generate_one_sentence_summary
from app.agent.tools import AgentToolbox
from app.db.repository import Repository
from app.perception.embeddings import LocalHashEmbedder

embedder = LocalHashEmbedder(dim=512)


@pytest.fixture()
def grounded_context(tmp_db_url: str) -> tuple[Repository, str, str]:
    repo = Repository(tmp_db_url)
    repo.init_db()
    video = repo.create_video(
        {
            "id": "vid-flagship-qa",
            "title": "Flagship 24h Security Patrol",
            "source_path": "data/raw_videos/flagship.mp4",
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
            "monitoring_intent": "Watch main gate and garage for vehicles and after-hours loitering",
        }
    )

    f1 = repo.save_frame(
        {
            "session_id": session["id"],
            "video_id": video["id"],
            "frame_idx": 1,
            "sec": 1,
            "clock_time": "12:00",
            "timestamp_iso": "2026-12-30T12:00:01",
            "caption": "Blue Ford F150 pickup truck entering garage bay",
            "ocr_text": "12:00:01 GARAGE F150",
            "ocr_hits": [{"text": "F150", "confidence": 0.94, "bbox": [0, 0, 0.2, 0.1], "source": "ocr"}],
            "detections": [
                {
                    "track_id": "veh-1",
                    "label": "truck",
                    "confidence": 0.95,
                    "bbox": [0.2, 0.3, 0.7, 0.8],
                    "attributes": {"color": "blue", "make_model": "Ford F150"},
                }
            ],
            "spot_states": [
                {
                    "spot_id": "spot-garage",
                    "spot_name": "garage",
                    "status": "OCCUPIED",
                    "ssim_diff": 0.34,
                    "dwell_sec": 5,
                    "entry_count": 1,
                    "object_labels": ["truck"],
                }
            ],
            "embedding": embedder.embed_frame(
                caption="Blue Ford F150 pickup truck entering garage bay",
                ocr_text="12:00:01 GARAGE F150",
                spot_names=["garage"],
                object_labels=["truck"],
            ),
        }
    )
    f2 = repo.save_frame(
        {
            "session_id": session["id"],
            "video_id": video["id"],
            "frame_idx": 2,
            "sec": 2,
            "clock_time": "00:01",
            "timestamp_iso": "2026-12-30T00:01:30",
            "caption": "Person loitering at main_gate after midnight for 45 seconds",
            "ocr_text": "00:01:30 MAIN_GATE",
            "ocr_hits": [{"text": "MAIN_GATE", "confidence": 0.91, "bbox": [0, 0, 0.2, 0.1], "source": "hud"}],
            "detections": [
                {"track_id": "per-1", "label": "person", "confidence": 0.92, "bbox": [0.4, 0.3, 0.55, 0.8]}
            ],
            "spot_states": [
                {
                    "spot_id": "spot-gate",
                    "spot_name": "main_gate",
                    "status": "DWELLING",
                    "ssim_diff": 0.29,
                    "dwell_sec": 45,
                    "entry_count": 1,
                    "object_labels": ["person"],
                }
            ],
            "embedding": embedder.embed_frame(
                caption="Person loitering at main_gate after midnight",
                ocr_text="00:01:30 MAIN_GATE",
                spot_names=["main_gate"],
                object_labels=["person"],
            ),
        }
    )

    repo.save_event(
        {
            "session_id": session["id"],
            "video_id": video["id"],
            "frame_id": f1["id"],
            "frame_idx": 1,
            "sec": 1,
            "timestamp_iso": "2026-12-30T12:00:01",
            "spot_id": "spot-garage",
            "spot_name": "garage",
            "event_type": "ENTRY",
            "object_label": "truck",
            "severity": "INFO",
            "summary": "Blue Ford F150 entered garage",
        }
    )
    repo.save_event(
        {
            "session_id": session["id"],
            "video_id": video["id"],
            "frame_id": f2["id"],
            "frame_idx": 2,
            "sec": 2,
            "timestamp_iso": "2026-12-30T00:01:30",
            "spot_id": "spot-gate",
            "spot_name": "main_gate",
            "event_type": "DWELLING",
            "object_label": "person",
            "severity": "HIGH",
            "summary": "Person loitering at main_gate at 00:01:30 for 45s",
        }
    )
    rule = repo.create_rule(
        {
            "id": "rule-after-hours-loiter",
            "name": "After-hours loitering",
            "enabled": True,
            "severity": "HIGH",
            "object_classes": ["person"],
            "time_window_start": "22:00",
            "time_window_end": "05:00",
            "min_dwell_sec": 30,
        }
    )
    repo.save_alert(
        {
            "session_id": session["id"],
            "video_id": video["id"],
            "frame_id": f2["id"],
            "frame_idx": 2,
            "sec": 2,
            "rule_id": rule["id"],
            "rule_name": rule["name"],
            "severity": "HIGH",
            "status": "OPEN",
            "spot_id": "spot-gate",
            "spot_name": "main_gate",
            "title": "After-hours loitering at main_gate",
            "summary": "Person remained at main_gate for 45s at 00:01:30.",
            "recommended_action": "Dispatch security patrol to inspect main_gate.",
        }
    )

    return repo, session["id"], video["id"]


def _collect_stream(orchestrator: AgentOrchestrator, **kwargs) -> list[dict]:
    async def _run() -> list[dict]:
        out: list[dict] = []
        async for evt in orchestrator.stream_answer(**kwargs):
            out.append(evt)
        return out

    return asyncio.run(_run())


class TestAgentGrounding:
    def test_one_sentence_summary_is_concise_and_grounded(
        self,
        grounded_context: tuple[Repository, str, str],
    ) -> None:
        repo, session_id, video_id = grounded_context
        events = repo.query_events(session_id=session_id)
        alerts = repo.query_alerts(session_id=session_id)
        text = asyncio.run(
            generate_one_sentence_summary(
                video_title="Flagship 24h Security Patrol",
                monitoring_intent="Watch main gate and garage",
                frame_count=2,
                events=events,
                alerts=alerts,
                ocr_hit_count=2,
                vlm_saved_pct=40.0,
            )
        ).strip()
        assert text
        assert "\n" not in text
        sentence_breaks = re.findall(r"[.!?]+(?:\s+[A-Z])", text)
        assert len(sentence_breaks) == 0, f"Expected a single-sentence summary, got: {text!r}"

    def test_multi_turn_qa_emits_valid_citations(
        self,
        grounded_context: tuple[Repository, str, str],
    ) -> None:
        repo, session_id, video_id = grounded_context
        toolbox = AgentToolbox(repo=repo, embedder=embedder)
        orchestrator = AgentOrchestrator(toolbox=toolbox)

        events1 = _collect_stream(
            orchestrator,
            message="Did any truck enter the garage?",
            session_id=session_id,
            video_id=video_id,
            history=[],
        )
        types1 = {e["type"] for e in events1}
        assert "step" in types1
        assert "citation" in types1
        assert "token" in types1
        assert "done" in types1

        full_text1 = "".join(e.get("content", "") for e in events1 if e["type"] == "token")
        assert "truck" in full_text1.lower() or "f150" in full_text1.lower() or "garage" in full_text1.lower()

        # Verify cited frames actually exist in DB
        valid_frames = {f["frame_idx"] for f in repo.query_frames(session_id=session_id)}
        citations = [e for e in events1 if e["type"] == "citation"]
        assert len(citations) >= 1
        for c in citations:
            payload = c.get("citation") or c
            if payload.get("frame_idx") is not None:
                assert payload["frame_idx"] in valid_frames

        # Follow-up turn referencing previous context
        events2 = _collect_stream(
            orchestrator,
            message="What happened at the main gate after midnight?",
            session_id=session_id,
            video_id=video_id,
            history=[
                {"role": "user", "content": "Did any truck enter the garage?"},
                {"role": "assistant", "content": full_text1},
            ],
        )
        full_text2 = "".join(e.get("content", "") for e in events2 if e["type"] == "token")
        assert any(kw in full_text2.lower() for kw in ("person", "loiter", "main_gate", "main gate", "00:01"))

    def test_strict_anti_hallucination_refusal_for_red_helicopter(
        self,
        grounded_context: tuple[Repository, str, str],
    ) -> None:
        repo, session_id, video_id = grounded_context
        toolbox = AgentToolbox(repo=repo, embedder=embedder)
        orchestrator = AgentOrchestrator(toolbox=toolbox)

        events = _collect_stream(
            orchestrator,
            message="Was there a red helicopter?",
            session_id=session_id,
            video_id=video_id,
            history=[],
        )
        full_text = "".join(e.get("content", "") for e in events if e["type"] == "token").lower()
        refusal_markers = (
            "not observed",
            "not found",
            "no record",
            "no evidence",
            "no red helicopter",
            "was not",
            "were not",
            "did not detect",
            "no helicopter",
            "cannot confirm",
            "not present",
            "not appear",
            "zero",
        )
        assert any(m in full_text for m in refusal_markers), (
            f"Expected explicit anti-hallucination refusal for 'red helicopter', got: {full_text!r}"
        )
        citations = [e for e in events if e["type"] == "citation"]
        assert len(citations) == 0, "Should not emit fabricated citations for unobserved entity"
