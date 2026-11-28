"""SQLAlchemy 2.0 Feedback ORM model for user-property interaction signals."""

import uuid
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship, validates

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.property import Property
    from app.models.user import User

FEEDBACK_CATEGORY_MAP: dict[str, str] = {
    "like": "reaction",
    "dislike": "reaction",
    "save": "bookmark",
    "unsave": "bookmark",
}


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _new_uuid() -> str:
    return str(uuid.uuid4())


class Feedback(Base):
    """Stores user feedback signals (like, dislike, save, unsave) per property."""

    __tablename__ = "feedback"

    __table_args__ = (
        CheckConstraint(
            "feedback_type IN ('like', 'dislike', 'save', 'unsave')",
            name="ck_feedback_valid_type",
        ),
        CheckConstraint(
            "signal_category IN ('reaction', 'bookmark')",
            name="ck_feedback_valid_category",
        ),
        UniqueConstraint(
            "user_id",
            "property_id",
            "signal_category",
            name="uq_feedback_user_property_category",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_uuid)
    user_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    property_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("properties.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    feedback_type: Mapped[str] = mapped_column(String(20), nullable=False)
    signal_category: Mapped[str] = mapped_column(String(20), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        onupdate=_utc_now,
        server_default=func.now(),
    )

    user: Mapped["User"] = relationship(back_populates="feedback_items")
    property: Mapped["Property"] = relationship(back_populates="feedback_items")

    def __init__(self, **kwargs: Any) -> None:
        feedback_type = kwargs.get("feedback_type")
        if feedback_type in FEEDBACK_CATEGORY_MAP and "signal_category" not in kwargs:
            kwargs["signal_category"] = FEEDBACK_CATEGORY_MAP[feedback_type]
        super().__init__(**kwargs)

    @validates("feedback_type")
    def _validate_feedback_type(self, _key: str, value: str) -> str:
        if value not in FEEDBACK_CATEGORY_MAP:
            raise ValueError(
                f"Invalid feedback_type '{value}'. Expected one of {tuple(FEEDBACK_CATEGORY_MAP)}."
            )
        self.signal_category = FEEDBACK_CATEGORY_MAP[value]
        return value
