"""M9: Deterministic explainable recommendation scoring service."""

from __future__ import annotations

from typing import Any

from app.ai.ranking.hybrid_ranker import RankedCandidateInternal
from app.schemas.preferences import ExtractedPreferences
from app.schemas.property import PropertyResponse
from app.schemas.ranking import RankedPropertyResult


def _format_rent_unit_label(bedrooms: int, property_type: str) -> str:
    if bedrooms == 0 or property_type.lower() == "studio":
        return "Studio"
    return f"{bedrooms}-BR {property_type}"


def _format_lease_label(lease_duration_type: str | None) -> str:
    labels = {
        "short_term": "short-term lease",
        "long_term": "long-term lease",
        "flexible": "flexible lease terms",
    }
    return labels.get(lease_duration_type or "", "standard lease terms")


def _format_furnishing_label(furnishing_status: str | None) -> str:
    labels = {
        "furnished": "furnished",
        "semi_furnished": "semi-furnished",
        "unfurnished": "unfurnished",
    }
    return labels.get(furnishing_status or "", "listed")


def _format_payment_label(payment_frequency: str | None) -> str:
    labels = {
        "monthly": "monthly",
        "quarterly": "quarterly",
        "semi_annual": "semi-annual",
        "annual": "annual",
    }
    return labels.get(payment_frequency or "", "scheduled")


def _build_rental_explanations(
    candidate: RankedCandidateInternal,
    preferences: ExtractedPreferences,
    relaxed_filters: list[dict[str, Any]] | None = None,
) -> tuple[list[str], list[str]]:
    """Generate 2-3 factual rental positive reasons and 0-1 cautions grounded in DB values."""
    prop = candidate.property
    scores = candidate.component_scores
    reasons: list[str] = []

    ranked_components = sorted(
        scores.items(),
        key=lambda item: (
            -candidate.weighted_contributions.get(item[0], 0.0),
            -item[1],
            item[0],
        ),
    )

    for comp, score in ranked_components:
        if len(reasons) >= 3:
            break
        if comp == "rental_budget" and score >= 0.70:
            if (
                preferences.rental_budget_period == "monthly"
                and prop.monthly_rent is not None
            ):
                if preferences.monthly_budget_max is not None:
                    reasons.append(
                        f"Fits your AED {preferences.monthly_budget_max:,}/month rental budget at AED {prop.monthly_rent:,}/month."
                    )
                elif preferences.monthly_budget_min is not None:
                    reasons.append(
                        f"Listed at AED {prop.monthly_rent:,}/month, meeting your AED {preferences.monthly_budget_min:,}/month minimum budget."
                    )
            elif (
                preferences.rental_budget_period == "annual"
                and prop.annual_rent is not None
            ):
                if preferences.annual_budget_max is not None:
                    reasons.append(
                        f"Fits your AED {preferences.annual_budget_max:,}/year annual rental budget at AED {prop.annual_rent:,}/year."
                    )
                elif preferences.annual_budget_min is not None:
                    reasons.append(
                        f"Listed at AED {prop.annual_rent:,}/year, meeting your AED {preferences.annual_budget_min:,}/year minimum budget."
                    )
        elif comp == "property_match" and score >= 0.75:
            unit_label = _format_rent_unit_label(prop.bedrooms, prop.property_type)
            if preferences.communities and any(
                c.lower() == prop.community.lower() for c in preferences.communities
            ):
                reasons.append(
                    f"Located in your preferred community ({prop.community}) as a {unit_label} ({prop.bathrooms} bath)."
                )
            else:
                reasons.append(
                    f"Matches your {unit_label} specification in {prop.community} ({prop.bathrooms} bath)."
                )
        elif comp == "lease" and score >= 0.70:
            lease_label = _format_lease_label(prop.lease_duration_type)
            if (
                prop.minimum_lease_months is not None
                and prop.maximum_lease_months is not None
            ):
                reasons.append(
                    f"Compatible with your requested lease duration via {lease_label} ({prop.minimum_lease_months}-{prop.maximum_lease_months} months)."
                )
            else:
                reasons.append(
                    f"Compatible with your requested lease duration ({lease_label})."
                )
        elif comp == "furnishing" and score >= 0.80 and prop.furnishing_status:
            furnishing_label = _format_furnishing_label(prop.furnishing_status)
            reasons.append(
                f"Matches your {furnishing_label}-property preference."
            )
        elif comp == "payment" and score >= 0.80 and prop.payment_frequency:
            pay_label = _format_payment_label(prop.payment_frequency)
            reasons.append(
                f"Supports your preferred {pay_label} payment frequency."
            )
        elif comp == "metro" and score >= 0.65:
            reasons.append(
                f"Located {prop.metro_distance_m:,}m from metro connectivity."
            )
        elif comp == "lifestyle" and score >= 0.60:
            if (
                preferences.preferred_noise_level
                and prop.noise_level == preferences.preferred_noise_level
            ):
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
                f"Strong lifestyle and community alignment with your rental search description in {prop.community}."
            )
        elif comp == "personalization" and score >= 0.60:
            reasons.append(
                "Aligns with lifestyle characteristics of properties you previously liked."
            )

    # Guarantee at least 2 factual positive bullets grounded strictly in rental DB attributes.
    if len(reasons) < 2:
        unit_label = _format_rent_unit_label(prop.bedrooms, prop.property_type)
        rent_parts: list[str] = []
        if prop.monthly_rent is not None:
            rent_parts.append(f"AED {prop.monthly_rent:,}/month")
        if prop.annual_rent is not None:
            rent_parts.append(f"AED {prop.annual_rent:,}/year")
        rent_summary = " / ".join(rent_parts) if rent_parts else "listed rental terms"

        lease_span = (
            f"{prop.minimum_lease_months}-{prop.maximum_lease_months} months"
            if prop.minimum_lease_months is not None and prop.maximum_lease_months is not None
            else _format_lease_label(prop.lease_duration_type)
        )
        furnishing_label = _format_furnishing_label(prop.furnishing_status)
        pay_label = _format_payment_label(prop.payment_frequency)
        facility_note = (
            f"Close to {', '.join(prop.nearby_facilities[:2])} in a {prop.noise_level.lower()} setting."
            if prop.nearby_facilities
            else f"Situated in {prop.location} ({prop.noise_level.lower()} setting)."
        )

        fallback_bullets = [
            f"{unit_label} in {prop.community} at {rent_summary} ({prop.size_sqft:,} sq ft).",
            f"Offered {furnishing_label} with {_format_lease_label(prop.lease_duration_type)} ({lease_span}) and {pay_label} payments.",
            facility_note,
        ]
        for bullet in fallback_bullets:
            if bullet not in reasons:
                reasons.append(bullet)
            if len(reasons) >= 2:
                break

    cautions: list[str] = []
    if relaxed_filters:
        relaxed_names = ", ".join(str(r.get("constraint")) for r in relaxed_filters)
        cautions.append(
            f"Included after relaxing strict filter(s): {relaxed_names}."
        )
    elif scores:
        weakest_comp, weakest_score = min(scores.items(), key=lambda item: item[1])
        if weakest_score < 0.55:
            if weakest_comp == "metro":
                cautions.append(
                    f"Metro station is {prop.metro_distance_m:,}m away, further than your ideal proximity."
                )
            elif weakest_comp == "lease":
                cautions.append(
                    f"Listed lease structure ({_format_lease_label(prop.lease_duration_type)}) differs from your stated preference."
                )
            elif weakest_comp == "furnishing":
                cautions.append(
                    f"Property is {_format_furnishing_label(prop.furnishing_status)}, differing from your stated furnishing preference."
                )
            elif weakest_comp == "payment":
                cautions.append(
                    f"Listed payment cadence is {_format_payment_label(prop.payment_frequency)}, differing from your stated preference."
                )
            elif weakest_comp == "rental_budget":
                cautions.append(
                    "Listed rent sits near or outside your ideal rental budget range."
                )
            elif weakest_comp == "lifestyle":
                cautions.append(
                    f"Ambient setting is {prop.noise_level.lower()} with partial overlap on lifestyle tags."
                )
            elif weakest_comp == "semantic":
                cautions.append(
                    "Lower qualitative text similarity compared to top semantic matches."
                )

    return reasons[:3], cautions[:1]


def build_deterministic_explanations(
    candidate: RankedCandidateInternal,
    preferences: ExtractedPreferences,
    relaxed_filters: list[dict[str, Any]] | None = None,
) -> tuple[list[str], list[str]]:
    """Generate 2-3 factual positive reasons and 0-1 cautions from DB values & scores."""
    prop = candidate.property
    if prop.listing_purpose == "rent" or preferences.listing_purpose == "rent":
        return _build_rental_explanations(
            candidate=candidate,
            preferences=preferences,
            relaxed_filters=relaxed_filters,
        )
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
