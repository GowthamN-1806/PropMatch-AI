"""Pydantic v2 schemas for M23 Retrieval Inspector."""

from typing import Any, Literal

from pydantic import BaseModel, Field


class RagInspectRequest(BaseModel):
    """Request payload for development-only POST /api/rag/inspect."""

    question: str = Field(..., min_length=1, max_length=2000)
    property_ids: list[str] = Field(default_factory=list)
    communities: list[str] = Field(default_factory=list)
    source_types: list[str] = Field(default_factory=list)
    listing_purpose: Literal["buy", "rent"] | None = None
    top_k: int | None = Field(default=None, ge=1, le=30)
    similarity_threshold: float | None = Field(default=None, ge=0.0, le=1.0)


class InspectedChunkItem(BaseModel):
    """Single retrieved chunk entry exposed by the M23 inspector."""

    chunk_id: str
    source_type: str
    title: str
    property_id: str | None = None
    community: str | None = None
    cosine_similarity: float
    is_forced: bool
    token_estimate: int


class RagInspectResponse(BaseModel):
    """Retrieval diagnostics payload returned by POST /api/rag/inspect."""

    question: str
    retrieved_chunks: list[InspectedChunkItem]
    forced_fact_chunks: list[str]
    applied_scopes: dict[str, Any]
    threshold_decisions: dict[str, Any]
    requires_abstention: bool
    abstention_reason: str | None = None
