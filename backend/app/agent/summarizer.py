"""Generates a crisp one-sentence AI video summary tailored to monitoring purpose."""

from __future__ import annotations

from collections import Counter
from typing import Any

from app.perception.vlm_client import VlmClient


def _deterministic_summary(
    video_title: str,
    monitoring_intent: str,
    frame_count: int,
    events: list[dict[str, Any]],
    alerts: list[dict[str, Any]],
    ocr_hit_count: int,
    vlm_saved_pct: float = 0.0,
) -> str:
    label_counts: Counter[str] = Counter()
    spot_names: Counter[str] = Counter()
    for ev in events:
        lbl = str(ev.get("object_label") or "").strip().lower()
        if lbl and lbl not in {"none", "object"}:
            label_counts[lbl] += 1
        sp = str(ev.get("spot_name") or "").strip()
        if sp:
            spot_names[sp] += 1

    top_spot = spot_names.most_common(1)[0][0] if spot_names else "monitored zones"
    top_alert = alerts[0] if alerts else None

    if top_alert:
        alert_clause = (
            f"raising {len(alerts)} alert(s) led by a {top_alert.get('severity', 'HIGH')} "
            f"event ({top_alert.get('title', 'security event')})"
        )
    elif events:
        alert_clause = f"logging {len(events)} continuity event(s) with no triggered alerts"
    else:
        alert_clause = "observing baseline conditions with zero alerts"

    activity_clause = ""
    if label_counts:
        top_labels = ", ".join(f"{cnt}× {lbl}" for lbl, cnt in label_counts.most_common(2))
        activity_clause = f" ({top_labels} around {top_spot})"

    savings_clause = f", cutting VLM calls by {vlm_saved_pct:.0f}%" if vlm_saved_pct > 0 else ""
    ocr_clause = f" and {ocr_hit_count} OCR hit(s)" if ocr_hit_count > 0 else ""
    clean_title = (video_title or "this patrol clip").strip()
    del monitoring_intent

    return (
        f"Indexed {frame_count} 1-FPS frame(s) from {clean_title}{activity_clause}, "
        f"{alert_clause}{ocr_clause}{savings_clause}."
    )


async def generate_one_sentence_summary(
    *,
    video_title: str,
    monitoring_intent: str,
    frame_count: int,
    events: list[dict[str, Any]],
    alerts: list[dict[str, Any]],
    ocr_hit_count: int,
    vlm_saved_pct: float = 0.0,
    vlm_client: VlmClient | None = None,
) -> str:
    """Produce a grounded single-sentence summary using Groq LLM if configured, else deterministic template."""
    fallback = _deterministic_summary(
        video_title=video_title,
        monitoring_intent=monitoring_intent,
        frame_count=frame_count,
        events=events,
        alerts=alerts,
        ocr_hit_count=ocr_hit_count,
        vlm_saved_pct=vlm_saved_pct,
    )
    if vlm_client is None or not vlm_client.is_configured:
        return fallback

    alert_lines = [f"- [{a.get('severity')}] {a.get('title')} at {a.get('spot_name') or a.get('zone_id')}" for a in alerts[:5]]
    event_lines = [f"- t={e.get('sec', 0)}s {e.get('summary')}" for e in events[:6]]
    prompt = (
        f"Video: {video_title}\n"
        f"Monitoring purpose: {monitoring_intent}\n"
        f"Total 1-FPS frames: {frame_count} | OCR hits: {ocr_hit_count} | VLM calls saved: {vlm_saved_pct:.1f}%\n"
        f"Alerts ({len(alerts)}):\n" + ("\n".join(alert_lines) or "none") + "\n"
        f"Key events ({len(events)}):\n" + ("\n".join(event_lines) or "none") + "\n\n"
        "Write EXACTLY ONE crisp, factual sentence (max 35 words) summarizing this patrol video "
        "for a security operator. Do not invent facts."
    )
    reply = await vlm_client.complete_text(
        system_prompt="You are a concise drone security analyst. Output one single sentence only.",
        user_prompt=prompt,
        temperature=0.1,
        max_tokens=90,
    )
    if not reply:
        return fallback
    # Ensure strictly one sentence without markdown quotes
    cleaned = " ".join(reply.strip().strip('"').split())
    return cleaned if cleaned else fallback
