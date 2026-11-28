"""Property discovery and detail API routes."""

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.comparison import PropertyCompareRequest, PropertyCompareResponse
from app.schemas.property import PropertyListResponse, PropertyResponse
from app.services.comparison_service import compare_properties
from app.services.property_service import (
    PropertyFilterParams,
    get_property_by_id,
    list_properties,
)

router = APIRouter(prefix="/properties", tags=["Properties"])


@router.post(
    "/compare",
    response_model=PropertyCompareResponse,
    status_code=status.HTTP_200_OK,
    summary="Compare 2 to 4 properties side by side",
)
def compare_properties_endpoint(
    payload: PropertyCompareRequest,
    db: Session = Depends(get_db),
) -> PropertyCompareResponse:
    """Return a structured comparison matrix, deterministic winners, and verdict."""
    return compare_properties(
        db=db,
        property_ids=payload.property_ids,
        search_id=payload.search_id,
    )


@router.get(
    "",
    response_model=PropertyListResponse,
    status_code=status.HTTP_200_OK,
    summary="List properties with pagination and filtering",
)
def get_properties(
    page: int = Query(default=1, ge=1, description="1-based page index"),
    page_size: int = Query(
        default=12, ge=1, le=100, description="Number of items per page"
    ),
    community: str | None = Query(
        default=None, description="Filter by Dubai community name"
    ),
    property_type: str | None = Query(
        default=None,
        description="Filter by property type (Apartment, Villa, Townhouse, Studio)",
    ),
    min_price: int | None = Query(
        default=None, ge=0, description="Minimum price in AED"
    ),
    max_price: int | None = Query(
        default=None, ge=0, description="Maximum price in AED"
    ),
    bedrooms: int | None = Query(
        default=None, ge=0, description="Exact bedroom count (0 for Studio)"
    ),
    db: Session = Depends(get_db),
) -> PropertyListResponse:
    """Return paginated properties matching optional structured filters."""
    filters = PropertyFilterParams(
        page=page,
        page_size=page_size,
        community=community,
        property_type=property_type,
        min_price=min_price,
        max_price=max_price,
        bedrooms=bedrooms,
    )
    items, total, total_pages = list_properties(db=db, filters=filters)
    return PropertyListResponse(
        items=[PropertyResponse.model_validate(item) for item in items],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


@router.get(
    "/{property_id}",
    response_model=PropertyResponse,
    status_code=status.HTTP_200_OK,
    summary="Get complete property details by ID",
)
def get_property_detail(
    property_id: str,
    db: Session = Depends(get_db),
) -> PropertyResponse:
    """Return full details for a single property."""
    prop = get_property_by_id(db=db, property_id=property_id)
    return PropertyResponse.model_validate(prop)
