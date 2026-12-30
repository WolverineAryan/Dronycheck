# Implementation Plan & Milestones
## Dronycheck — Private Property Drone Security Analyst Agent

---

## 1. System Architecture

```mermaid
flowchart TD
    A["Private Property Feed: Real Video (MP4/WebM) + Telemetry (JSONL)"] --> B["1-FPS Frame Extractor (FFmpeg / OpenCV)"]
    B --> B1["Telemetry Aligner (+-500ms) & WebP Thumbnails"]
    B1 --> C1["Layer A: Tesseract OCR (HUD / Plates / Signage)"]
    B1 --> C2["Layer B: Watch-Spot ROI Continuity (SSIM Diff + Tracking)"]
    C1 --> D["Deterministic Rule Engine (Loitering / Repeat / Extra Object / Watchlist)"]
    C2 --> D
    D --> E["Live Admin Alert & Action (SSE /api/v1/stream/events)"]
    C2 --> F["Trigger Gate (Change / Alert / Heartbeat)"]
    F --> G["Layer C: Groq Vision (qwen/qwen3.8-27b) + Embeddings"]
    D --> H["Hybrid Index (SQLite dev / PostgreSQL + pgvector DDL)"]
    G --> H
    C1 --> H
    C2 --> H
    H --> I["Guarded Analyst Agent (openai/gpt-oss-120b + Tools)"]
    I --> J["Next.js 15 Minimalist Neumorphic Dashboard"]
    E --> J
```

---

## 2. Technology Stack
- **Frontend:** Next.js 15 (App Router), React 19, TypeScript, Tailwind CSS, Radix/CVA shadcn/ui primitives, Recharts, Lucide icons, custom 60-30-10 porcelain neumorphism theme, modular black-on-white `DC` logo.
- **Backend:** FastAPI (Python 3.12 via `uv`), Pydantic v2, SQLAlchemy 2.0, OpenCV, `scikit-image` (SSIM), Pillow, `pytesseract`, `httpx`.
- **AI / VLM Layer:** OpenAI-compatible adapter defaulting to **GroqCloud free tier** (`VLM_MODEL=qwen/qwen3.8-27b`, `LLM_MODEL=openai/gpt-oss-120b`) with rate-limit pacing, HTTP `429` backoff, and plain-English fallback.
- **Database:** SQLite (`backend/data/dronycheck.db`) for zero-friction local runs + matching PostgreSQL `pgvector` schema (`backend/app/db/schema.sql`) for cloud scale.
- **Media Tooling:** FFmpeg / FFprobe (`1 FPS` extraction, WebP thumbnails).

---

## 3. Defined Project Milestones

| Milestone | Scope | Key Output | Status |
| :--- | :--- | :--- | :--- |
| **M0 — Discovery & Design** | Requirements, rubric alignment, architecture blueprint | `PRD.md`, `SRS.md`, `IMPLEMENTATION_PLAN.md` | Done |
| **M1 — Real Video Dataset** | Curate 5 open-license security/drone videos, 1-FPS extraction, companion telemetry | `data/manifest.json`, `599` real frames, `docs/video_study_notes.md` | Done |
| **M2 — Backend Core & Index** | DB schema, Repository (SQL + OCR + vector cosine), telemetry aligner, Watch-Spot SSIM, RuleEngine | `backend/app/db/`, `ingestion/`, `rules/` | Done |
| **M3 — 3-Layer AI Pipeline** | OCR engine, detector/tracker, continuity state machine, Groq VLM client, embeddings | `backend/app/perception/` | Done |
| **M4 — Full 5m 17s Live AI Run** | Enrich full `wiki_parking_cctv` (`316` frames) with live Groq Vision & short 1-line AI summaries | `10 / 316` VLM keyframes (`96.8%` saved), crisp summaries across 5 videos | Done |
| **M5 — Guarded Analyst Agent** | Greetings, sensitive-data/prompt-injection guard, off-topic guard, timestamp pinning, anti-hallucination refusal | `backend/app/agent/graph.py` (`8/8` prompt checks green) | Done |
| **M6 — Production UI Redesign** | Minimalist neumorphic 60-30-10 shadcn/ui, global navbar video selector, 6 core tabs, plain single-line reasoning, modular `DC` logo | `frontend/src/` (`tsc --noEmit` exit `0`) | Done |
| **M7 — Security & Verification** | Upload size/type/path hardening, CORS & security headers, redacted `/health`, secret scan, 7-file pytest suite | `SECURITY.md`, `26 passed / 1 skipped`, pushed to GitHub | Done |
| **M8 — Deployment & Submission** | Cloud deploy (Vercel + Render/Railway), report PDF, 5–8 min voiceover walkthrough | Live URL + Report + Video | Next |

---

## 4. Scalability Path (1 → 100+ Docked Drones)
1. **Two-Tier Trigger Gate:** Always-on local CV/diff/OCR filters out quiet frames before calling Vision LLMs (proven `96.8%` reduction on 5m 17s footage).
2. **Adaptive Sampling:** 1 FPS during quiet monitoring, bursting higher only while an alert or intrusion is active.
3. **Decoupled Queues & Partitioned Storage:** Move `asyncio` background tasks to Redis + Celery/BullMQ worker pools, partition Postgres `frames`/`events` by `date` and `drone_id`, and archive snapshots to S3/R2 object storage.
