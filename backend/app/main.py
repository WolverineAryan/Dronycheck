"""FastAPI application entrypoint for Dronycheck — Drone Security Analyst Agent."""

from __future__ import annotations

import logging
import os
import shutil
import tarfile
import tempfile
from contextlib import asynccontextmanager
from pathlib import Path

import httpx

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.api import router as api_router
from app.api.deps import get_repository
from app.config import settings

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
logger = logging.getLogger(__name__)


def _maybe_restore_seed_bundle(repo) -> None:
    url = os.environ.get("SEED_BUNDLE_URL", "").strip()
    if not url or repo.count_videos() > 0:
        return
    if not (url.startswith("https://") or url.startswith("http://")):
        logger.warning("Ignoring invalid SEED_BUNDLE_URL scheme")
        return

    logger.info("Downloading seed bundle from SEED_BUNDLE_URL...")
    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(suffix=".tar.gz", delete=False) as tmp:
            tmp_path = Path(tmp.name)
            with httpx.stream("GET", url, follow_redirects=True, timeout=180.0) as resp:
                resp.raise_for_status()
                for chunk in resp.iter_bytes(chunk_size=1024 * 1024):
                    tmp.write(chunk)

        db_target = None
        if settings.resolved_database_url.startswith("sqlite:///"):
            db_target = Path(settings.resolved_database_url[len("sqlite:///") :]).resolve()
            db_target.parent.mkdir(parents=True, exist_ok=True)

        frames_root = settings.frames_path.resolve()
        frames_root.mkdir(parents=True, exist_ok=True)

        with tarfile.open(tmp_path, "r:gz") as tf:
            for member in tf.getmembers():
                if not member.isfile():
                    continue
                name = member.name.replace("\\", "/").lstrip("./")
                if ".." in Path(name).parts:
                    continue
                if name == "dronycheck.db" and db_target is not None:
                    src = tf.extractfile(member)
                    if src:
                        with src, db_target.open("wb") as out:
                            shutil.copyfileobj(src, out)
                elif name.startswith("frames/"):
                    rel = name[len("frames/") :]
                    dest = (frames_root / rel).resolve()
                    if not dest.is_relative_to(frames_root):
                        continue
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    src = tf.extractfile(member)
                    if src:
                        with src, dest.open("wb") as out:
                            shutil.copyfileobj(src, out)

        repo.init_db()
        logger.info(
            "Seed bundle restored: %d videos, %d frames.",
            repo.count_videos(),
            repo.count_frames(),
        )
    except Exception as exc:
        logger.warning("Seed bundle restore failed: %s", exc)
    finally:
        if tmp_path is not None:
            tmp_path.unlink(missing_ok=True)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Ensure static frames directory exists
    settings.frames_path.mkdir(parents=True, exist_ok=True)
    settings.spots_path.mkdir(parents=True, exist_ok=True)
    settings.raw_videos_path.mkdir(parents=True, exist_ok=True)

    # Init DB & restore optional pre-indexed demo bundle before fallback seeding
    repo = get_repository()
    repo.init_db()
    _maybe_restore_seed_bundle(repo)

    if not repo.list_rules():
        try:
            from app.rules.engine import load_rules_yaml

            rules = load_rules_yaml(settings.resolved_rules_yaml_path)
            if rules:
                repo.seed_default_rules(rules)
            else:
                _seed_builtin_rules(repo)
        except Exception:
            _seed_builtin_rules(repo)

    if repo.count_videos() == 0:
        try:
            from scripts.seed_demo import seed_all

            logger.info("Database is empty; auto-seeding demo scenarios and manifest videos...")
            await seed_all(repo=repo)
        except Exception as exc:
            logger.warning("Auto-seed skipped or partially failed: %s", exc)

    yield


def _seed_builtin_rules(repo) -> None:
    repo.seed_default_rules(
        [
            {
                "name": "After-Hours Loitering",
                "description": "Person dwelling >=30s between 22:00 and 05:00.",
                "severity": "HIGH",
                "object_classes": ["person"],
                "time_window_start": "22:00",
                "time_window_end": "05:00",
                "min_dwell_sec": 30,
                "cooldown_sec": 60,
                "recommended_action": "Dispatch guard to verify authorization and inspect main gate.",
            },
            {
                "name": "Repeat Vehicle Entry",
                "description": "Same vehicle enters a monitored watch spot >=2 times.",
                "severity": "MEDIUM",
                "object_classes": ["truck", "car", "vehicle", "van"],
                "min_repeats": 2,
                "cooldown_sec": 30,
                "recommended_action": "Verify vehicle authorization against visitor log.",
            },
            {
                "name": "Unattended / Extra Object",
                "description": "Unexpected object persisting >=10s compared to watch-spot baseline.",
                "severity": "HIGH",
                "extra_object_flag": True,
                "min_dwell_sec": 10,
                "cooldown_sec": 45,
                "recommended_action": "Inspect unattended item immediately following safety protocol.",
            },
            {
                "name": "Restricted Perimeter Breach",
                "description": "Person detected in perimeter_north restricted zone.",
                "severity": "CRITICAL",
                "zone_ids": ["perimeter_north"],
                "object_classes": ["person"],
                "cooldown_sec": 30,
                "recommended_action": "Trigger immediate perimeter breach response.",
            },
            {
                "name": "OCR Watchlist Keyword",
                "description": "OCR detected restricted/security watchlist token.",
                "severity": "MEDIUM",
                "ocr_keywords": ["RESTRICTED", "UNAUTHORIZED", "ALERT", "TRESPASS"],
                "cooldown_sec": 60,
                "recommended_action": "Inspect frame HUD and verify zone access.",
            },
        ]
    )


app = FastAPI(
    title="Dronycheck — Drone Security Analyst Agent",
    version="1.0.0",
    description="1-FPS adaptive hybrid drone security analytics API (Tesseract OCR + Watch-Spot Continuity + Groq VLM + Grounded Investigator Agent).",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization", "Accept"],
)


@app.middleware("http")
async def add_security_headers(request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    response.headers["Cross-Origin-Resource-Policy"] = "cross-origin"
    if request.url.path.startswith("/api/v1/") and not request.url.path.startswith("/api/v1/stream/"):
        response.headers.setdefault("Cache-Control", "no-store")
    return response

settings.frames_path.mkdir(parents=True, exist_ok=True)
app.mount("/static/frames", StaticFiles(directory=str(settings.frames_path)), name="frames")

app.include_router(api_router)


@app.get("/")
def root() -> dict[str, str]:
    return {
        "service": "Dronycheck — Drone Security Analyst Agent",
        "docs": "/docs",
        "health": "/api/v1/health",
    }
