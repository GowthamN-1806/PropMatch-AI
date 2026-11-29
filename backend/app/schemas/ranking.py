"""Pydantic v2 schemas for M8 hybrid ranking, M9 explanations, and POST /api/search."""

from typing import Any, Literal

from pydantic import BaseModel, Field

from app.schemas.preferences import ExtractedPreferences, ListingPurpose, TokenUsage
from app.schemas.property import PropertyResponse


class ScoreThresholdMetadata(BaseModel):
    """Transparent audit metadata when a minimum score threshold is active."""

    threshold_enabled: bool = False
    min_score: float | None = None
    filtered_out_count: int = 0
    filtered_out_ids: list[str] = Field(default_factory=list)


class RankedPropertyResult(BaseModel):
    """A ranked property with explainable scores, weights, and deterministic reasons."""

    property: PropertyResponse
    final_score: float = Field(..., ge=0.0, le=1.0)
    match_percentage: float = Field(..., ge=0.0, le=100.0)
    component_scores: dict[str, float]
    active_weights: dict[str, float]
    weighted_contributions: dict[str, float]
    positive_reasons: list[str]
    cautions: list[str] = Field(default_factory=list)


class HybridSearchRequest(BaseModel):
    """Request payload for POST /api/search."""

    query: str = Field(..., min_length=1, max_length=2000)
    listing_purpose: ListingPurpose | None = Field(
        default=None,
        description="Optional explicit purpose override ('buy' or 'rent'); inferred from query when omitted.",
    )
    user_id: str | None = Field(
        default=None,
        description="Optional anonymous user UUID for personalization.",
    )
    top_k: int = Field(default=10, ge=1, le=150)
    min_score: float | None = Field(
        default=None,
        ge=0.0,
        le=1.0,
        description="Optional minimum recommendation score threshold in [0, 1].",
    )
    enhance_explanations: bool = Field(
        default=False,
        description="Optional post-ranking RAG explanation enhancement (never modifies scores or order).",
    )


class HybridSearchResponse(BaseModel):
    """Complete hybrid search and explainable recommendation response."""

    search_id: str
    listing_purpose: ListingPurpose = "buy"
    query: str
    preferences: ExtractedPreferences
    extraction_source: Literal["gemini", "fallback"]
    applied_filters: dict[str, Any]
    relaxed_filters: list[dict[str, Any]] = Field(default_factory=list)
    active_weights: dict[str, float]
    threshold_metadata: ScoreThresholdMetadata
    results: list[RankedPropertyResult]
    total_results: int
    latency_ms: float
    warnings: list[str] = Field(default_factory=list)
    repairs: list[str] = Field(default_factory=list)
    token_usage: TokenUsage | None = None
