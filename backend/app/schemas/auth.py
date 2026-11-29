"""Pydantic v2 schemas for customer authentication, preferences, and personalized emails."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator


def _normalize_email(value: str) -> str:
    cleaned = value.strip().lower()
    if "@" not in cleaned or "." not in cleaned.split("@", 1)[-1] or len(cleaned) < 5:
        raise ValueError("Please enter a valid email address.")
    return cleaned


class MagicLinkRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=320)
    display_name: str | None = Field(default=None, max_length=120)
    redirect_to: str | None = Field(default=None, max_length=500)

    @field_validator("email")
    @classmethod
    def validate_email(cls, v: str) -> str:
        return _normalize_email(v)


class MagicLinkResponse(BaseModel):
    status: Literal["sent", "dry_run", "rate_limited"]
    message: str
    auth_provider: Literal["supabase", "local_magic_link"]
    email: str
    expires_in_seconds: int
    delivery_status: str
    dev_magic_link: str | None = None


class VerifyMagicLinkRequest(BaseModel):
    token: str | None = Field(default=None, min_length=10, max_length=256)
    supabase_access_token: str | None = Field(default=None, min_length=20, max_length=4096)
    anonymous_user_id: str | None = Field(default=None, max_length=64)
    local_saved_property_ids: list[str] = Field(default_factory=list, max_length=200)


class PropertyPreferencesSchema(BaseModel):
    preferred_listing_purpose: Literal["buy", "rent"] = "buy"
    preferred_communities: list[str] = Field(default_factory=list, max_length=20)
    budget_min: int | None = Field(default=None, ge=0)
    budget_max: int | None = Field(default=None, ge=0)
    preferred_property_types: list[str] = Field(default_factory=list, max_length=15)
    preferred_bedrooms: int | None = Field(default=None, ge=0, le=20)


class EmailPreferencesSchema(BaseModel):
    pref_essential_account: bool = True
    pref_personalized_recommendations: bool = True
    pref_saved_search_updates: bool = True
    pref_ai_summaries: bool = True
    unsubscribed_all_marketing: bool = False


class CustomerProfileResponse(BaseModel):
    id: str
    auth_user_id: str
    linked_user_id: str
    email: str
    display_name: str | None
    email_verified: bool
    welcome_email_sent: bool
    property_preferences: PropertyPreferencesSchema
    email_preferences: EmailPreferencesSchema
    created_at: datetime
    last_sign_in_at: datetime | None


class AuthSessionResponse(BaseModel):
    session_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_at: datetime
    is_new_account: bool
    welcome_email_status: str | None = None
    migrated_saved_count: int = 0
    customer: CustomerProfileResponse


class UpdateCustomerPreferencesRequest(BaseModel):
    display_name: str | None = Field(default=None, max_length=120)
    preferred_listing_purpose: Literal["buy", "rent"] | None = None
    preferred_communities: list[str] | None = Field(default=None, max_length=20)
    budget_min: int | None = Field(default=None, ge=0)
    budget_max: int | None = Field(default=None, ge=0)
    preferred_property_types: list[str] | None = Field(default=None, max_length=15)
    preferred_bedrooms: int | None = Field(default=None, ge=0, le=20)
    pref_personalized_recommendations: bool | None = None
    pref_saved_search_updates: bool | None = None
    pref_ai_summaries: bool | None = None
    unsubscribed_all_marketing: bool | None = None


class MigrateLocalDataRequest(BaseModel):
    anonymous_user_id: str | None = Field(default=None, max_length=64)
    local_saved_property_ids: list[str] = Field(default_factory=list, max_length=200)


class MigrateLocalDataResponse(BaseModel):
    migrated_saved_count: int
    total_saved_count: int


class UnsubscribeRequest(BaseModel):
    token: str = Field(..., min_length=10, max_length=512)
    scope: Literal["marketing", "recommendations", "saved_searches", "ai_summaries"] = "marketing"


class UnsubscribeResponse(BaseModel):
    status: Literal["unsubscribed"]
    email: str
    scope: str
    message: str


class SendRecommendationsEmailRequest(BaseModel):
    listing_purpose: Literal["buy", "rent"] | None = None
    top_k: int = Field(default=5, ge=1, le=10)


class SendSavedSearchEmailRequest(BaseModel):
    query: str = Field(..., min_length=2, max_length=300)
    listing_purpose: Literal["buy", "rent"] | None = None
    top_k: int = Field(default=5, ge=1, le=10)


class SendPropertySummaryEmailRequest(BaseModel):
    property_id: str = Field(..., min_length=1, max_length=64)
    notes: str | None = Field(default=None, max_length=1000)


class ConversationTurnSnippet(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(..., min_length=1, max_length=4000)


class SendConversationSummaryEmailRequest(BaseModel):
    title: str = Field(default="Your PropMatch AI Property Consultation", max_length=180)
    turns: list[ConversationTurnSnippet] = Field(..., min_length=1, max_length=40)
    recommended_property_ids: list[str] = Field(default_factory=list, max_length=10)


class EmailDeliveryResponse(BaseModel):
    email_log_id: str
    email_type: str
    recipient_email: str
    status: Literal["sent", "dry_run", "failed", "suppressed"]
    provider: str
    provider_message_id: str | None = None
    message: str
    created_at: datetime
