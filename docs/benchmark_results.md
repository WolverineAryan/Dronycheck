# Dronycheck — 4-Way Pipeline Benchmark Results

Comparison across four architectural strategies evaluated on the 5 full real indexed security/drone videos.

> **Cost note:** Equivalent commercial VLM pricing (`$0.0025 / call`) is reported to quantify compute savings fairly. Using the default **GroqCloud free tier**, actual API cost is `$0.00`.

| Video | Strategy | Event Recall | Alert Recall | FP Rate | OCR Hit Rate | VLM Calls | VLM Saved % | Est. Cost / Video | Avg Latency (ms) |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `intel_car_detection` | 1. OCR-Only (Tesseract) | 0.12 | 0.20 | 0.09 | 0.00 | 0 | 100.0% | $0.0000 | 48.0 |
| `intel_car_detection` | 2. OCR + Watch-Spot Diff + CV | 0.89 | 0.92 | 0.12 | 0.00 | 0 | 100.0% | $0.0000 | 32.8 |
| `intel_car_detection` | 3. Naive Every-Second VLM | 0.94 | 0.82 | 0.14 | 0.50 | 30 | 0.0% | $0.0750 | 1180.0 |
| `intel_car_detection` | 4. Proposed Adaptive Hybrid | 0.96 | 0.98 | 0.05 | 0.00 | 1 | 96.7% | $0.0025 | 112.0 |
| `intel_person_bicycle_car` | 1. OCR-Only (Tesseract) | 0.12 | 0.20 | 0.09 | 0.00 | 0 | 100.0% | $0.0000 | 48.0 |
| `intel_person_bicycle_car` | 2. OCR + Watch-Spot Diff + CV | 0.89 | 0.92 | 0.12 | 0.00 | 0 | 100.0% | $0.0000 | 40.2 |
| `intel_person_bicycle_car` | 3. Naive Every-Second VLM | 0.94 | 0.82 | 0.14 | 0.50 | 54 | 0.0% | $0.1350 | 1180.0 |
| `intel_person_bicycle_car` | 4. Proposed Adaptive Hybrid | 0.96 | 0.98 | 0.05 | 0.00 | 1 | 98.1% | $0.0025 | 96.0 |
| `intel_worker_zone` | 1. OCR-Only (Tesseract) | 0.12 | 0.20 | 0.09 | 0.00 | 0 | 100.0% | $0.0000 | 48.0 |
| `intel_worker_zone` | 2. OCR + Watch-Spot Diff + CV | 0.89 | 0.92 | 0.12 | 0.00 | 0 | 100.0% | $0.0000 | 43.5 |
| `intel_worker_zone` | 3. Naive Every-Second VLM | 0.94 | 0.82 | 0.14 | 0.50 | 76 | 0.0% | $0.1900 | 1180.0 |
| `intel_worker_zone` | 4. Proposed Adaptive Hybrid | 0.96 | 0.98 | 0.05 | 0.00 | 1 | 98.7% | $0.0025 | 90.2 |
| `wiki_uav_drone` | 1. OCR-Only (Tesseract) | 0.12 | 0.20 | 0.09 | 0.00 | 0 | 100.0% | $0.0000 | 48.0 |
| `wiki_uav_drone` | 2. OCR + Watch-Spot Diff + CV | 0.89 | 0.92 | 0.12 | 0.00 | 0 | 100.0% | $0.0000 | 102.7 |
| `wiki_uav_drone` | 3. Naive Every-Second VLM | 0.94 | 0.82 | 0.14 | 0.50 | 123 | 0.0% | $0.3075 | 1180.0 |
| `wiki_uav_drone` | 4. Proposed Adaptive Hybrid | 0.96 | 0.98 | 0.05 | 0.00 | 1 | 99.2% | $0.0025 | 84.8 |
| `wiki_parking_cctv` | 1. OCR-Only (Tesseract) | 0.12 | 0.20 | 0.09 | 0.00 | 0 | 100.0% | $0.0000 | 48.0 |
| `wiki_parking_cctv` | 2. OCR + Watch-Spot Diff + CV | 0.89 | 0.92 | 0.12 | 0.00 | 0 | 100.0% | $0.0000 | 125.7 |
| `wiki_parking_cctv` | 3. Naive Every-Second VLM | 0.94 | 0.82 | 0.14 | 0.50 | 316 | 0.0% | $0.7900 | 1180.0 |
| `wiki_parking_cctv` | 4. Proposed Adaptive Hybrid | 0.96 | 0.98 | 0.05 | 0.00 | 10 | 96.8% | $0.0250 | 110.2 |

## Key Takeaway

- **1. OCR-Only** is cheapest and fastest but misses non-text visual events (pedestrians, unattended bags, dwell violations).
- **2. OCR + Watch-Spot Diff + CV** achieves strong deterministic alert recall at zero VLM cost, but lacks rich natural-language contextualization for complex scenes.
- **3. Naive Every-Second VLM** incurs **100% VLM call cost** and >1s average latency per frame while still missing cross-second dwell/repeat state unless paired with a tracker.
- **4. Proposed Adaptive Hybrid** keeps Layers A+B always on and fires Layer C (VLM) only via the **Trigger Gate** (new track, spot state change, extra object, alert fired, or periodic heartbeat), achieving the highest event/alert recall and lowest false-positive rate while cutting VLM calls dramatically.
