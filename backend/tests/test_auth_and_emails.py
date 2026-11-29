"""Comprehensive tests for customer passwordless authentication, welcome email, Resend delivery, preferences, unsubscribe, and user isolation."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings, get_settings
from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models.customer import CustomerAccount, EmailLog, EmailVerificationToken
from app.models.feedback import Feedback
from app.models.property import Property
from app.services import email_service


@pytest.fixture()
def auth_test_ctx(tmp_path):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    test_settings = Settings(
        RESEND_API_KEY="",
        RESEND_FROM_EMAIL="PropMatch AI <noreply@propmatch.test>",
        APP_BASE_URL="http://localhost:5173",
        AUTH_SECRET_KEY="test-auth-secret-key-for-pytest",
        MAGIC_LINK_RATE_LIMIT_PER_10MIN=3,
        EMAIL_RATE_LIMIT_PER_HOUR=15,
    )

    # Seed one Buy and one Rent property for summary & recommendation tests
    with TestingSessionLocal() as db:
        db.add_all(
            [
                Property(
                    id="prop-buy-test-1",
                    title="Marina Terrace 2BR Residence",
                    listing_purpose="buy",
                    community="Dubai Marina",
                    location="Marina Promenade, Dubai Marina",
                    property_type="Apartment",
                    bedrooms=2,
                    bathrooms=2,
                    size_sqft=1350,
                    metro_distance_m=420,
                    price_aed=2450000,
                    rental_yield=6.2,
                    estimated_annual_rent=152000,
                    service_charge=18.5,
                    investment_category="Yield",
                    lifestyle_description="Spacious waterfront apartment with marina views.",
                    nearby_facilities=["Pool", "Gym", "Parking"],
                    noise_level="Low",
                ),
                Property(
                    id="prop-rent-test-1",
                    title="Downtown Boulevard Loft",
                    listing_purpose="rent",
                    community="Downtown Dubai",
                    location="Boulevard Plaza, Downtown Dubai",
                    property_type="Apartment",
                    bedrooms=1,
                    bathrooms=2,
                    size_sqft=950,
                    metro_distance_m=300,
                    annual_rent=135000,
                    monthly_rent=11500,
                    furnishing_status="furnished",
                    lease_duration_type="long_term",
                    minimum_lease_months=12,
                    maximum_lease_months=24,
                    payment_frequency="quarterly",
                    lifestyle_description="Furnished loft steps from Dubai Mall.",
                    nearby_facilities=["Pool", "Concierge"],
                    noise_level="Moderate",
                ),
            ]
        )
        db.commit()

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_settings] = lambda: test_settings

    try:
        with TestClient(app) as client:
            yield client, TestingSessionLocal, test_settings
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)


def _extract_token_from_dev_link(dev_link: str) -> str:
    parsed = urlparse(dev_link)
    return parse_qs(parsed.query)["token"][0]


def test_new_customer_magic_link_verification_welcome_email_and_dedup(auth_test_ctx):
    client, SessionLocal, _ = auth_test_ctx

    # 1. Request magic link (dry_run because RESEND_API_KEY is empty)
    req_resp = client.post("/api/auth/magic-link", json={"email": "Alice@Example.com", "display_name": "Alice"})
    assert req_resp.status_code == 200
    req_data = req_resp.json()
    assert req_data["status"] == "dry_run"
    assert req_data["email"] == "alice@example.com"
    assert req_data["dev_magic_link"] is not None
    token = _extract_token_from_dev_link(req_data["dev_magic_link"])

    # 2. Verify magic link + migrate local saved property
    ver_resp = client.post(
        "/api/auth/verify",
        json={"token": token, "local_saved_property_ids": ["prop-buy-test-1", "prop-buy-test-1"]},
    )
    assert ver_resp.status_code == 200
    ver_data = ver_resp.json()
    assert ver_data["is_new_account"] is True
    assert ver_data["migrated_saved_count"] == 1
    assert ver_data["welcome_email_status"] == "dry_run"
    assert ver_data["customer"]["welcome_email_sent"] is True
    session_token = ver_data["session_token"]

    # 3. Reusing the same magic-link token must fail
    reuse_resp = client.post("/api/auth/verify", json={"token": token})
    assert reuse_resp.status_code == 400
    assert "already been used" in str(reuse_resp.json()).lower()

    # 4. Subsequent sign-in must NOT send a duplicate welcome email
    req2 = client.post("/api/auth/magic-link", json={"email": "alice@example.com"})
    token2 = _extract_token_from_dev_link(req2.json()["dev_magic_link"])
    ver2 = client.post("/api/auth/verify", json={"token": token2})
    assert ver2.status_code == 200
    assert ver2.json()["is_new_account"] is False
    assert ver2.json()["welcome_email_status"] is None

    with SessionLocal() as db:
        welcome_logs = db.scalars(select(EmailLog).where(EmailLog.email_type == "welcome")).all()
        assert len(welcome_logs) == 1

    # 5. Session works for /api/auth/me and is invalidated by /api/auth/signout
    me_resp = client.get("/api/auth/me", headers={"Authorization": f"Bearer {session_token}"})
    assert me_resp.status_code == 200
    assert me_resp.json()["email"] == "alice@example.com"

    signout_resp = client.post("/api/auth/signout", headers={"Authorization": f"Bearer {session_token}"})
    assert signout_resp.status_code == 204

    me_after = client.get("/api/auth/me", headers={"Authorization": f"Bearer {session_token}"})
    assert me_after.status_code == 401


def test_expired_and_invalid_tokens_rejected(auth_test_ctx):
    client, SessionLocal, _ = auth_test_ctx

    bad_resp = client.post("/api/auth/verify", json={"token": "invalid-token-1234567890"})
    assert bad_resp.status_code == 400

    req_resp = client.post("/api/auth/magic-link", json={"email": "expired@example.com"})
    token = _extract_token_from_dev_link(req_resp.json()["dev_magic_link"])

    with SessionLocal() as db:
        row = db.scalar(select(EmailVerificationToken).where(EmailVerificationToken.email == "expired@example.com"))
        row.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
        db.commit()

    exp_resp = client.post("/api/auth/verify", json={"token": token})
    assert exp_resp.status_code == 400
    assert "expired" in str(exp_resp.json()).lower()


def test_magic_link_rate_limiting(auth_test_ctx):
    client, _, _ = auth_test_ctx
    for _ in range(3):
        r = client.post("/api/auth/magic-link", json={"email": "ratelimit@example.com"})
        assert r.status_code == 200
        assert r.json()["status"] != "rate_limited"

    r4 = client.post("/api/auth/magic-link", json={"email": "ratelimit@example.com"})
    assert r4.status_code == 200
    assert r4.json()["status"] == "rate_limited"


def test_resend_live_success_and_failure_handling(auth_test_ctx, monkeypatch):
    client, _, test_settings = auth_test_ctx
    test_settings.RESEND_API_KEY = "re_test_mock_key"

    class FakeResp:
        def __init__(self, status_code: int, body: dict):
            self.status_code = status_code
            self._body = body

        def json(self):
            return self._body

    calls = []

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, url, headers=None, json=None):
            calls.append((url, headers, json))
            return FakeResp(200, {"id": "re_msg_999"})

    monkeypatch.setattr(email_service.httpx, "Client", FakeClient)

    r = client.post("/api/auth/magic-link", json={"email": "live@example.com"})
    assert r.status_code == 200
    data = r.json()
    assert data["status"] == "sent"
    assert data["dev_magic_link"] is None  # Never expose dev link when live email is sent
    assert len(calls) == 1
    assert calls[0][1]["Authorization"] == "Bearer re_test_mock_key"

    # Simulate Resend API 500 failure cleanly without crashing
    class FailingClient(FakeClient):
        def post(self, url, headers=None, json=None):
            return FakeResp(500, {"message": "internal error"})

    monkeypatch.setattr(email_service.httpx, "Client", FailingClient)
    r_fail = client.post("/api/auth/magic-link", json={"email": "fail@example.com"})
    assert r_fail.status_code == 200
    assert r_fail.json()["delivery_status"] == "failed"


def test_preferences_unsubscribe_and_personalized_emails(auth_test_ctx):
    client, SessionLocal, test_settings = auth_test_ctx
    req = client.post("/api/auth/magic-link", json={"email": "buyer@example.com"})
    token = _extract_token_from_dev_link(req.json()["dev_magic_link"])
    ver = client.post("/api/auth/verify", json={"token": token}).json()
    headers = {"Authorization": f"Bearer {ver['session_token']}"}
    customer_id = ver["customer"]["id"]

    # Update preferences
    pref_resp = client.put(
        "/api/auth/preferences",
        headers=headers,
        json={
            "display_name": "Dubai Buyer",
            "preferred_listing_purpose": "rent",
            "preferred_communities": ["Downtown Dubai"],
            "budget_max": 160000,
        },
    )
    assert pref_resp.status_code == 200
    assert pref_resp.json()["property_preferences"]["preferred_listing_purpose"] == "rent"

    # Send property summary email
    prop_email = client.post(
        "/api/emails/property-summary",
        headers=headers,
        json={"property_id": "prop-rent-test-1", "notes": "Check balcony size"},
    )
    assert prop_email.status_code == 200
    assert prop_email.json()["email_type"] == "property_summary"

    # Send conversation summary email
    conv_email = client.post(
        "/api/emails/conversation-summary",
        headers=headers,
        json={
            "title": "Downtown Rent Consultation",
            "turns": [
                {"role": "user", "content": "Show furnished apartments in Downtown Dubai"},
                {"role": "assistant", "content": "Here is Downtown Boulevard Loft."},
            ],
            "recommended_property_ids": ["prop-rent-test-1"],
        },
    )
    assert conv_email.status_code == 200
    assert conv_email.json()["email_type"] == "conversation_summary"

    # Unsubscribe via signed token
    unsub_token = email_service.generate_unsubscribe_token(customer_id, "marketing", test_settings)
    unsub_resp = client.post("/api/auth/unsubscribe", json={"token": unsub_token, "scope": "marketing"})
    assert unsub_resp.status_code == 200
    assert unsub_resp.json()["status"] == "unsubscribed"

    # Recommendations email should now be suppressed
    rec_email = client.post("/api/emails/recommendations", headers=headers, json={"listing_purpose": "rent"})
    assert rec_email.status_code == 200
    assert rec_email.json()["status"] == "suppressed"

    # Verify DB flag updated
    with SessionLocal() as db:
        acct = db.get(CustomerAccount, customer_id)
        assert acct.unsubscribed_all_marketing is True


def test_user_data_isolation_between_customers(auth_test_ctx):
    client, _, _ = auth_test_ctx

    # User A signs in and triggers property summary email
    req_a = client.post("/api/auth/magic-link", json={"email": "usera@example.com"})
    ver_a = client.post("/api/auth/verify", json={"token": _extract_token_from_dev_link(req_a.json()["dev_magic_link"])}).json()
    headers_a = {"Authorization": f"Bearer {ver_a['session_token']}"}
    email_a = client.post(
        "/api/emails/property-summary",
        headers=headers_a,
        json={"property_id": "prop-buy-test-1"},
    ).json()

    # User B signs in
    req_b = client.post("/api/auth/magic-link", json={"email": "userb@example.com"})
    ver_b = client.post("/api/auth/verify", json={"token": _extract_token_from_dev_link(req_b.json()["dev_magic_link"])}).json()
    headers_b = {"Authorization": f"Bearer {ver_b['session_token']}"}

    # User B cannot access User A's email log
    forbidden_resp = client.get(f"/api/emails/logs/{email_a['email_log_id']}", headers=headers_b)
    assert forbidden_resp.status_code == 403

    # User B's logs do not include User A's logs
    logs_b = client.get("/api/emails/logs", headers=headers_b).json()
    assert all(item["recipient_email"] == "userb@example.com" for item in logs_b)

    # Unauthenticated request rejected with 401
    unauth = client.get("/api/auth/me")
    assert unauth.status_code == 401
