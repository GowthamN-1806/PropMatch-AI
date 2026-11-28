"""Anonymous user registration and M11 feedback API routes."""

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.feedback import (
    AnonymousUserResponse,
    FeedbackRequest,
    FeedbackResponse,
)
from app.services.feedback_service import (
    create_anonymous_user,
    record_feedback_signal,
)

router = APIRouter(tags=["Feedback & Users"])


@router.post(
    "/users/anonymous",
    response_model=AnonymousUserResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create an anonymous UUID user identifier",
)
def create_anonymous_user_endpoint(
    db: Session = Depends(get_db),
) -> AnonymousUserResponse:
    """Register an anonymous UUID user without authentication or login."""
    return create_anonymous_user(db=db)


@router.post(
    "/feedback",
    response_model=FeedbackResponse,
    status_code=status.HTTP_200_OK,
    summary="Record or update like, dislike, save, or unsave feedback",
)
def submit_feedback_endpoint(
    payload: FeedbackRequest,
    db: Session = Depends(get_db),
) -> FeedbackResponse:
    """Persist feedback transactionally and update the user's reaction vector."""
    return record_feedback_signal(
        db=db,
        user_id=payload.user_id,
        property_id=payload.property_id,
        signal=payload.signal,
        search_id=payload.search_id,
    )
