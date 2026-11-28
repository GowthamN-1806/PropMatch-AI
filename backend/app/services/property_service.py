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
    community: str | None = None
    property_type: str | None = None
    min_price: int | None = None
    max_price: int | None = None
    bedrooms: int | None = None


def _apply_property_filters(
    stmt: Select[tuple[Property]],
    filters: PropertyFilterParams,
) -> Select[tuple[Property]]:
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
    return stmt


def list_properties(
    db: Session,
    filters: PropertyFilterParams,
) -> tuple[list[Property], int, int]:
    """Return paginated properties matching filters along with total count and total pages."""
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


def list_communities(db: Session) -> CommunityListResponse:
    """Return all available communities and their property counts."""
    stmt = (
        select(Property.community, func.count(Property.id).label("property_count"))
        .group_by(Property.community)
        .order_by(Property.community.asc())
    )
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
