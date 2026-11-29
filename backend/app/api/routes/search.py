"""Hybrid property search and candidate retrieval API routes (Phases 3 & 4)."""

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.ranking import HybridSearchRequest, HybridSearchResponse
from app.schemas.retrieval import CandidateSearchRequest, CandidateSearchResponse
from app.services.candidate_search_service import search_property_candidates
from app.services.hybrid_search_service import execute_hybrid_search

router = APIRouter(prefix="/search", tags=["Search"])


@router.post(
    "",
    response_model=HybridSearchResponse,
    status_code=status.HTTP_200_OK,
    summary="Run full hybrid search with explainable scoring and personalization",
)
def hybrid_search_endpoint(
    payload: HybridSearchRequest,
    db: Session = Depends(get_db),
) -> HybridSearchResponse:
    """Execute extraction, SQL hard filtering, FAISS retrieval, hybrid ranking, and explanations."""
    return execute_hybrid_search(
        query=payload.query,
        db=db,
        user_id=payload.user_id,
        top_k=payload.top_k,
        min_score=payload.min_score,
        enhance_explanations=payload.enhance_explanations,
        listing_purpose=payload.listing_purpose,
    )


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
        listing_purpose=payload.listing_purpose,
    )
