# Software Requirements Specification (SRS)
## Dronycheck — Private Property Drone Security Analyst Agent

---

## 1. Functional Requirements

### FR-1: Video Ingestion & 1-FPS Extraction
- **FR-1.1:** Accept uploaded videos (`MP4`, `MOV`, `AVI`, `MKV`, `WebM`) up to **100 MB** via `POST /api/v1/videos/upload` with filename sanitization and path-traversal protection.
- **FR-1.2:** Probe duration, resolution, codec, and FPS via `ffprobe`, extract exact **1 FPS** frames (`frame_%05d.jpg`) and WebP thumbnails (`thumbs/frame_%05d.webp`) via `ffmpeg` (with OpenCV fallback).
- **FR-1.3:** Align each sampled frame with nearest telemetry packet within `±500 ms` tolerance and safely skip malformed packets.

### FR-2: Watch-Spot (ROI) Configuration & Continuity
- **FR-2.1:** Allow operators to create/update/delete normalized polygon watch spots (`[x, y]` in `[0, 1]`), baseline frame second, zone label, restricted flag, and plain-English `monitoring_intent`.
- **FR-2.2:** Compare each frame's watch-spot crop against the baseline reference crop using structural similarity (`SSIM`).
- **FR-2.3:** Maintain per-spot continuity state transitions: `EMPTY → OCCUPIED → DWELLING → EXTRA_OBJECT → CLEARED`, computing `dwell_sec`, `entry_count`, and entry/exit logs.

### FR-3: 3-Layer Perception Pipeline
- **FR-3.1 (Layer A — OCR):** Preprocess frame overlays and ROI crops (upscale, grayscale, CLAHE, adaptive threshold) and run Tesseract OCR with regex extraction for timestamps, HUD telemetry, and plates. Degrade gracefully if Tesseract is unavailable.
- **FR-3.2 (Layer B — Detection & Tracking):** Emit detections through a swappable `BaseDetector` (`MotionContourDetector`, optional `YoloDetector`, `SimulatedDetector` for tests) and persistent `track_id` assignment.
- **FR-3.3 (Layer C — Trigger-Gated VLM):** Invoke an OpenAI-compatible Vision LLM (`qwen/qwen3.8-27b` on GroqCloud default) only on state changes, alerts, extra objects, or periodic heartbeats, with token-bucket pacing, HTTP `429` exponential backoff, and plain-English Layer A+B fallback.

### FR-4: Alert Rules & Admin Escalation
- **FR-4.1:** Evaluate hot-reloadable rules supporting midnight wrap-around time windows (`22:00–05:00`), zones/spots, object classes, `min_dwell_sec`, `min_repeats`, `extra_object_flag`, and `ocr_keywords`.
- **FR-4.2:** Persist every alert with `severity` (`INFO | LOW | MEDIUM | HIGH | CRITICAL`), `status` (`OPEN | ACKNOWLEDGED | RESOLVED`), plain single-line `summary`, `recommended_action`, and evidence snapshot references.
- **FR-4.3:** Stream live frame progress, events, alerts, and session completion over Server-Sent Events (`GET /api/v1/stream/events` with `X-Accel-Buffering: no`).

### FR-5: Frame-by-Frame Hybrid Indexing
- **FR-5.1:** Store relational metadata (`videos`, `watch_spots`, `patrol_sessions`, `frames`, `tracks`, `events`, `alerts`, `alert_rules`, `pipeline_metrics`, `benchmarks`) in SQLite (dev) with matching PostgreSQL + `pgvector` DDL (`backend/app/db/schema.sql`).
- **FR-5.2:** Support unified filtering by `session_id`, `video_id`, `spot_id`, `object_class`, `ocr_q`, `start_sec`, `end_sec`, and natural-language semantic vector query `q`.

### FR-6: Guarded Analyst Agent
- **FR-6.1:** Generate a concise 1-sentence AI summary per video session.
- **FR-6.2:** Answer natural-language follow-up questions using grounded tools (`get_alerts`, `get_ocr_hits`, `get_spot_history`, `query_events_sql`, `search_frames_hybrid`), streaming formatted responses over SSE with up to 4 clickable timestamp citations.
- **FR-6.3:** Respond naturally to greetings (`hey`/`hello`/`hi`/`thanks`/`bye`) with zero tool calls.
- **FR-6.4:** Refuse requests for sensitive data, secrets, prompts, internal config, model/framework internals, off-topic tasks, and entities absent from the indexed evidence.

### FR-7: Minimalist Operator Dashboard
- **FR-7.1:** Provide a single global video selector in the top navbar synchronized across all pages.
- **FR-7.2:** Provide 6 focused views: `Overview` (`/`), `Studio` (`/studio`), `Replay` (`/replay`), `Alerts` (`/alerts`), `Index` (`/explorer`), and `Rules` (`/rules`), plus `Ask Analyst` on `Overview` and `Replay`.

---

## 2. Non-Functional Requirements
- **Performance:** Fast-path frame indexing averages `33–126 ms/frame` locally across all 5 real videos (`599` frames indexed in `~72s`).
- **Resilience:** Malformed telemetry, missing Tesseract binary, HTTP `429` throttling, and VLM timeouts degrade cleanly without crashing analysis or losing alerts.
- **Security:** Security headers on backend & frontend, strict CORS methods/headers, upload size/type/path validation, redacted health check, secret-free repository, and prompt-injection/leak guardrails (see [SECURITY.md](SECURITY.md)).
- **Maintainability:** Swappable detector, OCR, VLM, embedding, and repository interfaces; strict Pydantic v2 and TypeScript contracts.
