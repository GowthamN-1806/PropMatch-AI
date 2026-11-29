"""Stage 6 tests for Rent comparison, Buy/Rent isolation, and Rent personalization."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.core.exceptions import AppException
from app.db.session import SessionLocal
from app.main import app
from app.services.comparison_service import compare_properties
from app.services.feedback_service import create_anonymous_user, record_feedback_signal
from app.ai.ranking.personalization_service import get_personalized_recommendations


def test_rent_property_comparison_winners_and_fields() -> None:
    """Rent comparison returns rental attributes, lowest rent winners, and rental verdict."""
    with SessionLocal() as db:
        result = compare_properties(
            db=db,
            property_ids=["pm-rent-001", "pm-rent-004", "pm-rent-010"],
        )

    assert len(result.properties) == 3
    assert all(p.listing_purpose == "rent" for p in result.properties)
    assert all(p.lease_duration_type is not None for p in result.properties)
    assert all(p.furnishing_status is not None for p in result.properties)
    assert all(p.payment_frequency is not None for p in result.properties)
    assert len(result.winners.lowest_monthly_rent) >= 1 or len(result.winners.lowest_annual_rent) >= 1
    assert "rent" in result.verdict.lower() or "metro" in result.verdict.lower()


def test_comparison_blocks_mixed_buy_and_rent() -> None:
    """Mixing Buy and Rent properties in comparison raises 422 MIXED_LISTING_PURPOSE."""
    with SessionLocal() as db:
        try:
            compare_properties(db=db, property_ids=["pm-dxb-001", "pm-rent-001"])
            assert False, "Expected AppException for mixed Buy and Rent comparison"
        except AppException as exc:
            assert exc.status_code == 422
            assert exc.error_code == "MIXED_LISTING_PURPOSE"


def test_personalized_recommendations_rent_cold_and_warm_start() -> None:
    """GET /api/recommendations/personalized supports listing_purpose='rent' and 'buy'."""
    with SessionLocal() as db:
        user = create_anonymous_user(db)

        # Cold start Rent
        cold_rent = get_personalized_recommendations(
            db=db,
            user_id=user.user_id,
            top_k=5,
            listing_purpose="rent",
        )
        assert cold_rent.is_cold_start is True
        assert len(cold_rent.recommendations) == 5
        assert all(item.property.listing_purpose == "rent" for item in cold_rent.recommendations)
        assert all("rental" in item.explanation.lower() for item in cold_rent.recommendations)

        # Like a Marina rental and dislike another
        record_feedback_signal(
            db=db,
            user_id=user.user_id,
            property_id="pm-rent-010",
            signal="like",
        )
        record_feedback_signal(
            db=db,
            user_id=user.user_id,
            property_id="pm-rent-001",
            signal="dislike",
        )

        # Warm start Rent
        warm_rent = get_personalized_recommendations(
            db=db,
            user_id=user.user_id,
            top_k=10,
            listing_purpose="rent",
        )
        assert warm_rent.is_cold_start is False
        assert warm_rent.liked_count == 1
        assert warm_rent.disliked_count == 1
        assert "pm-rent-001" in warm_rent.excluded_disliked_ids
        rec_ids = [item.property.id for item in warm_rent.recommendations]
        assert "pm-rent-001" not in rec_ids
        assert all(item.property.listing_purpose == "rent" for item in warm_rent.recommendations)

        # API endpoint check for listing_purpose=rent
        with TestClient(app) as client:
            resp = client.get(
                "/api/recommendations/personalized",
                params={"user_id": user.user_id, "top_k": 4, "listing_purpose": "rent"},
            )
            assert resp.status_code == 200
            payload = resp.json()
            assert len(payload["recommendations"]) == 4
            assert all(
                item["property"]["listing_purpose"] == "rent"
                for item in payload["recommendations"]
            )
