# Dronycheck — Private Property Drone Security Analyst Agent

<p align="center">
  <img src="frontend/public/logo.png" alt="Dronycheck Logo" width="110" />
</p>

**Dronycheck** is an AI security agent built to continuously monitor a **private property** through a docked drone or fixed CCTV camera feed. It analyzes video **frame by frame (1 FPS)** alongside telemetry, recognizes **unwanted visitors, loitering, repeat entries, or unwanted actions** inside user-defined watch spots, **alerts the property admin immediately**, and provides a **clear single-line reason and recommended action**—while keeping every second searchable and answerable via a guarded AI analyst.

---

## Core Mission & What It Does

1. **Frame-by-Frame Decomposition (1 FPS):** Converts uploaded or monitored videos into 1 frame per second with lightweight WebP thumbnails and aligned telemetry (`lat`, `lon`, `altitude`, `heading`, `battery`, `zone`).
2. **Watch-Spot Continuity Monitoring:** Lets an operator draw fixed regions of interest (**Box** or **Polygon**), pick a clean **Baseline Frame**, and describe what should be monitored in plain English. Tracks state transitions (`EMPTY → OCCUPIED → DWELLING → EXTRA_OBJECT → CLEARED`), dwell duration, and repeat entries.
3. **3-Layer Hybrid Perception:**
   - **Layer A — OCR (Tesseract):** Reads burned-in timestamps, HUD overlays, signage, and license plates (with graceful fallback when the binary is absent).
   - **Layer B — Motion/Object Tracking & Baseline Diff:** Detects people, vehicles, and unexpected objects relative to the clear baseline frame.
   - **Layer C — Trigger-Gated Vision AI (GroqCloud):** Calls `qwen/qwen3.8-27b` only on meaningful state changes, alerts, or periodic heartbeats instead of every single second—achieving **96.8% VLM call savings** on the full **5m 17s** `wiki_parking_cctv` feed (`10 / 316` frames).
4. **Immediate Admin Alerts & Actions:** Deterministic rule engine supporting midnight wrap-around (`22:00–05:00`), loitering dwell thresholds, repeat vehicle entries, unattended/extra objects, restricted-zone breaches, and OCR watchlists. Every alert presents a **single plain-English reason** and a **recommended action**.
5. **Hybrid Search & Guarded Analyst Chat:** Search every second by time, watch spot, object, OCR text, or natural language. Ask follow-up questions with timestamped citation links, natural greeting handling, anti-hallucination refusal, off-topic blocking, and protection against revealing internal config or secrets.

---

## Project Structure

```text
Dronycheck/
├── backend/                  # FastAPI + Python 3.12 (uv) backend
│   ├── app/
│   │   ├── main.py           # App entry, CORS, security headers, static mount
│   │   ├── config.py         # Pydantic Settings & local binary auto-detection
│   │   ├── db/               # SQLAlchemy models, Postgres+pgvector DDL, Repository
│   │   ├── ingestion/        # FFmpeg 1-FPS extractor, telemetry aligner, ROI diffing
│   │   ├── perception/       # Tesseract OCR, detector/tracker, continuity, VLM, embeddings
│   │   ├── rules/            # default_rules.yaml + hot-reloadable RuleEngine
│   │   ├── agent/            # Guarded Investigator Agent, tools, summarizer
│   │   └── api/              # REST + SSE routes (/api/v1/*)
│   ├── scripts/              # seed_demo.py & benchmark_experiments.py
│   └── tests/                # 7-file pytest verification suite
├── frontend/                 # Next.js 15 + TypeScript + Tailwind + shadcn/ui dashboard
│   ├── public/               # Modular DC logo assets (PNG / SVG)
│   └── src/
│       ├── app/              # Overview (/), Studio (/studio), Replay (/replay), Alerts (/alerts), Index (/explorer), Rules (/rules)
│       ├── components/       # Sidebar, AppShell (global video navbar), AnalystChat, WatchSpotCanvas, UI primitives
│       └── lib/              # Typed API client, SSE hooks, utils
├── data/
│   ├── manifest.json         # Open-license dataset catalog
│   ├── geofences/            # Property zone polygons
│   ├── telemetry/            # Companion telemetry JSONL tracks
│   └── scenarios/            # Synthetic unit-test fixtures (not seeded in live DB)
├── docs/                     # video_study_notes.md, process_log.md, benchmark_results.md
├── PRD.md                    # Product Requirements Document
├── SRS.md                    # Software Requirements Specification
├── IMPLEMENTATION_PLAN.md    # Architecture & delivery milestones
├── RESEARCH.md               # Dataset, OCR, model & benchmark research
└── SECURITY.md               # Security architecture & hardening controls
```

---

## Indexed Real Video Dataset (5 Open-License Videos)

All **599 frames** in the live database are backed by real extracted video images (`0` placeholders):

| Video ID | Duration | Frames (1 FPS) | License | Monitoring Scenario |
| :--- | ---: | ---: | :--- | :--- |
| `wiki_parking_cctv` *(default)* | `5m 17s` | `316` | Public Domain | Long-form parking lot CCTV (`10 / 316` live Groq Vision keyframes, `96.8%` saved) |
| `wiki_uav_drone` | `2m 03s` | `123` | CC BY 3.0 | Aerial UAV drone street & vehicle monitoring |
| `intel_worker_zone` | `1m 16s` | `76` | CC BY 4.0 | Restricted work zone occupancy & unattended objects |
| `intel_person_bicycle_car` | `54s` | `54` | CC BY 4.0 | Mixed pedestrian, bicycle, and vehicle corridor |
| `intel_car_detection` | `30s` | `30` | CC BY 4.0 | Vehicle entry lane tracking |

---

## Full Local Setup Guide

### Prerequisites
- **Node.js** `20+` and `npm`
- **Python** `3.11–3.13` and **[`uv`](https://docs.astral.sh/uv/)**
- **FFmpeg & FFprobe** (for 1-FPS frame extraction and video probing)
- **Tesseract-OCR** *(optional, recommended for live OCR extraction)*:
  - Windows: `winget install --id UB-Mannheim.TesseractOCR -e`
  - macOS: `brew install tesseract`
  - Ubuntu/Debian: `sudo apt install tesseract-ocr`
- **GroqCloud API Key** *(free developer tier from [console.groq.com](https://console.groq.com))* — optional; deterministic fallback runs cleanly when unset.

### 1. Clone the Repository
```bash
git clone https://github.com/WolverineAryan/Dronycheck.git
cd Dronycheck
```

### 2. Configure Backend Environment
```bash
cd backend
cp .env.example .env
```

Edit `backend/.env` and set your key (never commit `.env`!):
```env
LLM_BASE_URL=https://api.groq.com/openai/v1
LLM_API_KEY=gsk_your_groq_api_key_here
LLM_MODEL=openai/gpt-oss-120b
VLM_MODEL=qwen/qwen3.8-27b
DATABASE_URL=sqlite:///./data/dronycheck.db
TESSERACT_CMD=
DATA_DIR=../data
FRONTEND_ORIGIN=http://localhost:3000
```

> Any OpenAI-compatible provider (e.g., xAI Grok `https://api.x.ai/v1`) can be used by changing `LLM_BASE_URL`, `LLM_MODEL`, and `VLM_MODEL`.

### 3. Install Backend Dependencies & Seed Data
```bash
uv sync
```

*(Note: Raw downloaded MP4s and extracted frames are git-ignored. Place your 5 videos in `data/raw_videos/` or extract 1-FPS frames into `data/frames/<video_id>/frame_%05d.jpg`, or upload any MP4 directly inside the **Studio** tab after starting the app.)*

Seed the database from extracted frames and run benchmarks:
```bash
uv run python scripts/seed_demo.py
uv run python scripts/benchmark_experiments.py
```

### 4. Start the Backend Server
```bash
uv run uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```
- Health check: `http://127.0.0.1:8000/api/v1/health`
- Interactive OpenAPI docs: `http://127.0.0.1:8000/docs`

### 5. Install & Start the Frontend Dashboard
In a second terminal:
```bash
cd ../frontend
npm install
npm run dev
```
Open **`http://localhost:3000`** in your browser.

---

## Live Deployment (Render + Vercel)

The repository includes ready-to-deploy Docker + Render Blueprint config:
- [`backend/Dockerfile`](backend/Dockerfile) — Python 3.12, `uv`, **FFmpeg**, and **Tesseract OCR** (enables live OCR in production)
- [`backend/.dockerignore`](backend/.dockerignore) — Blocks `.env`, `.venv`, caches, and local DB files from the build context
- [`render.yaml`](render.yaml) — Render Blueprint for `dronycheck-backend` with a `2 GB` persistent disk mounted at `/data`

### 1. Deploy Backend on Render
1. In Render, click **New → Blueprint** and connect `WolverineAryan/Dronycheck` (or **New → Web Service**, Runtime: **Docker**, Root Directory: `backend`, Dockerfile: `./Dockerfile`).
2. Fill the two prompted secrets in Render's dashboard:
   - `LLM_API_KEY` — your GroqCloud API key
   - `FRONTEND_ORIGIN` — your deployed Vercel URL (e.g., `https://dronycheck.vercel.app`)
3. *(Persistent disk requires `starter` plan or higher.)* To keep the 5 pre-indexed real videos (`599` frames), copy `backend/data/dronycheck.db` (`3.5 MB`) and `data/frames/` (`96.7 MB`) into `/data` via Render Shell / SSH:
   - Pack locally:
     ```bash
     tar -czf dronycheck_data.tar.gz -C backend/data dronycheck.db -C ../../data frames
     ```
   - Upload and extract into `/data` so you have `/data/dronycheck.db` and `/data/frames/...`.
   - Restart the Render service and verify `GET https://<your-render-url>/api/v1/health` returns `"video_count": 5, "frame_count": 599`.

*(To run on Render's `free` plan without a disk, change `plan: starter` to `plan: free` and remove the `disk:` block in [`render.yaml`](render.yaml); note free instances sleep when idle and reset uploaded files on restart.)*

### 2. Deploy Frontend on Vercel
1. Import `WolverineAryan/Dronycheck` in [vercel.com/new](https://vercel.com/new).
2. Set **Root Directory** to `frontend`.
3. Add environment variable:
   ```env
   NEXT_PUBLIC_API_URL=https://<your-render-url>
   ```
4. Deploy, then paste the live Vercel URL back into `FRONTEND_ORIGIN` on Render.

---

## Dashboard Tabs

| Route | Purpose |
| :--- | :--- |
| **`/` (Overview)** | Executive view of the globally selected video: 1-line AI summary, core KPIs, activity timeline, top alerts, recent events, and `Ask Analyst`. |
| **`/studio` (Studio)** | Upload any MP4, pick a clean baseline frame, draw **Box/Polygon** watch spots, state monitoring intent, and launch 1-FPS analysis. |
| **`/replay` (Replay)** | Second-by-second visual inspector with toggleable spot/detection/OCR overlays, telemetry bar, baseline-vs-current diff, OCR panel, and `Ask Analyst`. |
| **`/alerts` (Alerts)** | Filterable admin alert queue with baseline/evidence images, plain-English single-line reasoning, recommended actions, and `Acknowledge`/`Resolve` controls. |
| **`/explorer` (Index)** | Frame-by-frame search by natural language, OCR keyword, watch spot, object class, and time range. |
| **`/rules` (Rules)** | Live rule management supporting midnight wrap-around windows, dwell thresholds, repeat visits, extra objects, and OCR watchlists. |

---

## Running Automated Tests

```bash
cd backend
uv run pytest -v
```
Latest verification: **`26 passed, 1 skipped`** (`test_ocr_on_hud_frame_when_tesseract_installed` skips cleanly when Tesseract binary is not installed; fallback test passes).

Frontend type check & build:
```bash
cd frontend
npx tsc --noEmit
npm run build
```

---

## Key Milestones

| Milestone | Deliverable | Status |
| :--- | :--- | :--- |
| **M1 — Product & Architecture** | PRD, SRS, Implementation Plan, Research Notes, Security Spec | Complete |
| **M2 — Dataset & 1-FPS Pipeline** | 5 open-license real videos (`599` frames), telemetry tracks, FFmpeg extractor | Complete |
| **M3 — 3-Layer Perception & Rules** | Tesseract OCR, Watch-Spot continuity/SSIM diff, Groq VLM trigger gate, RuleEngine | Complete |
| **M4 — Hybrid Index & Analyst Agent** | Relational + OCR + vector search, concise guarded Q&A with citations & refusal | Complete |
| **M5 — Production Dashboard** | Minimalist neumorphic 60-30-10 shadcn/ui, global navbar selector, modular `DC` logo | Complete |
| **M6 — Testing & Security Hardening** | 7-file pytest suite, upload caps, path checks, headers, CORS, secret scan | Complete |
| **M7 — Deployment & Walkthrough** | Cloud deploy (Vercel + Render/Railway), report PDF, 5–8 min voiceover video | Pending |

---

## Key API Endpoints

- `GET /api/v1/health` — Redacted service status & counts
- `GET /api/v1/videos` · `POST /api/v1/videos/upload` · `GET /api/v1/videos/{video_id}`
- `GET / POST /api/v1/videos/{video_id}/watch-spots` · `PATCH / DELETE /api/v1/watch-spots/{spot_id}`
- `POST /api/v1/videos/{video_id}/analyze`
- `GET /api/v1/sessions` · `GET /api/v1/sessions/{id}/summary` · `GET /api/v1/sessions/{id}/metrics`
- `GET /api/v1/frames` · `GET /api/v1/events` · `GET /api/v1/tracks`
- `GET /api/v1/alerts` · `PATCH /api/v1/alerts/{alert_id}`
- `GET / POST /api/v1/rules` · `PATCH / DELETE /api/v1/rules/{rule_id}`
- `GET /api/v1/stream/events` (SSE live pipeline feed)
- `POST /api/v1/chat` (SSE streaming guarded analyst chat)

---

## Documentation
- [PRD.md](PRD.md) — Product Requirements Document
- [SRS.md](SRS.md) — Software Requirements Specification
- [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md) — System Architecture & Milestones
- [RESEARCH.md](RESEARCH.md) — Experimentation, Dataset & Benchmark Findings
- [SECURITY.md](SECURITY.md) — Security Controls & Threat Mitigation
- [docs/benchmark_results.md](docs/benchmark_results.md) — 4-Way Strategy Benchmark Table
- [docs/video_study_notes.md](docs/video_study_notes.md) — Video & Watch-Spot Study Notes
- [docs/process_log.md](docs/process_log.md) — Engineering & Iteration Log
