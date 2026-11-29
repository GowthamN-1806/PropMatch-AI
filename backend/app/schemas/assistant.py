"""Pydantic v2 schemas for M22 Conversational Property Assistant & Source Inspection."""

from typing import Any, Literal

from pydantic import BaseModel, Field

from app.schemas.property import PropertyResponse


class AssistantChatRequest(BaseModel):
    """Request payload for POST /api/assistant/chat."""

    session_id: str = Field(
        ...,
        min_length=1,
        max_length=64,
        description="Anonymous session UUID.",
    )
    message: str = Field(..., min_length=1, max_length=2000)
    active_search_id: str | None = Field(default=None, max_length=64)
    active_property_ids: list[str] = Field(default_factory=list)
    listing_purpose: Literal["buy", "rent"] | None = Field(
        default=None,
        description="Optional explicit purpose context ('buy' or 'rent'); inferred when omitted.",
    )


class CitationItem(BaseModel):
    """Citation entry returned alongside grounded assistant answers."""

    source_label: str
    chunk_id: str
    source_type: str
    title: str
    property_id: str | None = None
    community: str | None = None
    listing_purpose: Literal["buy", "rent"] | None = None
    cosine_similarity: float


class GroundingMetadataResponse(BaseModel):
    """M21 Grounding Guard audit metadata."""

    guard_status: Literal["passed", "repaired_with_fallback", "abstained"]
    citation_validation: Literal["valid", "failed"]
    fallback_used: bool
    abstained: bool
    rejected_statements_count: int = 0
    rejection_reasons: list[str] = Field(default_factory=list)


class AssistantChatResponse(BaseModel):
    """Grounded conversational response returned by POST /api/assistant/chat."""

    session_id: str
    turn_id: str
    intent: str
    answer: str
    citations: list[CitationItem] = Field(default_factory=list)
    referenced_property_ids: list[str] = Field(default_factory=list)
    property_cards: list[PropertyResponse] = Field(default_factory=list)
    follow_up_suggestions: list[str] = Field(default_factory=list)
    grounding_metadata: GroundingMetadataResponse
    active_search_id: str | None = None
    listing_purpose: Literal["buy", "rent"] | None = None
    extra_data: dict[str, Any] = Field(default_factory=dict)


class ChunkSourceResponse(BaseModel):
    """Response payload for GET /api/assistant/sources/{chunk_id}."""

    chunk_id: str
    source_type: str
    source_id: str
    title: str
    content: str
    property_id: str | None = None
    community: str | None = None
    listing_purpose: Literal["buy", "rent"] | None = None
    token_estimate: int
    dataset_version: str
