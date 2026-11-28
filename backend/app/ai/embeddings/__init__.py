"""Semantic document building, embedding generation, and index lifecycle (M5)."""

from app.ai.embeddings.document_builder import build_property_semantic_document
from app.ai.embeddings.embedding_service import (
    SentenceTransformerEncoder,
    TextEncoderProtocol,
    get_default_encoder,
)
from app.ai.embeddings.index_manager import (
    IndexBuildResult,
    IndexStatus,
    build_property_embeddings_and_index,
    check_index_status,
    compute_db_properties_hash,
)

__all__ = [
    "IndexBuildResult",
    "IndexStatus",
    "SentenceTransformerEncoder",
    "TextEncoderProtocol",
    "build_property_embeddings_and_index",
    "build_property_semantic_document",
    "check_index_status",
    "compute_db_properties_hash",
    "get_default_encoder",
]
