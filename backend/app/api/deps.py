"""Shared singleton dependencies for FastAPI route handlers."""

from __future__ import annotations

from functools import lru_cache
from typing import Any

from app.agent.graph import AgentOrchestrator
from app.agent.tools import AgentToolbox
from app.config import settings
from app.db.repository import Repository
from app.perception.embeddings import LocalHashEmbedder
from app.perception.ocr_tesseract import TesseractOcrEngine
from app.perception.pipeline import AnalysisPipeline
from app.perception.vlm_client import VlmClient


@lru_cache(maxsize=1)
def get_repository() -> Repository:
    repo = Repository(database_url=settings.resolved_database_url)
    repo.init_db()
    return repo


@lru_cache(maxsize=1)
def get_embedder() -> LocalHashEmbedder:
    return LocalHashEmbedder(dim=settings.embedding_dim)


@lru_cache(maxsize=1)
def get_ocr_engine() -> TesseractOcrEngine:
    return TesseractOcrEngine(tesseract_cmd=settings.resolved_tesseract_cmd)


@lru_cache(maxsize=1)
def get_vlm_client() -> VlmClient:
    return VlmClient(
        base_url=settings.llm_base_url,
        api_key=settings.llm_api_key,
        llm_model=settings.llm_model,
        vlm_model=settings.vlm_model,
    )


def get_rule_engine(repo: Repository) -> Any | None:
    """Instantiate backend-core's RuleEngine directly."""
    try:
        from app.rules.engine import RuleEngine

        return RuleEngine(repo=repo, yaml_path=settings.resolved_rules_yaml_path)
    except Exception:
        return None


def get_pipeline() -> AnalysisPipeline:
    repo = get_repository()
    return AnalysisPipeline(
        repo=repo,
        settings=settings,
        ocr_engine=get_ocr_engine(),
        vlm_client=get_vlm_client(),
        embedder=get_embedder(),
        rule_engine=get_rule_engine(repo),
    )


def get_agent() -> AgentOrchestrator:
    repo = get_repository()
    toolbox = AgentToolbox(repo=repo, embedder=get_embedder())
    return AgentOrchestrator(toolbox=toolbox, vlm_client=get_vlm_client())
