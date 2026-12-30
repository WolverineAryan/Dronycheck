"""Per-watch-spot continuity state machine tracking arrivals, departures, dwell times, repeats, and extra objects."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .detector import DetectionItem

# Valid spot statuses matching schemas/frame.py SpotState
STATUS_EMPTY = "EMPTY"
STATUS_OCCUPIED = "OCCUPIED"
STATUS_DWELLING = "DWELLING"
STATUS_EXTRA_OBJECT = "EXTRA_OBJECT"
STATUS_CLEARED = "CLEARED"

_OBJECT_LIKE_LABELS = {"object", "bag", "package", "box", "backpack", "suitcase", "luggage", "item"}
_VEHICLE_LABELS = {"vehicle", "car", "truck", "van", "suv", "pickup"}


def _point_in_polygon(px: float, py: float, polygon: list[list[float]]) -> bool:
    if not polygon or len(polygon) < 3:
        return True
    inside = False
    n = len(polygon)
    j = n - 1
    for i in range(n):
        xi, yi = float(polygon[i][0]), float(polygon[i][1])
        xj, yj = float(polygon[j][0]), float(polygon[j][1])
        intersects = ((yi > py) != (yj > py)) and (
            px < (xj - xi) * (py - yi) / ((yj - yi) + 1e-12) + xi
        )
        if intersects:
            inside = not inside
        j = i
    return inside


def _detection_signature(det: DetectionItem) -> str:
    """Build a repeat-entry matching signature from label + color/make/model/plate attributes."""
    attrs = det.attributes or {}
    color = str(attrs.get("color", "")).strip().lower()
    make_model = str(attrs.get("make_model") or attrs.get("vehicle_model") or attrs.get("description") or "").strip().lower()
    plate = str(attrs.get("plate") or attrs.get("license_plate") or "").strip().upper()
    if plate:
        return f"plate:{plate}"
    if make_model:
        return f"{color} {make_model}".strip()
    if color:
        return f"{det.label}:{color}"
    return det.track_id or det.label


@dataclass
class SpotRuntimeState:
    spot_id: str
    spot_name: str
    polygon: list[list[float]]
    status: str = STATUS_EMPTY
    previous_status: str = STATUS_EMPTY
    ssim_diff: float = 0.0
    active_track_ids: set[str] = field(default_factory=set)
    active_labels: list[str] = field(default_factory=list)
    active_signatures: set[str] = field(default_factory=set)
    entered_at_sec: float | None = None
    last_occupied_sec: float | None = None
    dwell_sec: float = 0.0
    entry_count: int = 0
    extra_object_sec: float = 0.0
    extra_object_flag: bool = False
    cleared_frames: int = 0
    signature_entry_counts: dict[str, int] = field(default_factory=dict)
    max_signature_repeats: int = 0
    last_repeat_signature: str | None = None

    def to_spot_state_dict(self, note: str = "") -> dict[str, Any]:
        return {
            "spot_id": self.spot_id,
            "spot_name": self.spot_name,
            "status": self.status,
            "ssim_diff": round(float(self.ssim_diff), 4),
            "dwell_sec": round(float(self.dwell_sec), 2),
            "entry_count": int(self.entry_count),
            "object_labels": list(self.active_labels),
            "extra_object_flag": bool(self.extra_object_flag),
            "repeat_count": int(self.max_signature_repeats),
            "repeat_signature": self.last_repeat_signature,
            "note": note,
        }


@dataclass
class ContinuityUpdate:
    spot_states: list[dict[str, Any]]
    events: list[dict[str, Any]]
    state_changed: bool
    new_entry: bool
    extra_object_detected: bool
    repeat_entry_detected: bool


class ContinuityTracker:
    """Tracks per-watch-spot occupancy, transitions, dwell timers, repeats, and extra objects."""

    def __init__(
        self,
        dwell_threshold_sec: float = 15.0,
        ssim_extra_threshold: float = 0.24,
        cleared_hold_frames: int = 2,
    ):
        self.dwell_threshold_sec = dwell_threshold_sec
        self.ssim_extra_threshold = ssim_extra_threshold
        self.cleared_hold_frames = cleared_hold_frames
        self._spots: dict[str, SpotRuntimeState] = {}
        # Global signature counts across the video for repeat-vehicle tracking (e.g., Blue Ford F150)
        self._global_signature_counts: dict[str, int] = {}
        self._global_active_signatures: set[str] = set()

    def register_spot(self, spot_id: str, spot_name: str, polygon: list[list[float]] | None = None) -> None:
        if spot_id not in self._spots:
            self._spots[spot_id] = SpotRuntimeState(
                spot_id=spot_id,
                spot_name=spot_name,
                polygon=polygon or [[0.0, 0.0], [1.0, 0.0], [1.0, 1.0], [0.0, 1.0]],
            )

    def get_spot_state(self, spot_id: str) -> SpotRuntimeState | None:
        return self._spots.get(spot_id)

    def get_all_states(self) -> list[dict[str, Any]]:
        return [s.to_spot_state_dict() for s in self._spots.values()]

    def update(
        self,
        frame_sec: float,
        timestamp_str: str,
        detections: list[DetectionItem],
        spot_ssim_diffs: dict[str, float] | None = None,
        spot_extra_hints: dict[str, bool] | None = None,
        frame_idx: int = 0,
        dwell_override_by_spot: dict[str, float] | None = None,
    ) -> ContinuityUpdate:
        """Advance all registered watch spots by one frame step."""
        spot_ssim_diffs = spot_ssim_diffs or {}
        spot_extra_hints = spot_extra_hints or {}
        dwell_override_by_spot = dwell_override_by_spot or {}

        spot_states: list[dict[str, Any]] = []
        events: list[dict[str, Any]] = []
        any_state_changed = False
        any_new_entry = False
        any_extra_object = False
        any_repeat_entry = False

        for spot_id, state in self._spots.items():
            state.previous_status = state.status
            ssim_diff = float(spot_ssim_diffs.get(spot_id, 0.0))
            state.ssim_diff = ssim_diff

            # Match detections whose center falls inside this watch spot polygon (or explicitly tagged spot_id)
            spot_dets: list[DetectionItem] = []
            for det in detections:
                tagged_spot = (det.attributes or {}).get("spot_id")
                tagged_name = (det.attributes or {}).get("spot_name")
                if tagged_spot and tagged_spot == spot_id:
                    spot_dets.append(det)
                elif tagged_name and tagged_name == state.spot_name:
                    spot_dets.append(det)
                elif not tagged_spot and not tagged_name:
                    cx, cy = det.center
                    if _point_in_polygon(cx, cy, state.polygon):
                        spot_dets.append(det)

            current_track_ids = {d.track_id or f"{d.label}_{i}" for i, d in enumerate(spot_dets)}
            current_labels = sorted({d.label for d in spot_dets})
            current_signatures = {_detection_signature(d) for d in spot_dets}

            entered_ids = current_track_ids - state.active_track_ids
            exited_ids = state.active_track_ids - current_track_ids

            has_object_label = any(d.label in _OBJECT_LIKE_LABELS for d in spot_dets)
            explicit_extra = bool(spot_extra_hints.get(spot_id, False)) or any(
                bool((d.attributes or {}).get("unattended") or (d.attributes or {}).get("extra_object"))
                for d in spot_dets
            )
            ssim_only_extra = (not spot_dets) and ssim_diff >= self.ssim_extra_threshold
            is_extra_object = explicit_extra or has_object_label or ssim_only_extra

            note_parts: list[str] = []

            # Log entry events and update repeat counters
            if entered_ids:
                any_new_entry = True
                for det in spot_dets:
                    tid = det.track_id or det.label
                    if tid not in entered_ids:
                        continue
                    sig = _detection_signature(det)
                    state.entry_count += 1
                    state.signature_entry_counts[sig] = state.signature_entry_counts.get(sig, 0) + 1
                    local_count = state.signature_entry_counts[sig]

                    if sig not in self._global_active_signatures:
                        self._global_signature_counts[sig] = self._global_signature_counts.get(sig, 0) + 1
                    global_count = max(local_count, self._global_signature_counts.get(sig, 1))

                    # Update repeat tracking for vehicles and notable named entities
                    if det.label in _VEHICLE_LABELS or "plate:" in sig or local_count >= 2:
                        if global_count > state.max_signature_repeats:
                            state.max_signature_repeats = global_count
                            state.last_repeat_signature = sig
                        if local_count >= 2 or global_count >= 2:
                            any_repeat_entry = True
                            state.last_repeat_signature = sig
                            state.max_signature_repeats = max(state.max_signature_repeats, global_count)

                    desc_name = (
                        det.attributes.get("description")
                        or det.attributes.get("make_model")
                        or f"{det.attributes.get('color', '')} {det.label}".strip()
                    )
                    events.append(
                        {
                            "event_type": "ENTRY",
                            "spot_id": spot_id,
                            "spot_name": state.spot_name,
                            "track_id": tid,
                            "label": det.label,
                            "signature": sig,
                            "entry_count": state.entry_count,
                            "repeat_count": global_count,
                            "frame_sec": frame_sec,
                            "frame_idx": frame_idx,
                            "timestamp": timestamp_str,
                            "summary": (
                                f"{desc_name} entered {state.spot_name}"
                                + (f" (visit #{global_count})" if global_count >= 2 else "")
                            ),
                            "attributes": dict(det.attributes or {}),
                        }
                    )
                    note_parts.append(f"Entered: {desc_name}")

            # Log exit events
            if exited_ids:
                for tid in sorted(exited_ids):
                    events.append(
                        {
                            "event_type": "EXIT",
                            "spot_id": spot_id,
                            "spot_name": state.spot_name,
                            "track_id": tid,
                            "label": state.active_labels[0] if state.active_labels else "object",
                            "dwell_sec": round(state.dwell_sec, 1),
                            "frame_sec": frame_sec,
                            "frame_idx": frame_idx,
                            "timestamp": timestamp_str,
                            "summary": (
                                f"Track {tid} exited {state.spot_name} "
                                f"after {state.dwell_sec:.0f}s dwell"
                            ),
                            "attributes": {},
                        }
                    )
                    note_parts.append(f"Exited: {tid}")

            # State machine transition
            if is_extra_object:
                state.extra_object_flag = True
                if state.entered_at_sec is None:
                    state.entered_at_sec = frame_sec
                state.last_occupied_sec = frame_sec
                state.extra_object_sec = max(state.extra_object_sec + 1.0, frame_sec - state.entered_at_sec)
                state.dwell_sec = max(
                    float(dwell_override_by_spot.get(spot_id, 0.0)),
                    max(state.extra_object_sec, frame_sec - state.entered_at_sec),
                )
                state.status = STATUS_EXTRA_OBJECT
                state.cleared_frames = 0
                any_extra_object = True
                if state.previous_status != STATUS_EXTRA_OBJECT:
                    events.append(
                        {
                            "event_type": "EXTRA_OBJECT",
                            "spot_id": spot_id,
                            "spot_name": state.spot_name,
                            "track_id": next(iter(current_track_ids), None),
                            "label": current_labels[0] if current_labels else "unattended_object",
                            "dwell_sec": round(state.dwell_sec, 1),
                            "ssim_diff": round(ssim_diff, 4),
                            "frame_sec": frame_sec,
                            "frame_idx": frame_idx,
                            "timestamp": timestamp_str,
                            "summary": f"Unexpected object noticed at {state.spot_name}.",
                            "attributes": {"extra_object": True},
                        }
                    )
                note_parts.append("Unexpected object present")
            elif spot_dets:
                state.extra_object_flag = False
                state.extra_object_sec = 0.0
                state.cleared_frames = 0
                if state.entered_at_sec is None or (not state.active_track_ids and current_track_ids):
                    state.entered_at_sec = frame_sec
                state.last_occupied_sec = frame_sec
                elapsed = max(0.0, frame_sec - state.entered_at_sec)
                # Respect explicit scenario dwell annotations (e.g., 45s loitering summary frame)
                hinted_dwell = max(
                    [float((d.attributes or {}).get("dwell_sec", 0.0)) for d in spot_dets]
                    + [float(dwell_override_by_spot.get(spot_id, 0.0))]
                )
                state.dwell_sec = max(elapsed, hinted_dwell)

                if state.dwell_sec >= self.dwell_threshold_sec:
                    state.status = STATUS_DWELLING
                    if state.previous_status != STATUS_DWELLING:
                        events.append(
                            {
                                "event_type": "DWELL",
                                "spot_id": spot_id,
                                "spot_name": state.spot_name,
                                "track_id": next(iter(current_track_ids), None),
                                "label": current_labels[0],
                                "dwell_sec": round(state.dwell_sec, 1),
                                "frame_sec": frame_sec,
                                "frame_idx": frame_idx,
                                "timestamp": timestamp_str,
                                "summary": (
                                    f"{current_labels[0]} dwelling at {state.spot_name} "
                                    f"for {state.dwell_sec:.0f}s"
                                ),
                                "attributes": {},
                            }
                        )
                    note_parts.append(f"Dwelling {state.dwell_sec:.0f}s")
                else:
                    state.status = STATUS_OCCUPIED
                    note_parts.append(f"Occupied ({', '.join(current_labels)})")
            else:
                state.extra_object_flag = False
                state.extra_object_sec = 0.0
                if state.previous_status in {STATUS_OCCUPIED, STATUS_DWELLING, STATUS_EXTRA_OBJECT}:
                    prev_st = state.previous_status
                    state.status = STATUS_CLEARED
                    state.cleared_frames = 1
                    state.dwell_sec = 0.0
                    state.entered_at_sec = None
                    events.append(
                        {
                            "event_type": "CLEARED",
                            "spot_id": spot_id,
                            "spot_name": state.spot_name,
                            "track_id": None,
                            "label": "none",
                            "dwell_sec": 0.0,
                            "frame_sec": frame_sec,
                            "frame_idx": frame_idx,
                            "timestamp": timestamp_str,
                            "summary": f"{state.spot_name} cleared (from {prev_st})",
                            "attributes": {"previous_status": prev_st},
                        }
                    )
                    note_parts.append("Spot cleared")
                elif state.previous_status == STATUS_CLEARED:
                    state.cleared_frames += 1
                    if state.cleared_frames >= self.cleared_hold_frames:
                        state.status = STATUS_EMPTY
                        note_parts.append("Matches baseline")
                    else:
                        state.status = STATUS_CLEARED
                        note_parts.append("Spot cleared")
                else:
                    state.status = STATUS_EMPTY
                    state.dwell_sec = 0.0
                    state.entered_at_sec = None
                    note_parts.append("Matches baseline")

            # Update active signatures & track IDs
            state.active_track_ids = current_track_ids
            state.active_labels = current_labels
            state.active_signatures = current_signatures
            self._global_active_signatures.update(current_signatures)

            if state.status != state.previous_status:
                any_state_changed = True

            spot_states.append(state.to_spot_state_dict(note="; ".join(note_parts)))

        return ContinuityUpdate(
            spot_states=spot_states,
            events=events,
            state_changed=any_state_changed,
            new_entry=any_new_entry,
            extra_object_detected=any_extra_object,
            repeat_entry_detected=any_repeat_entry,
        )
