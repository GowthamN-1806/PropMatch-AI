"""SQLAlchemy ORM models for customer authentication, sessions, preferences, and email logs."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class CustomerAccount(Base):
    """Authenticated customer account with property and email notification preferences."""

    __tablename__ = "customer_accounts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    auth_user_id: Mapped[str] = mapped_column(String(128), unique=True, nullable=False, index=True)
    linked_user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), unique=True, nullable=False, index=True)
    email: Mapped[str] = mapped_column(String(320), unique=True, nullable=False, index=True)
    display_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    email_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    welcome_email_sent: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    # Property preferences
    preferred_listing_purpose: Mapped[str] = mapped_column(String(16), default="buy", nullable=False)
    preferred_communities_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    budget_min: Mapped[int | None] = mapped_column(Integer, nullable=True)
    budget_max: Mapped[int | None] = mapped_column(Integer, nullable=True)
    preferred_property_types_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    preferred_bedrooms: Mapped[int | None] = mapped_column(Integer, nullable=True)

    # Email notification preferences
    pref_essential_account: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    pref_personalized_recommendations: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    pref_saved_search_updates: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    pref_ai_summaries: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    unsubscribed_all_marketing: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False)
    last_sign_in_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    sessions = relationship("CustomerSession", back_populates="customer", cascade="all, delete-orphan")
    email_logs = relationship("EmailLog", back_populates="customer", cascade="all, delete-orphan")

    @property
    def preferred_communities(self) -> list[str]:
        try:
            data = json.loads(self.preferred_communities_json or "[]")
            return [str(x) for x in data if isinstance(x, str)]
        except Exception:
            return []

    @preferred_communities.setter
    def preferred_communities(self, value: list[str]) -> None:
        self.preferred_communities_json = json.dumps(list(dict.fromkeys(v.strip() for v in value if v.strip())))

    @property
    def preferred_property_types(self) -> list[str]:
        try:
            data = json.loads(self.preferred_property_types_json or "[]")
            return [str(x) for x in data if isinstance(x, str)]
        except Exception:
            return []

    @preferred_property_types.setter
    def preferred_property_types(self, value: list[str]) -> None:
        self.preferred_property_types_json = json.dumps(list(dict.fromkeys(v.strip() for v in value if v.strip())))


class EmailVerificationToken(Base):
    """Single-use hashed magic-link verification tokens."""

    __tablename__ = "email_verification_tokens"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    email: Mapped[str] = mapped_column(String(320), nullable=False, index=True)
    token_hash: Mapped[str] = mapped_column(String(128), unique=True, nullable=False, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class CustomerSession(Base):
    """Hashed bearer session tokens for authenticated customers."""

    __tablename__ = "customer_sessions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    customer_id: Mapped[str] = mapped_column(String(36), ForeignKey("customer_accounts.id"), nullable=False, index=True)
    token_hash: Mapped[str] = mapped_column(String(128), unique=True, nullable=False, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    customer = relationship("CustomerAccount", back_populates="sessions")


class EmailLog(Base):
    """Sanitized email delivery audit log (never stores secrets or raw auth tokens)."""

    __tablename__ = "email_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    customer_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("customer_accounts.id"), nullable=True, index=True)
    recipient_email: Mapped[str] = mapped_column(String(320), nullable=False, index=True)
    email_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    subject: Mapped[str] = mapped_column(String(240), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)  # sent | dry_run | failed | suppressed
    provider: Mapped[str] = mapped_column(String(32), default="resend", nullable=False)
    provider_message_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(128), unique=True, nullable=True, index=True)
    error_message: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    customer = relationship("CustomerAccount", back_populates="email_logs")
