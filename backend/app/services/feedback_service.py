"""M11: Anonymous user creation and transactional feedback persistence service."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Literal

from fastapi import status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.ranking.personalization_service import compute_user_reaction_profile
from app.core.config import Settings, get_settings
from app.core.exceptions import AppException
from app.models.feedback import FEEDBACK_CATEGORY_MAP, Feedback
from app.models.property import Property
from app.models.search import Search
from app.models.user import User
from app.schemas.feedback import AnonymousUserResponse, FeedbackResponse


def create_anonymous_user(db: Session) -> AnonymousUserResponse:
    """Create and persist an anonymous UUID-based User record."""
    user = User()
    db.add(user)
    db.commit()
    db.refresh(user)
    return AnonymousUserResponse(
        user_id=user.id,
        created_at=user.created_at,
        last_active_at=user.last_active_at,
    )


def _validate_uuid_format(raw_id: str, field_name: str) -> str:
    try:
        parsed = uuid.UUID(raw_id.strip())
    except (ValueError, AttributeError) as exc:
        raise AppException(
            message=f"Invalid UUID format for '{field_name}'.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            error_code="INVALID_UUID",
        ) from exc
    return str(parsed)


def record_feedback_signal(
    db: Session,
    user_id: str,
    property_id: str,
    signal: Literal["like", "dislike", "save", "unsave"],
    search_id: str | None = None,
    settings: Settings | None = None,
) -> FeedbackResponse:
    """Transactionally upsert a reaction or bookmark signal and refresh preference vector."""
    normalized_user_id = _validate_uuid_format(user_id, "user_id")
    normalized_property_id = property_id.strip()

    user = db.get(User, normalized_user_id)
    if user is None:
        raise AppException(
            message=f"User '{normalized_user_id}' was not found.",
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="USER_NOT_FOUND",
        )

    prop = db.get(Property, normalized_property_id)
    if prop is None:
        raise AppException(
            message=f"Property '{normalized_property_id}' was not found.",
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="PROPERTY_NOT_FOUND",
        )

    normalized_search_id: str | None = None
    if search_id is not None and search_id.strip():
        normalized_search_id = _validate_uuid_format(search_id, "search_id")
        search_row = db.get(Search, normalized_search_id)
        if search_row is None:
            raise AppException(
                message=f"Search '{normalized_search_id}' was not found.",
                status_code=status.HTTP_404_NOT_FOUND,
                error_code="SEARCH_NOT_FOUND",
            )

    signal_category = FEEDBACK_CATEGORY_MAP[signal]

    try:
        existing = db.scalar(
            select(Feedback).where(
                Feedback.user_id == normalized_user_id,
                Feedback.property_id == normalized_property_id,
                Feedback.signal_category == signal_category,
            )
        )
        if existing is not None:
            existing.feedback_type = signal
            existing.updated_at = datetime.now(timezone.utc)
            persisted = existing
        else:
            persisted = Feedback(
                user_id=normalized_user_id,
                property_id=normalized_property_id,
                feedback_type=signal,
                signal_category=signal_category,
            )
            db.add(persisted)

        user.last_active_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(persisted)
    except Exception:
        db.rollback()
        raise

    # Fetch current reaction and bookmark state for this user-property pair.
    pair_rows = list(
        db.scalars(
            select(Feedback).where(
                Feedback.user_id == normalized_user_id,
                Feedback.property_id == normalized_property_id,
            )
        ).all()
    )
    reaction_state: Literal["like", "dislike"] | None = None
    bookmark_state: Literal["save", "unsave"] | None = None
    for row in pair_rows:
        if row.signal_category == "reaction" and row.feedback_type in ("like", "dislike"):
            reaction_state = row.feedback_type  # type: ignore[assignment]
        elif row.signal_category == "bookmark" and row.feedback_type in ("save", "unsave"):
            bookmark_state = row.feedback_type  # type: ignore[assignment]

    vector_updated = False
    if signal_category == "reaction":
        compute_user_reaction_profile(
            db=db,
            user_id=normalized_user_id,
            settings=settings or get_settings(),
            persist_vector=True,
        )
        vector_updated = True

    return FeedbackResponse(
        id=persisted.id,
        user_id=normalized_user_id,
        property_id=normalized_property_id,
        search_id=normalized_search_id,
        signal=signal,
        signal_category=signal_category,  # type: ignore[arg-type]
        reaction_state=reaction_state,
        bookmark_state=bookmark_state,
        preference_vector_updated=vector_updated,
        updated_at=persisted.updated_at,
    )
