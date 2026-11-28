"""SQLAlchemy 2.0 Property ORM model."""

from datetime import datetime, timezone
from typing import TYPE_CHECKING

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


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Property(Base):
    """Represents a Dubai real estate property listing (demo/synthetic or real)."""

    __tablename__ = "properties"

    __table_args__ = (
        CheckConstraint("bedrooms >= 0", name="ck_properties_bedrooms_non_negative"),
        CheckConstraint("bathrooms >= 1", name="ck_properties_bathrooms_positive"),
        CheckConstraint("price_aed > 0", name="ck_properties_price_positive"),
        CheckConstraint("size_sqft > 0", name="ck_properties_size_positive"),
        CheckConstraint("metro_distance_m >= 0", name="ck_properties_metro_non_negative"),
        CheckConstraint("rental_yield >= 0", name="ck_properties_yield_non_negative"),
        CheckConstraint(
            "estimated_annual_rent >= 0",
            name="ck_properties_annual_rent_non_negative",
        ),
        CheckConstraint(
            "service_charge >= 0",
            name="ck_properties_service_charge_non_negative",
        ),
        Index(
            "ix_properties_community_type_price",
            "community",
            "property_type",
            "price_aed",
        ),
        Index("ix_properties_bedrooms_price", "bedrooms", "price_aed"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    community: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    location: Mapped[str] = mapped_column(String(255), nullable=False)
    property_type: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    bedrooms: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    bathrooms: Mapped[int] = mapped_column(Integer, nullable=False)
    price_aed: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    size_sqft: Mapped[int] = mapped_column(Integer, nullable=False)
    metro_distance_m: Mapped[int] = mapped_column(Integer, nullable=False)
    nearby_facilities: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    lifestyle_description: Mapped[str] = mapped_column(Text, nullable=False)
    noise_level: Mapped[str] = mapped_column(String(30), nullable=False)
    rental_yield: Mapped[float] = mapped_column(Float, nullable=False)
    estimated_annual_rent: Mapped[int] = mapped_column(Integer, nullable=False)
    service_charge: Mapped[float] = mapped_column(Float, nullable=False)
    investment_category: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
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
