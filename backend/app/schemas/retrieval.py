"""Pydantic v2 schemas for M7 SQL filtering and M6 FAISS candidate retrieval."""

from typing import Any, Literal

from pydantic import BaseModel, Field

from app.schemas.preferences import ExtractedPreferences, ListingPurpose, TokenUsage
from app.schemas.property import PropertyResponse


class CandidateSearchRequest(BaseModel):
    """Request payload for POST /api/search/candidates."""

    query: str = Field(..., min_length=1, max_length=2000)
    listing_purpose: ListingPurpose | None = Field(
        default=None,
        description="Optional explicit purpose override ('buy' or 'rent'); inferred from query when omitted.",
    )
    top_k: int = Field(default=20, ge=1, le=150)


class PropertyCandidate(BaseModel):
    """A candidate property paired with its cosine similarity score from FAISS."""

    property: PropertyResponse
    semantic_similarity: float


class CandidateSearchResponse(BaseModel):
    """Response payload for POST /api/search/candidates."""

    listing_purpose: ListingPurpose = "buy"
    query: str
    preferences: ExtractedPreferences
    candidates: list[PropertyCandidate]
    total_candidates: int
    applied_filters: dict[str, Any]
    relaxed_filters: list[dict[str, Any]] = Field(default_factory=list)
    extraction_source: Literal["gemini", "fallback"]
    warnings: list[str] = Field(default_factory=list)
    repairs: list[str] = Field(default_factory=list)
    latency_ms: float
    token_usage: TokenUsage | None = None
