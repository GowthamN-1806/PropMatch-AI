"""Pydantic v2 request and response schemas."""

from app.schemas.community import CommunityCount, CommunityListResponse
from app.schemas.health import HealthResponse
from app.schemas.preferences import (
    ExtractedPreferences,
    GeminiPreferenceSchema,
    PreferenceExtractRequest,
    PreferenceExtractResponse,
    TokenUsage,
)
from app.schemas.property import PropertyListResponse, PropertyResponse
from app.schemas.retrieval import (
    CandidateSearchRequest,
    CandidateSearchResponse,
    PropertyCandidate,
)

__all__ = [
    "CandidateSearchRequest",
    "CandidateSearchResponse",
    "CommunityCount",
    "CommunityListResponse",
    "ExtractedPreferences",
    "GeminiPreferenceSchema",
    "HealthResponse",
    "PreferenceExtractRequest",
    "PreferenceExtractResponse",
    "PropertyCandidate",
    "PropertyListResponse",
    "PropertyResponse",
    "TokenUsage",
]
