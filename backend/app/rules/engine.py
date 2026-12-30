"""Deterministic, hot-reloadable security RuleEngine with midnight wrap-around support."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Optional

import yaml

from ..config import settings

_TIME_RE = re.compile(r"(\d{1,2}):(\d{2})(?::(\d{2}))?")


def load_rules_yaml(path: Optional[str | Path] = None) -> list[dict[str, Any]]:
    """Load rule definitions from YAML."""
    yaml_path = Path(path) if path else settings.resolved_rules_yaml_path
    if not yaml_path.is_file():
        return []
    raw = yaml.safe_load(yaml_path.read_text(encoding="utf-8")) or {}
    rules = raw.get("rules", raw) if isinstance(raw, dict) else raw
    if not isinstance(rules, list):
        return []
    normalized: list[dict[str, Any]] = []
    for item in rules:
        if isinstance(item, dict) and item.get("name"):
            normalized.append(dict(item))
    return normalized


def _parse_minutes(hhmm: Optional[str]) -> Optional[int]:
    if not hhmm:
        return None
    m = _TIME_RE.search(str(hhmm))
    if not m:
        return None
    hh = int(m.group(1))
    mm = int(m.group(2))
    if not (0 <= hh <= 23 and 0 <= mm <= 59):
        return None
    return hh * 60 + mm


def is_in_time_window(
    clock_time: Optional[str],
    start_hhmm: Optional[str],
    end_hhmm: Optional[str],
) -> bool:
    """Return True if `clock_time` falls within [start, end], supporting midnight wrap-around (e.g. 22:00-05:00)."""
    if not start_hhmm or not end_hhmm:
        return True
    cur = _parse_minutes(clock_time)
    if cur is None:
        return False
    start = _parse_minutes(start_hhmm)
    end = _parse_minutes(end_hhmm)
    if start is None or end is None:
        return True
    if start <= end:
        return start <= cur <= end
    # Wrap-around past midnight (e.g. 22:00 -> 05:00)
    return cur >= start or cur <= end


def _extract_clock_time(context: dict[str, Any]) -> Optional[str]:
    if context.get("clock_time"):
        return str(context["clock_time"])
    ts = context.get("timestamp_iso")
    if isinstance(ts, str):
        # Match HH:MM inside ISO timestamp or plain time
        m = re.search(r"T(\d{2}:\d{2})", ts)
        if m:
            return m.group(1)
        m2 = _TIME_RE.search(ts)
        if m2:
            return f"{int(m2.group(1)):02d}:{int(m2.group(2)):02d}"
    return None


def _class_matches(rule_classes: list[str], candidate_labels: list[str]) -> list[str]:
    if not rule_classes:
        return candidate_labels
    rc = [c.strip().lower() for c in rule_classes if c]
    matched: list[str] = []
    for lbl in candidate_labels:
        ll = lbl.strip().lower()
        for r in rc:
            if r == ll or r in ll or (r == "vehicle" and any(v in ll for v in ("car", "truck", "van", "pickup", "suv", "ford", "bus"))):
                matched.append(lbl)
                break
    return matched


def _build_notification_payload(
    rule: dict[str, Any],
    title: str,
    summary: str,
    recommended_action: str,
    context: dict[str, Any],
) -> dict[str, Any]:
    channels = rule.get("notification_channels") or ["email", "slack"]
    severity = (rule.get("severity") or "MEDIUM").upper()
    clock = _extract_clock_time(context) or f"t={context.get('sec', 0)}s"
    zone = context.get("zone_id") or context.get("spot_name") or "property"
    payload: dict[str, Any] = {"channels": channels, "simulated": True}
    if "email" in channels:
        payload["email"] = {
            "to": "security-admin@dronycheck.local",
            "subject": f"[{severity}] {title} — {zone} ({clock})",
            "body": f"{summary}\n\nRecommended Action: {recommended_action}",
        }
    if "slack" in channels:
        badge = {"CRITICAL": "🚨", "HIGH": "⚠️", "MEDIUM": "🟡", "LOW": "🔵"}.get(severity, "ℹ️")
        payload["slack"] = {
            "channel": "#soc-drone-alerts",
            "text": f"{badge} *[{severity}] {title}* | `{zone}` @ `{clock}`\n{summary}\n> Action: {recommended_action}",
        }
    return payload


class RuleEngine:
    """Evaluates security rules against per-frame/per-spot context with live reload."""

    def __init__(
        self,
        rules: Optional[list[dict[str, Any]]] = None,
        repo: Any = None,
        yaml_path: Optional[str | Path] = None,
    ) -> None:
        self._repo = repo
        self._yaml_path = Path(yaml_path) if yaml_path else settings.resolved_rules_yaml_path
        self._rules: list[dict[str, Any]] = []
        self._last_fired: dict[tuple[str, str], int] = {}

        if rules is not None:
            self._rules = [dict(r) for r in rules]
        else:
            self.reload()

    @property
    def rules(self) -> list[dict[str, Any]]:
        return list(self._rules)

    def reload(self, rules: Optional[list[dict[str, Any]]] = None) -> list[dict[str, Any]]:
        """Hot-reload rules from explicit list, DB repository, or YAML fallback."""
        if rules is not None:
            self._rules = [dict(r) for r in rules]
            return self.rules
        if self._repo is not None:
            db_rules = self._repo.list_rules(enabled_only=True)
            if db_rules:
                self._rules = db_rules
                return self.rules
        self._rules = load_rules_yaml(self._yaml_path)
        return self.rules

    def reset_cooldowns(self) -> None:
        """Clear cooldown state (e.g., when starting a new patrol session)."""
        self._last_fired.clear()

    def evaluate(self, context: dict[str, Any]) -> list[dict[str, Any]]:
        """Evaluate all enabled rules against a frame/event context dict.

        Expected optional keys in `context`:
            session_id, video_id, frame_id, frame_idx, sec, timestamp_iso, clock_time,
            zone_id, spot_id, spot_name, restricted, track_id,
            object_labels (or detections), dwell_sec, entry_count,
            extra_object (or spot_status == 'EXTRA_OBJECT'),
            ocr_text, ocr_hits, evidence_json
        """
        sec = int(context.get("sec") or 0)
        clock_time = _extract_clock_time(context)
        zone_id = str(context.get("zone_id") or "")
        spot_id = str(context.get("spot_id") or "")
        spot_name = str(context.get("spot_name") or "")
        restricted = bool(context.get("restricted", False))
        track_id = str(context.get("track_id") or "")
        dwell_sec = int(context.get("dwell_sec") or 0)
        entry_count = int(context.get("entry_count") or 0)
        spot_status = str(context.get("spot_status") or "").upper()
        extra_object = bool(context.get("extra_object", False) or spot_status == "EXTRA_OBJECT")

        # Gather candidate labels from explicit list + detections
        labels: list[str] = [str(l) for l in (context.get("object_labels") or []) if l]
        for det in context.get("detections") or []:
            if isinstance(det, dict):
                lbl = det.get("label")
                if lbl:
                    labels.append(str(lbl))
                attrs = det.get("attributes") or {}
                for k in ("vehicle_type", "model", "make", "color"):
                    if attrs.get(k):
                        labels.append(str(attrs[k]))

        ocr_blob = str(context.get("ocr_text") or "")
        if not ocr_blob and context.get("ocr_hits"):
            ocr_blob = " ".join(str(h.get("text") or "") for h in context["ocr_hits"] if isinstance(h, dict))
        ocr_upper = ocr_blob.upper()

        alerts: list[dict[str, Any]] = []
        for rule in self._rules:
            if not rule.get("enabled", True):
                continue

            # 1. Zone / watch-spot filter
            rule_zones = [str(z).lower() for z in (rule.get("zone_ids") or []) if z]
            if rule_zones:
                if zone_id.lower() not in rule_zones and spot_name.lower() not in rule_zones:
                    continue

            rule_spots = [str(sp).lower() for sp in (rule.get("spot_names") or []) if sp]
            if rule_spots:
                if spot_name.lower() not in rule_spots and spot_id.lower() not in rule_spots:
                    continue

            # 2. Restricted watch-spot check
            if rule.get("restricted_zone_only", False) and not restricted:
                continue

            # 3. Time-window check (midnight wrap-around aware)
            tw_start = rule.get("time_window_start")
            tw_end = rule.get("time_window_end")
            if tw_start and tw_end and not is_in_time_window(clock_time, tw_start, tw_end):
                continue

            # 4. Extra/unattended object check
            if rule.get("extra_object_flag", False) and not extra_object:
                continue

            # 5. Object class check
            rule_classes = list(rule.get("object_classes") or [])
            matched_labels: list[str] = []
            if rule_classes:
                matched_labels = _class_matches(rule_classes, labels)
                if not matched_labels:
                    continue
            else:
                matched_labels = list(dict.fromkeys(labels))

            # 6. Dwell threshold check
            min_dwell = rule.get("min_dwell_sec")
            if min_dwell is not None and dwell_sec < int(min_dwell):
                continue

            # 7. Repeat-entry threshold check
            min_repeats = rule.get("min_repeats")
            if min_repeats is not None and entry_count < int(min_repeats):
                continue

            # 8. OCR watchlist keyword check
            ocr_keywords = [str(k).strip() for k in (rule.get("ocr_keywords") or []) if str(k).strip()]
            matched_keywords: list[str] = []
            if ocr_keywords:
                for kw in ocr_keywords:
                    if kw.upper() in ocr_upper:
                        matched_keywords.append(kw)
                if not matched_keywords:
                    continue

            # 9. Cooldown deduplication per (rule, scope)
            rule_key = str(rule.get("id") or rule.get("name"))
            scope_key = spot_id or spot_name or zone_id or track_id or "global"
            cooldown = int(rule.get("cooldown_sec", 30))
            last_sec = self._last_fired.get((rule_key, scope_key))
            if last_sec is not None and (sec - last_sec) < cooldown:
                continue
            self._last_fired[(rule_key, scope_key)] = sec

            severity = str(rule.get("severity") or "MEDIUM").upper()
            title = str(rule.get("name") or "Security Alert")
            rec_action = str(
                rule.get("recommended_action")
                or "Review frame evidence and notify on-duty security staff."
            )

            parts: list[str] = []
            where = spot_name or zone_id or "monitored zone"
            if matched_labels:
                label_txt = ", ".join(dict.fromkeys(matched_labels[:2]))
                if entry_count > 1 and min_repeats:
                    parts.append(f"{label_txt.capitalize()} returned to {where}")
                elif dwell_sec > 0 and min_dwell:
                    parts.append(f"{label_txt.capitalize()} stayed at {where} for {dwell_sec}s")
                else:
                    parts.append(f"{label_txt.capitalize()} seen at {where}")
            elif extra_object:
                if dwell_sec > 0:
                    parts.append(f"Unexpected object left at {where} for {dwell_sec}s")
                else:
                    parts.append(f"Unexpected object left at {where}")
            else:
                parts.append(f"Alert triggered at {where}")
            if matched_keywords:
                parts.append(f"with text '{', '.join(matched_keywords[:2])}'")
            summary = " ".join(parts).strip() + "."

            evidence = dict(context.get("evidence_json") or {})
            evidence.update(
                {
                    "matched_labels": list(dict.fromkeys(matched_labels)),
                    "matched_ocr_keywords": matched_keywords,
                    "dwell_sec": dwell_sec,
                    "entry_count": entry_count,
                    "extra_object": extra_object,
                    "clock_time": clock_time,
                    "rule_window": f"{tw_start}-{tw_end}" if tw_start and tw_end else None,
                }
            )

            alerts.append(
                {
                    "session_id": context.get("session_id"),
                    "video_id": context.get("video_id"),
                    "rule_id": rule.get("id"),
                    "rule_name": rule.get("name"),
                    "frame_id": context.get("frame_id"),
                    "frame_idx": context.get("frame_idx"),
                    "sec": sec,
                    "timestamp_iso": context.get("timestamp_iso"),
                    "zone_id": zone_id or None,
                    "spot_id": spot_id or None,
                    "spot_name": spot_name or None,
                    "track_id": track_id or None,
                    "severity": severity,
                    "status": "OPEN",
                    "title": title,
                    "summary": summary,
                    "recommended_action": rec_action,
                    "evidence_json": evidence,
                    "notification_payload": _build_notification_payload(
                        rule, title, summary, rec_action, context
                    ),
                }
            )

        return alerts
