"""SQLAlchemy 2.0 Chunk ORM model for RAG knowledge-base storage."""

from datetime import datetime, timezone

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Chunk(Base):
    """Stores a single knowledge-base chunk for scoped RAG evidence retrieval."""

    __tablename__ = "chunks"

    __table_args__ = (
        CheckConstraint(
            "source_type IN ('property_facts', 'property_story', 'area_guide', 'kb_method')",
            name="ck_chunks_valid_source_type",
        ),
        CheckConstraint("token_estimate >= 0", name="ck_chunks_token_estimate_non_negative"),
    )

    chunk_id: Mapped[str] = mapped_column(String(120), primary_key=True)
    source_type: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    source_id: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    property_id: Mapped[str | None] = mapped_column(
        String(64),
        ForeignKey("properties.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    community: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    token_estimate: Mapped[int] = mapped_column(Integer, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    dataset_version: Mapped[str] = mapped_column(String(50), nullable=False)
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
