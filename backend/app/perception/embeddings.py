"""Offline deterministic 512-dim normalized embeddings for zero-cost hybrid semantic search."""

from __future__ import annotations

import hashlib
import math
import re
from abc import ABC, abstractmethod

import numpy as np

EMBEDDING_DIM = 512
_TOKEN_RE = re.compile(r"[a-z0-9]+")

# Lightweight domain synonym expansion so queries like "truck" match "f150", "pickup", "van", "vehicle"
_SYNONYMS: dict[str, tuple[str, ...]] = {
    "truck": ("pickup", "f150", "ford", "vehicle", "lorry"),
    "pickup": ("truck", "f150", "ford", "vehicle"),
    "f150": ("truck", "pickup", "ford", "vehicle"),
    "car": ("sedan", "suv", "vehicle", "auto"),
    "van": ("delivery", "truck", "vehicle"),
    "vehicle": ("car", "truck", "van", "pickup", "suv"),
    "person": ("human", "pedestrian", "man", "woman", "intruder", "loiterer"),
    "pedestrian": ("person", "human", "walking"),
    "loitering": ("dwelling", "person", "afterhours", "midnight"),
    "loiter": ("loitering", "dwelling", "person"),
    "package": ("box", "bag", "object", "unattended", "extra"),
    "bag": ("backpack", "luggage", "object", "unattended", "extra"),
    "unattended": ("extra", "object", "package", "bag"),
    "gate": ("entrance", "main_gate", "entry"),
    "garage": ("parking", "driveway", "bay"),
    "plate": ("license", "ocr", "number"),
    "breach": ("perimeter", "intrusion", "alert", "unauthorized"),
}


def _tokenize(text: str) -> list[str]:
    return _TOKEN_RE.findall((text or "").lower())


def _hash_feature(feature: str, dim: int) -> tuple[int, float]:
    digest = hashlib.blake2b(feature.encode("utf-8"), digest_size=8).digest()
    raw = int.from_bytes(digest, "little")
    idx = raw % dim
    sign = 1.0 if ((raw >> 63) & 1) == 0 else -1.0
    return idx, sign


class EmbeddingProvider(ABC):
    """Pluggable interface for text/multimodal vector embeddings."""

    dim: int = EMBEDDING_DIM

    @abstractmethod
    def embed(self, text: str) -> list[float]:
        """Return an L2-normalized embedding vector."""

    def embed_frame(
        self,
        caption: str = "",
        ocr_text: str = "",
        tags: list[str] | None = None,
        spot_names: list[str] | None = None,
        object_labels: list[str] | None = None,
    ) -> list[float]:
        parts = [
            caption,
            ocr_text,
            " ".join(tags or []),
            " ".join(spot_names or []),
            " ".join(object_labels or []),
        ]
        return self.embed(" | ".join(p for p in parts if p))


class LocalHashEmbedder(EmbeddingProvider):
    """Fast deterministic 512-dim signed feature-hashing + bigram + synonym embedder."""

    def __init__(self, dim: int = EMBEDDING_DIM):
        self.dim = dim

    def embed(self, text: str) -> list[float]:
        tokens = _tokenize(text)
        if not tokens:
            return [0.0] * self.dim

        vec = np.zeros(self.dim, dtype=np.float32)

        # Unigrams with TF sublinear scaling + gentle synonym weighting
        tf: dict[str, float] = {}
        for tok in tokens:
            tf[tok] = tf.get(tok, 0.0) + 1.0
            for syn in _SYNONYMS.get(tok, ()):
                tf[syn] = tf.get(syn, 0.0) + 0.45

        for term, count in tf.items():
            weight = 1.0 + math.log1p(count)
            idx, sign = _hash_feature(f"u:{term}", self.dim)
            vec[idx] += sign * weight

        # Character-prefix trigrams for partial OCR/plate robustness (e.g., "KA01" or "F15")
        for tok in tokens:
            if len(tok) >= 4:
                for i in range(len(tok) - 2):
                    idx, sign = _hash_feature(f"c:{tok[i:i+3]}", self.dim)
                    vec[idx] += sign * 0.25

        # Adjacent word bigrams for phrases like "blue ford", "main gate", "extra object"
        for i in range(len(tokens) - 1):
            idx, sign = _hash_feature(f"b:{tokens[i]}_{tokens[i+1]}", self.dim)
            vec[idx] += sign * 0.85

        norm = float(np.linalg.norm(vec))
        if norm > 1e-8:
            vec /= norm
        return [round(float(x), 6) for x in vec.tolist()]


def cosine_similarity(vec_a: list[float] | np.ndarray, vec_b: list[float] | np.ndarray) -> float:
    a = np.asarray(vec_a, dtype=np.float32)
    b = np.asarray(vec_b, dtype=np.float32)
    if a.size == 0 or b.size == 0 or a.shape != b.shape:
        return 0.0
    denom = float(np.linalg.norm(a) * np.linalg.norm(b))
    if denom <= 1e-8:
        return 0.0
    return float(np.dot(a, b) / denom)
