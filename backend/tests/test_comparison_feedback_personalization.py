"""Tests for M10 property comparison, M11 feedback persistence, and M12 personalization."""

from __future__ import annotations

import hashlib
import re
import sys
import uuid
from collections.abc import Generator
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, func, select
from sqlalchemy.orm import Session, sessionmaker

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from app.ai.embeddings.index_manager import build_property_embeddings_and_index
from app.ai.ranking.personalization_service import (
    compute_user_reaction_profile,
    get_personalized_recommendations,
)
from app.core.config import Settings
from app.db.init_db import init_db
from app.db.session import get_db
from app.main import app
from app.models import Feedback, Property, User
from app.schemas.comparison import ComparisonPropertyItem
from app.services.comparison_service import (
    _build_verdict,
    _pick_min_winners,
    _pick_quietest_winners,
    compare_properties,
)
from app.services.feedback_service import create_anonymous_user, record_feedback_signal
from generate_properties import generate_synthetic_properties
from seed_database import seed_properties_session


class _DeterministicEncoder:
    dim = 384

    def encode(self, texts: list[str], batch_size: int = 64) -> np.ndarray:  # noqa: ARG002
        vectors = np.zeros((len(texts), self.dim), dtype=np.float32)
        for row_idx, text in enumerate(texts):
            tokens = re.findall(r"[a-z]+", text.lower())
            for token in tokens:
                digest = hashlib.sha256(token.encode("utf-8")).digest()
                bucket = int.from_bytes(digest[:2], "big") % self.dim
                sign = 1.0 if digest[2] % 2 == 0 else -1.0
                vectors[row_idx, bucket] += sign
            norm = float(np.linalg.norm(vectors[row_idx]))
            if norm > 0.0:
                vectors[row_idx] /= norm
            else:
                vectors[row_idx, 0] = 1.0
        return vectors.astype(np.float32)


@pytest.fixture()
def phase4_env(tmp_path: Path) -> Generator[tuple[Session, Settings], None, None]:
    db_path = tmp_path / "test_phase4.db"
    index_dir = tmp_path / "indexes"

    test_engine = create_engine(
        f"sqlite:///{db_path.as_posix()}",
        connect_args={"check_same_thread": False},
    )

    @event.listens_for(test_engine, "connect")
    def _enable_fk(dbapi_connection: object, _record: object) -> None:
        cursor = dbapi_connection.cursor()  # type: ignore[attr-defined]
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    TestingSessionLocal = sessionmaker(
        bind=test_engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
        class_=Session,
    )

    init_db(test_engine)
    payload = generate_synthetic_properties()
    settings = Settings(GEMINI_API_KEY="", INDEX_DIR=index_dir)

    with TestingSessionLocal() as session:
        seed_properties_session(session, payload)
        build_property_embeddings_and_index(
            db=session,
            force=True,
            encoder=_DeterministicEncoder(),
            settings=settings,
        )
        yield session, settings

    test_engine.dispose()


def test_comparison_two_and_four_properties_and_winners(
    phase4_env: tuple[Session, Settings],
) -> None:
    db, _ = phase4_env
    # Pick 4 distinct properties across communities/noise/yields
    p_quiet = db.scalar(select(Property).where(Property.noise_level == "Quiet").limit(1))
    p_lively = db.scalar(select(Property).where(Property.noise_level == "Lively").limit(1))
    assert p_quiet is not None and p_lively is not None

    res_two = compare_properties(db, [p_quiet.id, p_lively.id])
    assert len(res_two.properties) == 2
    assert p_quiet.id in res_two.winners.quietest
    assert res_two.verdict

    four_props = list(db.scalars(select(Property).order_by(Property.id.asc()).limit(4)).all())
    four_ids = [p.id for p in four_props]
    res_four = compare_properties(db, four_ids)
    assert len(res_four.properties) == 4

    min_ppsf = min(p.price_aed / p.size_sqft for p in four_props)
    expected_best_value = [
        p.id for p in four_props if round(p.price_aed / p.size_sqft, 2) == round(min_ppsf, 2)
    ]
    assert set(res_four.winners.best_value) == set(expected_best_value)

    max_yield = max(p.rental_yield for p in four_props)
    assert set(res_four.winners.best_yield) == {
        p.id for p in four_props if p.rental_yield == max_yield
    }


def test_comparison_validation_and_missing_values_handling(
    phase4_env: tuple[Session, Settings],
) -> None:
    db, _ = phase4_env

    def _override_get_db() -> Generator[Session, None, None]:
        yield db

    app.dependency_overrides[get_db] = _override_get_db
    try:
        with TestClient(app) as client:
            dup = client.post(
                "/api/properties/compare",
                json={"property_ids": ["pm-dxb-001", "pm-dxb-001"]},
            )
            assert dup.status_code == 422
            assert dup.json()["error"]["code"] == "DUPLICATE_PROPERTY_IDS"

            too_few = client.post(
                "/api/properties/compare",
                json={"property_ids": ["pm-dxb-001"]},
            )
            assert too_few.status_code == 422
            assert too_few.json()["error"]["code"] == "INVALID_COMPARISON_COUNT"

            too_many = client.post(
                "/api/properties/compare",
                json={
                    "property_ids": [
                        "pm-dxb-001",
                        "pm-dxb-002",
                        "pm-dxb-003",
                        "pm-dxb-004",
                        "pm-dxb-005",
                    ]
                },
            )
            assert too_many.status_code == 422

            missing = client.post(
                "/api/properties/compare",
                json={"property_ids": ["pm-dxb-001", "does-not-exist"]},
            )
            assert missing.status_code == 404
            assert missing.json()["error"]["code"] == "PROPERTY_NOT_FOUND"
    finally:
        app.dependency_overrides.clear()

    # Missing/None comparison fields do not fabricate values or crash winner selection
    sparse_items = [
        ComparisonPropertyItem(
            id="sparse-1",
            title="Sparse 1",
            community="Dubai Marina",
            property_type="Apartment",
            bedrooms=None,
            price_aed=None,
            price_per_sqft=None,
            size_sqft=None,
            metro_distance_m=None,
            rental_yield=None,
            estimated_annual_rent=None,
            noise_level=None,
            nearby_facilities=[],
        ),
        ComparisonPropertyItem(
            id="sparse-2",
            title="Sparse 2",
            community="Dubai Marina",
            property_type="Apartment",
            bedrooms=2,
            price_aed=1_500_000,
            price_per_sqft=1500.0,
            size_sqft=1000,
            metro_distance_m=500,
            rental_yield=6.2,
            estimated_annual_rent=93_000,
            noise_level="Moderate",
            nearby_facilities=[],
        ),
    ]
    assert _pick_min_winners(sparse_items, "price_per_sqft") == ["sparse-2"]
    assert _pick_quietest_winners(sparse_items) == ["sparse-2"]
    assert sparse_items[0].price_per_sqft is None


def test_feedback_upsert_and_duplicate_prevention(
    phase4_env: tuple[Session, Settings],
) -> None:
    db, settings = phase4_env
    user = create_anonymous_user(db)

    # Like -> Save -> Dislike (upsert replaces like) -> Unsave (upsert replaces save)
    r_like = record_feedback_signal(db, user.user_id, "pm-dxb-001", "like", settings=settings)
    assert r_like.reaction_state == "like"
    assert r_like.bookmark_state is None
    assert r_like.preference_vector_updated is True

    r_save = record_feedback_signal(db, user.user_id, "pm-dxb-001", "save", settings=settings)
    assert r_save.reaction_state == "like"
    assert r_save.bookmark_state == "save"
    assert r_save.preference_vector_updated is False

    r_dislike = record_feedback_signal(db, user.user_id, "pm-dxb-001", "dislike", settings=settings)
    assert r_dislike.reaction_state == "dislike"
    assert r_dislike.bookmark_state == "save"
    assert r_dislike.preference_vector_updated is True

    r_unsave = record_feedback_signal(db, user.user_id, "pm-dxb-001", "unsave", settings=settings)
    assert r_unsave.reaction_state == "dislike"
    assert r_unsave.bookmark_state == "unsave"

    # Exactly 1 reaction row and 1 bookmark row (no duplicates)
    row_count = db.scalar(
        select(func.count(Feedback.id)).where(
            Feedback.user_id == user.user_id,
            Feedback.property_id == "pm-dxb-001",
        )
    )
    assert row_count == 2


def test_feedback_invalid_user_and_property_ids(
    phase4_env: tuple[Session, Settings],
) -> None:
    db, _ = phase4_env
    valid_user = create_anonymous_user(db)

    def _override_get_db() -> Generator[Session, None, None]:
        yield db

    app.dependency_overrides[get_db] = _override_get_db
    try:
        with TestClient(app) as client:
            bad_uuid = client.post(
                "/api/feedback",
                json={"user_id": "not-a-uuid", "property_id": "pm-dxb-001", "signal": "like"},
            )
            assert bad_uuid.status_code == 422

            unknown_user = client.post(
                "/api/feedback",
                json={"user_id": str(uuid.uuid4()), "property_id": "pm-dxb-001", "signal": "like"},
            )
            assert unknown_user.status_code == 404
            assert unknown_user.json()["error"]["code"] == "USER_NOT_FOUND"

            unknown_prop = client.post(
                "/api/feedback",
                json={"user_id": valid_user.user_id, "property_id": "pm-missing", "signal": "like"},
            )
            assert unknown_prop.status_code == 404
            assert unknown_prop.json()["error"]["code"] == "PROPERTY_NOT_FOUND"
    finally:
        app.dependency_overrides.clear()


def test_personalization_vector_save_isolation_disliked_exclusion_and_cold_start(
    phase4_env: tuple[Session, Settings],
) -> None:
    db, settings = phase4_env
    user = create_anonymous_user(db)

    # Cold-start before any reaction
    cold = get_personalized_recommendations(db, user.user_id, top_k=5, settings=settings)
    assert cold.is_cold_start is True
    assert cold.total_recommendations == 5
    yields = [item.property.rental_yield for item in cold.recommendations]
    assert yields == sorted(yields, reverse=True)

    # Save/unsave MUST NOT create a reaction preference vector
    record_feedback_signal(db, user.user_id, "pm-dxb-001", "save", settings=settings)
    profile_after_save = compute_user_reaction_profile(db, user.user_id, settings=settings)
    assert profile_after_save.preference_vector is None
    still_cold = get_personalized_recommendations(db, user.user_id, top_k=5, settings=settings)
    assert still_cold.is_cold_start is True
    assert still_cold.saved_count == 1

    # Like & Dislike update normalized vector and exclude disliked properties
    record_feedback_signal(db, user.user_id, "pm-dxb-121", "like", settings=settings)
    record_feedback_signal(db, user.user_id, "pm-dxb-016", "dislike", settings=settings)

    profile = compute_user_reaction_profile(db, user.user_id, settings=settings)
    assert profile.preference_vector is not None
    assert profile.preference_vector.shape == (384,)
    assert float(np.linalg.norm(profile.preference_vector)) == pytest.approx(1.0, abs=1e-5)

    warm = get_personalized_recommendations(db, user.user_id, top_k=20, settings=settings)
    assert warm.is_cold_start is False
    assert "pm-dxb-016" in warm.excluded_disliked_ids
    assert all(item.property.id != "pm-dxb-016" for item in warm.recommendations)
    assert all(0.0 <= item.personalization_score <= 1.0 for item in warm.recommendations)
