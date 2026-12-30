# Video Study Notes — Dronycheck Dataset

All videos listed below were actually downloaded (or locally synthesized in the explicit case of `synthetic_hud_test`), verified via `ffprobe.exe`, and extracted at **1 FPS** into `data/frames/<video_id>/frame_%05d.jpg` (scaled `min(960,iw):-2`, JPEG `-q:v 4`) plus lightweight WebP thumbnails (`data/frames/<video_id>/thumbs/frame_%05d.webp`, max width 320px).

Companion telemetry files (`data/telemetry/<video_id>.jsonl`) are **synthetic companion telemetry** generated solely to demonstrate ±500 ms telemetry alignment, geofence lookup, and drone HUD rendering. They are explicitly flagged with `"is_synthetic_telemetry": true`.

---

## Summary Table

| Slot | `video_id` | Source & License | Duration | Resolution | Codec / FPS | Frames (1 FPS) | Size | Category |
| ---: | :--- | :--- | ---: | :---: | :---: | ---: | ---: | :--- |
| 1 | `intel_car_detection` | Intel IoT DevKit (`CC BY 4.0`) | 30.16s | 768×432 | `h264` / 12.5 fps | 30 | 2.68 MB | Vehicle / Parking |
| 2 | `intel_person_bicycle_car` | Intel IoT DevKit (`CC BY 4.0`) | 53.92s | 768×432 | `h264` / 12.0 fps | 54 | 5.75 MB | Multi-Class Gate |
| 3 | `intel_worker_zone` | Intel IoT DevKit (`CC BY 4.0`) | 75.88s | 1920×1080 | `h264` / 59.94 fps | 76 | 12.01 MB | Restricted Work Bay |
| 4 | `wiki_parking_cctv` | Wikimedia Commons (`Public domain`) | 316.71s (5m 17s) | 1920×1080 | `vp9` / 30.0 fps | 316 | 64.59 MB | Parking Lot CCTV |
| 5 | `wiki_uav_drone` | Wikimedia Commons (`CC BY 3.0`) | 123.14s (2m 03s) | 1280×720 | `vp9` / 25.0 fps | 123 | 37.29 MB | Aerial UAV Drone |
| Bonus | `wiki_jalan_traffic` | Wikimedia Commons (`CC BY-SA 4.0`) | 10.50s | 1920×1080 | `vp9` / 30.01 fps | 10 | 3.80 MB | Multi-Lane Traffic |
| Test | `synthetic_hud_test` | Local `ffmpeg` synthetic (`CC0`) | 30.00s | 960×540 | `h264` / 10.0 fps | 30 | 50.8 KB | Automated HUD/OCR Test |
| 6–10 | `unseen_*_06..10` | Stubbed (`planned_unseen_test`) | — | — | — | — | — | Blind Generalization |

> **Honest Duration Note:** Only `wiki_parking_cctv` (5m 17s) reaches the 5–8 min target window directly from an open, direct-downloadable public source. `wiki_uav_drone` is 2m 03s, and the three Intel IoT DevKit benchmark clips range from 30s to 76s. Exact durations above match `ffprobe` output.

---

## Per-Video Study Observations

### 1. `intel_car_detection` (Slot 1)
- **Source URL:** `https://raw.githubusercontent.com/intel-iot-devkit/sample-videos/master/car-detection.mp4`
- **License:** CC BY 4.0 (Intel IoT DevKit)
- **Specs:** 30.16s, 768×432, H.264, 12.5 fps, 30 extracted 1-FPS frames.
- **Visual Study:** Overhead downward-facing camera looking at painted asphalt parking stalls. Early frame (`frame_00001.jpg`) is completely empty gray pavement with crisp white stall lines, making it an ideal clean baseline; vehicles enter briefly from the edges (`frame_00005.jpg`).
- **Recommended Watch Spot:** `ws_garage_lane` — `[[0.10, 0.25], [0.90, 0.25], [0.90, 0.90], [0.10, 0.90]]`
- **Baseline Frame Sec:** `0`
- **Monitoring Intent:** Track vehicles entering, dwelling, and exiting the roadway/garage approach zone.
- **OCR Observations:** No burned-in CCTV HUD timestamp or camera ID. Low scene text density; suitable as a control clip showing that Layer A OCR returns sparse hits on clean overhead asphalt while Layer B/SSIM diff reliably catches vehicles.

### 2. `intel_person_bicycle_car` (Slot 2)
- **Source URL:** `https://raw.githubusercontent.com/intel-iot-devkit/sample-videos/master/person-bicycle-car-detection.mp4`
- **License:** CC BY 4.0 (Intel IoT DevKit)
- **Specs:** 53.92s, 768×432, H.264, 12.0 fps, 54 extracted 1-FPS frames.
- **Visual Study:** High-angle static overhead view of diagonal painted parking markings and a circular storm drain grate. Empty baseline at `sec=0`, with intermittent vehicles/cyclists/pedestrians traversing (`frame_00020.jpg` shows a white sedan entering from the left border).
- **Recommended Watch Spot:** `ws_gate_approach` — `[[0.12, 0.28], [0.88, 0.28], [0.88, 0.92], [0.12, 0.92]]`
- **Baseline Frame Sec:** `0`
- **Monitoring Intent:** Detect mixed pedestrian, cyclist, and vehicle traffic passing a monitored gate/approach zone.
- **OCR Observations:** No burned-in HUD overlay. Clean test case for false-positive suppression during empty frames (most seconds remain static asphalt).

### 3. `intel_worker_zone` (Slot 3)
- **Source URL:** `https://raw.githubusercontent.com/intel-iot-devkit/sample-videos/master/worker-zone-detection.mp4`
- **License:** CC BY 4.0 (Intel IoT DevKit)
- **Specs:** 75.88s, 1920×1080, H.264, 59.94 fps, 76 extracted 1-FPS frames (downscaled to 960×540).
- **Visual Study:** Elevated indoor warehouse bay with **literal floor-taped grid watch spots** (red tape squares and yellow/black hazard diagonal stripe). `frame_00001.jpg` is empty; `frame_00025.jpg` clearly shows a worker wearing a high-visibility orange vest and yellow hard hat standing inside the restricted zone.
- **Recommended Watch Spot:** `ws_restricted_workbay` — `[[0.18, 0.22], [0.82, 0.22], [0.82, 0.88], [0.18, 0.88]]`
- **Baseline Frame Sec:** `0`
- **Monitoring Intent:** Monitor personnel entering restricted loading/work bays, dwelling inside safety zones, and leaving equipment.
- **OCR Observations:** Crisp 1080p elevated optics, no burned-in timestamp HUD. Ideal visual demo for polygon Watch-Spot masking and SSIM diff heat/comparison cards.

### 4. `wiki_parking_cctv` (Slot 4 — Long Real CCTV Clip)
- **Source URL:** `https://upload.wikimedia.org/wikipedia/commons/1/14/BLK-HDPTZ12_Security_Camera_Parking_Lot_Surveillance_Video.webm`
- **License:** Public domain (automated CCTV capture, Wikimedia Commons)
- **Specs:** 316.71s (5m 17s), 1920×1080, VP9, 30.0 fps, 316 extracted 1-FPS frames (downscaled to 960×540).
- **Visual Study:** High-value real-world parking lot security camera feed showing multiple rows of parked passenger cars, handicap signs, utility vans, and white box trucks in the rear drive aisle (`frame_00005.jpg`, `frame_00150.jpg`). Includes subtle semi-transparent bottom-right camera OSD (`ID:001`).
- **Recommended Watch Spot:** `ws_parking_lot_center` — `[[0.15, 0.35], [0.85, 0.35], [0.85, 0.85], [0.15, 0.85]]`
- **Baseline Frame Sec:** `2`
- **Monitoring Intent:** Long-duration (5+ min) real parking lot CCTV surveillance: vehicle movements, parked state continuity, and PTZ camera shifts.
- **OCR Observations:** Contains burned-in large block OSD text (`ID:001`) at bottom-right; good test for OCR preprocessing (CLAHE/adaptive threshold) against translucent overlays over vehicles.

### 5. `wiki_uav_drone` (Slot 5 — Aerial UAV Drone Footage)
- **Source URL:** `https://upload.wikimedia.org/wikipedia/commons/5/5b/Photodrones_UAV_drone_Showreel.webm`
- **License:** CC BY 3.0 (Wikimedia Commons)
- **Specs:** 123.14s (2m 03s), 1280×720, VP9, 25.0 fps, 123 extracted 1-FPS frames (downscaled to 960×540).
- **Visual Study:** True aerial UAV footage with dynamic altitude, panning, and scene cuts (`frame_00010.jpg` shows an elevated desert-like track with a parked vehicle and several people walking along tire tracks).
- **Recommended Watch Spot:** `ws_aerial_center` — `[[0.20, 0.25], [0.80, 0.25], [0.80, 0.80], [0.20, 0.80]]`
- **Baseline Frame Sec:** `5`
- **Monitoring Intent:** Evaluate aerial drone perspective shifts, motion robustness, and adaptive VLM trigger gating / rate-limit pacing on changing UAV frames.
- **OCR Observations:** Clean aerial imagery without persistent security HUD. High inter-frame SSIM change stresses trigger gating budgets.

### Bonus: `wiki_jalan_traffic`
- **Source URL:** `https://upload.wikimedia.org/wikipedia/commons/6/66/Jalan_Kuching_traffic%2C_Kuala_Lumpur_%28240110%29.webm`
- **License:** CC BY-SA 4.0 (Wikimedia Commons)
- **Specs:** 10.50s, 1920×1080, VP9, 30.01 fps, 10 extracted 1-FPS frames.
- **Visual Study:** Elevated overpass view of dense multi-lane highway traffic plus adjacent roadside parking bays (`frame_00005.jpg` includes white box trucks, vans, sedans, signage).
- **Recommended Watch Spot:** `ws_road_lanes` — `[[0.08, 0.40], [0.92, 0.40], [0.92, 0.90], [0.08, 0.90]]`
- **Baseline Frame Sec:** `0`
- **OCR Observations:** Good short throughput test with crisp daytime contrast; vehicles move too fast/small for reliable plate OCR at 960px width.

### Synthetic Verification Clip: `synthetic_hud_test`
- **Source:** Generated locally via `ffmpeg` (`lavfi` color inputs + `drawbox` + `drawtext` + animated `overlay`).
- **Specs:** 30.00s, 960×540, H.264, 10.0 fps, 30 extracted 1-FPS frames (`50,798` bytes).
- **Visual Study:** Verified at `frame_00012.jpg` (`t=11s`): crisp black top HUD bar with white Consolas text (`CAM01 2026-12-30 00:01:11  ALT:18.0m  ZONE:MAIN_GATE  PLATE:CA7TRK942`), green `WATCH SPOT: MAIN_GATE` box containing a moving blue vehicle rectangle (`t=4..13s` and repeat entry `t=18..26s`), and blue `WATCH SPOT: LOADING_BAY` box containing an amber person rectangle (`t=10..22s`).
- **Purpose:** Deterministic automated verification of 1-FPS extraction, Tesseract OCR regex extraction (timestamp, altitude, zone, plate), repeat-entry continuity (`2` visits in `MAIN_GATE`), and SSIM diff transitions.

---

## Curated Scenarios (JSON)

1. **`data/scenarios/flagship_24h.json`** (36 curated frames):
   - Repeat vehicle entry: **Blue Ford F150** entering `garage` twice (`12:00:00` and `15:40:00`)
   - Delivery van at `loading_bay` with plate OCR token **`CA 7TRK942`** (`13:20:10`)
   - Daytime pedestrian at `main_gate` (`10:12:00`)
   - Midnight loitering person at `main_gate` starting `00:01:00`, reaching **45s dwell** at `00:01:45` (tests `22:00–05:00` wrap-around rule)
   - Anti-hallucination test list: `["red helicopter", "boat", "bear", "airplane"]`
2. **`data/scenarios/emergency_breach.json`** (12 curated frames):
   - Restricted fence breach at `perimeter_north` (`02:14:10`)
   - Unattended backpack (`EXTRA_OBJECT`) dropped at `02:14:20` and persisting 15s+
   - 1 intentionally malformed telemetry packet at `sec=6` (`telemetry: null`, `telemetry_raw_malformed`) for pipeline resilience testing
   - Watchlist OCR token: `RESTRICTED`

---

## Planned Unseen Test Slots (6–10)
Slots 6–10 in `data/manifest.json` are intentionally stubbed as `"status": "planned_unseen_test"` for blind generalization evaluation (night gate, loading dock unattended parcel, perimeter fence line, rooftop equipment inspection, driveway ANPR/OCR).
