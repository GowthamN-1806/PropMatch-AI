"""M6: Dedicated FAISS IndexFlatIP retriever for property semantic matching.

Strictly isolated from any future RAG knowledge-base index.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

import faiss
import numpy as np
from fastapi import status
from sqlalchemy.orm import Session

from app.ai.embeddings.embedding_service import (
    TextEncoderProtocol,
    _ensure_normalized_float32,
    get_default_encoder,
)
from app.ai.embeddings.index_manager import (
    build_property_embeddings_and_index,
    check_index_status,
)
from app.core.config import Settings, get_settings
from app.core.exceptions import AppException
from app.core.logging import get_logger
from app.schemas.preferences import ExtractedPreferences

logger = get_logger(__name__)


@dataclass(frozen=True)
class SemanticMatch:
    """Property ID paired with cosine similarity score from FAISS IndexFlatIP."""

    property_id: str
    similarity_score: float


def build_semantic_query_text(preferences: ExtractedPreferences) -> str | None:
    """Resolve qualitative query text strictly from soft_preference_text (not raw numeric query)."""
    if preferences.soft_preference_text and preferences.soft_preference_text.strip():
        return preferences.soft_preference_text.strip()

    qualitative_parts: list[str] = []
    if preferences.preferred_noise_level:
        qualitative_parts.append(f"{preferences.preferred_noise_level.lower()} residential atmosphere")
    if preferences.listing_purpose == "rent":
        if preferences.furnishing_status:
            qualitative_parts.append(preferences.furnishing_status.replace("_", " "))
        if preferences.lease_duration_type:
            qualitative_parts.append(f"{preferences.lease_duration_type.replace('_', ' ')} lease")
    if preferences.lifestyle_tags:
        qualitative_parts.extend(preferences.lifestyle_tags)
    if preferences.communities:
        qualitative_parts.append(f"in {', '.join(preferences.communities)}")
    if preferences.residual_intent:
        qualitative_parts.append(preferences.residual_intent)

    if qualitative_parts:
        return ", ".join(qualitative_parts)
    return None


class PropertyFaissRetriever:
    """Loads property.faiss + property_id_map.json and retrieves cosine-scored matches."""

    def __init__(
        self,
        settings: Settings | None = None,
        encoder: TextEncoderProtocol | None = None,
    ) -> None:
        self._settings = settings or get_settings()
        self._encoder = encoder
        self._index: faiss.Index | None = None
        self._property_ids: list[str] = []
        self._loaded_hash: str | None = None

    def _get_encoder(self) -> TextEncoderProtocol:
        return self._encoder or get_default_encoder()

    def load_index(
        self,
        db: Session | None = None,
        auto_build_if_stale: bool = True,
    ) -> None:
        """Safely load property.faiss and property_id_map.json, rebuilding if stale when DB provided."""
        if db is not None:
            status_info = check_index_status(db, settings=self._settings)
            if not status_info.is_ready:
                if not auto_build_if_stale:
                    raise AppException(
                        message=status_info.reason or "Property vector index is not ready.",
                        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                        error_code="INDEX_NOT_READY",
                    )
                logger.info(
                    "Property FAISS index missing or stale (%s); rebuilding.",
                    status_info.reason,
                )
                build_property_embeddings_and_index(
                    db=db,
                    force=True,
                    encoder=self._get_encoder(),
                    settings=self._settings,
                )
            elif (
                self._index is not None
                and self._loaded_hash == status_info.expected_dataset_hash
            ):
                return

        faiss_path = self._settings.property_faiss_path
        map_path = self._settings.property_id_map_path
        if not faiss_path.exists() or not map_path.exists():
            raise AppException(
                message="Property FAISS index files were not found. Run scripts/build_property_index.py.",
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                error_code="INDEX_NOT_FOUND",
            )

        id_map_payload: dict[str, Any] = json.loads(map_path.read_text(encoding="utf-8"))
        property_ids = id_map_payload.get("property_ids", [])
        dataset_hash = id_map_payload.get("dataset_hash")
        index = faiss.read_index(str(faiss_path))

        if index.ntotal != len(property_ids):
            raise AppException(
                message="FAISS index size does not match property_id_map.json length.",
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                error_code="INDEX_CORRUPTED",
            )

        self._index = index
        self._property_ids = list(property_ids)
        self._loaded_hash = str(dataset_hash) if dataset_hash else None

    def search_and_intersect(
        self,
        preferences: ExtractedPreferences,
        allowed_property_ids: set[str],
        top_k: int = 20,
        db: Session | None = None,
    ) -> list[SemanticMatch]:
        """Search all vectors in property.faiss and intersect with SQL hard-filter survivors."""
        if not allowed_property_ids:
            return []

        self.load_index(db=db, auto_build_if_stale=True)
        assert self._index is not None

        if self._index.ntotal == 0:
            return []

        semantic_query = build_semantic_query_text(preferences)
        if not semantic_query:
            ordered_ids = sorted(allowed_property_ids)[:top_k]
            return [SemanticMatch(property_id=pid, similarity_score=0.0) for pid in ordered_ids]

        query_vec = self._get_encoder().encode([semantic_query], batch_size=1)
        query_vec = _ensure_normalized_float32(query_vec)

        # Search all indexed property vectors (150) so SQL intersection never drops valid matches.
        search_k = self._index.ntotal
        scores, indices = self._index.search(query_vec, search_k)

        matches: list[SemanticMatch] = []
        for score, idx in zip(scores[0], indices[0], strict=True):
            if idx < 0 or idx >= len(self._property_ids):
                continue
            prop_id = self._property_ids[idx]
            if prop_id not in allowed_property_ids:
                continue
            matches.append(
                SemanticMatch(
                    property_id=prop_id,
                    similarity_score=round(float(score), 6),
                )
            )
            if len(matches) >= top_k:
                break

        return matches


@lru_cache
def get_default_property_retriever() -> PropertyFaissRetriever:
    """Return a cached PropertyFaissRetriever instance for default settings."""
    return PropertyFaissRetriever()


def resolve_property_retriever(
    active_settings: Settings,
    explicit_retriever: PropertyFaissRetriever | None = None,
    explicit_settings: Settings | None = None,
) -> PropertyFaissRetriever:
    """Return an explicit, isolated-settings, or cached default property retriever."""
    if explicit_retriever is not None:
        return explicit_retriever
    if explicit_settings is not None:
        return PropertyFaissRetriever(settings=explicit_settings)
    default_settings = get_settings()
    if active_settings.INDEX_DIR != default_settings.INDEX_DIR:
        return PropertyFaissRetriever(settings=active_settings)
    default_retriever = get_default_property_retriever()
    if default_retriever._settings.INDEX_DIR != active_settings.INDEX_DIR:
        return PropertyFaissRetriever(settings=active_settings)
    return default_retriever
