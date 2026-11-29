"""M23 Development-only RAG Retrieval Inspector API route."""

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.ai.rag.rag_retriever import (
    RagChunkRetriever,
    get_default_rag_retriever,
)
from app.core.config import get_settings
from app.core.exceptions import AppException
from app.db.session import get_db
from app.schemas.rag import (
    InspectedChunkItem,
    RagInspectRequest,
    RagInspectResponse,
)

router = APIRouter(prefix="/rag", tags=["RAG Inspector (Dev)"])


@router.post(
    "/inspect",
    response_model=RagInspectResponse,
    status_code=status.HTTP_200_OK,
    summary="Inspect scoped RAG retrieval, cosine scores, and forced facts (dev only)",
)
def inspect_rag_retrieval_endpoint(
    payload: RagInspectRequest,
    db: Session = Depends(get_db),
) -> RagInspectResponse:
    """Return retrieval diagnostics. Disabled in production unless DEBUG is true."""
    settings = get_settings()
    if (
        not settings.ENABLE_RAG_INSPECTOR
        or (settings.ENVIRONMENT == "production" and not settings.DEBUG)
    ):
        raise AppException(
            message="RAG retrieval inspector is disabled in production.",
            status_code=status.HTTP_403_FORBIDDEN,
            error_code="DEBUG_ENDPOINT_DISABLED",
        )

    retriever = get_default_rag_retriever() if settings.INDEX_DIR == get_settings().INDEX_DIR else RagChunkRetriever(settings=settings)
    retrieval = retriever.retrieve(
        question=payload.question,
        db=db,
        property_ids=payload.property_ids or None,
        communities=payload.communities or None,
        source_types=payload.source_types or None,
        top_k=payload.top_k,
        similarity_threshold=payload.similarity_threshold,
        listing_purpose=payload.listing_purpose,
    )

    return RagInspectResponse(
        question=retrieval.question,
        retrieved_chunks=[
            InspectedChunkItem(
                chunk_id=item.chunk.chunk_id,
                source_type=item.chunk.source_type,
                title=item.chunk.title,
                property_id=item.chunk.property_id,
                community=item.chunk.community,
                cosine_similarity=item.cosine_similarity,
                is_forced=item.is_forced,
                token_estimate=item.chunk.token_estimate,
            )
            for item in retrieval.chunks
        ],
        forced_fact_chunks=retrieval.forced_chunk_ids,
        applied_scopes=retrieval.applied_scopes,
        threshold_decisions=retrieval.threshold_decisions,
        requires_abstention=retrieval.requires_abstention,
        abstention_reason=retrieval.abstention_reason,
    )
