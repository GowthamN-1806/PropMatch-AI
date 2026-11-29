"""Customer authentication, preferences, unsubscribe, and personalized email API routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.models.customer import CustomerAccount, EmailLog
from app.schemas.auth import (
    AuthSessionResponse,
    CustomerProfileResponse,
    EmailDeliveryResponse,
    MagicLinkRequest,
    MagicLinkResponse,
    MigrateLocalDataRequest,
    MigrateLocalDataResponse,
    SendConversationSummaryEmailRequest,
    SendPropertySummaryEmailRequest,
    SendRecommendationsEmailRequest,
    SendSavedSearchEmailRequest,
    UnsubscribeRequest,
    UnsubscribeResponse,
    UpdateCustomerPreferencesRequest,
    VerifyMagicLinkRequest,
)
from app.services import auth_service

auth_router = APIRouter(prefix="/auth", tags=["auth"])
emails_router = APIRouter(prefix="/emails", tags=["emails"])


def _extract_bearer(authorization: str | None = Header(default=None)) -> str | None:
    if not authorization:
        return None
    parts = authorization.split(" ", 1)
    if len(parts) == 2 and parts[0].lower() == "bearer":
        return parts[1].strip()
    return None


def require_customer(
    db: Session = Depends(get_db),
    bearer_token: str | None = Depends(_extract_bearer),
) -> CustomerAccount:
    return auth_service.get_current_customer(db, bearer_token)


@auth_router.post("/magic-link", response_model=MagicLinkResponse)
def request_magic_link_endpoint(
    payload: MagicLinkRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> MagicLinkResponse:
    return auth_service.request_magic_link(db=db, payload=payload, settings=settings)


@auth_router.post("/verify", response_model=AuthSessionResponse)
def verify_magic_link_endpoint(
    payload: VerifyMagicLinkRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthSessionResponse:
    return auth_service.verify_magic_link(db=db, payload=payload, settings=settings)


@auth_router.get("/me", response_model=CustomerProfileResponse)
def get_me_endpoint(
    customer: CustomerAccount = Depends(require_customer),
) -> CustomerProfileResponse:
    return auth_service.build_customer_profile(customer)


@auth_router.post("/signout", status_code=status.HTTP_204_NO_CONTENT)
def signout_endpoint(
    db: Session = Depends(get_db),
    bearer_token: str | None = Depends(_extract_bearer),
) -> None:
    auth_service.sign_out(db, bearer_token)


@auth_router.put("/preferences", response_model=CustomerProfileResponse)
def update_preferences_endpoint(
    payload: UpdateCustomerPreferencesRequest,
    customer: CustomerAccount = Depends(require_customer),
    db: Session = Depends(get_db),
) -> CustomerProfileResponse:
    return auth_service.update_customer_preferences(db=db, customer=customer, payload=payload)


@auth_router.post("/migrate-local", response_model=MigrateLocalDataResponse)
def migrate_local_endpoint(
    payload: MigrateLocalDataRequest,
    customer: CustomerAccount = Depends(require_customer),
    db: Session = Depends(get_db),
) -> MigrateLocalDataResponse:
    return auth_service.migrate_local_data(db=db, customer=customer, payload=payload)


@auth_router.post("/unsubscribe", response_model=UnsubscribeResponse)
def unsubscribe_endpoint(
    payload: UnsubscribeRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> UnsubscribeResponse:
    return auth_service.unsubscribe_by_token(
        db=db,
        token=payload.token,
        scope_override=payload.scope,
        settings=settings,
    )


@emails_router.post("/recommendations", response_model=EmailDeliveryResponse)
def send_recommendations_email_endpoint(
    payload: SendRecommendationsEmailRequest,
    customer: CustomerAccount = Depends(require_customer),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> EmailDeliveryResponse:
    return auth_service.send_personalized_recommendations_email(
        db=db,
        customer=customer,
        payload=payload,
        settings=settings,
    )


@emails_router.post("/saved-search", response_model=EmailDeliveryResponse)
def send_saved_search_email_endpoint(
    payload: SendSavedSearchEmailRequest,
    customer: CustomerAccount = Depends(require_customer),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> EmailDeliveryResponse:
    return auth_service.send_saved_search_email(
        db=db,
        customer=customer,
        payload=payload,
        settings=settings,
    )


@emails_router.post("/property-summary", response_model=EmailDeliveryResponse)
def send_property_summary_email_endpoint(
    payload: SendPropertySummaryEmailRequest,
    customer: CustomerAccount = Depends(require_customer),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> EmailDeliveryResponse:
    return auth_service.send_property_summary_email(
        db=db,
        customer=customer,
        payload=payload,
        settings=settings,
    )


@emails_router.post("/conversation-summary", response_model=EmailDeliveryResponse)
def send_conversation_summary_email_endpoint(
    payload: SendConversationSummaryEmailRequest,
    customer: CustomerAccount = Depends(require_customer),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> EmailDeliveryResponse:
    return auth_service.send_conversation_summary_email(
        db=db,
        customer=customer,
        payload=payload,
        settings=settings,
    )


@emails_router.get("/logs", response_model=list[EmailDeliveryResponse])
def list_customer_email_logs_endpoint(
    customer: CustomerAccount = Depends(require_customer),
    db: Session = Depends(get_db),
) -> list[EmailDeliveryResponse]:
    logs = db.scalars(
        select(EmailLog)
        .where(EmailLog.customer_id == customer.id)
        .order_by(desc(EmailLog.created_at))
        .limit(25)
    ).all()
    return [auth_service.build_email_delivery_response(log, log.error_message or "Delivered") for log in logs]


@emails_router.get("/logs/{log_id}", response_model=EmailDeliveryResponse)
def get_customer_email_log_endpoint(
    log_id: str,
    customer: CustomerAccount = Depends(require_customer),
    db: Session = Depends(get_db),
) -> EmailDeliveryResponse:
    log = db.get(EmailLog, log_id)
    if log is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Email log not found.")
    if log.customer_id != customer.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")
    return auth_service.build_email_delivery_response(log, log.error_message or "Delivered")
