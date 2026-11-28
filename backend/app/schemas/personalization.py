"""Pydantic v2 schemas for M12 personalized recommendations."""

from pydantic import BaseModel, Field

from app.schemas.property import PropertyResponse


class PersonalizedItem(BaseModel):
    """A personalized or cold-start recommended property with explanation."""

    property: PropertyResponse
    personalization_score: float = Field(..., ge=0.0, le=1.0)
    match_percentage: float = Field(..., ge=0.0, le=100.0)
    explanation: str


class PersonalizedRecommendationsResponse(BaseModel):
    """Response payload for GET /api/recommendations/personalized."""

    user_id: str
    is_cold_start: bool
    liked_count: int
    disliked_count: int
    saved_count: int
    excluded_disliked_ids: list[str] = Field(default_factory=list)
    recommendations: list[PersonalizedItem]
    total_recommendations: int
