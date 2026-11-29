"""M22 Conversational Property Assistant & Source Inspection API routes."""

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.assistant import (
    AssistantChatRequest,
    AssistantChatResponse,
    ChunkSourceResponse,
)
from app.services.assistant_service import get_chunk_source, handle_assistant_chat

router = APIRouter(prefix="/assistant", tags=["Assistant & Sources"])


@router.post(
    "/chat",
    response_model=AssistantChatResponse,
    status_code=status.HTTP_200_OK,
    summary="Grounded conversational property assistant",
)
def assistant_chat_endpoint(
    payload: AssistantChatRequest,
    db: Session = Depends(get_db),
) -> AssistantChatResponse:
    """Process a conversational turn with intent routing, scoped RAG, and M21 guard."""
    return handle_assistant_chat(
        db=db,
        session_id=payload.session_id,
        message=payload.message,
        active_search_id=payload.active_search_id,
        active_property_ids=payload.active_property_ids,
        listing_purpose=payload.listing_purpose,
    )


@router.get(
    "/sources/{chunk_id:path}",
    response_model=ChunkSourceResponse,
    status_code=status.HTTP_200_OK,
    summary="Retrieve exact cited knowledge chunk for citation inspection",
)
def get_assistant_source_endpoint(
    chunk_id: str,
    session_id: str | None = Query(
        default=None, description="Optional anonymous session UUID"
    ),
    db: Session = Depends(get_db),
) -> ChunkSourceResponse:
    """Return the exact stored knowledge chunk associated with a citation ID."""
    return get_chunk_source(db=db, chunk_id=chunk_id, session_id=session_id)
