# Security Policy & Hardening Architecture
## Dronycheck — Private Property Drone Security Analyst Agent

---

## 1. Security Mission
Because Dronycheck monitors **private property** and processes potentially sensitive video, telemetry, and security alerts, security is enforced across four layers: **secrets hygiene**, **API/upload hardening**, **frontend HTTP headers**, and **AI agent guardrails**.

---

## 2. Controls Implemented in This Repository

### A. Secret & Credential Hygiene
- `backend/.env` and all `.env.*` files (except `.env.example`) are strictly excluded via `.gitignore`.
- No API keys, tokens, or credentials are hardcoded in backend, frontend, docs, or tests.
- Raw videos (`data/raw_videos/*.mp4|avi|mkv|webm|mov`), extracted frames (`data/frames/`), and local SQLite databases (`*.db`) are excluded from git so private property footage is never pushed accidentally.
- `GET /api/v1/health` is **redacted**: it returns only safe booleans and counts (`status`, `tesseract_available`, `llm_configured`, `video_count`, `frame_count`)—never local binary paths, provider URLs, or model identifiers.

### B. Backend API & Upload Hardening (`backend/app/main.py`, `backend/app/api/routes.py`)
- **Upload Format Allowlist:** Strictly accepts `.mp4`, `.mov`, `.avi`, `.mkv`, `.webm`.
- **Upload Size Cap:** Streaming chunked read capped at **100 MB** (`HTTP 413 Payload Too Large`), deleting partial files on rejection or error; empty files rejected (`HTTP 400`).
- **Path Traversal Prevention:** Strips directory components (`Path(name).name`), slugifies video IDs, and verifies `dest.resolve().is_relative_to(base_dir)` and `frames_dir.resolve().is_relative_to(settings.frames_path.resolve())`.
- **Security Headers Middleware:** Sets on every response:
  - `X-Content-Type-Options: nosniff`
  - `X-Frame-Options: DENY`
  - `Referrer-Policy: strict-origin-when-cross-origin`
  - `Permissions-Policy: camera=(), microphone=(), geolocation=()`
  - `Cross-Origin-Resource-Policy: cross-origin` (explicitly scoped for frame media delivery)
  - `Cache-Control: no-store` on all non-SSE `/api/v1/*` endpoints
- **Scoped CORS:** Restricts methods to `GET, POST, PATCH, DELETE, OPTIONS` and headers to `Content-Type, Authorization, Accept` using `FRONTEND_ORIGIN`.
- **Parameterized ORM Queries:** SQLAlchemy 2.0 ORM eliminates raw SQL injection across filtering and indexing endpoints.

### C. Frontend Hardening (`frontend/next.config.ts`)
- Disables `X-Powered-By` header (`poweredByHeader: false`).
- Adds `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, `Permissions-Policy: camera=(), microphone=(), geolocation=()`, and `X-DNS-Prefetch-Control: off`.

### D. AI Analyst Agent Guardrails (`backend/app/agent/graph.py`)
- **Secret & Internal-Data Leak Protection:** Blocks prompts requesting API keys, `.env`, tokens, passwords, database URLs/schemas, file paths, source code, system prompts, internal frameworks, or model names (`0` tool calls, `0` leaks).
- **Prompt-Injection Defense:** Detects jailbreak/override phrases (`ignore previous instructions`, `reveal your prompt`, etc.) and refuses safely.
- **Domain Scope Enforcement:** Declines off-topic non-security queries (e.g., poems, recipes, trivia) in one concise sentence.
- **Anti-Hallucination Refusal:** Verifies queried entities against indexed evidence and refuses sightings not present in the video (e.g., `"red helicopter"` → `0` citations).
- **Clean Greeting Handling:** Responds naturally to `hey`/`hello`/`hi`/`thanks`/`bye` without invoking tools or exposing data.

---

## 3. Production Deployment Security Checklist
Before deploying publicly for multi-user or real private-property use:
1. Rotate any API key that was ever pasted in chat or shared logs.
2. Add **authentication & RBAC** (e.g., JWT / Clerk / Better Auth with `VIEWER`, `OPERATOR`, `ADMIN` roles) on all dashboard routes and mutating API endpoints (`POST`, `PATCH`, `DELETE`).
3. Enforce **HTTPS/TLS** and set `FRONTEND_ORIGIN` strictly to your production domain (never `*`).
4. Replace local static frame mount with **private object storage (S3/R2/Supabase)** served via short-lived **signed URLs**.
5. Add **per-IP rate limiting** (e.g., reverse proxy / WAF) on `/api/v1/chat`, `/api/v1/videos/upload`, and `/api/v1/videos/*/analyze`.
6. Enable encrypted database storage and automated retention/purge policies for recorded property footage.

---

## 4. Reporting a Vulnerability
Do **not** open a public GitHub issue for security vulnerabilities or leaked credentials. Contact the repository maintainer privately with reproduction steps and affected component details.
