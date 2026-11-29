"""M5: CPU-compatible sentence-transformers/all-MiniLM-L6-v2 embedding service."""

from __future__ import annotations

from functools import lru_cache
from typing import Protocol

import numpy as np

from app.core.config import get_settings


class EmbeddingUnavailableError(RuntimeError):
    """Raised when neither local SentenceTransformer nor HuggingFace Inference API is available."""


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
            try:
                from sentence_transformers import SentenceTransformer
            except ImportError:
                self._model = False
                return None

            try:
                self._model = SentenceTransformer(
                    self.model_name, device="cpu", local_files_only=True
                )
            except Exception:
                self._model = SentenceTransformer(self.model_name, device="cpu")
        return self._model if self._model is not False else None

    def _encode_via_hf_api(self, texts: list[str], hf_token: str) -> np.ndarray:
        import httpx

        url = f"https://router.huggingface.co/hf-inference/models/{self.model_name}/pipeline/feature-extraction"
        try:
            with httpx.Client(timeout=10.0) as client:
                resp = client.post(
                    url,
                    headers={"Authorization": f"Bearer {hf_token}"},
                    json={"inputs": texts, "options": {"wait_for_model": True}},
                )
        except Exception as exc:
            raise EmbeddingUnavailableError(
                f"HuggingFace Inference API request failed ({type(exc).__name__})."
            ) from exc

        if not (200 <= resp.status_code < 300):
            raise EmbeddingUnavailableError(
                f"HuggingFace Inference API returned status {resp.status_code}."
            )

        arr = np.asarray(resp.json(), dtype=np.float32)
        if arr.ndim == 3:
            # Mean-pool token embeddings if token-level output is returned
            arr = arr.mean(axis=1)
        elif arr.ndim == 1:
            arr = arr.reshape(1, -1)

        if arr.shape != (len(texts), self.expected_dimension):
            raise EmbeddingUnavailableError(
                f"Unexpected HuggingFace embedding shape {arr.shape}; expected {(len(texts), self.expected_dimension)}."
            )
        return _ensure_normalized_float32(arr)

    def encode(
        self,
        texts: list[str],
        batch_size: int = 64,
    ) -> np.ndarray:
        """Encode texts into L2-normalized 384-dimensional float32 numpy vectors."""
        if not texts:
            return np.empty((0, self.expected_dimension), dtype=np.float32)

        model = self._load_model()
        if model is not None:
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

        hf_token = (get_settings().HF_TOKEN or "").strip()
        if not hf_token:
            raise EmbeddingUnavailableError(
                "Local sentence-transformers is not installed and HF_TOKEN is not configured."
            )
        return self._encode_via_hf_api(texts, hf_token)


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
