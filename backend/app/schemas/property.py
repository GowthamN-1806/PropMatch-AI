"""Pydantic v2 schemas for Buy and Rent Property responses and validation."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, field_validator, model_validator

ListingPurpose = Literal["buy", "rent"]
LeaseDurationType = Literal["short_term", "long_term", "flexible"]
FurnishingStatus = Literal["furnished", "semi_furnished", "unfurnished"]
PaymentFrequency = Literal["monthly", "quarterly", "semi_annual", "annual"]


class PropertyResponse(BaseModel):
    """Complete Buy or Rent property detail payload."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    listing_purpose: ListingPurpose = "buy"
    title: str
    community: str
    location: str
    property_type: str
    bedrooms: int
    bathrooms: int
    price_aed: int | None = None
    size_sqft: int
    metro_distance_m: int
    nearby_facilities: list[str]
    lifestyle_description: str
    noise_level: str

    # Buy-only financials (None for Rent listings)
    rental_yield: float | None = None
    estimated_annual_rent: int | None = None
    service_charge: float | None = None
    investment_category: str | None = None

    # Rent-only lease attributes (None for Buy listings)
    monthly_rent: int | None = None
    annual_rent: int | None = None
    lease_duration_type: LeaseDurationType | None = None
    minimum_lease_months: int | None = None
    maximum_lease_months: int | None = None
    furnishing_status: FurnishingStatus | None = None
    payment_frequency: PaymentFrequency | None = None

    property_image: str | None
    is_demo_data: bool
    created_at: datetime
    updated_at: datetime

    @field_validator("listing_purpose", mode="before")
    @classmethod
    def _default_listing_purpose(cls, value: str | None) -> str:
        return value if value is not None else "buy"

    @model_validator(mode="after")
    def _validate_purpose_consistency(self) -> "PropertyResponse":
        if self.listing_purpose == "buy":
            if self.price_aed is None or self.price_aed <= 0:
                raise ValueError("Buy listing requires positive price_aed.")
            if (
                self.monthly_rent is not None
                or self.annual_rent is not None
                or self.lease_duration_type is not None
            ):
                raise ValueError("Buy listing cannot carry rental lease fields.")
        else:
            if self.price_aed is not None:
                raise ValueError("Rent listing must have price_aed=None.")
            if (self.monthly_rent is None or self.monthly_rent <= 0) and (
                self.annual_rent is None or self.annual_rent <= 0
            ):
                raise ValueError("Rent listing requires positive monthly_rent or annual_rent.")
            if (
                self.minimum_lease_months is not None
                and self.maximum_lease_months is not None
                and self.maximum_lease_months < self.minimum_lease_months
            ):
                raise ValueError("maximum_lease_months cannot be less than minimum_lease_months.")
        return self


class PropertyListResponse(BaseModel):
    """Paginated response wrapper for property listing queries."""

    items: list[PropertyResponse]
    total: int
    page: int
    page_size: int
    total_pages: int
