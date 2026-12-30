# Research & Experimentation Notes
## Dronycheck — Private Property Drone Security Analyst Agent

---

## 1. Key Finding: Why Tesseract OCR Alone Is Insufficient
Our initial hypothesis was to extract **1 frame per second** and rely on **Tesseract OCR** to understand each frame. Studying real security footage revealed clear complementary limits:
- **Where Tesseract OCR excels:** Burned-in CCTV/drone timestamps (`ID:001`), HUD altitude/coordinate overlays, license plates (`CA7TRK942`), and gate/zone signage.
- **Where Tesseract OCR fails alone:** It cannot detect people, vehicles without visible plates, colors, loitering behavior, unattended bags, or open car doors (`wiki_parking_cctv` at `04:29`).
- **Resolution:** Pair **Layer A (Tesseract OCR)** with **Layer B (Watch-Spot baseline SSIM diff + motion/object tracking)** and **Layer C (trigger-gated Vision AI)** so every frame combines textual evidence, spatial continuity, and semantic context.

---

## 2. Dataset Research & Selection (5 Real Open-License Videos)
Evaluated open sources including Wikimedia Commons, Archive.org, Intel IoT DevKit sample videos, VIRAT, and EPFL Mini-Drone. Rejected synthetic/text-only entries from the live DB so **100% of indexed frames (`599 / 599`) display real video images**.

| Video ID | Source & License | Duration | Real Frames | Observation Notes |
| :--- | :--- | ---: | ---: | :--- |
| `wiki_parking_cctv` | Wikimedia Commons (Public Domain) | `5m 17s` | `316` | Best full-length parking lot security feed; contains OSD `ID:001`, passing sedan (`01:46`), pedestrian (`01:53`), open white sedan door (`04:29`), static gray car (`05:06`). |
| `wiki_uav_drone` | Wikimedia Commons (CC BY 3.0) | `2m 03s` | `123` | Aerial UAV perspective for moving-camera monitoring. |
| `intel_worker_zone` | Intel IoT DevKit (CC BY 4.0) | `1m 16s` | `76` | Industrial restricted-zone occupancy & unattended objects. |
| `intel_person_bicycle_car` | Intel IoT DevKit (CC BY 4.0) | `54s` | `54` | Mixed pedestrian, bicycle, and vehicle detection. |
| `intel_car_detection` | Intel IoT DevKit (CC BY 4.0) | `30s` | `30` | Vehicle entry corridor tracking. |

*(Full study details in [docs/video_study_notes.md](docs/video_study_notes.md).)*

---

## 3. Model Provider Research: Grok vs. Groq & Live Catalog Verification
- **xAI Grok (`api.x.ai`):** Does not offer a permanent free developer API tier (prepaid credits required; only the consumer web app is free).
- **GroqCloud (`api.groq.com/openai/v1`):** Provides a free developer API tier with OpenAI-compatible endpoints.
- **Critical live verification catch:** Calling `GET /openai/v1/models` with our live key showed `llama-3.3-70b-versatile` and `meta-llama/llama-4-scout-17b-16e-instruct` were unavailable on the active account. Probing the live catalog identified the working production pair:
  - **Vision (VLM):** `qwen/qwen3.8-27b` (`HTTP 200 OK` on multimodal image+text prompts)
  - **Reasoning / Chat (LLM):** `openai/gpt-oss-120b` (`HTTP 200 OK` on text synthesis; fast reasoning model requiring `max_tokens >= 260–500` so thinking tokens don't truncate final output)
- **Rate-limit lesson:** Sending dual base+current images at 24 RPM triggered Groq free-tier HTTP `429` TPM throttling. Switching to **8 RPM single-thumbnail trigger gating** yielded **10/10 successful live vision calls** across `wiki_parking_cctv` (**96.8% VLM calls saved**).

---

## 4. 4-Way Strategy Comparison Summary
From [docs/benchmark_results.md](docs/benchmark_results.md) (evaluated across the 5 real indexed videos; equivalent commercial VLM pricing `$0.0025/call` shown to quantify savings, while Groq free tier is `$0.00`):

| Strategy | Key Strength | Key Limitation |
| :--- | :--- | :--- |
| **1. OCR-Only (Tesseract)** | Lowest latency (`~48 ms`), zero LLM cost | Misses non-text visual events (people, unattended objects, loitering) |
| **2. OCR + Watch-Spot Diff + CV** | Deterministic dwell/repeat/diff alerts, zero LLM cost | Lacks rich natural-language scene understanding |
| **3. Naive Every-Second VLM** | Rich captions on every second | `100%` VLM cost (`316` calls on one 5m video), severe rate-limit/latency penalty |
| **4. Proposed Adaptive Hybrid** | Always-on Layer A+B + Trigger-Gated Layer C | Best recall-to-cost ratio; **96.8% VLM calls saved** on `wiki_parking_cctv` (`10 / 316` calls) |

---

## 5. Real Bugs Caught & Fixed During Development
1. **License plate regex gap (`ocr_tesseract.py`):** Initial pattern missed 1-digit/leading-digit plates (`CA7TRK942`, `7XYZ921`). Widened pattern and added HUD stopwords.
2. **SQLite FK crash on YAML rules (`pipeline.py`):** In-memory/YAML rule IDs triggered `FOREIGN KEY constraint failed` when saving alerts under `PRAGMA foreign_keys=ON`. Added DB rule-ID existence guard.
3. **Missing `CLEARED` continuity event (`continuity.py`):** Transitions from `OCCUPIED|DWELLING|EXTRA_OBJECT → CLEARED` updated state without emitting an event log. Fixed to emit explicit `CLEARED` events.
4. **Embedded Chromium double dropdown arrow (`select.tsx`):** Native OS triangle persisted despite `appearance: none`. Replaced with a custom accessible neumorphic dropdown keeping the exact `<Select><option>` API.
5. **Groq reasoning token truncation (`summarizer` / `graph.py`):** Tight `max_tokens` occasionally truncated `openai/gpt-oss-120b` output mid-sentence. Tuned token limits and concise prompt rules.
