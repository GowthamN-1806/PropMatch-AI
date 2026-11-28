"""Pydantic v2 schemas for anonymous users and M11 feedback persistence."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class AnonymousUserResponse(BaseModel):
    """Anonymous UUID user profile."""

    user_id: str
    created_at: datetime
    last_active_at: datetime


class FeedbackRequest(BaseModel):
    """Request payload for POST /api/feedback."""

    user_id: str = Field(..., min_length=1, max_length=64)
    property_id: str = Field(..., min_length=1, max_length=64)
    search_id: str | None = Field(default=None, max_length=64)
    signal: Literal["like", "dislike", "save", "unsave"]


class FeedbackResponse(BaseModel):
    """Persisted feedback state for the user-property pair."""

    id: str
    user_id: str
    property_id: str
    search_id: str | None = None
    signal: Literal["like", "dislike", "save", "unsave"]
    signal_category: Literal["reaction", "bookmark"]
    reaction_state: Literal["like", "dislike"] | None = None
    bookmark_state: Literal["save", "unsave"] | None = None
    preference_vector_updated: bool
    updated_at: datetime
