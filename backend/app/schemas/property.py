"""Pydantic v2 schemas for Property responses and paginated property listings."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class PropertyResponse(BaseModel):
    """Complete property detail payload."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    community: str
    location: str
    property_type: str
    bedrooms: int
    bathrooms: int
    price_aed: int
    size_sqft: int
    metro_distance_m: int
    nearby_facilities: list[str]
    lifestyle_description: str
    noise_level: str
    rental_yield: float
    estimated_annual_rent: int
    service_charge: float
    investment_category: str
    property_image: str | None
    is_demo_data: bool
    created_at: datetime
    updated_at: datetime


class PropertyListResponse(BaseModel):
    """Paginated response wrapper for property listing queries."""

    items: list[PropertyResponse]
    total: int
    page: int
    page_size: int
    total_pages: int
