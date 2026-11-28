"""Pydantic v2 schemas for M10 side-by-side property comparison."""

from pydantic import BaseModel, Field


class PropertyCompareRequest(BaseModel):
    """Request payload for POST /api/properties/compare."""

    property_ids: list[str] = Field(
        ...,
        description="2 to 4 unique property IDs to compare.",
    )
    search_id: str | None = Field(
        default=None,
        description="Optional originating search ID to attach recommendation scores.",
    )


class ComparisonPropertyItem(BaseModel):
    """Normalized comparison row for a single property."""

    id: str
    title: str
    community: str
    property_type: str
    bedrooms: int | None
    price_aed: int | None
    price_per_sqft: float | None
    size_sqft: int | None
    metro_distance_m: int | None
    rental_yield: float | None
    estimated_annual_rent: int | None
    noise_level: str | None
    nearby_facilities: list[str]
    recommendation_score: float | None = None


class ComparisonWinners(BaseModel):
    """Deterministic winner property ID(s) across comparison dimensions."""

    best_value: list[str] = Field(default_factory=list)
    best_yield: list[str] = Field(default_factory=list)
    closest_to_metro: list[str] = Field(default_factory=list)
    quietest: list[str] = Field(default_factory=list)


class PropertyCompareResponse(BaseModel):
    """Structured comparison matrix, deterministic winner flags, and verdict."""

    search_id: str | None = None
    properties: list[ComparisonPropertyItem]
    winners: ComparisonWinners
    verdict: str
