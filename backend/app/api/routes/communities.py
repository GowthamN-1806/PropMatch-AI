"""Dubai community summary API routes."""

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.community import CommunityListResponse
from app.services.property_service import list_communities

router = APIRouter(prefix="/communities", tags=["Communities"])


@router.get(
    "",
    response_model=CommunityListResponse,
    status_code=status.HTTP_200_OK,
    summary="List available communities and property counts",
)
def get_communities(db: Session = Depends(get_db)) -> CommunityListResponse:
    """Return all available communities and the number of properties in each."""
    return list_communities(db=db)
