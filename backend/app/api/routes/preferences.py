"""Preference extraction API routes (M2 + M3, Buy & Rent)."""

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.ai.extraction.preference_service import extract_and_validate_preferences
from app.db.session import get_db
from app.schemas.preferences import PreferenceExtractRequest, PreferenceExtractResponse

router = APIRouter(prefix="/preferences", tags=["Preferences"])


@router.post(
    "/extract",
    response_model=PreferenceExtractResponse,
    status_code=status.HTTP_200_OK,
    summary="Extract and validate structured Buy or Rent preferences from natural language",
)
def extract_preferences_endpoint(
    payload: PreferenceExtractRequest,
    db: Session = Depends(get_db),
) -> PreferenceExtractResponse:
    """Extract, validate, and normalize preferences using Gemini with deterministic fallback."""
    return extract_and_validate_preferences(
        query=payload.query,
        db=db,
        listing_purpose=payload.listing_purpose,
    )
