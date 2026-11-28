"""Unit tests for M8 Hybrid Property Ranking Engine and M9 Explainable Scoring."""

from __future__ import annotations

from datetime import datetime, timezone

import numpy as np
import pytest

from app.ai.ranking.explanation_service import build_ranked_result
from app.ai.ranking.hybrid_ranker import (
    compute_budget_score,
    compute_dynamic_weights,
    compute_lifestyle_score,
    compute_metro_score,
    compute_semantic_score,
    compute_yield_score,
    rank_property_candidates,
)
from app.core.config import Settings
from app.models.property import Property
from app.schemas.preferences import ExtractedPreferences


def _make_property(
    prop_id: str = "pm-test-001",
    community: str = "Dubai Marina",
    property_type: str = "Apartment",
    price_aed: int = 1_400_000,
    size_sqft: int = 1_000,
    metro_distance_m: int = 450,
    rental_yield: float = 6.8,
    noise_level: str = "Quiet",
    facilities: list[str] | None = None,
) -> Property:
    return Property(
        id=prop_id,
        title=f"Test Property {prop_id} (Demo)",
        community=community,
        location=f"Precinct, {community}, Dubai",
        property_type=property_type,
        bedrooms=2,
        bathrooms=2,
        price_aed=price_aed,
        size_sqft=size_sqft,
        metro_distance_m=metro_distance_m,
        nearby_facilities=facilities or ["DMCC Metro Station", "Community Park", "International School"],
        lifestyle_description="Family-friendly quiet waterfront residence.",
        noise_level=noise_level,
        rental_yield=rental_yield,
        estimated_annual_rent=int(price_aed * (rental_yield / 100.0)),
        service_charge=15_000.0,
        investment_category="High Yield" if rental_yield >= 6.8 else "Balanced Growth",
        property_image=None,
        is_demo_data=True,
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )


def test_component_scoring_functions() -> None:
    assert compute_semantic_score(0.75) == 0.75
    assert compute_semantic_score(-0.2) == 0.0
    assert compute_semantic_score(1.2) == 1.0

    # Budget fit: full score inside range, gradual drop outside
    assert compute_budget_score(1_400_000, None, 1_500_000) == 1.0
    assert compute_budget_score(1_400_000, 1_000_000, 1_500_000) == 1.0
    assert 0.0 < compute_budget_score(1_650_000, None, 1_500_000) < 1.0
    assert 0.0 < compute_budget_score(800_000, 1_000_000, 1_500_000) < 1.0

    # Metro proximity: closer gets higher score
    close_metro = compute_metro_score(200, 1000)
    edge_metro = compute_metro_score(950, 1000)
    far_metro = compute_metro_score(2000, 1000)
    assert close_metro > edge_metro > far_metro
    assert 0.0 <= far_metro <= close_metro <= 1.0

    # Yield scoring: target & band
    high_y = compute_yield_score(7.5, 7.0)
    low_y = compute_yield_score(5.0, 7.0)
    assert high_y > low_y
    assert compute_yield_score(8.5, None) > compute_yield_score(4.5, None)

    # Lifestyle scoring: quiet + family tags
    prop_quiet = _make_property(noise_level="Quiet")
    prop_lively = _make_property(noise_level="Lively", facilities=["Nightlife Strip"])
    prefs = ExtractedPreferences(
        preferred_noise_level="Quiet",
        lifestyle_tags=["family-friendly", "Community Park"],
    )
    assert compute_lifestyle_score(prop_quiet, prefs) > compute_lifestyle_score(
        prop_lively, prefs
    )


def test_dynamic_weights_activation_renormalization_boost_and_cap() -> None:
    # 1. Minimal query (no metro, no yield, no lifestyle, no budget, no personalization)
    minimal_prefs = ExtractedPreferences(soft_preference_text="nice home")
    w_min = compute_dynamic_weights(minimal_prefs, has_semantic=True, has_personalization=False)
    assert list(w_min.keys()) == ["semantic"]
    assert w_min["semantic"] == pytest.approx(1.0, abs=1e-5)

    # 2. Metro & yield deactivated when user didn't ask for them
    budget_only = ExtractedPreferences(budget_max=2_000_000, soft_preference_text="modern home")
    w_budget = compute_dynamic_weights(budget_only, has_semantic=True, has_personalization=False)
    assert "metro" not in w_budget
    assert "yield" not in w_budget
    assert sum(w_budget.values()) == pytest.approx(1.0, abs=1e-5)

    # 3. High-priority boost increases yield share relative to non-boosted
    investor_normal = ExtractedPreferences(
        budget_max=2_000_000,
        preferred_yield=7.0,
        soft_preference_text="investment apartment",
    )
    investor_boosted = ExtractedPreferences(
        budget_max=2_000_000,
        preferred_yield=7.0,
        high_priority=["rental_yield"],
        soft_preference_text="investment apartment",
    )
    w_norm = compute_dynamic_weights(investor_normal, has_semantic=True, has_personalization=False)
    w_boost = compute_dynamic_weights(investor_boosted, has_semantic=True, has_personalization=False)
    assert w_boost["yield"] > w_norm["yield"]
    assert sum(w_boost.values()) == pytest.approx(1.0, abs=1e-5)

    # 4. Personalization strictly capped at <= 10% even with minimal other active components
    w_pers = compute_dynamic_weights(
        minimal_prefs,
        has_semantic=True,
        has_personalization=True,
        settings=Settings(RANKING_WEIGHT_PERSONALIZATION=0.10, RANKING_WEIGHT_SEMANTIC=0.05),
    )
    assert "personalization" in w_pers
    assert w_pers["personalization"] <= 0.10
    assert sum(w_pers.values()) == pytest.approx(1.0, abs=1e-5)


def test_hybrid_ranking_stability_and_threshold_filtering() -> None:
    p1 = _make_property("p1", price_aed=1_200_000, metro_distance_m=300, rental_yield=7.4, noise_level="Quiet")
    p2 = _make_property("p2", price_aed=1_450_000, metro_distance_m=900, rental_yield=5.2, noise_level="Lively")

    prefs = ExtractedPreferences(
        budget_max=1_500_000,
        max_metro_distance_m=1000,
        preferred_noise_level="Quiet",
        preferred_yield=7.0,
        lifestyle_tags=["family-friendly"],
        must_have=["budget_max", "near_metro"],
        high_priority=["rental_yield"],
        soft_preference_text="quiet family apartment near metro",
    )

    user_vec = np.ones(384, dtype=np.float32)
    user_vec /= np.linalg.norm(user_vec)
    emb_lookup = {
        "p1": user_vec.copy(),
        "p2": (-user_vec).copy(),
    }

    out1 = rank_property_candidates(
        properties_with_similarity=[(p2, 0.40), (p1, 0.85)],
        preferences=prefs,
        user_preference_vector=user_vec,
        property_embedding_lookup=emb_lookup,
    )
    out2 = rank_property_candidates(
        properties_with_similarity=[(p1, 0.85), (p2, 0.40)],
        preferences=prefs,
        user_preference_vector=user_vec,
        property_embedding_lookup=emb_lookup,
    )

    assert [c.property.id for c in out1.ranked] == ["p1", "p2"]
    assert [c.final_score for c in out1.ranked] == [c.final_score for c in out2.ranked]
    assert all(0.0 <= c.final_score <= 1.0 for c in out1.ranked)
    assert out1.active_weights["personalization"] <= 0.10
    assert sum(out1.active_weights.values()) == pytest.approx(1.0, abs=1e-5)

    # Threshold removes weak candidate p2 transparently
    out_thresh = rank_property_candidates(
        properties_with_similarity=[(p2, 0.40), (p1, 0.85)],
        preferences=prefs,
        user_preference_vector=user_vec,
        property_embedding_lookup=emb_lookup,
        min_score=0.75,
    )
    assert out_thresh.threshold_enabled is True
    assert [c.property.id for c in out_thresh.ranked] == ["p1"]
    assert out_thresh.filtered_out_ids == ["p2"]


def test_explanation_service_grounds_reasons_and_cautions_in_real_values() -> None:
    prop = _make_property(
        "p-exp",
        price_aed=1_350_000,
        metro_distance_m=1_600,
        rental_yield=4.6,
        noise_level="Quiet",
    )
    prefs = ExtractedPreferences(
        budget_max=1_500_000,
        max_metro_distance_m=800,
        preferred_noise_level="Quiet",
        preferred_yield=7.0,
        soft_preference_text="quiet family residence",
    )

    out = rank_property_candidates(
        properties_with_similarity=[(prop, 0.72)],
        preferences=prefs,
    )
    explained = build_ranked_result(
        candidate=out.ranked[0],
        preferences=prefs,
        relaxed_filters=[{"constraint": "max_metro_distance_m"}],
    )

    assert explained.match_percentage == round(explained.final_score * 100.0, 1)
    assert sum(explained.weighted_contributions.values()) == pytest.approx(
        explained.final_score, abs=1e-3
    )
    assert 2 <= len(explained.positive_reasons) <= 3
    assert len(explained.cautions) == 1
    assert "max_metro_distance_m" in explained.cautions[0]
    joined_reasons = " ".join(explained.positive_reasons)
    assert "1,350,000" in joined_reasons or "Quiet" in joined_reasons or "Dubai Marina" in joined_reasons

    # Without relaxed filters, weak component (< 0.55) produces factual caution
    explained_no_relax = build_ranked_result(
        candidate=out.ranked[0],
        preferences=prefs,
        relaxed_filters=[],
    )
    assert len(explained_no_relax.cautions) == 1
    assert "1,600m" in explained_no_relax.cautions[0] or "4.60%" in explained_no_relax.cautions[0]
