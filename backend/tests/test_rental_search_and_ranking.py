"""Stage 3 tests: Rental SQL filtering, hybrid ranking, explanations, FAISS isolation, and APIs."""

from __future__ import annotations

import hashlib
import re
import sys
import uuid
from collections.abc import Generator
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session, sessionmaker

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from app.ai.embeddings.index_manager import build_property_embeddings_and_index
from app.ai.ranking.explanation_service import build_deterministic_explanations
from app.ai.ranking.hybrid_ranker import (
    RankedCandidateInternal,
    compute_dynamic_weights,
    compute_furnishing_score,
    compute_lease_compatibility_score,
    compute_payment_frequency_score,
    compute_rental_budget_score,
    compute_rental_lifestyle_score,
    compute_rental_spec_score,
    rank_property_candidates,
)
from app.ai.retrieval.faiss_retriever import (
    PropertyFaissRetriever,
    SemanticMatch,
    get_default_property_retriever,
)
from app.core.config import Settings, get_settings
from app.db.init_db import init_db
from app.db.session import get_db
from app.main import app
from app.models.feedback import Feedback
from app.models.property import Property
from app.models.user import User
from app.schemas.preferences import ExtractedPreferences
from app.services.candidate_search_service import search_property_candidates
from app.services.filtering_service import filter_properties_with_relaxation
from app.services.hybrid_search_service import execute_hybrid_search
from generate_properties import generate_synthetic_properties
from generate_rentals import generate_synthetic_rentals
from seed_database import seed_properties_session, seed_rentals_session


class _DummyDualEncoder:
    """Fast deterministic 384-dim encoder over semantic property text."""

    dim = 384

    def encode(self, texts: list[str], batch_size: int = 64) -> np.ndarray:  # noqa: ARG002
        vectors = np.zeros((len(texts), self.dim), dtype=np.float32)
        for row_idx, text in enumerate(texts):
            for tok in re.findall(r"[a-z]+", text.lower()):
                digest = hashlib.sha256(tok.encode("utf-8")).digest()
                bucket = int.from_bytes(digest[:2], "big") % self.dim
                sign = 1.0 if digest[2] % 2 == 0 else -1.0
                vectors[row_idx, bucket] += sign
            norm = float(np.linalg.norm(vectors[row_idx]))
            if norm > 0.0:
                vectors[row_idx] /= norm
            else:
                vectors[row_idx, 0] = 1.0
        return vectors.astype(np.float32)


def _make_mock_rental(
    prop_id: str = "pm-rent-test-001",
    community: str = "Dubai Marina",
    property_type: str = "Apartment",
    bedrooms: int = 2,
    bathrooms: int = 2,
    monthly_rent: int | None = 10_000,
    annual_rent: int | None = 115_000,
    lease_duration_type: str | None = "long_term",
    minimum_lease_months: int | None = 12,
    maximum_lease_months: int | None = 24,
    furnishing_status: str | None = "furnished",
    payment_frequency: str | None = "quarterly",
    metro_distance_m: int = 400,
    noise_level: str = "Quiet",
) -> Property:
    return Property(
        id=prop_id,
        listing_purpose="rent",
        title=f"Mock Rental {prop_id} (Demo)",
        community=community,
        location=f"District, {community}, Dubai",
        property_type=property_type,
        bedrooms=bedrooms,
        bathrooms=bathrooms,
        price_aed=None,
        size_sqft=1100,
        metro_distance_m=metro_distance_m,
        nearby_facilities=["DMCC Metro Station", "Marina Walk", "Community Park"],
        lifestyle_description="Quiet waterfront apartment near transit and retail.",
        noise_level=noise_level,
        rental_yield=None,
        estimated_annual_rent=None,
        service_charge=None,
        investment_category=None,
        monthly_rent=monthly_rent,
        annual_rent=annual_rent,
        lease_duration_type=lease_duration_type,
        minimum_lease_months=minimum_lease_months,
        maximum_lease_months=maximum_lease_months,
        furnishing_status=furnishing_status,
        payment_frequency=payment_frequency,
        property_image=None,
        is_demo_data=True,
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )


@pytest.fixture()
def dual_seeded_env(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> Generator[tuple[Session, Settings, PropertyFaissRetriever, sessionmaker[Session]], None, None]:
    """Isolated SQLite DB (150 Buy + 150 Rent = 300 rows) + isolated temp FAISS index."""
    db_path = tmp_path / "dual_stage3.db"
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
    buy_payload = generate_synthetic_properties()
    rent_payload = generate_synthetic_rentals()

    settings = Settings(
        GEMINI_API_KEY="",
        INDEX_DIR=index_dir,
        MIN_SQL_SURVIVORS=3,
    )
    encoder = _DummyDualEncoder()

    get_default_property_retriever.cache_clear()
    get_settings.cache_clear()
    monkeypatch.setattr("app.ai.retrieval.faiss_retriever.get_settings", lambda: settings)
    monkeypatch.setattr("app.ai.extraction.preference_service.get_settings", lambda: settings)
    monkeypatch.setattr("app.services.hybrid_search_service.get_settings", lambda: settings)
    monkeypatch.setattr("app.services.candidate_search_service.get_settings", lambda: settings)
    monkeypatch.setattr("app.services.filtering_service.get_settings", lambda: settings)
    monkeypatch.setattr("app.ai.ranking.personalization_service.get_settings", lambda: settings)
    monkeypatch.setattr(
        "app.ai.embeddings.index_manager.get_default_encoder",
        lambda: encoder,
    )

    with TestingSessionLocal() as session:
        seed_properties_session(session, buy_payload)
        seed_rentals_session(session, rent_payload)
        build_property_embeddings_and_index(
            db=session,
            force=True,
            encoder=encoder,
            settings=settings,
        )
        retriever = PropertyFaissRetriever(settings=settings, encoder=encoder)
        retriever.load_index(db=session, auto_build_if_stale=False)
        yield session, settings, retriever, TestingSessionLocal

    get_default_property_retriever.cache_clear()
    get_settings.cache_clear()
    test_engine.dispose()


# ---------------------------------------------------------------------------
# A. Purpose Isolation
# ---------------------------------------------------------------------------


def test_purpose_isolation_buy_rent_and_default_search(
    dual_seeded_env: tuple[Session, Settings, PropertyFaissRetriever, sessionmaker[Session]],
) -> None:
    db, settings, retriever, _ = dual_seeded_env

    # Default search without rent wording -> Buy only
    buy_res = execute_hybrid_search(
        query="2BR apartment in Dubai Marina under 2.5M",
        db=db,
        top_k=10,
        settings=settings,
        retriever=retriever,
    )
    assert buy_res.listing_purpose == "buy"
    assert buy_res.total_results > 0
    assert all(item.property.listing_purpose == "buy" for item in buy_res.results)
    assert all(not item.property.id.startswith("pm-rent-") for item in buy_res.results)
    assert all(item.property.price_aed is not None for item in buy_res.results)
    assert all(item.property.monthly_rent is None for item in buy_res.results)

    # Rent search -> Rent only
    rent_res = execute_hybrid_search(
        query="2BR apartment to rent in Dubai Marina under 180K per year",
        db=db,
        top_k=10,
        settings=settings,
        retriever=retriever,
    )
    assert rent_res.listing_purpose == "rent"
    assert rent_res.total_results > 0
    assert all(item.property.listing_purpose == "rent" for item in rent_res.results)
    assert all(item.property.id.startswith("pm-rent-") for item in rent_res.results)
    assert all(item.property.price_aed is None for item in rent_res.results)
    assert all(item.property.rental_yield is None for item in rent_res.results)

    # Unspecified query defaults to Buy
    ambiguous = execute_hybrid_search(
        query="Quiet 2BR apartment near metro",
        db=db,
        top_k=5,
        settings=settings,
        retriever=retriever,
    )
    assert ambiguous.listing_purpose == "buy"
    assert all(item.property.listing_purpose == "buy" for item in ambiguous.results)


# ---------------------------------------------------------------------------
# B. Rental Budgets & No 12x Conversion / Leakage
# ---------------------------------------------------------------------------


def test_rental_monthly_annual_ambiguous_budget_and_no_12x_conversion(
    dual_seeded_env: tuple[Session, Settings, PropertyFaissRetriever, sessionmaker[Session]],
) -> None:
    db, _, _, _ = dual_seeded_env

    # Monthly budget strictly filters monthly_rent (8,000 - 12,000 AED/mo)
    monthly_prefs = ExtractedPreferences(
        listing_purpose="rent",
        rental_budget_period="monthly",
        monthly_budget_min=8_000,
        monthly_budget_max=12_000,
    )
    m_filter = filter_properties_with_relaxation(db, monthly_prefs, allow_relaxation=False)
    assert len(m_filter.properties) > 0
    assert all(p.listing_purpose == "rent" for p in m_filter.properties)
    assert all(
        p.monthly_rent is not None and 8_000 <= p.monthly_rent <= 12_000
        for p in m_filter.properties
    )

    # Annual budget strictly filters annual_rent (100,000 - 160,000 AED/yr)
    annual_prefs = ExtractedPreferences(
        listing_purpose="rent",
        rental_budget_period="annual",
        annual_budget_min=100_000,
        annual_budget_max=160_000,
    )
    a_filter = filter_properties_with_relaxation(db, annual_prefs, allow_relaxation=False)
    assert len(a_filter.properties) > 0
    assert all(
        p.annual_rent is not None and 100_000 <= p.annual_rent <= 160_000
        for p in a_filter.properties
    )

    # Prove NO silent 12x conversion: monthly_budget_max=10,000 without period='annual'
    # never matches against annual_rent, and setting annual_budget_max=10,000 finds 0 annual rows.
    no_conversion = ExtractedPreferences(
        listing_purpose="rent",
        rental_budget_period="annual",
        annual_budget_max=10_000,
    )
    zero_annual = filter_properties_with_relaxation(db, no_conversion, allow_relaxation=True)
    assert len(zero_annual.properties) == 0

    # Ambiguous period leaves budget unrestricted & ignores any leaked budget_max
    ambiguous_period_prefs = ExtractedPreferences(
        listing_purpose="rent",
        rental_budget_period=None,
        budget_max=1_000,
        property_type="Studio",
    )
    amb_filter = filter_properties_with_relaxation(db, ambiguous_period_prefs, allow_relaxation=False)
    assert len(amb_filter.properties) > 0
    assert all(p.property_type == "Studio" for p in amb_filter.properties)
    assert "budget_max" not in amb_filter.applied_filters


# ---------------------------------------------------------------------------
# C. Rental Constraints (Lease Terms, Furnishing, Payment, Specs)
# ---------------------------------------------------------------------------


def test_rental_sql_filters_for_lease_furnishing_payment_and_specs(
    dual_seeded_env: tuple[Session, Settings, PropertyFaissRetriever, sessionmaker[Session]],
) -> None:
    db, _, _, _ = dual_seeded_env

    # Short-term
    short_prefs = ExtractedPreferences(
        listing_purpose="rent",
        lease_duration_type="short_term",
        min_lease_months=1,
        max_lease_months=6,
    )
    short_res = filter_properties_with_relaxation(db, short_prefs, allow_relaxation=False)
    assert len(short_res.properties) > 0
    assert all(p.lease_duration_type == "short_term" for p in short_res.properties)

    # Long-term
    long_prefs = ExtractedPreferences(
        listing_purpose="rent",
        lease_duration_type="long_term",
        min_lease_months=12,
    )
    long_res = filter_properties_with_relaxation(db, long_prefs, allow_relaxation=False)
    assert len(long_res.properties) > 0
    assert all(
        p.lease_duration_type == "long_term" and (p.maximum_lease_months or 0) >= 12
        for p in long_res.properties
    )

    # Flexible
    flex_prefs = ExtractedPreferences(
        listing_purpose="rent",
        lease_duration_type="flexible",
    )
    flex_res = filter_properties_with_relaxation(db, flex_prefs, allow_relaxation=False)
    assert len(flex_res.properties) > 0
    assert all(p.lease_duration_type == "flexible" for p in flex_res.properties)

    # Intermediate duration (8 months -> lease_duration_type=None) selects compatible flexible spans
    eight_mo_prefs = ExtractedPreferences(
        listing_purpose="rent",
        min_lease_months=8,
        max_lease_months=8,
    )
    eight_res = filter_properties_with_relaxation(db, eight_mo_prefs, allow_relaxation=False)
    assert len(eight_res.properties) > 0
    assert all(
        (p.minimum_lease_months or 99) <= 8 <= (p.maximum_lease_months or 0)
        for p in eight_res.properties
    )

    # Minimum 6-month lease (open-ended min=6, max=None) excludes max_lease < 6
    min6_prefs = ExtractedPreferences(
        listing_purpose="rent",
        min_lease_months=6,
        max_lease_months=None,
    )
    min6_res = filter_properties_with_relaxation(db, min6_prefs, allow_relaxation=False)
    assert len(min6_res.properties) > 0
    assert all((p.maximum_lease_months or 0) >= 6 for p in min6_res.properties)

    # Furnishing, payment frequency, bedrooms & bathrooms
    combo_prefs = ExtractedPreferences(
        listing_purpose="rent",
        furnishing_status="furnished",
        payment_frequency="quarterly",
        bedrooms=2,
        bathrooms=2,
    )
    combo_res = filter_properties_with_relaxation(db, combo_prefs, allow_relaxation=False)
    assert all(
        p.furnishing_status == "furnished"
        and p.payment_frequency == "quarterly"
        and p.bedrooms == 2
        and p.bathrooms >= 2
        for p in combo_res.properties
    )


# ---------------------------------------------------------------------------
# D. Rental Hybrid Ranking & Explanations
# ---------------------------------------------------------------------------


def test_rental_hybrid_ranking_weights_ordering_and_explanations() -> None:
    prefs = ExtractedPreferences(
        listing_purpose="rent",
        rental_budget_period="annual",
        annual_budget_max=130_000,
        communities=["Dubai Marina"],
        property_type="Apartment",
        bedrooms=2,
        bathrooms=2,
        lease_duration_type="long_term",
        min_lease_months=12,
        furnishing_status="furnished",
        payment_frequency="quarterly",
        preferred_noise_level="Quiet",
        soft_preference_text="quiet waterfront residence",
    )

    weights = compute_dynamic_weights(prefs, has_semantic=True, has_personalization=False)
    assert pytest.approx(sum(weights.values()), abs=1e-5) == 1.0
    assert "budget" not in weights
    assert "yield" not in weights
    assert {"rental_budget", "property_match", "lease", "furnishing", "payment", "lifestyle", "semantic"} <= set(weights)

    ideal = _make_mock_rental(
        prop_id="pm-rent-ideal",
        monthly_rent=10_000,
        annual_rent=115_000,
        lease_duration_type="long_term",
        minimum_lease_months=12,
        maximum_lease_months=24,
        furnishing_status="furnished",
        payment_frequency="quarterly",
        noise_level="Quiet",
    )
    partial = _make_mock_rental(
        prop_id="pm-rent-partial",
        monthly_rent=10_500,
        annual_rent=125_000,
        lease_duration_type="flexible",
        minimum_lease_months=6,
        maximum_lease_months=18,
        furnishing_status="semi_furnished",
        payment_frequency="monthly",
        noise_level="Moderate",
    )
    weak = _make_mock_rental(
        prop_id="pm-rent-weak",
        community="Business Bay",
        monthly_rent=13_000,
        annual_rent=155_000,
        lease_duration_type="short_term",
        minimum_lease_months=1,
        maximum_lease_months=3,
        furnishing_status="unfurnished",
        payment_frequency="annual",
        noise_level="Lively",
    )

    ranked = rank_property_candidates(
        properties_with_similarity=[(weak, 0.85), (partial, 0.70), (ideal, 0.82)],
        preferences=prefs,
    )
    assert [c.property.id for c in ranked.ranked] == [
        "pm-rent-ideal",
        "pm-rent-partial",
        "pm-rent-weak",
    ]
    assert 0.0 <= ranked.ranked[0].match_percentage <= 100.0
    assert ranked.ranked[0].final_score > ranked.ranked[1].final_score > ranked.ranked[2].final_score

    # Deterministic tie-breaker: equal scores -> lower rent -> lexicographic id
    tie_a = _make_mock_rental(prop_id="pm-rent-b", annual_rent=110_000, monthly_rent=9_500)
    tie_b = _make_mock_rental(prop_id="pm-rent-a", annual_rent=110_000, monthly_rent=9_500)
    tie_expensive = _make_mock_rental(prop_id="pm-rent-c", annual_rent=120_000, monthly_rent=10_500)
    tied = rank_property_candidates(
        properties_with_similarity=[(tie_expensive, 0.80), (tie_a, 0.80), (tie_b, 0.80)],
        preferences=prefs,
    )
    assert [c.property.id for c in tied.ranked] == ["pm-rent-a", "pm-rent-b", "pm-rent-c"]

    # Explanations grounded strictly in rental DB fields
    reasons, cautions = build_deterministic_explanations(ranked.ranked[0], prefs)
    assert 2 <= len(reasons) <= 3
    joined = " ".join(reasons).lower()
    assert "aed 115,000/year" in joined or "aed 130,000/year" in joined
    assert "yield" not in joined and "price_aed" not in joined
    assert len(cautions) <= 1

    # Individual scoring helpers behave monotonically and safely on None
    assert compute_rental_budget_score(ideal, prefs) == 1.0
    assert compute_rental_spec_score(ideal, prefs) == 1.0
    assert compute_lease_compatibility_score(ideal, prefs) > compute_lease_compatibility_score(partial, prefs)
    assert compute_furnishing_score("furnished", "furnished") == 1.0
    assert compute_payment_frequency_score("quarterly", "quarterly") == 1.0
    assert compute_rental_lifestyle_score(ideal, prefs) > compute_rental_lifestyle_score(weak, prefs)


# ---------------------------------------------------------------------------
# E. API Compatibility & Structured Search
# ---------------------------------------------------------------------------


def test_search_and_structured_properties_api_for_rent_and_buy(
    dual_seeded_env: tuple[Session, Settings, PropertyFaissRetriever, sessionmaker[Session]],
) -> None:
    _, settings, retriever, SessionMaker = dual_seeded_env

    def _override_get_db() -> Generator[Session, None, None]:
        with SessionMaker() as session:
            yield session

    app.dependency_overrides[get_db] = _override_get_db
    # Inject isolated retriever for route endpoints
    import app.services.candidate_search_service as cand_svc
    import app.services.hybrid_search_service as hyb_svc

    orig_hyb_resolve = hyb_svc.resolve_property_retriever
    orig_cand_resolve = cand_svc.resolve_property_retriever
    hyb_svc.resolve_property_retriever = lambda **kwargs: retriever  # type: ignore[assignment]
    cand_svc.resolve_property_retriever = lambda **kwargs: retriever  # type: ignore[assignment]

    try:
        with TestClient(app) as client:
            # 1. Natural language Rent search via POST /api/search
            r_rent = client.post(
                "/api/search",
                json={
                    "query": "Furnished 2BR apartment to rent in Dubai Marina under 180K per year, 12 month lease",
                    "top_k": 5,
                },
            )
            assert r_rent.status_code == 200
            rent_body = r_rent.json()
            assert rent_body["listing_purpose"] == "rent"
            assert rent_body["total_results"] > 0
            assert all(item["property"]["listing_purpose"] == "rent" for item in rent_body["results"])
            assert all(item["property"]["price_aed"] is None for item in rent_body["results"])

            # 2. Natural language Buy default remains intact
            r_buy = client.post(
                "/api/search",
                json={"query": "2BR apartment in Dubai Marina under 2.5M", "top_k": 5},
            )
            assert r_buy.status_code == 200
            buy_body = r_buy.json()
            assert buy_body["listing_purpose"] == "buy"
            assert buy_body["total_results"] > 0
            assert all(item["property"]["listing_purpose"] == "buy" for item in buy_body["results"])

            # 3. Candidate search for Rent returns pm-rent-* records
            r_cand = client.post(
                "/api/search/candidates",
                json={
                    "query": "Studio to rent in JVC under 7,000 AED per month",
                    "top_k": 5,
                },
            )
            assert r_cand.status_code == 200
            cand_body = r_cand.json()
            assert cand_body["listing_purpose"] == "rent"
            assert cand_body["total_candidates"] > 0
            assert all(c["property"]["listing_purpose"] == "rent" for c in cand_body["candidates"])

            # 4. Structured search via GET /api/properties?listing_purpose=rent&...
            r_struct = client.get(
                "/api/properties",
                params={
                    "listing_purpose": "rent",
                    "max_monthly_rent": 15000,
                    "furnishing_status": "furnished",
                    "lease_duration_type": "long_term",
                    "page_size": 10,
                },
            )
            assert r_struct.status_code == 200
            s_body = r_struct.json()
            assert s_body["total"] > 0
            assert all(
                item["listing_purpose"] == "rent"
                and item["monthly_rent"] <= 15000
                and item["furnishing_status"] == "furnished"
                and item["lease_duration_type"] == "long_term"
                for item in s_body["items"]
            )

            # 5. Structured endpoint rejects silent Buy/Rent filter mixing
            r_mix_rent = client.get(
                "/api/properties",
                params={"listing_purpose": "rent", "max_price": 150000},
            )
            assert r_mix_rent.status_code == 422

            r_mix_buy = client.get(
                "/api/properties",
                params={"listing_purpose": "buy", "max_monthly_rent": 10000},
            )
            assert r_mix_buy.status_code == 422

            r_mix_periods = client.get(
                "/api/properties",
                params={
                    "listing_purpose": "rent",
                    "max_monthly_rent": 10000,
                    "max_annual_rent": 120000,
                },
            )
            assert r_mix_periods.status_code == 422
    finally:
        hyb_svc.resolve_property_retriever = orig_hyb_resolve
        cand_svc.resolve_property_retriever = orig_cand_resolve
        app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# F. Edge Cases, Personalization, and Mixed/Stale FAISS Safeguards
# ---------------------------------------------------------------------------


def test_rental_edge_cases_and_mixed_faiss_ids_blocked(
    dual_seeded_env: tuple[Session, Settings, PropertyFaissRetriever, sessionmaker[Session]],
) -> None:
    db, settings, _, _ = dual_seeded_env

    # Create a stale/adversarial retriever returning Buy IDs, nonexistent IDs, and one valid Rent ID
    valid_rent = db.scalar(select(Property).where(Property.listing_purpose == "rent").limit(1))
    valid_buy = db.scalar(select(Property).where(Property.listing_purpose == "buy").limit(1))
    assert valid_rent is not None and valid_buy is not None

    class _MixedAdversarialRetriever:
        def search_and_intersect(
            self,
            preferences: ExtractedPreferences,
            allowed_property_ids: set[str],
            top_k: int = 20,
            db: Session | None = None,
        ) -> list[SemanticMatch]:
            del preferences, top_k, db
            # Deliberately emit a Buy ID and fake ID alongside whatever allowed IDs exist
            raw = [
                SemanticMatch(property_id=valid_buy.id, similarity_score=0.99),
                SemanticMatch(property_id="pm-nonexistent-999", similarity_score=0.95),
            ]
            for pid in sorted(allowed_property_ids)[:5]:
                raw.append(SemanticMatch(property_id=pid, similarity_score=0.75))
            return raw

    res = execute_hybrid_search(
        query="Studio to rent in JVC",
        db=db,
        top_k=5,
        listing_purpose="rent",
        settings=settings,
        retriever=_MixedAdversarialRetriever(),  # type: ignore[arg-type]
    )
    assert res.listing_purpose == "rent"
    assert res.total_results > 0
    assert all(r.property.listing_purpose == "rent" for r in res.results)
    assert valid_buy.id not in [r.property.id for r in res.results]
    assert "pm-nonexistent-999" not in [r.property.id for r in res.results]

    # Nullable rental fields in mock ranking do not crash
    nullable_rent = _make_mock_rental(
        prop_id="pm-rent-null",
        monthly_rent=None,
        annual_rent=95_000,
        lease_duration_type=None,
        minimum_lease_months=None,
        maximum_lease_months=None,
        furnishing_status=None,
        payment_frequency=None,
    )
    ranked_null = rank_property_candidates(
        properties_with_similarity=[(nullable_rent, 0.5)],
        preferences=ExtractedPreferences(
            listing_purpose="rent",
            rental_budget_period="monthly",
            monthly_budget_max=10_000,
            lease_duration_type="short_term",
            furnishing_status="furnished",
            payment_frequency="monthly",
        ),
    )
    assert len(ranked_null.ranked) == 1
    assert ranked_null.ranked[0].component_scores["rental_budget"] == 0.0
    reasons, _ = build_deterministic_explanations(ranked_null.ranked[0], ExtractedPreferences(listing_purpose="rent"))
    assert len(reasons) >= 2

    # User personalization works seamlessly on Rent search too
    uid = str(uuid.uuid4())
    db.add(User(id=uid))
    db.flush()
    db.add(Feedback(user_id=uid, property_id=valid_rent.id, feedback_type="like"))
    db.commit()

    pers_res = execute_hybrid_search(
        query="Furnished apartment to rent under 15,000 per month",
        db=db,
        user_id=uid,
        top_k=5,
        settings=settings,
        retriever=PropertyFaissRetriever(settings=settings, encoder=_DummyDualEncoder()),
    )
    assert pers_res.listing_purpose == "rent"
    assert pers_res.total_results > 0
    assert pers_res.active_weights.get("personalization", 0.0) <= 0.10

    # Impossible low max monthly rent never relaxes max budget (returns 0 survivors)
    zero_res = execute_hybrid_search(
        query="Studio to rent under 500 AED per month",
        db=db,
        top_k=5,
        listing_purpose="rent",
        settings=settings,
        retriever=PropertyFaissRetriever(settings=settings, encoder=_DummyDualEncoder()),
    )
    assert zero_res.listing_purpose == "rent"
    assert zero_res.total_results == 0
    assert all(
        step.get("constraint") not in ("monthly_budget_max", "annual_budget_max")
        for step in zero_res.relaxed_filters
    )

    # Contradictory min/max bounds handled safely without crash
    contradictory = ExtractedPreferences(
        listing_purpose="rent",
        rental_budget_period="monthly",
        monthly_budget_min=15_000,
        monthly_budget_max=8_000,
    )
    swapped_filter = filter_properties_with_relaxation(db, contradictory, allow_relaxation=False)
    assert all(
        p.monthly_rent is not None and 8_000 <= p.monthly_rent <= 15_000
        for p in swapped_filter.properties
    )

    # Empty/minimal rental preferences return only Rent properties and rank cleanly
    empty_rent = filter_properties_with_relaxation(
        db, ExtractedPreferences(listing_purpose="rent"), allow_relaxation=False
    )
    assert len(empty_rent.properties) == 150
    assert all(p.listing_purpose == "rent" for p in empty_rent.properties)
    empty_ranked = rank_property_candidates(
        properties_with_similarity=[(p, 0.5) for p in empty_rent.properties[:5]],
        preferences=ExtractedPreferences(listing_purpose="rent"),
    )
    assert list(empty_ranked.active_weights.keys()) == ["semantic"]
    assert empty_ranked.active_weights["semantic"] == pytest.approx(1.0, abs=1e-5)

    # Rental relaxation ladder keeps short_term/flexible isolation and preserves max budget
    narrow_short = ExtractedPreferences(
        listing_purpose="rent",
        rental_budget_period="monthly",
        monthly_budget_max=15_000,
        lease_duration_type="short_term",
        furnishing_status="unfurnished",
        payment_frequency="quarterly",
        communities=["Palm Jumeirah"],
        property_type="Studio",
        max_metro_distance_m=200,
        must_have=["near_metro"],
    )
    relaxed_short = filter_properties_with_relaxation(db, narrow_short, min_survivors=3, allow_relaxation=True)
    assert all(p.listing_purpose == "rent" for p in relaxed_short.properties)
    assert all((p.monthly_rent or 0) <= 15_000 for p in relaxed_short.properties)
    assert all(p.lease_duration_type != "long_term" for p in relaxed_short.properties)
    assert all(
        step.get("constraint") not in ("monthly_budget_max", "annual_budget_max")
        for step in relaxed_short.relaxed_filters
    )
