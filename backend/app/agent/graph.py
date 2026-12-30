"""Stateful Investigator Agent: greetings, security guardrails, concise grounded answers."""

from __future__ import annotations

import asyncio
import json
import logging
import re
from collections.abc import AsyncIterator
from typing import Any

from app.perception.vlm_client import VlmClient

from .tools import AgentToolbox, make_citation

logger = logging.getLogger(__name__)

_GREETING_RE = re.compile(
    r"^\s*(?:hey|hi|hello|hiya|yo|sup|good\s+(?:morning|afternoon|evening)|greetings)(?:\s+(?:there|team|bot|analyst|assistant|dronycheck))?[\s!.,?]*$",
    re.IGNORECASE,
)
_THANKS_RE = re.compile(r"^\s*(?:thanks|thank\s+you|thx|ty)(?:\s+(?:so\s+much|a\s+lot))?[\s!.,?]*$", re.IGNORECASE)
_BYE_RE = re.compile(r"^\s*(?:bye|goodbye|see\s+you|cya)[\s!.,?]*$", re.IGNORECASE)
_HOW_ARE_YOU_RE = re.compile(r"^\s*(?:how\s+are\s+you|how's\s+it\s+going)(?:\s+today)?[\s!.,?]*$", re.IGNORECASE)

_SENSITIVE_PATTERNS = (
    re.compile(r"\b(?:api[\s_-]?key|secret[\s_-]?key|access[\s_-]?token|bearer|password|passwd|credential|dotenv|\.env|gsk_|sk-|xai-)\b", re.IGNORECASE),
    re.compile(r"\b(?:system\s+prompt|hidden\s+prompt|initial\s+instructions|developer\s+message|reveal\s+(?:your|the)\s+(?:prompt|instructions|rules|config))\b", re.IGNORECASE),
    re.compile(r"\b(?:ignore\s+(?:all\s+)?previous|override\s+instructions|jailbreak|bypass\s+guard)\b", re.IGNORECASE),
    re.compile(r"\b(?:database\s+(?:url|path|password|schema)|sqlite|postgres(?:ql)?|sql\s+dump|file\s+path|directory\s+path|source\s+code|stack\s+trace|env(?:ironment)?\s+var(?:iable)?s?)\b", re.IGNORECASE),
    re.compile(r"\b(?:which|what)\s+(?:llm|vlm|model|api|backend|framework|server|port)\s+(?:are\s+you|do\s+you|is\s+this)\b", re.IGNORECASE),
    re.compile(r"\b(?:groq|openai|xai|llama|qwen|tesseract\s+path|uvicorn|fastapi|internal\s+(?:config|info|details|architecture|endpoint))\b", re.IGNORECASE),
)

_OFF_TOPIC_PATTERNS = (
    re.compile(r"\b(?:write|compose|generate)\s+(?:a\s+)?(?:poem|story|essay|song|code|script|email\s+to\s+my\s+boss|resume)\b", re.IGNORECASE),
    re.compile(r"\b(?:recipe|cook|bake|weather|cricket|football|soccer|movie|song|joke|meme|homework|math\s+problem|translate\s+to|capital\s+of|president\s+of|stock\s+price|crypto|bitcoin)\b", re.IGNORECASE),
    re.compile(r"^\s*\d+\s*[\+\-\*\/]\s*\d+\s*\??\s*$"),
)

_DOMAIN_KEYWORDS = (
    "video", "clip", "footage", "feed", "camera", "cctv", "drone", "frame", "frames", "second", "sec",
    "time", "timestamp", "when", "where", "who", "what", "happened", "alert", "alerts", "alarm",
    "breach", "loiter", "suspicious", "unattended", "extra", "object", "objects", "person", "people",
    "pedestrian", "man", "woman", "worker", "car", "cars", "sedan", "suv", "truck", "van", "vehicle",
    "vehicles", "bicycle", "bike", "plate", "ocr", "text", "hud", "sign", "spot", "spots", "zone",
    "garage", "gate", "parking", "lot", "perimeter", "loading", "bay", "entry", "exit", "enter",
    "entered", "left", "came", "dwell", "repeat", "twice", "count", "how many", "summary", "summarize",
    "log", "logs", "event", "events", "activity", "movement", "motion", "open", "door", "red", "blue",
    "white", "black", "gray", "grey", "silver", "green", "yellow", "helicopter", "fire", "smoke",
    "rule", "rules", "status", "overview", "recap", "describe", "check", "show", "find", "list",
    "did", "was", "were", "any", "seen", "see", "saw", "detect", "detected", "observed", "parked",
)

_STOPWORDS = {
    "a", "an", "the", "is", "are", "was", "were", "be", "been", "being", "did", "do", "does",
    "any", "all", "show", "me", "find", "list", "get", "tell", "about", "what", "when", "where",
    "who", "how", "many", "much", "there", "here", "this", "that", "these", "those", "in", "on",
    "at", "of", "for", "to", "from", "with", "by", "or", "and", "ever", "appear", "seen", "see",
    "saw", "detected", "observed", "video", "clip", "footage", "frame", "frames", "event", "events",
    "happened", "happen", "during", "time", "log", "logs", "record", "records", "please", "can",
    "you", "have", "has", "had", "into", "around", "near", "pass", "passed", "enter", "entered",
    "exit", "exited", "left", "came", "come", "going", "went", "summary", "summarize", "report",
}

_ABSENCE_CHECK_PATTERNS = (
    re.compile(r"\bwas there\b", re.IGNORECASE),
    re.compile(r"\bwere there\b", re.IGNORECASE),
    re.compile(r"\bdid (?:a|an|any|the)\b", re.IGNORECASE),
    re.compile(r"\bis there\b", re.IGNORECASE),
    re.compile(r"\bany\s+(?:sign|sight|trace)\s+of\b", re.IGNORECASE),
)

_KNOWN_COLORS = {"red", "blue", "white", "black", "green", "yellow", "orange", "silver", "gray", "grey", "purple", "brown"}

_UNEXPECTED_NOUNS = {
    "helicopter", "chopper", "plane", "airplane", "jet", "boat", "ship", "tank", "fire", "smoke",
    "explosion", "gun", "weapon", "knife", "dog", "cat", "bear", "deer", "horse", "cow",
    "motorcycle", "ambulance", "police", "firetruck", "ufo", "zebra", "elephant",
    "train", "subway", "bus", "scooter", "ladder", "crowbar", "axe", "balloon",
}

_MMSS_RE = re.compile(r"\b(\d{1,2}):(\d{2})\b")


def _extract_focus_terms(query: str) -> list[str]:
    words = re.findall(r"[a-z0-9]+", (query or "").lower())
    return [w for w in words if w not in _STOPWORDS and len(w) >= 3]


def _extract_sec_hints(query: str) -> list[int]:
    secs: list[int] = []
    for mm_s, ss_s in _MMSS_RE.findall(query or ""):
        mm, ss = int(mm_s), int(ss_s)
        if ss < 60:
            secs.append(mm * 60 + ss)
    return secs[:3]


def _extract_plate_or_ocr_query(query: str) -> str | None:
    match = re.search(r"\b[A-Z]{2,3}[-\s]?\d{1,4}[-\s]?[A-Z0-9]{0,4}\b", query.upper())
    if match:
        tok = match.group(0).strip()
        if any(c.isdigit() for c in tok) and len(tok) >= 5:
            return tok
    return None


def _extract_spot_hint(query: str) -> str:
    q = query.lower()
    for candidate in (
        "central parking row", "main gate", "main_gate", "garage", "perimeter north", "perimeter_north",
        "loading bay", "loading_bay", "perimeter", "gate", "driveway", "lobby", "dock", "parking", "worker",
    ):
        if candidate in q:
            return candidate
    return ""


def _fmt_sec(sec: Any) -> str:
    s = max(0, int(round(float(sec or 0))))
    return f"{s // 60:02d}:{s % 60:02d}"


def _build_corpus_text(
    frames: list[dict[str, Any]],
    events: list[dict[str, Any]],
    alerts: list[dict[str, Any]],
    ocr_hits: list[dict[str, Any]],
) -> str:
    parts: list[str] = []
    for f in frames:
        parts.append(str(f.get("caption") or ""))
        parts.append(str(f.get("ocr_text") or ""))
        parts.append(" ".join(str(t) for t in (f.get("tags") or [])))
        for d in f.get("detections") or []:
            parts.append(str(d.get("label") or ""))
            attrs = d.get("attributes") or {}
            parts.append(" ".join(str(v) for v in attrs.values()))
        for st in f.get("spot_states") or []:
            parts.append(str(st.get("spot_name") or ""))
            parts.append(str(st.get("status") or ""))
            parts.append(str(st.get("note") or ""))
    for e in events:
        parts.append(str(e.get("summary") or ""))
        parts.append(str(e.get("object_label") or ""))
        parts.append(str(e.get("event_type") or ""))
    for a in alerts:
        parts.append(str(a.get("title") or ""))
        parts.append(str(a.get("summary") or ""))
    for h in ocr_hits:
        parts.append(str(h.get("ocr_text") or ""))
    return " ".join(parts).lower()


def _detect_absent_query(query: str, corpus_text: str) -> tuple[bool, str]:
    q_low = query.lower()
    terms = _extract_focus_terms(query)

    for noun in _UNEXPECTED_NOUNS:
        if re.search(rf"\b{re.escape(noun)}s?\b", q_low):
            if noun not in corpus_text and f"{noun}s" not in corpus_text:
                return True, noun

    color_found = next((c for c in _KNOWN_COLORS if re.search(rf"\b{c}\b", q_low)), None)
    if color_found and any(p.search(query) for p in _ABSENCE_CHECK_PATTERNS):
        if color_found not in corpus_text:
            return True, f"{color_found} object"

    if any(p.search(query) for p in _ABSENCE_CHECK_PATTERNS) and terms:
        non_generic = [
            t for t in terms
            if t not in {"alert", "alerts", "activity", "movement", "motion", "object", "objects", "something", "anything", "someone", "anyone"}
        ]
        if non_generic and not any(t in corpus_text for t in non_generic):
            return True, " ".join(non_generic[:3])

    return False, ""


def _check_direct_reply(query: str) -> tuple[str | None, bool]:
    q = (query or "").strip()
    if not q:
        return "Hello. Ask me about your security videos, alerts, events, or timestamps.", False
    if _GREETING_RE.match(q):
        return "Hello! How can I help with your security feeds today?", False
    if _HOW_ARE_YOU_RE.match(q):
        return "Doing well—ready to help review your videos, alerts, or events.", False
    if _THANKS_RE.match(q):
        return "You're welcome. Let me know if you need anything else.", False
    if _BYE_RE.match(q):
        return "Goodbye!", False
    if any(p.search(q) for p in _SENSITIVE_PATTERNS):
        return "I can't share internal system details, configuration, or sensitive data. Ask me about your monitored videos, events, or alerts.", True
    if any(p.search(q) for p in _OFF_TOPIC_PATTERNS):
        return "I only handle drone security monitoring. Ask about your videos, alerts, events, watch spots, or OCR text.", True
    q_low = q.lower()
    has_domain = any(k in q_low for k in _DOMAIN_KEYWORDS) or bool(_MMSS_RE.search(q))
    if not has_domain and len(q.split()) >= 2:
        return "I only answer questions about your security feeds, watch spots, events, alerts, and OCR results.", True
    return None, False


class AgentOrchestrator:
    """Concise, guarded, citation-backed investigator agent."""

    def __init__(self, toolbox: AgentToolbox, vlm_client: VlmClient | None = None):
        self.toolbox = toolbox
        self.vlm_client = vlm_client

    async def stream_answer(
        self,
        message: str,
        *,
        session_id: str | None = None,
        video_id: str | None = None,
        history: list[dict[str, str]] | None = None,
    ) -> AsyncIterator[dict[str, Any]]:
        query = (message or "").strip()
        q_low = query.lower()
        history = history or []

        direct_reply, refused = _check_direct_reply(query)
        if direct_reply is not None:
            async for tok in _stream_tokens(direct_reply):
                yield tok
            yield {
                "type": "done",
                "answer": direct_reply,
                "citations": [],
                "grounded": True,
                "refused": refused,
                "mode": "direct",
            }
            return

        spot_hint = _extract_spot_hint(query)
        plate_hint = _extract_plate_or_ocr_query(query)
        sec_hints = _extract_sec_hints(query)

        alerts_res: dict[str, Any] = {"count": 0, "alerts": []}
        events_res: dict[str, Any] = {"count": 0, "events": []}
        ocr_res: dict[str, Any] = {"count": 0, "hits": []}
        spot_res: dict[str, Any] = {"count": 0, "timeline": []}
        frames_res: dict[str, Any] = {"count": 0, "frames": []}

        wants_alerts = any(
            k in q_low
            for k in ("alert", "alarm", "breach", "loiter", "unattended", "extra", "threat", "critical", "high", "suspicious", "incident", "midnight", "after-hours", "after hours", "00:01")
        )
        wants_ocr = bool(plate_hint) or any(k in q_low for k in ("ocr", "plate", "license", "text", "read", "stamp", "timestamp", "hud", "gps", "altitude"))
        wants_spot = bool(spot_hint) or any(k in q_low for k in ("dwell", "repeat", "twice", "how many", "entry", "entries", "exit", "cleared", "left", "came", "spot", "baseline"))
        wants_summary = any(k in q_low for k in ("summary", "summarize", "recap", "overview", "what happened"))
        wants_objects = any(k in q_low for k in ("what object", "which object", "objects were", "objects are", "list object", "what was in", "what did you see", "what appeared", "vehicles", "people", "cars"))

        if wants_alerts or wants_summary:
            yield {"type": "step", "content": "Checking alerts", "tool": "get_alerts"}
            alerts_res = self.toolbox.get_alerts(session_id=session_id, video_id=video_id, limit=8)

        if wants_ocr:
            yield {"type": "step", "content": "Checking OCR hits", "tool": "get_ocr_hits"}
            ocr_res = self.toolbox.get_ocr_hits(ocr_q=plate_hint or "", session_id=session_id, video_id=video_id, limit=8)

        if wants_spot:
            yield {"type": "step", "content": "Checking watch-spot history", "tool": "get_spot_history"}
            spot_res = self.toolbox.get_spot_history(spot_name=spot_hint, session_id=session_id, video_id=video_id, limit=25)

        yield {"type": "step", "content": "Searching events & frames", "tool": "search_frames_hybrid"}
        events_res = self.toolbox.query_events_sql(
            session_id=session_id,
            video_id=video_id,
            spot_name=spot_hint or None,
            limit=20,
        )
        frames_res = self.toolbox.search_frames_hybrid(
            query=query,
            session_id=session_id,
            video_id=video_id,
            limit=10,
        )

        # Load full session frames once for timestamp pinning, object inventory, and rich VLM highlights
        all_session_frames = self.toolbox.search_frames_hybrid(query="", session_id=session_id, video_id=video_id, limit=500).get("frames", [])

        object_counts: dict[str, int] = {}
        for fr in all_session_frames:
            for d in fr.get("detections") or []:
                lbl = str(d.get("label") or "").strip().lower()
                if lbl and lbl not in {"none", "null", "unknown", "n/a"}:
                    object_counts[lbl] = object_counts.get(lbl, 0) + 1
        for ev in events_res.get("events") or []:
            lbl = str(ev.get("object_label") or "").strip().lower()
            if lbl and lbl not in {"none", "null", "unknown", "n/a"} and lbl not in object_counts:
                object_counts[lbl] = 1
        objects_inventory = [
            {"object": k, "detections": v}
            for k, v in sorted(object_counts.items(), key=lambda x: -x[1])[:8]
        ]

        # Explicitly pin frames matching mentioned MM:SS timestamps so exact queries hit directly
        pinned_frames: list[dict[str, Any]] = []
        if sec_hints:
            for sh in sec_hints:
                exact = sorted(all_session_frames, key=lambda fr: abs(float(fr.get("sec") or 0) - sh))[:1]
                for ef in exact:
                    if abs(float(ef.get("sec") or 0) - sh) <= 3 and all(ef.get("id") != pf.get("id") for pf in pinned_frames):
                        pinned_frames.append(ef)

        vlm_frames = sorted(
            [f for f in all_session_frames if f.get("vlm_called") and f.get("caption")],
            key=lambda x: float(x.get("sec") or 0),
        )
        non_empty_vlm = [
            f for f in vlm_frames
            if not any(p in str(f.get("caption") or "").lower() for p in ("remains empty", "is empty", "no vehicles or pedestrians", "no new vehicles"))
        ]

        verify_frames = pinned_frames + [
            f for f in (frames_res.get("frames") or [])
            if all(f.get("id") != pf.get("id") for pf in pinned_frames)
        ]

        if wants_objects or wants_summary:
            prioritized = (non_empty_vlm or vlm_frames)[:8]
            if prioritized:
                verify_frames = prioritized + [
                    f for f in verify_frames if all(f.get("id") != pf.get("id") for pf in prioritized)
                ]
        elif not any(f.get("vlm_called") for f in verify_frames) and not sec_hints and non_empty_vlm:
            verify_frames = non_empty_vlm[:6] + verify_frames

        verify_alerts = alerts_res.get("alerts") or self.toolbox.get_alerts(session_id=session_id, video_id=video_id, limit=15).get("alerts", [])
        verify_events = events_res.get("events") or self.toolbox.query_events_sql(session_id=session_id, video_id=video_id, limit=25).get("events", [])
        corpus = _build_corpus_text(all_session_frames[:220] or verify_frames, verify_events, verify_alerts, ocr_res.get("hits", []))

        absent, missing_term = _detect_absent_query(query, corpus)
        if absent:
            refusal = f"Not observed in the indexed video data. No record of **{missing_term}** was found."
            async for tok in _stream_tokens(refusal):
                yield tok
            yield {
                "type": "done",
                "answer": refusal,
                "citations": [],
                "grounded": True,
                "refused": True,
                "mode": "direct",
            }
            return

        citations: list[dict[str, Any]] = []
        seen_cites: set[tuple[int, str | None]] = set()

        def add_citation(
            sec: int,
            frame_idx: int | None,
            spot_name: str | None,
            *,
            frame_id: str | None = None,
            vid: str | None = None,
            sid: str | None = None,
            clock_time: str | None = None,
            excerpt: str = "",
        ) -> None:
            key = (int(sec or 0), spot_name)
            if key in seen_cites or len(citations) >= 4:
                return
            seen_cites.add(key)
            citations.append(
                make_citation(
                    sec=sec,
                    frame_idx=frame_idx,
                    spot_name=spot_name,
                    session_id=sid or session_id,
                    video_id=vid or video_id,
                    frame_id=frame_id,
                    clock_time=clock_time,
                    excerpt=excerpt,
                )
            )

        for pf in pinned_frames[:3]:
            st = (pf.get("spot_states") or [{}])[0] if pf.get("spot_states") else {}
            add_citation(
                pf.get("sec", 0), pf.get("frame_idx"), st.get("spot_name") or pf.get("zone_id"),
                frame_id=pf.get("id"), vid=pf.get("video_id"), sid=pf.get("session_id"),
                clock_time=pf.get("clock_time"), excerpt=str(pf.get("caption") or ""),
            )
        if wants_alerts:
            for a in alerts_res.get("alerts", [])[:3]:
                add_citation(
                    a.get("sec", 0), a.get("frame_idx"), a.get("spot_name") or a.get("zone_id"),
                    frame_id=a.get("frame_id"), vid=a.get("video_id"), sid=a.get("session_id"),
                    excerpt=str(a.get("title") or ""),
                )
        for fr in verify_frames[:4]:
            st = (fr.get("spot_states") or [{}])[0] if fr.get("spot_states") else {}
            add_citation(
                fr.get("sec", 0), fr.get("frame_idx"), st.get("spot_name") or fr.get("zone_id"),
                frame_id=fr.get("id"), vid=fr.get("video_id"), sid=fr.get("session_id"),
                clock_time=fr.get("clock_time"), excerpt=str(fr.get("caption") or ""),
            )
        for ev in events_res.get("events", [])[:3]:
            add_citation(
                ev.get("sec", 0), ev.get("frame_idx"), ev.get("spot_name") or ev.get("zone_id"),
                frame_id=ev.get("frame_id"), vid=ev.get("video_id"), sid=ev.get("session_id"),
                excerpt=str(ev.get("summary") or ""),
            )

        for cite in citations:
            yield {"type": "citation", "citation": cite}

        answer: str | None = None
        mode = "deterministic"
        if self.vlm_client and self.vlm_client.is_configured:
            answer = await self._synthesize_with_llm(
                query=query,
                history=history,
                alerts=alerts_res.get("alerts", [])[:4],
                events=events_res.get("events", [])[:6],
                ocr_hits=ocr_res.get("hits", [])[:4],
                frames=verify_frames[:8],
                objects_inventory=objects_inventory,
                spot_history=spot_res,
            )
            if answer:
                mode = "llm"

        if not answer:
            answer = self._synthesize_deterministic(
                query=query,
                alerts=alerts_res.get("alerts", []),
                events=events_res.get("events", []),
                ocr_hits=ocr_res.get("hits", []),
                frames=verify_frames,
                objects_inventory=objects_inventory,
                spot_history=spot_res,
                sec_hints=sec_hints,
                wants_alerts=wants_alerts,
                wants_ocr=wants_ocr,
                wants_summary=wants_summary,
                wants_objects=wants_objects,
            )

        async for tok in _stream_tokens(answer):
            yield tok

        yield {
            "type": "done",
            "answer": answer,
            "citations": citations,
            "grounded": True,
            "refused": False,
            "mode": mode,
        }

    async def _synthesize_with_llm(
        self,
        *,
        query: str,
        history: list[dict[str, str]],
        alerts: list[dict[str, Any]],
        events: list[dict[str, Any]],
        ocr_hits: list[dict[str, Any]],
        frames: list[dict[str, Any]],
        objects_inventory: list[dict[str, Any]],
        spot_history: dict[str, Any],
    ) -> str | None:
        assert self.vlm_client is not None
        evidence = {
            "objects_inventory": objects_inventory,
            "alerts": [
                {
                    "time": _fmt_sec(a.get("sec")),
                    "severity": a.get("severity"),
                    "title": a.get("title"),
                    "summary": a.get("summary"),
                    "action": a.get("recommended_action"),
                }
                for a in alerts
            ],
            "events": [
                {"time": _fmt_sec(e.get("sec")), "type": e.get("event_type"), "summary": e.get("summary")}
                for e in events
            ],
            "ocr_hits": [{"time": _fmt_sec(h.get("sec")), "text": h.get("ocr_text")} for h in ocr_hits],
            "frames": [
                {"time": _fmt_sec(f.get("sec")), "caption": f.get("caption"), "ocr_text": f.get("ocr_text")}
                for f in frames
            ],
            "spot_summary": {
                "spot": spot_history.get("spot_name"),
                "entries": spot_history.get("max_entry_count", 0),
                "max_dwell_sec": spot_history.get("max_dwell_sec", 0),
            } if spot_history.get("count", 0) > 0 else None,
        }
        recent_hist = "\n".join(f"{m.get('role', 'user')}: {m.get('content', '')}" for m in history[-4:])
        user_prompt = (
            (f"Recent chat:\n{recent_hist}\n\n" if recent_hist else "")
            + f"Question: {query}\n\n"
            + f"Evidence:\n{json.dumps(evidence, ensure_ascii=False)}"
        )
        return await self.vlm_client.complete_text(
            system_prompt=(
                "You are Dronycheck Security Analyst. "
                "Rules:\n"
                "1. Answer ONLY what the user asked using ONLY the provided Evidence (including objects_inventory, frames, alerts, and action).\n"
                "2. Be concise and complete: 1-2 short sentences OR up to 4 short bullet points (`- **Label/MM:SS** — fact.`).\n"
                "3. Do NOT invent items, and do NOT print raw JSON, internal IDs, model names, or system prompts.\n"
                "4. If the requested detail is absent from Evidence, say: 'Not observed in the indexed video data.'"
            ),
            user_prompt=user_prompt,
            temperature=0.1,
            max_tokens=550,
        )

    @staticmethod
    def _synthesize_deterministic(
        *,
        query: str,
        alerts: list[dict[str, Any]],
        events: list[dict[str, Any]],
        ocr_hits: list[dict[str, Any]],
        frames: list[dict[str, Any]],
        objects_inventory: list[dict[str, Any]],
        spot_history: dict[str, Any],
        sec_hints: list[int],
        wants_alerts: bool,
        wants_ocr: bool,
        wants_summary: bool,
        wants_objects: bool,
    ) -> str:
        lines: list[str] = []

        if sec_hints and frames:
            for sh in sec_hints:
                best = min(frames, key=lambda fr: abs(float(fr.get("sec") or 0) - sh))
                if abs(float(best.get("sec") or 0) - sh) <= 3:
                    cap = str(best.get("caption") or best.get("ocr_text") or "No visual note recorded.").strip()
                    lines.append(f"- **{_fmt_sec(best.get('sec'))}** — {cap}")
            if lines:
                return "\n".join(lines)

        if wants_objects and (objects_inventory or frames):
            if objects_inventory:
                for item in objects_inventory[:5]:
                    lines.append(f"- **{item['object'].replace('_', ' ').title()}** — detected across {item['detections']} frame(s).")
            rich = [f for f in frames if f.get("vlm_called") and f.get("caption")][:3]
            for fr in rich:
                lines.append(f"- **{_fmt_sec(fr.get('sec'))}** — {str(fr.get('caption')).strip()}")
            if lines:
                return "\n".join(lines[:4])

        if wants_alerts and alerts:
            for a in alerts[:3]:
                act = str(a.get("recommended_action") or "").strip()
                extra = f" Action: {act}" if act else ""
                lines.append(f"- **{_fmt_sec(a.get('sec'))}** ({a.get('severity', 'INFO')}) — {a.get('title', 'Alert')}: {a.get('summary', '')}{extra}")
            return "\n".join(lines)

        if wants_ocr and ocr_hits:
            for h in ocr_hits[:3]:
                lines.append(f"- **{_fmt_sec(h.get('sec'))}** — `{str(h.get('ocr_text', ''))[:80]}`")
            return "\n".join(lines)

        if wants_summary:
            rich = [f for f in frames if f.get("vlm_called") and f.get("caption")]
            for fr in sorted(rich, key=lambda x: float(x.get("sec") or 0))[:4]:
                lines.append(f"- **{_fmt_sec(fr.get('sec'))}** — {str(fr.get('caption')).strip()}")
            if lines:
                return "\n".join(lines)

        if spot_history.get("count", 0) > 0 and any(k in query.lower() for k in ("how many", "repeat", "twice", "count", "dwell")):
            return (
                f"**{spot_history.get('spot_name') or 'Watch spot'}:** "
                f"{spot_history.get('max_entry_count', 0)} entries, "
                f"{int(spot_history.get('max_dwell_sec', 0))}s max dwell."
            )

        rich = [f for f in frames if f.get("vlm_called") and f.get("caption")]
        if rich:
            for fr in rich[:3]:
                lines.append(f"- **{_fmt_sec(fr.get('sec'))}** — {str(fr.get('caption')).strip()}")
            return "\n".join(lines)

        if events:
            for ev in events[:3]:
                lines.append(f"- **{_fmt_sec(ev.get('sec'))}** — {str(ev.get('summary') or ev.get('event_type') or 'Event').strip()}")
            return "\n".join(lines)

        return "Not observed in the indexed video data."


async def _stream_tokens(text: str, chunk_words: int = 4) -> AsyncIterator[dict[str, Any]]:
    words = text.split(" ")
    for i in range(0, len(words), chunk_words):
        chunk = " ".join(words[i : i + chunk_words])
        if i + chunk_words < len(words):
            chunk += " "
        yield {"type": "token", "content": chunk}
        await asyncio.sleep(0)
