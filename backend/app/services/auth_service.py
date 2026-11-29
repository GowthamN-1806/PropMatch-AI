"""Customer authentication, session management, data migration, and personalized email workflows."""

from __future__ import annotations

import hashlib
import logging
import secrets
import uuid
from datetime import datetime, timedelta, timezone

import httpx
from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ai.ranking.personalization_service import get_personalized_recommendations
from app.core.config import Settings, get_settings
from app.models.customer import (
    CustomerAccount,
    CustomerSession,
    EmailLog,
    EmailVerificationToken,
)
from app.models.feedback import Feedback
from app.models.property import Property
from app.models.search import Search
from app.models.user import User
from app.schemas.auth import (
    AuthSessionResponse,
    CustomerProfileResponse,
    EmailDeliveryResponse,
    EmailPreferencesSchema,
    MagicLinkRequest,
    MagicLinkResponse,
    MigrateLocalDataRequest,
    MigrateLocalDataResponse,
    PropertyPreferencesSchema,
    SendConversationSummaryEmailRequest,
    SendPropertySummaryEmailRequest,
    SendRecommendationsEmailRequest,
    SendSavedSearchEmailRequest,
    UnsubscribeResponse,
    UpdateCustomerPreferencesRequest,
    VerifyMagicLinkRequest,
)
from app.services.email_service import (
    generate_unsubscribe_token,
    render_conversation_summary_email,
    render_magic_link_email,
    render_property_summary_email,
    render_recommendations_email,
    render_saved_search_email,
    render_welcome_email,
    send_email,
    verify_unsubscribe_token,
)
from app.services.hybrid_search_service import execute_hybrid_search

logger = logging.getLogger(__name__)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _as_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def _hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def build_customer_profile(customer: CustomerAccount) -> CustomerProfileResponse:
    return CustomerProfileResponse(
        id=customer.id,
        auth_user_id=customer.auth_user_id,
        linked_user_id=customer.linked_user_id,
        email=customer.email,
        display_name=customer.display_name,
        email_verified=customer.email_verified,
        welcome_email_sent=customer.welcome_email_sent,
        property_preferences=PropertyPreferencesSchema(
            preferred_listing_purpose="rent" if customer.preferred_listing_purpose == "rent" else "buy",
            preferred_communities=customer.preferred_communities,
            budget_min=customer.budget_min,
            budget_max=customer.budget_max,
            preferred_property_types=customer.preferred_property_types,
            preferred_bedrooms=customer.preferred_bedrooms,
        ),
        email_preferences=EmailPreferencesSchema(
            pref_essential_account=customer.pref_essential_account,
            pref_personalized_recommendations=customer.pref_personalized_recommendations,
            pref_saved_search_updates=customer.pref_saved_search_updates,
            pref_ai_summaries=customer.pref_ai_summaries,
            unsubscribed_all_marketing=customer.unsubscribed_all_marketing,
        ),
        created_at=_as_utc(customer.created_at),
        last_sign_in_at=_as_utc(customer.last_sign_in_at) if customer.last_sign_in_at else None,
    )


def build_email_delivery_response(log: EmailLog, message: str) -> EmailDeliveryResponse:
    return EmailDeliveryResponse(
        email_log_id=log.id,
        email_type=log.email_type,
        recipient_email=log.recipient_email,
        status=log.status,  # type: ignore[arg-type]
        provider=log.provider,
        provider_message_id=log.provider_message_id,
        message=message,
        created_at=_as_utc(log.created_at),
    )


def _ensure_user_record(db: Session, user_id: str | None = None) -> User:
    target_id = user_id or str(uuid.uuid4())
    user = db.get(User, target_id)
    if user is None:
        user = User(id=target_id)
        db.add(user)
        db.flush()
    return user


def _migrate_saved_and_anonymous_data(
    db: Session,
    customer: CustomerAccount,
    anonymous_user_id: str | None,
    local_saved_property_ids: list[str],
) -> int:
    migrated_count = 0
    existing_saved_ids = set(
        db.scalars(
            select(Feedback.property_id).where(
                Feedback.user_id == customer.linked_user_id,
                Feedback.feedback_type == "save",
            )
        ).all()
    )
    existing_categories = set(
        db.execute(
            select(Feedback.property_id, Feedback.signal_category).where(
                Feedback.user_id == customer.linked_user_id
            )
        ).all()
    )

    if anonymous_user_id and anonymous_user_id.strip() and anonymous_user_id.strip() != customer.linked_user_id:
        anon_id = anonymous_user_id.strip()
        anon_feedback = db.scalars(select(Feedback).where(Feedback.user_id == anon_id)).all()
        for fb in anon_feedback:
            if (fb.property_id, fb.signal_category) in existing_categories:
                continue
            existing_categories.add((fb.property_id, fb.signal_category))
            if fb.feedback_type == "save":
                existing_saved_ids.add(fb.property_id)
                migrated_count += 1
            db.add(
                Feedback(
                    user_id=customer.linked_user_id,
                    property_id=fb.property_id,
                    search_id=fb.search_id,
                    feedback_type=fb.feedback_type,
                    signal_category=fb.signal_category,
                    created_at=fb.created_at,
                )
            )
        anon_searches = db.scalars(select(Search).where(Search.user_id == anon_id)).all()
        for s in anon_searches:
            s.user_id = customer.linked_user_id

    clean_ids = [pid.strip() for pid in local_saved_property_ids if isinstance(pid, str) and pid.strip()]
    if clean_ids:
        valid_props = set(db.scalars(select(Property.id).where(Property.id.in_(clean_ids))).all())
        for pid in clean_ids:
            if pid in valid_props and (pid, "bookmark") not in existing_categories:
                existing_categories.add((pid, "bookmark"))
                existing_saved_ids.add(pid)
                db.add(
                    Feedback(
                        user_id=customer.linked_user_id,
                        property_id=pid,
                        feedback_type="save",
                        signal_category="bookmark",
                    )
                )
                migrated_count += 1

    db.flush()
    return migrated_count


def request_magic_link(
    db: Session,
    payload: MagicLinkRequest,
    settings: Settings | None = None,
) -> MagicLinkResponse:
    cfg = settings or get_settings()
    email = payload.email.strip().lower()
    ten_min_ago = _utcnow() - timedelta(minutes=10)
    recent_requests = db.scalar(
        select(func.count(EmailVerificationToken.id)).where(
            EmailVerificationToken.email == email,
            EmailVerificationToken.created_at >= ten_min_ago,
        )
    ) or 0
    if int(recent_requests) >= cfg.MAGIC_LINK_RATE_LIMIT_PER_10MIN:
        return MagicLinkResponse(
            status="rate_limited",
            message="Too many sign-in links requested recently. Please wait a few minutes and try again.",
            auth_provider="supabase" if cfg.has_supabase_auth else "local_magic_link",
            email=email,
            expires_in_seconds=cfg.AUTH_TOKEN_TTL_SECONDS,
            delivery_status="suppressed",
        )

    base_redirect = (payload.redirect_to or f"{cfg.APP_BASE_URL.rstrip('/')}/auth/callback").strip()

    # Optional pre-store display_name if customer already exists or will be created
    existing_customer = db.scalar(select(CustomerAccount).where(CustomerAccount.email == email))
    if existing_customer is not None and payload.display_name and not existing_customer.display_name:
        existing_customer.display_name = payload.display_name.strip()

    if cfg.has_supabase_auth:
        try:
            with httpx.Client(timeout=10.0) as client:
                resp = client.post(
                    f"{cfg.SUPABASE_URL.rstrip('/')}/auth/v1/otp",
                    headers={
                        "apikey": cfg.SUPABASE_ANON_KEY.strip(),
                        "Authorization": f"Bearer {cfg.SUPABASE_ANON_KEY.strip()}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "email": email,
                        "create_user": True,
                        "email_redirect_to": base_redirect,
                    },
                )
            if 200 <= resp.status_code < 300:
                return MagicLinkResponse(
                    status="sent",
                    message="A secure sign-in link has been sent to your email address.",
                    auth_provider="supabase",
                    email=email,
                    expires_in_seconds=cfg.AUTH_TOKEN_TTL_SECONDS,
                    delivery_status="sent",
                )
            logger.warning("Supabase OTP request failed with status=%s; falling back to local magic link.", resp.status_code)
        except Exception as exc:
            logger.warning("Supabase OTP transport error (%s); falling back to local magic link.", type(exc).__name__)

    raw_token = secrets.token_urlsafe(32)
    token_row = EmailVerificationToken(
        email=email,
        token_hash=_hash_token(raw_token),
        expires_at=_utcnow() + timedelta(seconds=cfg.AUTH_TOKEN_TTL_SECONDS),
    )
    db.add(token_row)
    db.commit()

    separator = "&" if "?" in base_redirect else "?"
    magic_link_url = f"{base_redirect}{separator}token={raw_token}"
    rendered = render_magic_link_email(
        magic_link_url=magic_link_url,
        ttl_minutes=max(1, cfg.AUTH_TOKEN_TTL_SECONDS // 60),
    )
    log_entry = send_email(
        db=db,
        recipient_email=email,
        email_type="magic_link",
        rendered=rendered,
        customer_id=existing_customer.id if existing_customer else None,
        settings=cfg,
        skip_rate_limit=True,
    )

    if log_entry.status == "sent":
        return MagicLinkResponse(
            status="sent",
            message="A secure verification link has been sent to your email.",
            auth_provider="local_magic_link",
            email=email,
            expires_in_seconds=cfg.AUTH_TOKEN_TTL_SECONDS,
            delivery_status="sent",
        )

    return MagicLinkResponse(
        status="dry_run",
        message=(
            "RESEND_API_KEY is not configured, so live email delivery was skipped (dry_run). "
            "Use the verification link below in local development."
        ),
        auth_provider="local_magic_link",
        email=email,
        expires_in_seconds=cfg.AUTH_TOKEN_TTL_SECONDS,
        delivery_status=log_entry.status,
        dev_magic_link=magic_link_url,
    )


def _verify_supabase_token(access_token: str, cfg: Settings) -> tuple[str, str]:
    if not cfg.has_supabase_auth:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Supabase Auth is not configured.")
    try:
        with httpx.Client(timeout=10.0) as client:
            resp = client.get(
                f"{cfg.SUPABASE_URL.rstrip('/')}/auth/v1/user",
                headers={
                    "apikey": cfg.SUPABASE_ANON_KEY.strip(),
                    "Authorization": f"Bearer {access_token.strip()}",
                },
            )
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=f"Auth verification failed: {type(exc).__name__}")

    if resp.status_code != 200:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired verification session.")

    data = resp.json()
    auth_user_id = str(data.get("id") or "").strip()
    email = str(data.get("email") or "").strip().lower()
    if not auth_user_id or not email:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Verified email missing from auth provider.")
    return auth_user_id, email


def verify_magic_link(
    db: Session,
    payload: VerifyMagicLinkRequest,
    settings: Settings | None = None,
) -> AuthSessionResponse:
    cfg = settings or get_settings()
    now = _utcnow()

    if payload.supabase_access_token:
        auth_user_id, email = _verify_supabase_token(payload.supabase_access_token, cfg)
    elif payload.token:
        token_hash = _hash_token(payload.token.strip())
        token_row = db.scalar(select(EmailVerificationToken).where(EmailVerificationToken.token_hash == token_hash))
        if token_row is None:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid verification link.")
        if token_row.used_at is not None:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="This verification link has already been used.")
        if _as_utc(token_row.expires_at) <= now:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="This verification link has expired. Please request a new one.")
        token_row.used_at = now
        email = token_row.email
        auth_user_id = f"local:{hashlib.sha256(email.encode('utf-8')).hexdigest()[:24]}"
    else:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Verification token is required.")

    customer = db.scalar(select(CustomerAccount).where(CustomerAccount.email == email))
    is_new_account = customer is None

    if customer is None:
        user_row = _ensure_user_record(db)
        customer = CustomerAccount(
            auth_user_id=auth_user_id,
            linked_user_id=user_row.id,
            email=email,
            email_verified=True,
            welcome_email_sent=False,
            last_sign_in_at=now,
        )
        db.add(customer)
        db.flush()
    else:
        customer.email_verified = True
        customer.last_sign_in_at = now
        if payload.supabase_access_token and customer.auth_user_id.startswith("local:"):
            customer.auth_user_id = auth_user_id

    migrated_count = _migrate_saved_and_anonymous_data(
        db=db,
        customer=customer,
        anonymous_user_id=payload.anonymous_user_id,
        local_saved_property_ids=payload.local_saved_property_ids,
    )

    raw_session_token = secrets.token_urlsafe(36)
    session_expires = now + timedelta(seconds=cfg.SESSION_TTL_SECONDS)
    session_row = CustomerSession(
        customer_id=customer.id,
        token_hash=_hash_token(raw_session_token),
        expires_at=session_expires,
    )
    db.add(session_row)
    db.commit()
    db.refresh(customer)

    welcome_status: str | None = None
    if not customer.welcome_email_sent:
        unsub_token = generate_unsubscribe_token(customer.id, "marketing", cfg)
        unsub_url = f"{cfg.APP_BASE_URL.rstrip('/')}/unsubscribe?token={unsub_token}"
        prefs_url = f"{cfg.APP_BASE_URL.rstrip('/')}/account"
        welcome_rendered = render_welcome_email(
            customer=customer,
            base_url=cfg.APP_BASE_URL,
            unsubscribe_url=unsub_url,
            preferences_url=prefs_url,
        )
        welcome_log = send_email(
            db=db,
            recipient_email=customer.email,
            email_type="welcome",
            rendered=welcome_rendered,
            customer_id=customer.id,
            idempotency_key=f"welcome:{customer.id}",
            settings=cfg,
        )
        customer.welcome_email_sent = True
        db.commit()
        db.refresh(customer)
        welcome_status = welcome_log.status

    return AuthSessionResponse(
        session_token=raw_session_token,
        token_type="bearer",
        expires_at=session_expires,
        is_new_account=is_new_account,
        welcome_email_status=welcome_status,
        migrated_saved_count=migrated_count,
        customer=build_customer_profile(customer),
    )


def get_current_customer(db: Session, bearer_token: str | None) -> CustomerAccount:
    if not bearer_token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required.")
    token_hash = _hash_token(bearer_token.strip())
    session_row = db.scalar(select(CustomerSession).where(CustomerSession.token_hash == token_hash))
    if session_row is None or session_row.revoked_at is not None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or signed-out session.")
    if _as_utc(session_row.expires_at) <= _utcnow():
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session expired. Please sign in again.")

    customer = db.get(CustomerAccount, session_row.customer_id)
    if customer is None or not customer.email_verified:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Verified customer account required.")
    return customer


def sign_out(db: Session, bearer_token: str | None) -> None:
    if not bearer_token:
        return
    token_hash = _hash_token(bearer_token.strip())
    session_row = db.scalar(select(CustomerSession).where(CustomerSession.token_hash == token_hash))
    if session_row is not None and session_row.revoked_at is None:
        session_row.revoked_at = _utcnow()
        db.commit()


def update_customer_preferences(
    db: Session,
    customer: CustomerAccount,
    payload: UpdateCustomerPreferencesRequest,
) -> CustomerProfileResponse:
    if payload.display_name is not None:
        customer.display_name = payload.display_name.strip() or None
    if payload.preferred_listing_purpose is not None:
        customer.preferred_listing_purpose = payload.preferred_listing_purpose
    if payload.preferred_communities is not None:
        customer.preferred_communities = payload.preferred_communities
    if payload.budget_min is not None:
        customer.budget_min = payload.budget_min
    if payload.budget_max is not None:
        customer.budget_max = payload.budget_max
    if payload.preferred_property_types is not None:
        customer.preferred_property_types = payload.preferred_property_types
    if payload.preferred_bedrooms is not None:
        customer.preferred_bedrooms = payload.preferred_bedrooms
    if payload.pref_personalized_recommendations is not None:
        customer.pref_personalized_recommendations = payload.pref_personalized_recommendations
    if payload.pref_saved_search_updates is not None:
        customer.pref_saved_search_updates = payload.pref_saved_search_updates
    if payload.pref_ai_summaries is not None:
        customer.pref_ai_summaries = payload.pref_ai_summaries
    if payload.unsubscribed_all_marketing is not None:
        customer.unsubscribed_all_marketing = payload.unsubscribed_all_marketing

    db.commit()
    db.refresh(customer)
    return build_customer_profile(customer)


def migrate_local_data(
    db: Session,
    customer: CustomerAccount,
    payload: MigrateLocalDataRequest,
) -> MigrateLocalDataResponse:
    migrated = _migrate_saved_and_anonymous_data(
        db=db,
        customer=customer,
        anonymous_user_id=payload.anonymous_user_id,
        local_saved_property_ids=payload.local_saved_property_ids,
    )
    db.commit()
    total_saved = db.scalar(
        select(func.count(Feedback.id)).where(
            Feedback.user_id == customer.linked_user_id,
            Feedback.feedback_type == "save",
        )
    ) or 0
    return MigrateLocalDataResponse(migrated_saved_count=migrated, total_saved_count=int(total_saved))


def unsubscribe_by_token(
    db: Session,
    token: str,
    scope_override: str | None = None,
    settings: Settings | None = None,
) -> UnsubscribeResponse:
    cfg = settings or get_settings()
    parsed = verify_unsubscribe_token(token.strip(), cfg)
    if parsed is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid unsubscribe token.")
    customer_id, token_scope = parsed
    scope = scope_override or token_scope
    customer = db.get(CustomerAccount, customer_id)
    if customer is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found.")

    if scope == "recommendations":
        customer.pref_personalized_recommendations = False
    elif scope == "saved_searches":
        customer.pref_saved_search_updates = False
    elif scope == "ai_summaries":
        customer.pref_ai_summaries = False
    else:
        customer.unsubscribed_all_marketing = True
        customer.pref_personalized_recommendations = False
        customer.pref_saved_search_updates = False

    db.commit()
    return UnsubscribeResponse(
        status="unsubscribed",
        email=customer.email,
        scope=scope,
        message="Your email notification preferences have been updated.",
    )


def _marketing_links(customer_id: str, scope: str, cfg: Settings) -> tuple[str, str]:
    token = generate_unsubscribe_token(customer_id, scope, cfg)
    return (
        f"{cfg.APP_BASE_URL.rstrip('/')}/unsubscribe?token={token}",
        f"{cfg.APP_BASE_URL.rstrip('/')}/account",
    )


def _suppressed_log(
    db: Session,
    customer: CustomerAccount,
    email_type: str,
    subject: str,
    reason: str,
) -> EmailLog:
    log_entry = EmailLog(
        customer_id=customer.id,
        recipient_email=customer.email,
        email_type=email_type,
        subject=subject,
        status="suppressed",
        provider="resend",
        error_message=reason,
    )
    db.add(log_entry)
    db.commit()
    db.refresh(log_entry)
    return log_entry


def send_personalized_recommendations_email(
    db: Session,
    customer: CustomerAccount,
    payload: SendRecommendationsEmailRequest,
    settings: Settings | None = None,
) -> EmailDeliveryResponse:
    cfg = settings or get_settings()
    if customer.unsubscribed_all_marketing or not customer.pref_personalized_recommendations:
        log = _suppressed_log(
            db,
            customer,
            "recommendations",
            "Your curated Dubai property matches",
            "Personalized recommendation emails are disabled in your preferences.",
        )
        return build_email_delivery_response(log, "Skipped because personalized recommendation emails are disabled.")

    purpose = payload.listing_purpose or customer.preferred_listing_purpose or "buy"
    purpose_label = "Rental" if purpose == "rent" else "Purchase"

    recs = get_personalized_recommendations(
        db=db,
        user_id=customer.linked_user_id,
        top_k=payload.top_k,
        listing_purpose=purpose,
        settings=cfg,
    )
    prop_ids = [item.property_id for item in recs.items]
    properties = list(db.scalars(select(Property).where(Property.id.in_(prop_ids))).all()) if prop_ids else []
    if not properties:
        stmt = select(Property).where(Property.listing_purpose == purpose)
        if customer.preferred_communities:
            stmt = stmt.where(Property.community.in_(customer.preferred_communities))
        properties = list(db.scalars(stmt.limit(payload.top_k)).all())

    unsub_url, prefs_url = _marketing_links(customer.id, "recommendations", cfg)
    rendered = render_recommendations_email(
        customer=customer,
        properties=properties,
        purpose_label=purpose_label,
        base_url=cfg.APP_BASE_URL,
        unsubscribe_url=unsub_url,
        preferences_url=prefs_url,
    )
    log = send_email(
        db=db,
        recipient_email=customer.email,
        email_type="recommendations",
        rendered=rendered,
        customer_id=customer.id,
        settings=cfg,
    )
    msg = (
        f"Sent {len(properties)} {purpose} recommendations to {customer.email}."
        if log.status == "sent"
        else f"Recorded {log.status} for {len(properties)} {purpose} recommendations."
    )
    return build_email_delivery_response(log, msg)


def send_saved_search_email(
    db: Session,
    customer: CustomerAccount,
    payload: SendSavedSearchEmailRequest,
    settings: Settings | None = None,
) -> EmailDeliveryResponse:
    cfg = settings or get_settings()
    if customer.unsubscribed_all_marketing or not customer.pref_saved_search_updates:
        log = _suppressed_log(
            db,
            customer,
            "saved_search_update",
            f"Saved search update: {payload.query[:60]}",
            "Saved-search email updates are disabled in your preferences.",
        )
        return build_email_delivery_response(log, "Skipped because saved-search updates are disabled.")

    purpose = payload.listing_purpose or customer.preferred_listing_purpose or "buy"
    search_resp = execute_hybrid_search(
        query=payload.query,
        db=db,
        top_k=payload.top_k,
        user_id=customer.linked_user_id,
        listing_purpose=purpose,
        settings=cfg,
    )
    prop_ids = [r.property.id for r in search_resp.results]
    properties = list(db.scalars(select(Property).where(Property.id.in_(prop_ids))).all()) if prop_ids else []

    unsub_url, prefs_url = _marketing_links(customer.id, "saved_searches", cfg)
    rendered = render_saved_search_email(
        query=payload.query,
        properties=properties,
        base_url=cfg.APP_BASE_URL,
        unsubscribe_url=unsub_url,
        preferences_url=prefs_url,
    )
    log = send_email(
        db=db,
        recipient_email=customer.email,
        email_type="saved_search_update",
        rendered=rendered,
        customer_id=customer.id,
        settings=cfg,
    )
    msg = (
        f"Sent {len(properties)} matches for your saved search."
        if log.status == "sent"
        else f"Recorded {log.status} for saved search update."
    )
    return build_email_delivery_response(log, msg)


def send_property_summary_email(
    db: Session,
    customer: CustomerAccount,
    payload: SendPropertySummaryEmailRequest,
    settings: Settings | None = None,
) -> EmailDeliveryResponse:
    cfg = settings or get_settings()
    if not customer.pref_ai_summaries:
        log = _suppressed_log(
            db,
            customer,
            "property_summary",
            "Requested Property Summary",
            "AI summary emails are disabled in your preferences.",
        )
        return build_email_delivery_response(log, "Skipped because AI summary emails are disabled.")

    prop = db.get(Property, payload.property_id)
    if prop is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Property not found.")

    unsub_url, prefs_url = _marketing_links(customer.id, "ai_summaries", cfg)
    rendered = render_property_summary_email(
        prop=prop,
        notes=payload.notes,
        base_url=cfg.APP_BASE_URL,
        unsubscribe_url=unsub_url,
        preferences_url=prefs_url,
    )
    log = send_email(
        db=db,
        recipient_email=customer.email,
        email_type="property_summary",
        rendered=rendered,
        customer_id=customer.id,
        settings=cfg,
    )
    msg = (
        f"Property summary sent to {customer.email}."
        if log.status == "sent"
        else f"Property summary recorded with status '{log.status}'."
    )
    return build_email_delivery_response(log, msg)


def send_conversation_summary_email(
    db: Session,
    customer: CustomerAccount,
    payload: SendConversationSummaryEmailRequest,
    settings: Settings | None = None,
) -> EmailDeliveryResponse:
    cfg = settings or get_settings()
    if not customer.pref_ai_summaries:
        log = _suppressed_log(
            db,
            customer,
            "conversation_summary",
            f"Consultation summary: {payload.title[:60]}",
            "AI summary emails are disabled in your preferences.",
        )
        return build_email_delivery_response(log, "Skipped because AI summary emails are disabled.")

    properties = (
        list(db.scalars(select(Property).where(Property.id.in_(payload.recommended_property_ids))).all())
        if payload.recommended_property_ids
        else []
    )
    unsub_url, prefs_url = _marketing_links(customer.id, "ai_summaries", cfg)
    rendered = render_conversation_summary_email(
        title=payload.title,
        turns=[{"role": t.role, "content": t.content} for t in payload.turns],
        properties=properties,
        base_url=cfg.APP_BASE_URL,
        unsubscribe_url=unsub_url,
        preferences_url=prefs_url,
    )
    log = send_email(
        db=db,
        recipient_email=customer.email,
        email_type="conversation_summary",
        rendered=rendered,
        customer_id=customer.id,
        settings=cfg,
    )
    msg = (
        f"Conversation summary sent to {customer.email}."
        if log.status == "sent"
        else f"Conversation summary recorded with status '{log.status}'."
    )
    return build_email_delivery_response(log, msg)
