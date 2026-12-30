"""Test 3: Deterministic Alert Rule Engine (midnight wrap-around, repeats, extra object, OCR, live reload)."""

from __future__ import annotations

from pathlib import Path

from app.rules.engine import RuleEngine, is_in_time_window, load_rules_yaml


def _base_rules() -> list[dict]:
    return [
        {
            "id": "rule-after-hours-loiter",
            "name": "After-hours loitering",
            "enabled": True,
            "severity": "HIGH",
            "zone_ids": [],
            "spot_names": ["main_gate"],
            "object_classes": ["person"],
            "time_window_start": "22:00",
            "time_window_end": "05:00",
            "min_dwell_sec": 30,
            "min_repeats": None,
            "extra_object_flag": False,
            "restricted_zone_only": False,
            "ocr_keywords": [],
            "cooldown_sec": 30,
        },
        {
            "id": "rule-repeat-vehicle",
            "name": "Repeat vehicle entry",
            "enabled": True,
            "severity": "MEDIUM",
            "zone_ids": [],
            "spot_names": ["garage"],
            "object_classes": ["vehicle", "truck", "car"],
            "time_window_start": None,
            "time_window_end": None,
            "min_dwell_sec": None,
            "min_repeats": 2,
            "extra_object_flag": False,
            "restricted_zone_only": False,
            "ocr_keywords": [],
            "cooldown_sec": 30,
        },
        {
            "id": "rule-extra-object",
            "name": "Unattended / extra object",
            "enabled": True,
            "severity": "HIGH",
            "zone_ids": [],
            "spot_names": [],
            "object_classes": [],
            "time_window_start": None,
            "time_window_end": None,
            "min_dwell_sec": 10,
            "min_repeats": None,
            "extra_object_flag": True,
            "restricted_zone_only": False,
            "ocr_keywords": [],
            "cooldown_sec": 30,
        },
        {
            "id": "rule-ocr-watchlist",
            "name": "OCR watchlist keyword",
            "enabled": True,
            "severity": "MEDIUM",
            "zone_ids": [],
            "spot_names": [],
            "object_classes": [],
            "time_window_start": None,
            "time_window_end": None,
            "min_dwell_sec": None,
            "min_repeats": None,
            "extra_object_flag": False,
            "restricted_zone_only": False,
            "ocr_keywords": ["HAZMAT", "STOLEN99"],
            "cooldown_sec": 30,
        },
    ]


class TestRuleEngine:
    def test_midnight_wrap_around_helper(self) -> None:
        assert is_in_time_window("22:00", "22:00", "05:00") is True
        assert is_in_time_window("00:01", "22:00", "05:00") is True
        assert is_in_time_window("04:59", "22:00", "05:00") is True
        assert is_in_time_window("12:00", "22:00", "05:00") is False
        assert is_in_time_window("21:59", "22:00", "05:00") is False

    def test_midnight_wrap_around_loitering_fires_at_0001_not_at_1200(self) -> None:
        engine = RuleEngine(rules=_base_rules())

        night_alerts = engine.evaluate(
            {
                "sec": 10,
                "clock_time": "00:01",
                "timestamp_iso": "2026-12-30T00:01:30",
                "spot_id": "s1",
                "spot_name": "main_gate",
                "spot_status": "DWELLING",
                "dwell_sec": 45,
                "entry_count": 1,
                "object_labels": ["person"],
                "detections": [
                    {"track_id": "p1", "label": "person", "confidence": 0.9, "bbox": [0.1, 0.1, 0.3, 0.6]}
                ],
                "ocr_hits": [],
            }
        )
        assert len(night_alerts) == 1
        assert night_alerts[0]["severity"] == "HIGH"
        assert night_alerts[0]["rule_id"] == "rule-after-hours-loiter"
        assert night_alerts[0]["recommended_action"]
        payload = night_alerts[0]["notification_payload"]
        assert payload["simulated"] is True
        assert "email" in payload and "slack" in payload

        # Daytime at 12:00 must NOT fire the 22:00-05:00 rule
        day_alerts = engine.evaluate(
            {
                "sec": 200,
                "clock_time": "12:00",
                "timestamp_iso": "2026-12-30T12:00:30",
                "spot_id": "s1",
                "spot_name": "main_gate",
                "spot_status": "DWELLING",
                "dwell_sec": 45,
                "entry_count": 1,
                "object_labels": ["person"],
                "detections": [
                    {"track_id": "p2", "label": "person", "confidence": 0.9, "bbox": [0.1, 0.1, 0.3, 0.6]}
                ],
                "ocr_hits": [],
            }
        )
        assert not any(a["rule_id"] == "rule-after-hours-loiter" for a in day_alerts)

    def test_repeat_vehicle_entry_alert(self) -> None:
        engine = RuleEngine(rules=_base_rules())

        first = engine.evaluate(
            {
                "sec": 100,
                "clock_time": "12:00",
                "spot_id": "s2",
                "spot_name": "garage",
                "spot_status": "OCCUPIED",
                "dwell_sec": 2,
                "entry_count": 1,
                "object_labels": ["truck"],
                "detections": [
                    {
                        "track_id": "t1",
                        "label": "truck",
                        "confidence": 0.92,
                        "bbox": [0.2, 0.2, 0.6, 0.7],
                        "attributes": {"color": "blue", "model": "Ford F150"},
                    }
                ],
                "ocr_hits": [],
            }
        )
        assert not any(a["rule_id"] == "rule-repeat-vehicle" for a in first)

        second = engine.evaluate(
            {
                "sec": 200,
                "clock_time": "15:40",
                "spot_id": "s2",
                "spot_name": "garage",
                "spot_status": "OCCUPIED",
                "dwell_sec": 2,
                "entry_count": 2,
                "object_labels": ["truck"],
                "detections": [
                    {
                        "track_id": "t2",
                        "label": "truck",
                        "confidence": 0.93,
                        "bbox": [0.2, 0.2, 0.6, 0.7],
                        "attributes": {"color": "blue", "model": "Ford F150"},
                    }
                ],
                "ocr_hits": [],
            }
        )
        assert any(a["rule_id"] == "rule-repeat-vehicle" and a["severity"] == "MEDIUM" for a in second)

    def test_unattended_extra_object_alert(self) -> None:
        engine = RuleEngine(rules=_base_rules())
        alerts = engine.evaluate(
            {
                "sec": 50,
                "clock_time": "18:10",
                "spot_id": "s3",
                "spot_name": "loading_bay",
                "spot_status": "EXTRA_OBJECT",
                "extra_object": True,
                "dwell_sec": 14,
                "entry_count": 1,
                "object_labels": ["bag"],
                "detections": [],
                "ocr_hits": [],
            }
        )
        assert any(a["rule_id"] == "rule-extra-object" and a["severity"] == "HIGH" for a in alerts)

    def test_ocr_watchlist_keyword_alert(self) -> None:
        engine = RuleEngine(rules=_base_rules())
        alerts = engine.evaluate(
            {
                "sec": 70,
                "clock_time": "14:05",
                "spot_id": "s1",
                "spot_name": "main_gate",
                "spot_status": "OCCUPIED",
                "dwell_sec": 1,
                "entry_count": 1,
                "object_labels": ["truck"],
                "detections": [],
                "ocr_hits": [
                    {"text": "PLATE STOLEN99", "confidence": 0.91, "bbox": [0.1, 0.1, 0.2, 0.2], "source": "ocr"}
                ],
            }
        )
        assert any(a["rule_id"] == "rule-ocr-watchlist" for a in alerts)

    def test_live_dynamic_rule_update_mid_session(self) -> None:
        engine = RuleEngine(rules=_base_rules())
        ctx = {
            "sec": 120,
            "clock_time": "11:00",
            "spot_id": "s4",
            "spot_name": "perimeter_north",
            "spot_status": "OCCUPIED",
            "dwell_sec": 1,
            "entry_count": 1,
            "object_labels": ["drone"],
            "detections": [
                {"track_id": "d1", "label": "drone", "confidence": 0.88, "bbox": [0.3, 0.1, 0.4, 0.2]}
            ],
            "ocr_hits": [],
        }
        assert engine.evaluate(ctx) == []

        # Dynamically inject a new rule mid-session
        updated = _base_rules() + [
            {
                "id": "rule-dyn-perimeter",
                "name": "Dynamic perimeter drone watch",
                "enabled": True,
                "severity": "CRITICAL",
                "zone_ids": [],
                "spot_names": ["perimeter_north"],
                "object_classes": ["drone"],
                "time_window_start": None,
                "time_window_end": None,
                "min_dwell_sec": 0,
                "min_repeats": 1,
                "extra_object_flag": False,
                "restricted_zone_only": False,
                "ocr_keywords": [],
                "cooldown_sec": 10,
            }
        ]
        engine.reload(updated)
        alerts = engine.evaluate(ctx)
        assert any(a["rule_id"] == "rule-dyn-perimeter" and a["severity"] == "CRITICAL" for a in alerts)

    def test_default_yaml_loads_cleanly(self) -> None:
        default_yaml = Path(__file__).resolve().parents[1] / "app" / "rules" / "default_rules.yaml"
        assert default_yaml.exists()
        rules = load_rules_yaml(default_yaml)
        assert len(rules) >= 5
        engine = RuleEngine(rules=rules)
        assert len(engine.rules) == len(rules)
