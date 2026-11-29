"""SQLAlchemy 2.0 Property ORM model supporting Buy and Rent listings."""

from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    Index,
    Integer,
    JSON,
    String,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.feedback import Feedback

VALID_LISTING_PURPOSES: tuple[str, ...] = ("buy", "rent")
VALID_LEASE_DURATION_TYPES: tuple[str, ...] = ("short_term", "long_term", "flexible")
VALID_FURNISHING_STATUSES: tuple[str, ...] = (
    "furnished",
    "semi_furnished",
    "unfurnished",
)
VALID_PAYMENT_FREQUENCIES: tuple[str, ...] = (
    "monthly",
    "quarterly",
    "semi_annual",
    "annual",
)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Property(Base):
    """Represents a Dubai real estate listing (Buy or Rent, demo/synthetic or real)."""

    __tablename__ = "properties"

    __table_args__ = (
        CheckConstraint("bedrooms >= 0", name="ck_properties_bedrooms_non_negative"),
        CheckConstraint("bathrooms >= 1", name="ck_properties_bathrooms_positive"),
        CheckConstraint("size_sqft > 0", name="ck_properties_size_positive"),
        CheckConstraint("metro_distance_m >= 0", name="ck_properties_metro_non_negative"),
        CheckConstraint(
            "listing_purpose IN ('buy', 'rent')",
            name="ck_properties_valid_listing_purpose",
        ),
        CheckConstraint(
            "price_aed IS NULL OR price_aed > 0",
            name="ck_properties_price_positive",
        ),
        CheckConstraint(
            "rental_yield IS NULL OR rental_yield >= 0",
            name="ck_properties_yield_non_negative",
        ),
        CheckConstraint(
            "estimated_annual_rent IS NULL OR estimated_annual_rent >= 0",
            name="ck_properties_annual_rent_non_negative",
        ),
        CheckConstraint(
            "service_charge IS NULL OR service_charge >= 0",
            name="ck_properties_service_charge_non_negative",
        ),
        CheckConstraint(
            "monthly_rent IS NULL OR monthly_rent > 0",
            name="ck_properties_monthly_rent_positive",
        ),
        CheckConstraint(
            "annual_rent IS NULL OR annual_rent > 0",
            name="ck_properties_annual_contract_rent_positive",
        ),
        CheckConstraint(
            "lease_duration_type IS NULL OR lease_duration_type IN ('short_term', 'long_term', 'flexible')",
            name="ck_properties_valid_lease_duration_type",
        ),
        CheckConstraint(
            "furnishing_status IS NULL OR furnishing_status IN ('furnished', 'semi_furnished', 'unfurnished')",
            name="ck_properties_valid_furnishing_status",
        ),
        CheckConstraint(
            "payment_frequency IS NULL OR payment_frequency IN ('monthly', 'quarterly', 'semi_annual', 'annual')",
            name="ck_properties_valid_payment_frequency",
        ),
        CheckConstraint(
            "minimum_lease_months IS NULL OR minimum_lease_months >= 1",
            name="ck_properties_min_lease_positive",
        ),
        CheckConstraint(
            "maximum_lease_months IS NULL OR (minimum_lease_months IS NOT NULL AND maximum_lease_months >= minimum_lease_months)",
            name="ck_properties_max_lease_valid",
        ),
        CheckConstraint(
            "(listing_purpose != 'buy') OR ("
            "price_aed IS NOT NULL AND rental_yield IS NOT NULL AND "
            "estimated_annual_rent IS NOT NULL AND service_charge IS NOT NULL AND "
            "investment_category IS NOT NULL AND "
            "monthly_rent IS NULL AND annual_rent IS NULL AND "
            "lease_duration_type IS NULL AND minimum_lease_months IS NULL AND "
            "maximum_lease_months IS NULL AND furnishing_status IS NULL AND "
            "payment_frequency IS NULL)",
            name="ck_properties_buy_integrity",
        ),
        CheckConstraint(
            "(listing_purpose != 'rent') OR ("
            "price_aed IS NULL AND "
            "(monthly_rent IS NOT NULL OR annual_rent IS NOT NULL) AND "
            "lease_duration_type IS NOT NULL AND minimum_lease_months IS NOT NULL AND "
            "maximum_lease_months IS NOT NULL AND furnishing_status IS NOT NULL AND "
            "payment_frequency IS NOT NULL)",
            name="ck_properties_rent_integrity",
        ),
        Index(
            "ix_properties_community_type_price",
            "community",
            "property_type",
            "price_aed",
        ),
        Index("ix_properties_bedrooms_price", "bedrooms", "price_aed"),
        Index(
            "ix_properties_purpose_community_type",
            "listing_purpose",
            "community",
            "property_type",
        ),
        Index(
            "ix_properties_purpose_rent_monthly",
            "listing_purpose",
            "monthly_rent",
        ),
        Index(
            "ix_properties_purpose_rent_annual",
            "listing_purpose",
            "annual_rent",
        ),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    listing_purpose: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="buy",
        server_default="buy",
        index=True,
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    community: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    location: Mapped[str] = mapped_column(String(255), nullable=False)
    property_type: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    bedrooms: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    bathrooms: Mapped[int] = mapped_column(Integer, nullable=False)
    price_aed: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    size_sqft: Mapped[int] = mapped_column(Integer, nullable=False)
    metro_distance_m: Mapped[int] = mapped_column(Integer, nullable=False)
    nearby_facilities: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    lifestyle_description: Mapped[str] = mapped_column(Text, nullable=False)
    noise_level: Mapped[str] = mapped_column(String(30), nullable=False)

    # Buy-only financial & investment attributes
    rental_yield: Mapped[float | None] = mapped_column(Float, nullable=True)
    estimated_annual_rent: Mapped[int | None] = mapped_column(Integer, nullable=True)
    service_charge: Mapped[float | None] = mapped_column(Float, nullable=True)
    investment_category: Mapped[str | None] = mapped_column(
        String(60), nullable=True, index=True
    )

    # Rent-only lease & pricing attributes (distinct from purchase price)
    monthly_rent: Mapped[int | None] = mapped_column(Integer, nullable=True, default=None)
    annual_rent: Mapped[int | None] = mapped_column(Integer, nullable=True, default=None)
    lease_duration_type: Mapped[str | None] = mapped_column(
        String(20), nullable=True, default=None
    )
    minimum_lease_months: Mapped[int | None] = mapped_column(
        Integer, nullable=True, default=None
    )
    maximum_lease_months: Mapped[int | None] = mapped_column(
        Integer, nullable=True, default=None
    )
    furnishing_status: Mapped[str | None] = mapped_column(
        String(24), nullable=True, default=None
    )
    payment_frequency: Mapped[str | None] = mapped_column(
        String(20), nullable=True, default=None
    )

    property_image: Mapped[str | None] = mapped_column(String(255), nullable=True, default=None)
    is_demo_data: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        onupdate=_utc_now,
        server_default=func.now(),
    )

    feedback_items: Mapped[list["Feedback"]] = relationship(
        back_populates="property",
        cascade="all, delete-orphan",
    )

    def __init__(self, **kwargs: Any) -> None:
        kwargs.setdefault("listing_purpose", "buy")
        super().__init__(**kwargs)
