"""M9: Deterministic explainable recommendation scoring service."""

from __future__ import annotations

from typing import Any

from app.ai.ranking.hybrid_ranker import RankedCandidateInternal
from app.schemas.preferences import ExtractedPreferences
from app.schemas.property import PropertyResponse
from app.schemas.ranking import RankedPropertyResult


def build_deterministic_explanations(
    candidate: RankedCandidateInternal,
    preferences: ExtractedPreferences,
    relaxed_filters: list[dict[str, Any]] | None = None,
) -> tuple[list[str], list[str]]:
    """Generate 2-3 factual positive reasons and 0-1 cautions from DB values & scores."""
    prop = candidate.property
    scores = candidate.component_scores
    reasons: list[str] = []

    # Ordered candidate positive reasons sorted by strongest component scores.
    ranked_components = sorted(
        scores.items(),
        key=lambda item: (-item[1], item[0]),
    )

    for comp, score in ranked_components:
        if len(reasons) >= 3:
            break
        if comp == "budget" and score >= 0.70 and preferences.budget_max is not None:
            reasons.append(
                f"Priced at AED {prop.price_aed:,}, within your AED {preferences.budget_max:,} budget."
            )
        elif comp == "budget" and score >= 0.70 and preferences.budget_min is not None:
            reasons.append(
                f"Priced at AED {prop.price_aed:,}, meeting your AED {preferences.budget_min:,} minimum budget."
            )
        elif comp == "metro" and score >= 0.65:
            reasons.append(
                f"Located {prop.metro_distance_m:,}m from metro connectivity."
            )
        elif comp == "yield" and score >= 0.60:
            if preferences.preferred_yield is not None:
                reasons.append(
                    f"Estimated {prop.rental_yield:.2f}% gross rental yield vs your {preferences.preferred_yield:.2f}% target."
                )
            else:
                reasons.append(
                    f"Offers an estimated {prop.rental_yield:.2f}% gross rental yield (AED {prop.estimated_annual_rent:,}/yr)."
                )
        elif comp == "lifestyle" and score >= 0.60:
            if preferences.preferred_noise_level and prop.noise_level == preferences.preferred_noise_level:
                reasons.append(
                    f"Matches your preference for a {prop.noise_level.lower()} setting in {prop.community}."
                )
            elif prop.nearby_facilities:
                top_facilities = ", ".join(prop.nearby_facilities[:2])
                reasons.append(
                    f"Lifestyle fit with nearby facilities including {top_facilities}."
                )
        elif comp == "semantic" and score >= 0.45:
            reasons.append(
                f"Strong lifestyle and community alignment with your search description in {prop.community}."
            )
        elif comp == "personalization" and score >= 0.60:
            reasons.append(
                f"Aligns with lifestyle characteristics of properties you previously liked."
            )

    # Guarantee at least 2 factual positive bullets grounded in real DB attributes.
    if len(reasons) < 2:
        facility_note = (
            f"Close to {', '.join(prop.nearby_facilities[:2])}."
            if prop.nearby_facilities
            else f"Situated in {prop.location}."
        )
        fallback_bullets = [
            f"{prop.property_type} in {prop.community} priced at AED {prop.price_aed:,} ({prop.size_sqft:,} sq ft).",
            facility_note,
            f"Estimated {prop.rental_yield:.2f}% gross rental yield in a {prop.noise_level.lower()} setting.",
        ]
        for bullet in fallback_bullets:
            if bullet not in reasons:
                reasons.append(bullet)
            if len(reasons) >= 2:
                break

    # Generate 0-1 factual caution bullet for weak component scores or relaxed constraints.
    cautions: list[str] = []
    if relaxed_filters:
        relaxed_names = ", ".join(str(r.get("constraint")) for r in relaxed_filters)
        cautions.append(
            f"Included after relaxing strict filter(s): {relaxed_names}."
        )
    else:
        weakest_comp, weakest_score = min(scores.items(), key=lambda item: item[1])
        if weakest_score < 0.55:
            if weakest_comp == "metro":
                cautions.append(
                    f"Metro station is {prop.metro_distance_m:,}m away, further than your ideal proximity."
                )
            elif weakest_comp == "yield":
                cautions.append(
                    f"Estimated {prop.rental_yield:.2f}% yield is below your stated return target."
                )
            elif weakest_comp == "lifestyle":
                cautions.append(
                    f"Ambient setting is {prop.noise_level.lower()} with partial overlap on lifestyle tags."
                )
            elif weakest_comp == "budget":
                cautions.append(
                    f"Price of AED {prop.price_aed:,} sits near or outside your ideal budget range."
                )
            elif weakest_comp == "semantic":
                cautions.append(
                    "Lower qualitative text similarity compared to top semantic matches."
                )

    return reasons[:3], cautions[:1]


def build_ranked_result(
    candidate: RankedCandidateInternal,
    preferences: ExtractedPreferences,
    relaxed_filters: list[dict[str, Any]] | None = None,
) -> RankedPropertyResult:
    """Convert internal scored candidate into an explainable RankedPropertyResult."""
    reasons, cautions = build_deterministic_explanations(
        candidate=candidate,
        preferences=preferences,
        relaxed_filters=relaxed_filters,
    )
    return RankedPropertyResult(
        property=PropertyResponse.model_validate(candidate.property),
        final_score=candidate.final_score,
        match_percentage=candidate.match_percentage,
        component_scores={k: round(v, 4) for k, v in candidate.component_scores.items()},
        active_weights=dict(candidate.active_weights),
        weighted_contributions={
            k: round(v, 4) for k, v in candidate.weighted_contributions.items()
        },
        positive_reasons=reasons,
        cautions=cautions,
    )
