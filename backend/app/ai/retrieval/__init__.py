"""FAISS property retrieval module (M6)."""

from app.ai.retrieval.faiss_retriever import (
    PropertyFaissRetriever,
    SemanticMatch,
    build_semantic_query_text,
)

__all__ = [
    "PropertyFaissRetriever",
    "SemanticMatch",
    "build_semantic_query_text",
]
