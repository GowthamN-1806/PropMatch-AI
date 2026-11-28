"""Pydantic v2 schemas for Dubai community summary responses."""

from pydantic import BaseModel, ConfigDict


class CommunityCount(BaseModel):
    """Property count for a single community."""

    model_config = ConfigDict(frozen=True)

    community: str
    property_count: int


class CommunityListResponse(BaseModel):
    """Available communities and aggregate property counts."""

    communities: list[CommunityCount]
    total_communities: int
    total_properties: int
