"""M12 personalized recommendations API route."""

from typing import Literal

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.ai.ranking.personalization_service import get_personalized_recommendations
from app.db.session import get_db
from app.schemas.personalization import PersonalizedRecommendationsResponse

router = APIRouter(prefix="/recommendations", tags=["Recommendations"])


@router.get(
    "/personalized",
    response_model=PersonalizedRecommendationsResponse,
    status_code=status.HTTP_200_OK,
    summary="Get personalized or cold-start property recommendations for an anonymous user",
)
def get_personalized_recommendations_endpoint(
    user_id: str = Query(..., description="Anonymous user UUID"),
    top_k: int = Query(default=10, ge=1, le=50, description="Number of recommendations"),
    listing_purpose: Literal["buy", "rent"] | None = Query(
        default=None,
        description="Optional purpose filter ('buy' or 'rent'); defaults to 'buy'.",
    ),
    db: Session = Depends(get_db),
) -> PersonalizedRecommendationsResponse:
    """Return top-N personalized recommendations excluding disliked properties."""
    return get_personalized_recommendations(
        db=db,
        user_id=user_id,
        top_k=top_k,
        listing_purpose=listing_purpose,
    )
