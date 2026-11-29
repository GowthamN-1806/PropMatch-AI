"""Pydantic v2 schemas for Buy and Rent preference extraction (M2 + M3)."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

ListingPurpose = Literal["buy", "rent"]
RentalBudgetPeriod = Literal["monthly", "annual"]
LeaseDurationType = Literal["short_term", "long_term", "flexible"]
FurnishingStatus = Literal["furnished", "semi_furnished", "unfurnished"]
PaymentFrequency = Literal["monthly", "quarterly", "semi_annual", "annual"]


class ExtractedPreferences(BaseModel):
    """Structured Buy or Rent preferences extracted from a natural-language query."""

    model_config = ConfigDict(extra="ignore")

    listing_purpose: ListingPurpose = Field(
        default="buy",
        description="Resolved search purpose: 'buy' for purchase or 'rent' for lease.",
    )
    budget_min: int | None = Field(
        default=None, description="Minimum purchase budget in AED (Buy only)."
    )
    budget_max: int | None = Field(
        default=None, description="Maximum purchase budget in AED (Buy only)."
    )
    bedrooms: int | None = Field(
        default=None, description="Requested bedroom count (0 for studio)."
    )
    bathrooms: int | None = Field(
        default=None, description="Requested bathroom count if specified."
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
        description="Target gross annual rental yield percentage (Buy only).",
    )

    # Rental-only budget & lease preferences (strictly separated from purchase budget)
    rental_budget_period: RentalBudgetPeriod | None = Field(
        default=None,
        description="Explicit rental budget period ('monthly' or 'annual'), never assumed.",
    )
    monthly_budget_min: int | None = Field(
        default=None,
        description="Minimum monthly rent in AED when rental_budget_period='monthly'.",
    )
    monthly_budget_max: int | None = Field(
        default=None,
        description="Maximum monthly rent in AED when rental_budget_period='monthly'.",
    )
    annual_budget_min: int | None = Field(
        default=None,
        description="Minimum annual rent in AED when rental_budget_period='annual'.",
    )
    annual_budget_max: int | None = Field(
        default=None,
        description="Maximum annual rent in AED when rental_budget_period='annual'.",
    )
    lease_duration_type: LeaseDurationType | None = Field(
        default=None,
        description="Lease term category: 'short_term' (1-6 mo), 'long_term' (12+ mo), or 'flexible'.",
    )
    min_lease_months: int | None = Field(
        default=None, description="Minimum desired lease duration in months."
    )
    max_lease_months: int | None = Field(
        default=None, description="Maximum desired lease duration in months."
    )
    furnishing_status: FurnishingStatus | None = Field(
        default=None,
        description="Preferred furnishing state ('furnished', 'semi_furnished', 'unfurnished').",
    )
    payment_frequency: PaymentFrequency | None = Field(
        default=None,
        description="Preferred rent payment cadence ('monthly', 'quarterly', 'semi_annual', 'annual').",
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

    model_config = ConfigDict(extra="ignore")

    listing_purpose: str | None = None
    budget_min: int | None = None
    budget_max: int | None = None
    bedrooms: int | None = None
    bathrooms: int | None = None
    property_type: str | None = None
    communities: list[str] = Field(default_factory=list)
    max_metro_distance_m: int | None = None
    preferred_noise_level: str | None = None
    lifestyle_tags: list[str] = Field(default_factory=list)
    preferred_yield: float | None = None
    rental_budget_period: str | None = None
    monthly_budget_min: int | None = None
    monthly_budget_max: int | None = None
    annual_budget_min: int | None = None
    annual_budget_max: int | None = None
    lease_duration_type: str | None = None
    min_lease_months: int | None = None
    max_lease_months: int | None = None
    furnishing_status: str | None = None
    payment_frequency: str | None = None
    must_have: list[str] = Field(default_factory=list)
    nice_to_have: list[str] = Field(default_factory=list)
    high_priority: list[str] = Field(default_factory=list)
    soft_preference_text: str | None = None
    residual_intent: str | None = None


class PreferenceExtractRequest(BaseModel):
    """Request payload for POST /api/preferences/extract."""

    query: str = Field(..., min_length=1, max_length=2000)
    listing_purpose: ListingPurpose | None = Field(
        default=None,
        description="Optional explicit purpose override ('buy' or 'rent'); inferred when omitted.",
    )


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
