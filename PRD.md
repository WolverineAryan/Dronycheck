# Product Requirements Document (PRD)
## Dronycheck — Private Property Drone Security Analyst Agent

---

## 1. Product Purpose & Vision
Property owners and facility managers operating docked autonomous drones or fixed security cameras cannot watch hours of raw footage continuously. **Dronycheck** acts as an always-on **private-property security analyst agent** that watches the video and telemetry feed frame by frame (1 FPS), recognizes **unwanted visitors** or **unwanted actions** inside user-defined watch spots, **alerts the property admin immediately**, explains **why** in plain single-line English, and recommends a concrete **action**.

---

## 2. Target Users
- **Private Property Owner / Homeowner:** Wants instant awareness of unexpected visitors, repeat vehicles, loitering, or unattended objects, plus a clear action to take—without scrubbing hours of video.
- **Security Operations (SOC) Admin:** Needs real-time prioritized alerts with baseline-vs-current evidence, one-click acknowledge/resolve workflows, and instant search across past hours by time, spot, object, or text.
- **System Administrator:** Needs configurable watch spots, plain-English monitoring intent per spot, dynamic alert rules, and strict security/privacy controls.

---

## 3. Core Requirements

1. **Full Video Decomposition & Telemetry Sync (1 FPS)**
   - Ingest any real video (`MP4`, `WebM`, `MOV`) and convert it into 1 frame per second with aligned telemetry (`timestamp`, `zone`, `lat`, `lon`, `altitude`, `heading`, `battery`).
2. **Watch-Spot Continuity & Perception**
   - Allow operators to draw fixed **Box/Polygon** watch spots over sensitive property areas (e.g., gate, parking row, doorway, perimeter), pick a clear baseline frame, and specify monitoring intent.
   - Combine **Tesseract OCR**, **motion/object tracking + baseline SSIM diff**, and **trigger-gated Vision AI** to track who arrived, left, stayed too long, returned repeatedly, or left an extra/unattended object.
3. **Real-Time Admin Alerts & Recommended Actions**
   - Evaluate configurable security rules (after-hours loitering `22:00–05:00`, repeat vehicle entry, unattended/extra object, restricted-zone breach, OCR watchlist keyword).
   - Deliver immediate admin alerts via SSE with **plain-English single-line reasoning**, visual evidence, severity, and a clear recommended action.
4. **Frame-by-Frame Hybrid Index**
   - Index every frame with structured metadata (time, spot, object class, OCR text) and normalized vector embeddings for fast natural-language and structured retrieval.
5. **Concise, Guarded Analyst Assistant**
   - Provide a 1-line AI video summary per feed.
   - Answer follow-up questions concisely with clickable timestamp citations, greet naturally on `hey`/`hello`/`hi`, refuse off-topic requests, refuse hallucinated sightings absent from evidence, and never leak internal configuration or secrets.
6. **Production Dashboard**
   - Minimalist neumorphic **60-30-10** shadcn/ui interface with a **single global video selector** in the top navbar and 6 focused views: `Overview`, `Studio`, `Replay`, `Alerts`, `Index`, and `Rules`.

---

## 4. Non-Goals (Out of Scope for v1)
- Multi-tenant enterprise billing/SSO/RBAC (documented for Phase 2).
- Live hardware RTSP/WebRTC drone docking control (simulated companion telemetry paired with real video footage).
- Unrelated general-purpose chatbot capabilities.

---

## 5. Success Metrics
- **Frame Coverage:** `100%` of live DB frames backed by real extracted video images (`599 / 599` across 5 real videos).
- **VLM Efficiency:** Trigger gating cuts Vision AI calls by **~96.8%** on the 5m 17s `wiki_parking_cctv` feed (`10 / 316` calls).
- **Grounding & Safety:** Zero fabricated sightings on adversarial checks (e.g., `"red helicopter"` refused with `0` citations) and zero internal config/secret leaks.
- **Clarity:** Plain single-line reasoning on every alert and 1-sentence executive summaries per video.
