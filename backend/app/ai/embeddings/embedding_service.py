"""M5: CPU-compatible sentence-transformers/all-MiniLM-L6-v2 embedding service."""

from __future__ import annotations

from functools import lru_cache
from typing import Protocol

import numpy as np

from app.core.config import get_settings


class TextEncoderProtocol(Protocol):
    """Protocol for text embedding encoders (allows lightweight test doubles)."""

    def encode(
        self,
        texts: list[str],
        batch_size: int = 64,
    ) -> np.ndarray: ...


class SentenceTransformerEncoder:
    """Wrapper around sentence-transformers/all-MiniLM-L6-v2 running on CPU."""

    def __init__(self, model_name: str | None = None) -> None:
        settings = get_settings()
        self.model_name = model_name or settings.EMBEDDING_MODEL_NAME
        self.expected_dimension = settings.EMBEDDING_DIMENSION
        self._model = None

    def _load_model(self):  # type: ignore[no-untyped-def]
        if self._model is None:
            from sentence_transformers import SentenceTransformer

            try:
                self._model = SentenceTransformer(
                    self.model_name, device="cpu", local_files_only=True
                )
            except Exception:
                self._model = SentenceTransformer(self.model_name, device="cpu")
        return self._model

    def encode(
        self,
        texts: list[str],
        batch_size: int = 64,
    ) -> np.ndarray:
        """Encode texts into L2-normalized 384-dimensional float32 numpy vectors."""
        if not texts:
            return np.empty((0, self.expected_dimension), dtype=np.float32)

        model = self._load_model()
        embeddings = model.encode(
            texts,
            batch_size=batch_size,
            normalize_embeddings=True,
            convert_to_numpy=True,
            show_progress_bar=False,
        )
        vectors = np.asarray(embeddings, dtype=np.float32)
        if vectors.ndim == 1:
            vectors = vectors.reshape(1, -1)
        if vectors.shape[1] != self.expected_dimension:
            raise ValueError(
                f"Expected {self.expected_dimension}-dim embeddings, got {vectors.shape[1]}."
            )
        return _ensure_normalized_float32(vectors)


def _ensure_normalized_float32(vectors: np.ndarray) -> np.ndarray:
    arr = np.asarray(vectors, dtype=np.float32)
    if arr.size == 0:
        return arr
    norms = np.linalg.norm(arr, axis=1, keepdims=True)
    safe_norms = np.where(norms == 0.0, 1.0, norms)
    return (arr / safe_norms).astype(np.float32)


@lru_cache
def get_default_encoder() -> SentenceTransformerEncoder:
    """Return a cached CPU SentenceTransformerEncoder instance."""
    return SentenceTransformerEncoder()
