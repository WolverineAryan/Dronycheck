"""Perception layer: Tesseract OCR, swappable detectors, continuity tracker, VLM client, embeddings, and pipeline."""

from .continuity import ContinuityTracker, ContinuityUpdate, SpotRuntimeState
from .detector import (
    BaseDetector,
    DetectionItem,
    MotionContourDetector,
    SimpleTracker,
    SimulatedDetector,
    YoloDetector,
)
from .embeddings import EmbeddingProvider, LocalHashEmbedder, cosine_similarity
from .ocr_tesseract import OcrResult, TesseractOcrEngine
from .vlm_client import VlmClient, VlmContextRequest, VlmContextResponse

__all__ = [
    "BaseDetector",
    "ContinuityTracker",
    "ContinuityUpdate",
    "DetectionItem",
    "EmbeddingProvider",
    "LocalHashEmbedder",
    "MotionContourDetector",
    "OcrResult",
    "SimpleTracker",
    "SimulatedDetector",
    "SpotRuntimeState",
    "TesseractOcrEngine",
    "VlmClient",
    "VlmContextRequest",
    "VlmContextResponse",
    "YoloDetector",
    "cosine_similarity",
]
