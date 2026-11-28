"""Candidate property retrieval API routes (M2 + M3 + M7 + M6)."""

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.retrieval import CandidateSearchRequest, CandidateSearchResponse
from app.services.candidate_search_service import search_property_candidates

router = APIRouter(prefix="/search", tags=["Search"])


@router.post(
    "/candidates",
    response_model=CandidateSearchResponse,
    status_code=status.HTTP_200_OK,
    summary="Retrieve SQL-filtered and semantically matched candidate properties",
)
def search_candidates_endpoint(
    payload: CandidateSearchRequest,
    db: Session = Depends(get_db),
) -> CandidateSearchResponse:
    """Extract preferences, apply SQL hard filters, and rank candidates by FAISS similarity."""
    return search_property_candidates(
        query=payload.query,
        db=db,
        top_k=payload.top_k,
    )
