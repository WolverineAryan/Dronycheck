"""5 typed grounded tools querying the Dronycheck Repository."""

from __future__ import annotations

import logging
from typing import Any

from app.perception.embeddings import EmbeddingProvider, LocalHashEmbedder

logger = logging.getLogger(__name__)


def _to_dict(item: Any) -> dict[str, Any]:
    if isinstance(item, dict):
        return item
    if hasattr(item, "model_dump"):
        return item.model_dump()
    if hasattr(item, "__dict__"):
        return {k: v for k, v in vars(item).items() if not k.startswith("_")}
    return {"value": str(item)}


def format_mmss(sec: int | float | None) -> str:
    s = max(0, int(sec or 0))
    mm, ss = divmod(s, 60)
    return f"{mm:02d}:{ss:02d}"


def make_citation(
    sec: int | float,
    frame_idx: int | None = None,
    spot_name: str | None = None,
    *,
    session_id: str | None = None,
    video_id: str | None = None,
    frame_id: str | None = None,
    clock_time: str | None = None,
    excerpt: str = "",
) -> dict[str, Any]:
    time_str = clock_time or format_mmss(sec)
    parts = [f"t={time_str}"]
    if frame_idx is not None:
        parts.append(f"Frame #{frame_idx}")
    if spot_name:
        parts.append(str(spot_name))
    label = "[" + " · ".join(parts) + "]"
    return {
        "label": label,
        "session_id": session_id,
        "video_id": video_id,
        "frame_id": frame_id,
        "frame_idx": frame_idx,
        "sec": int(sec or 0),
        "clock_time": time_str,
        "spot_name": spot_name,
        "excerpt": excerpt[:220],
    }


class AgentToolbox:
    """Grounded read-only tools exposed to the Investigator Agent."""

    def __init__(self, repo: Any, embedder: EmbeddingProvider | None = None):
        self.repo = repo
        self.embedder = embedder or LocalHashEmbedder()

    def query_events_sql(
        self,
        session_id: str | None = None,
        video_id: str | None = None,
        spot_name: str | None = None,
        object_label: str | None = None,
        event_type: str | None = None,
        start_sec: int | None = None,
        end_sec: int | None = None,
        limit: int = 25,
    ) -> dict[str, Any]:
        """Structured event lookup by session, video, spot, object label, type, and time window."""
        rows = self.repo.query_events(
            session_id=session_id,
            video_id=video_id,
            event_type=event_type,
            start_sec=start_sec,
            end_sec=end_sec,
            limit=limit,
        )
        items = [_to_dict(r) for r in rows]
        if spot_name:
            needle = spot_name.lower()
            items = [
                e for e in items
                if needle in str(e.get("spot_name") or "").lower()
                or needle in str(e.get("zone_id") or "").lower()
            ]
        if object_label:
            needle = object_label.lower()
            items = [
                e for e in items
                if needle in str(e.get("object_label") or "").lower()
                or needle in str(e.get("summary") or "").lower()
            ]
        return {"tool": "query_events_sql", "count": len(items), "events": items[:limit]}

    def search_frames_hybrid(
        self,
        query: str,
        session_id: str | None = None,
        video_id: str | None = None,
        spot_id: str | None = None,
        object_class: str | None = None,
        ocr_q: str | None = None,
        start_sec: int | None = None,
        end_sec: int | None = None,
        limit: int = 12,
    ) -> dict[str, Any]:
        """Hybrid vector + keyword + metadata frame search over indexed 1-FPS frames."""
        query_emb = self.embedder.embed(query) if query else None
        rows = self.repo.query_frames(
            session_id=session_id,
            video_id=video_id,
            spot_id=spot_id,
            object_class=object_class,
            ocr_q=ocr_q,
            start_sec=start_sec,
            end_sec=end_sec,
            query_embedding=query_emb,
            text_q=query or None,
            limit=limit,
            offset=0,
        )
        items = [_to_dict(r) for r in rows]
        return {"tool": "search_frames_hybrid", "query": query, "count": len(items), "frames": items}

    def get_ocr_hits(
        self,
        ocr_q: str = "",
        session_id: str | None = None,
        video_id: str | None = None,
        limit: int = 20,
    ) -> dict[str, Any]:
        """Return frames containing OCR text / license plates / HUD timestamps matching ocr_q."""
        rows = self.repo.query_frames(
            session_id=session_id,
            video_id=video_id,
            ocr_q=ocr_q or None,
            limit=max(limit * 2, 40),
            offset=0,
        )
        hits: list[dict[str, Any]] = []
        needle = (ocr_q or "").strip().lower()
        for row in rows:
            f = _to_dict(row)
            ocr_text = str(f.get("ocr_text") or "").strip()
            ocr_items = f.get("ocr_hits") or []
            if not ocr_text and not ocr_items:
                continue
            if needle and needle not in ocr_text.lower() and not any(
                needle in str(h.get("text", "")).lower() for h in ocr_items
            ):
                continue
            hits.append(
                {
                    "frame_id": f.get("id"),
                    "frame_idx": f.get("frame_idx"),
                    "sec": f.get("sec", 0),
                    "clock_time": f.get("clock_time"),
                    "zone_id": f.get("zone_id"),
                    "ocr_text": ocr_text,
                    "ocr_hits": ocr_items,
                    "caption": f.get("caption", ""),
                }
            )
            if len(hits) >= limit:
                break
        return {"tool": "get_ocr_hits", "query": ocr_q, "count": len(hits), "hits": hits}

    def get_spot_history(
        self,
        spot_name: str = "",
        session_id: str | None = None,
        video_id: str | None = None,
        limit: int = 40,
    ) -> dict[str, Any]:
        """Reconstruct state transitions, dwell times, and entry counts for a watch spot."""
        rows = self.repo.query_frames(
            session_id=session_id,
            video_id=video_id,
            limit=max(limit, 80),
            offset=0,
        )
        needle = (spot_name or "").strip().lower().replace(" ", "_")
        needle_raw = (spot_name or "").strip().lower()
        timeline: list[dict[str, Any]] = []
        max_entries = 0
        max_dwell = 0

        for row in rows:
            f = _to_dict(row)
            for st in f.get("spot_states") or []:
                sname = str(st.get("spot_name") or "").lower()
                if needle and needle not in sname and needle_raw not in sname.replace("_", " "):
                    continue
                dwell = int(st.get("dwell_sec") or 0)
                entries = int(st.get("entry_count") or 0)
                max_dwell = max(max_dwell, dwell)
                max_entries = max(max_entries, entries)
                timeline.append(
                    {
                        "frame_id": f.get("id"),
                        "frame_idx": f.get("frame_idx"),
                        "sec": f.get("sec", 0),
                        "clock_time": f.get("clock_time"),
                        "spot_name": st.get("spot_name"),
                        "status": st.get("status"),
                        "dwell_sec": dwell,
                        "entry_count": entries,
                        "ssim_diff": st.get("ssim_diff", 0.0),
                        "object_labels": st.get("object_labels", []),
                        "note": st.get("note", ""),
                    }
                )
                if len(timeline) >= limit:
                    break
        return {
            "tool": "get_spot_history",
            "spot_name": spot_name or "all",
            "count": len(timeline),
            "max_entry_count": max_entries,
            "max_dwell_sec": max_dwell,
            "timeline": timeline,
        }

    def get_alerts(
        self,
        session_id: str | None = None,
        video_id: str | None = None,
        severity: str | None = None,
        status: str | None = None,
        limit: int = 25,
    ) -> dict[str, Any]:
        """Retrieve deterministic security alerts raised by the RuleEngine."""
        rows = self.repo.query_alerts(
            session_id=session_id,
            video_id=video_id,
            severity=severity,
            status=status,
            limit=limit,
        )
        items = [_to_dict(r) for r in rows]
        return {"tool": "get_alerts", "count": len(items), "alerts": items}
