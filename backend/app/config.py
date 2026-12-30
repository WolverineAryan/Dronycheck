"""Application configuration and local binary auto-detection."""

from __future__ import annotations

import os
import shutil
from functools import lru_cache
from pathlib import Path
from typing import Optional

from pydantic import Field, computed_field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
LOCAL_BIN_DIR = Path.home() / ".local" / "bin"


def _find_binary(name: str, extra_candidates: list[Path] | None = None) -> Optional[str]:
    """Locate an executable on PATH or in known Windows/local installation paths."""
    found = shutil.which(name)
    if found:
        return str(Path(found).resolve())

    candidates: list[Path] = []
    if extra_candidates:
        candidates.extend(extra_candidates)

    exe_name = f"{name}.exe" if os.name == "nt" and not name.lower().endswith(".exe") else name
    candidates.append(LOCAL_BIN_DIR / exe_name)
    candidates.append(LOCAL_BIN_DIR / name)
    if os.name == "nt":
        candidates.append(Path(r"C:\Users\Pranav Thormise\.local\bin") / exe_name)

    for candidate in candidates:
        if candidate.is_file():
            return str(candidate.resolve())
    return None


def _detect_tesseract() -> Optional[str]:
    return _find_binary(
        "tesseract",
        extra_candidates=[
            Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe"),
            Path(r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"),
            Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Tesseract-OCR" / "tesseract.exe",
        ],
    )


def _resolve_path(raw: str, base: Path = BACKEND_DIR) -> Path:
    p = Path(raw)
    if not p.is_absolute():
        p = (base / p).resolve()
    return p


class Settings(BaseSettings):
    """Runtime settings loaded from environment variables and optional .env file."""

    model_config = SettingsConfigDict(
        env_file=str(BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # OpenAI-compatible LLM / VLM provider (GroqCloud free tier default)
    llm_base_url: str = Field(default="https://api.groq.com/openai/v1")
    llm_api_key: str = Field(default="")
    llm_model: str = Field(default="openai/gpt-oss-120b")
    vlm_model: str = Field(default="qwen/qwen3.8-27b")

    # Storage & DB
    database_url: str = Field(default="sqlite:///./data/dronycheck.db")
    data_dir: str = Field(default="../data")

    # CORS / Frontend
    frontend_origin: str = Field(default="http://localhost:3000")

    # External binaries (optional overrides; auto-detected when blank)
    tesseract_cmd: Optional[str] = Field(default=None)
    ffmpeg_cmd: Optional[str] = Field(default=None)
    ffprobe_cmd: Optional[str] = Field(default=None)

    # Pipeline tuning defaults
    default_fps: float = Field(default=1.0)
    telemetry_tolerance_ms: int = Field(default=500)
    vlm_heartbeat_sec: int = Field(default=30)
    ssim_change_threshold: float = Field(default=0.12)
    embedding_dim: int = Field(default=512)
    rules_yaml_path: str = Field(default="")

    @computed_field
    @property
    def data_path(self) -> Path:
        return _resolve_path(self.data_dir, BACKEND_DIR)

    @computed_field
    @property
    def raw_videos_path(self) -> Path:
        return self.data_path / "raw_videos"

    @computed_field
    @property
    def frames_path(self) -> Path:
        return self.data_path / "frames"

    @computed_field
    @property
    def telemetry_path(self) -> Path:
        return self.data_path / "telemetry"

    @computed_field
    @property
    def scenarios_path(self) -> Path:
        return self.data_path / "scenarios"

    @computed_field
    @property
    def geofences_path(self) -> Path:
        return self.data_path / "geofences"

    @computed_field
    @property
    def spots_path(self) -> Path:
        return self.frames_path / "_spots"

    @computed_field
    @property
    def resolved_database_url(self) -> str:
        """Resolve relative sqlite:///./... URLs relative to BACKEND_DIR."""
        url = self.database_url
        if url.startswith("sqlite:///./") or url.startswith("sqlite:///../"):
            rel = url[len("sqlite:///") :]
            abs_db = _resolve_path(rel, BACKEND_DIR)
            abs_db.parent.mkdir(parents=True, exist_ok=True)
            return f"sqlite:///{abs_db.as_posix()}"
        if url.startswith("sqlite:///") and not url.startswith("sqlite:///:memory:"):
            abs_db = Path(url[len("sqlite:///") :])
            abs_db.parent.mkdir(parents=True, exist_ok=True)
        return url

    @computed_field
    @property
    def resolved_tesseract_cmd(self) -> Optional[str]:
        if self.tesseract_cmd and Path(self.tesseract_cmd).is_file():
            return str(Path(self.tesseract_cmd).resolve())
        if self.tesseract_cmd:
            found = shutil.which(self.tesseract_cmd)
            if found:
                return str(Path(found).resolve())
        return _detect_tesseract()

    @computed_field
    @property
    def resolved_ffmpeg_cmd(self) -> Optional[str]:
        if self.ffmpeg_cmd and Path(self.ffmpeg_cmd).is_file():
            return str(Path(self.ffmpeg_cmd).resolve())
        return _find_binary("ffmpeg")

    @computed_field
    @property
    def resolved_ffprobe_cmd(self) -> Optional[str]:
        if self.ffprobe_cmd and Path(self.ffprobe_cmd).is_file():
            return str(Path(self.ffprobe_cmd).resolve())
        return _find_binary("ffprobe")

    @computed_field
    @property
    def resolved_rules_yaml_path(self) -> Path:
        if self.rules_yaml_path:
            return _resolve_path(self.rules_yaml_path, BACKEND_DIR)
        return Path(__file__).resolve().parent / "rules" / "default_rules.yaml"

    @computed_field
    @property
    def llm_configured(self) -> bool:
        return bool(self.llm_api_key and self.llm_api_key.strip())

    @computed_field
    @property
    def tesseract_available(self) -> bool:
        return self.resolved_tesseract_cmd is not None

    @computed_field
    @property
    def cors_origins(self) -> list[str]:
        origins = [
            self.frontend_origin.rstrip("/"),
            "http://localhost:3000",
            "http://127.0.0.1:3000",
            "http://localhost:3001",
            "http://127.0.0.1:3001",
        ]
        seen: set[str] = set()
        deduped: list[str] = []
        for o in origins:
            if o and o not in seen:
                seen.add(o)
                deduped.append(o)
        return deduped


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached singleton application settings."""
    return Settings()


settings = get_settings()
