"""Resilient JSONL telemetry loader and nearest-timestamp aligner (±500 ms tolerance)."""

from __future__ import annotations

import json
from bisect import bisect_left
from datetime import datetime
from pathlib import Path
from typing import Any, Optional


def _parse_packet_sec(packet: dict[str, Any]) -> Optional[float]:
    if "sec" in packet and packet["sec"] is not None:
        try:
            val = float(packet["sec"])
            if val >= 0:
                return val
        except (TypeError, ValueError):
            return None
    if "t" in packet and packet["t"] is not None:
        try:
            val = float(packet["t"])
            if val >= 0:
                return val
        except (TypeError, ValueError):
            return None
    ts = packet.get("timestamp")
    if isinstance(ts, str):
        try:
            dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
            return dt.timestamp()
        except ValueError:
            return None
    return None


class TelemetryAligner:
    """Aligns 1-FPS frame timestamps to the nearest valid telemetry packet."""

    def __init__(
        self,
        packets: Optional[list[dict[str, Any]]] = None,
        tolerance_ms: int = 500,
        malformed_count: int = 0,
        warnings: Optional[list[str]] = None,
    ) -> None:
        self.tolerance_ms = int(tolerance_ms)
        self.tolerance_sec = self.tolerance_ms / 1000.0
        self.malformed_count = malformed_count
        self.warnings: list[str] = list(warnings or [])
        self._packets: list[dict[str, Any]] = []
        self._times: list[float] = []

        if packets:
            self._index_packets(packets)

    def _index_packets(self, raw_packets: list[dict[str, Any]]) -> None:
        valid: list[tuple[float, dict[str, Any]]] = []
        for idx, pkt in enumerate(raw_packets):
            if not isinstance(pkt, dict):
                self.malformed_count += 1
                self.warnings.append(f"Packet #{idx} is not a JSON object; skipped.")
                continue
            sec = _parse_packet_sec(pkt)
            if sec is None:
                self.malformed_count += 1
                self.warnings.append(f"Packet #{idx} missing valid 'sec' timestamp; skipped.")
                continue
            clean = dict(pkt)
            clean["sec"] = sec
            valid.append((sec, clean))
        valid.sort(key=lambda item: item[0])
        self._times = [t for t, _ in valid]
        self._packets = [p for _, p in valid]

    @property
    def packet_count(self) -> int:
        return len(self._packets)

    @property
    def has_warnings(self) -> bool:
        return self.malformed_count > 0 or bool(self.warnings)

    @classmethod
    def from_jsonl(cls, path: str | Path, tolerance_ms: int = 500) -> "TelemetryAligner":
        """Load telemetry packets from a `.jsonl` file, skipping malformed lines gracefully."""
        fpath = Path(path)
        if not fpath.is_file():
            return cls(
                packets=[],
                tolerance_ms=tolerance_ms,
                warnings=[f"Telemetry file not found: {fpath}"],
            )

        packets: list[dict[str, Any]] = []
        malformed = 0
        warnings: list[str] = []

        with fpath.open("r", encoding="utf-8", errors="replace") as fh:
            for line_no, raw_line in enumerate(fh, start=1):
                line = raw_line.strip()
                if not line:
                    continue
                try:
                    parsed = json.loads(line)
                except json.JSONDecodeError as exc:
                    malformed += 1
                    warnings.append(f"Malformed telemetry JSON at line {line_no}: {exc.msg}")
                    continue
                if not isinstance(parsed, dict):
                    malformed += 1
                    warnings.append(f"Non-object telemetry packet at line {line_no}; skipped.")
                    continue
                if parsed.get("malformed") is True:
                    malformed += 1
                    warnings.append(f"Flagged malformed telemetry packet at line {line_no}; skipped.")
                    continue
                packets.append(parsed)

        return cls(
            packets=packets,
            tolerance_ms=tolerance_ms,
            malformed_count=malformed,
            warnings=warnings,
        )

    @classmethod
    def from_list(
        cls, packets: list[Any], tolerance_ms: int = 500
    ) -> "TelemetryAligner":
        """Build an aligner directly from an in-memory packet list."""
        malformed = 0
        warnings: list[str] = []
        clean_objs: list[dict[str, Any]] = []
        for idx, item in enumerate(packets):
            if isinstance(item, str):
                try:
                    item = json.loads(item)
                except json.JSONDecodeError:
                    malformed += 1
                    warnings.append(f"Malformed telemetry JSON string at index {idx}; skipped.")
                    continue
            if not isinstance(item, dict) or item.get("malformed") is True:
                malformed += 1
                warnings.append(f"Malformed telemetry packet at index {idx}; skipped.")
                continue
            clean_objs.append(item)
        return cls(
            packets=clean_objs,
            tolerance_ms=tolerance_ms,
            malformed_count=malformed,
            warnings=warnings,
        )

    def align(self, sec: float) -> dict[str, Any]:
        """Return nearest telemetry packet within ±tolerance_ms, or a fallback dict with `warning`."""
        if not self._times:
            return {
                "sec": float(sec),
                "matched": False,
                "warning": "No valid telemetry packets available.",
            }

        target = float(sec)
        pos = bisect_left(self._times, target)
        candidates: list[int] = []
        if pos < len(self._times):
            candidates.append(pos)
        if pos > 0:
            candidates.append(pos - 1)

        best_idx = min(candidates, key=lambda i: abs(self._times[i] - target))
        delta_sec = abs(self._times[best_idx] - target)
        if delta_sec > self.tolerance_sec:
            return {
                "sec": target,
                "matched": False,
                "delta_ms": round(delta_sec * 1000.0, 1),
                "warning": (
                    f"Nearest telemetry packet is {delta_sec * 1000.0:.0f} ms away "
                    f"(exceeds ±{self.tolerance_ms} ms tolerance)."
                ),
            }

        packet = dict(self._packets[best_idx])
        packet["matched"] = True
        packet["delta_ms"] = round(delta_sec * 1000.0, 1)
        packet["warning"] = None
        if self.malformed_count > 0:
            packet["stream_warning"] = f"Skipped {self.malformed_count} malformed telemetry packet(s)."
        return packet
