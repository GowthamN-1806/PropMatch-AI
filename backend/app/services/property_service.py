"""SQLAlchemy 2.0 query services for properties and community summaries."""

from dataclasses import dataclass
from math import ceil

from fastapi import status
from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from app.core.exceptions import AppException
from app.models.property import Property
from app.schemas.community import CommunityCount, CommunityListResponse


@dataclass(frozen=True)
class PropertyFilterParams:
    """Filter and pagination parameters for listing properties."""

    page: int = 1
    page_size: int = 12
    listing_purpose: str | None = "buy"
    community: str | None = None
    property_type: str | None = None
    min_price: int | None = None
    max_price: int | None = None
    bedrooms: int | None = None
    bathrooms: int | None = None
    min_monthly_rent: int | None = None
    max_monthly_rent: int | None = None
    min_annual_rent: int | None = None
    max_annual_rent: int | None = None
    lease_duration_type: str | None = None
    min_lease_months: int | None = None
    max_lease_months: int | None = None
    furnishing_status: str | None = None
    payment_frequency: str | None = None


def _apply_property_filters(
    stmt: Select[tuple[Property]],
    filters: PropertyFilterParams,
) -> Select[tuple[Property]]:
    if filters.listing_purpose and filters.listing_purpose.strip().lower() != "all":
        stmt = stmt.where(
            func.lower(Property.listing_purpose) == filters.listing_purpose.strip().lower()
        )
    if filters.community and filters.community.strip():
        stmt = stmt.where(
            func.lower(Property.community) == filters.community.strip().lower()
        )
    if filters.property_type and filters.property_type.strip():
        stmt = stmt.where(
            func.lower(Property.property_type) == filters.property_type.strip().lower()
        )
    if filters.min_price is not None:
        stmt = stmt.where(Property.price_aed >= filters.min_price)
    if filters.max_price is not None:
        stmt = stmt.where(Property.price_aed <= filters.max_price)
    if filters.bedrooms is not None:
        stmt = stmt.where(Property.bedrooms == filters.bedrooms)
    if filters.bathrooms is not None:
        stmt = stmt.where(Property.bathrooms >= filters.bathrooms)

    # Rental-only structured filters (period-strict, no 12x conversions)
    if filters.min_monthly_rent is not None or filters.max_monthly_rent is not None:
        stmt = stmt.where(Property.monthly_rent.is_not(None))
    if filters.min_monthly_rent is not None:
        stmt = stmt.where(Property.monthly_rent >= filters.min_monthly_rent)
    if filters.max_monthly_rent is not None:
        stmt = stmt.where(Property.monthly_rent <= filters.max_monthly_rent)

    if filters.min_annual_rent is not None or filters.max_annual_rent is not None:
        stmt = stmt.where(Property.annual_rent.is_not(None))
    if filters.min_annual_rent is not None:
        stmt = stmt.where(Property.annual_rent >= filters.min_annual_rent)
    if filters.max_annual_rent is not None:
        stmt = stmt.where(Property.annual_rent <= filters.max_annual_rent)

    if filters.lease_duration_type and filters.lease_duration_type.strip():
        stmt = stmt.where(
            Property.lease_duration_type.is_not(None),
            func.lower(Property.lease_duration_type)
            == filters.lease_duration_type.strip().lower(),
        )
    if filters.min_lease_months is not None and filters.max_lease_months is not None:
        stmt = stmt.where(
            Property.minimum_lease_months.is_not(None),
            Property.maximum_lease_months.is_not(None),
            Property.minimum_lease_months <= filters.max_lease_months,
            Property.maximum_lease_months >= filters.min_lease_months,
        )
    elif filters.min_lease_months is not None:
        stmt = stmt.where(
            Property.maximum_lease_months.is_not(None),
            Property.maximum_lease_months >= filters.min_lease_months,
        )
    elif filters.max_lease_months is not None:
        stmt = stmt.where(
            Property.minimum_lease_months.is_not(None),
            Property.minimum_lease_months <= filters.max_lease_months,
        )

    if filters.furnishing_status and filters.furnishing_status.strip():
        stmt = stmt.where(
            Property.furnishing_status.is_not(None),
            func.lower(Property.furnishing_status)
            == filters.furnishing_status.strip().lower(),
        )
    if filters.payment_frequency and filters.payment_frequency.strip():
        stmt = stmt.where(
            Property.payment_frequency.is_not(None),
            func.lower(Property.payment_frequency)
            == filters.payment_frequency.strip().lower(),
        )
    return stmt


def list_properties(
    db: Session,
    filters: PropertyFilterParams,
) -> tuple[list[Property], int, int]:
    """Return paginated properties matching filters along with total count and total pages."""
    purpose = (filters.listing_purpose or "buy").strip().lower()
    has_rental_filters = any(
        v is not None
        for v in (
            filters.min_monthly_rent,
            filters.max_monthly_rent,
            filters.min_annual_rent,
            filters.max_annual_rent,
            filters.lease_duration_type,
            filters.min_lease_months,
            filters.max_lease_months,
            filters.furnishing_status,
            filters.payment_frequency,
        )
    )
    has_buy_price_filters = filters.min_price is not None or filters.max_price is not None

    if purpose == "buy" and has_rental_filters:
        raise AppException(
            message="Rental filters cannot be applied when listing_purpose='buy'.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            error_code="PURPOSE_FILTER_MISMATCH",
        )
    if purpose == "rent" and has_buy_price_filters:
        raise AppException(
            message="Purchase price filters (min_price/max_price) cannot be used with listing_purpose='rent'; use monthly or annual rent parameters instead.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            error_code="PURPOSE_FILTER_MISMATCH",
        )
    if (
        (filters.min_monthly_rent is not None or filters.max_monthly_rent is not None)
        and (filters.min_annual_rent is not None or filters.max_annual_rent is not None)
    ):
        raise AppException(
            message="Cannot combine monthly and annual rent bounds in one query without period conversion.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            error_code="INVALID_RENTAL_PERIOD_MIX",
        )
    if (
        filters.min_price is not None
        and filters.max_price is not None
        and filters.min_price > filters.max_price
    ):
        raise AppException(
            message="min_price cannot exceed max_price.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            error_code="INVALID_PRICE_RANGE",
        )
    if (
        filters.min_monthly_rent is not None
        and filters.max_monthly_rent is not None
        and filters.min_monthly_rent > filters.max_monthly_rent
    ):
        raise AppException(
            message="min_monthly_rent cannot exceed max_monthly_rent.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            error_code="INVALID_RENT_RANGE",
        )
    if (
        filters.min_annual_rent is not None
        and filters.max_annual_rent is not None
        and filters.min_annual_rent > filters.max_annual_rent
    ):
        raise AppException(
            message="min_annual_rent cannot exceed max_annual_rent.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            error_code="INVALID_RENT_RANGE",
        )
    if (
        filters.min_lease_months is not None
        and filters.max_lease_months is not None
        and filters.min_lease_months > filters.max_lease_months
    ):
        raise AppException(
            message="min_lease_months cannot exceed max_lease_months.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            error_code="INVALID_LEASE_RANGE",
        )

    base_query = _apply_property_filters(select(Property), filters)

    count_query = select(func.count()).select_from(base_query.subquery())
    total = int(db.scalar(count_query) or 0)

    total_pages = ceil(total / filters.page_size) if total > 0 else 0
    offset = (filters.page - 1) * filters.page_size

    items_query = (
        base_query.order_by(Property.id.asc())
        .offset(offset)
        .limit(filters.page_size)
    )
    items = list(db.scalars(items_query).all())
    return items, total, total_pages


def get_property_by_id(db: Session, property_id: str) -> Property:
    """Fetch a single property by ID or raise a 404 AppException."""
    prop = db.scalar(select(Property).where(Property.id == property_id))
    if prop is None:
        raise AppException(
            message=f"Property '{property_id}' was not found.",
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="PROPERTY_NOT_FOUND",
        )
    return prop


def list_communities(
    db: Session,
    listing_purpose: str | None = "buy",
) -> CommunityListResponse:
    """Return available communities and property counts (defaulting to Buy listings)."""
    stmt = select(Property.community, func.count(Property.id).label("property_count"))
    if listing_purpose and listing_purpose.strip().lower() != "all":
        stmt = stmt.where(
            func.lower(Property.listing_purpose) == listing_purpose.strip().lower()
        )
    stmt = stmt.group_by(Property.community).order_by(Property.community.asc())
    rows = db.execute(stmt).all()

    communities = [
        CommunityCount(community=row.community, property_count=int(row.property_count))
        for row in rows
    ]
    total_properties = sum(item.property_count for item in communities)

    return CommunityListResponse(
        communities=communities,
        total_communities=len(communities),
        total_properties=total_properties,
    )
