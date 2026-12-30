# Process Log — Dronycheck Data & Environment Setup

## 2026-12-30 — Initial Repository, Tooling & Dataset Curation

### 1. Git & Ignore Hygiene
- Repository `d:\Project\Dronycheck` was already initialized (`.git` present).
- Wrote `.gitignore` to exclude raw video binaries (`data/raw_videos/*.mp4|avi|mkv|webm|mov`), extracted frames/thumbnails (`data/frames/`), `.env` secrets, `backend/.venv/`, `frontend/node_modules/`, `frontend/.next/`, SQLite DBs (`*.db`), and Python caches.
- Kept `data/manifest.json`, `data/telemetry/*.jsonl`, `data/geofences/property_zones.json`, `data/scenarios/*.json`, and `docs/*.md` tracked.

### 2. Local Tool Verification & Tesseract-OCR Status
- **Verified working on this machine:**
  - `git` `2.54.0.windows.1`
  - `ffmpeg` / `ffprobe` `N-129000-g64f6bcffaf-20261117` (`C:\Users\Pranav Thormise\.local\bin`)
  - `uv` `0.11.7` (`C:\Users\Pranav Thormise\.local\bin`)
  - `python3.12` `3.12.13` (`C:\Users\Pranav Thormise\.local\bin`)
  - `yt-dlp.exe` (`C:\Users\Pranav Thormise\.local\bin`)
  - `winget` `v1.30.320` (`$env:LOCALAPPDATA\Microsoft\WindowsApps\winget.exe`)
- **Tesseract-OCR status (`NOT INSTALLED` — requires admin UAC):**
  - Not present on `PATH`, `C:\Program Files\Tesseract-OCR\tesseract.exe`, `Program Files (x86)`, or `%LOCALAPPDATA%`.
  - Attempted `winget install --id UB-Mannheim.TesseractOCR -e --accept-source-agreements --accept-package-agreements --silent`: installer `tesseract-ocr-w64-setup-5.4.0.20240606.exe` downloaded and hash-verified into `%LOCALAPPDATA%\Temp\WinGet\UB-Mannheim.TesseractOCR.5.4.0.20240606\`, then paused at `Starting package install...` because the current shell is non-elevated (`Administrator = False`) and machine-scope install requires interactive UAC approval.
  - Checked `winget install --id UB-Mannheim.TesseractOCR -e --scope user`: returned `No applicable installer found`.
  - **Resolution:** Cancelled hung winget process cleanly without attempting to bypass UAC. System runs gracefully with `tesseract_available=False` fallback until the user runs the verified installer (or `winget install --id UB-Mannheim.TesseractOCR`) interactively with admin approval.

### 3. Open-License Video Sourcing & Downloads
- Queried GitHub API (`intel-iot-devkit/sample-videos`, confirmed `CC BY 4.0`) and Wikimedia Commons API (`imageinfo` + `extmetadata` license metadata) for genuine, direct-downloadable public videos.
- Successfully downloaded **6 real videos** (5 core slots + 1 bonus urban traffic clip) via `curl.exe` and validated every file with `ffprobe.exe`:
  1. `intel_car_detection.mp4` — 30.16s, 768×432, h264, `CC BY 4.0`
  2. `intel_person_bicycle_car.mp4` — 53.92s, 768×432, h264, `CC BY 4.0`
  3. `intel_worker_zone.mp4` — 75.88s, 1920×1080, h264, `CC BY 4.0`
  4. `wiki_parking_cctv.webm` — 316.71s (5m 17s), 1920×1080, vp9, `Public domain`
  5. `wiki_uav_drone.webm` — 123.14s (2m 03s), 1280×720, vp9, `CC BY 3.0`
  6. `wiki_jalan_traffic.webm` — 10.50s, 1920×1080, vp9, `CC BY-SA 4.0` (bonus)
- Generated 1 local synthetic verification clip (`synthetic_hud_test.mp4`, 30.0s, 960×540, h264) explicitly tagged `is_synthetic: true`.
  - **Bug caught by visual inspection:** Initial `drawbox` filter used a time-dependent `x` expression evaluated once at `t=0`, hiding the moving box. Rebuilt with `ffmpeg` `overlay` inputs + `enable='between(t,...)'`, re-extracted frames/thumbnails, and visually confirmed moving blue vehicle box (`MAIN_GATE`, two visits) and amber person box (`LOADING_BAY`) alongside the crisp white HUD bar.
- Stubbed slots 6–10 in `data/manifest.json` as `"status": "planned_unseen_test"` for blind generalization evaluation.

### 4. Frame Extraction, Telemetry, Geofences & Scenarios
- Extracted **639 total 1-FPS JPEG frames** (`min(960,iw):-2`, `-q:v 4`) and **639 matching WebP thumbnails** (`min(320,iw):-2`, quality 65) across the 7 ready videos (`30 + 54 + 76 + 316 + 123 + 10 + 30`).
- Generated synthetic companion telemetry JSONLs under `data/telemetry/<video_id>.jsonl` (`sec`, `timestamp`, `lat`, `lon`, `altitude_m`, `heading_deg`, `battery_pct`, `zone_id`, `is_synthetic_telemetry: true`).
- Authored `data/geofences/property_zones.json` (`main_gate`, `garage`, `perimeter_north`, `loading_bay`), `data/scenarios/flagship_24h.json` (36 curated frames), and `data/scenarios/emergency_breach.json` (12 curated frames incl. 1 malformed telemetry packet at `sec=6`).
- Detailed per-video observations and Watch-Spot recommendations recorded in `docs/video_study_notes.md`.
