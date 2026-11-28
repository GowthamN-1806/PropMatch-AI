"""Pydantic v2 schemas for M2 preference extraction and M3 validation."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ExtractedPreferences(BaseModel):
    """Structured buyer/investor preferences extracted from a natural-language query."""

    model_config = ConfigDict(extra="ignore")

    budget_min: int | None = Field(
        default=None, description="Minimum property budget in AED."
    )
    budget_max: int | None = Field(
        default=None, description="Maximum property budget in AED."
    )
    bedrooms: int | None = Field(
        default=None, description="Requested bedroom count (0 for studio)."
    )
    property_type: str | None = Field(
        default=None,
        description="Normalized property type (Studio, Apartment, Townhouse, Villa).",
    )
    communities: list[str] = Field(
        default_factory=list,
        description="Canonical Dubai community names validated against the database.",
    )
    max_metro_distance_m: int | None = Field(
        default=None,
        description="Maximum preferred distance to a metro station in meters.",
    )
    preferred_noise_level: str | None = Field(
        default=None,
        description="Preferred ambient noise profile (Quiet, Moderate, Lively).",
    )
    lifestyle_tags: list[str] = Field(
        default_factory=list,
        description="Qualitative lifestyle and amenity tags.",
    )
    preferred_yield: float | None = Field(
        default=None,
        description="Target gross annual rental yield percentage if specified.",
    )
    must_have: list[str] = Field(
        default_factory=list,
        description="Hard requirements explicitly demanded by the user.",
    )
    nice_to_have: list[str] = Field(
        default_factory=list,
        description="Soft preferences or secondary wishes.",
    )
    high_priority: list[str] = Field(
        default_factory=list,
        description="Top priority attributes emphasized in the query.",
    )
    soft_preference_text: str | None = Field(
        default=None,
        description="Qualitative preference summary used for semantic similarity search.",
    )
    residual_intent: str | None = Field(
        default=None,
        description="Unmatched nuance or soft community/lifestyle intent not captured by SQL filters.",
    )


class GeminiPreferenceSchema(BaseModel):
    """Flat Pydantic schema passed to Gemini structured JSON output."""

    budget_min: int | None = None
    budget_max: int | None = None
    bedrooms: int | None = None
    property_type: str | None = None
    communities: list[str] = Field(default_factory=list)
    max_metro_distance_m: int | None = None
    preferred_noise_level: str | None = None
    lifestyle_tags: list[str] = Field(default_factory=list)
    preferred_yield: float | None = None
    must_have: list[str] = Field(default_factory=list)
    nice_to_have: list[str] = Field(default_factory=list)
    high_priority: list[str] = Field(default_factory=list)
    soft_preference_text: str | None = None
    residual_intent: str | None = None


class PreferenceExtractRequest(BaseModel):
    """Request payload for POST /api/preferences/extract."""

    query: str = Field(..., min_length=1, max_length=2000)


class TokenUsage(BaseModel):
    """Optional token usage counters reported by Gemini."""

    prompt_tokens: int | None = None
    candidate_tokens: int | None = None
    total_tokens: int | None = None


class PreferenceExtractResponse(BaseModel):
    """Response payload for POST /api/preferences/extract."""

    preferences: ExtractedPreferences
    extraction_source: Literal["gemini", "fallback"]
    warnings: list[str] = Field(default_factory=list)
    repairs: list[str] = Field(default_factory=list)
    latency_ms: float
    token_usage: TokenUsage | None = None
