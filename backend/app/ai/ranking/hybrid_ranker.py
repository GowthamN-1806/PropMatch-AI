"""M8: Hybrid property ranking engine with normalized components and dynamic weights."""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from app.ai.ranking.personalization_service import score_personalization_similarity
from app.core.config import Settings, get_settings
from app.models.property import Property
from app.schemas.preferences import ExtractedPreferences

_NOISE_RANK: dict[str, int] = {
    "Quiet": 1,
    "Moderate": 2,
    "Lively": 3,
}


@dataclass(frozen=True)
class RankedCandidateInternal:
    """Internal scored candidate before explanation generation."""

    property: Property
    final_score: float
    match_percentage: float
    component_scores: dict[str, float]
    active_weights: dict[str, float]
    weighted_contributions: dict[str, float]


@dataclass(frozen=True)
class HybridRankingOutput:
    """Output of M8 hybrid ranking including dynamic weights and threshold filtering."""

    ranked: list[RankedCandidateInternal]
    active_weights: dict[str, float]
    threshold_enabled: bool
    min_score: float | None
    filtered_out_ids: list[str] = field(default_factory=list)


def _clamp01(value: float) -> float:
    return max(0.0, min(1.0, float(value)))


def compute_semantic_score(raw_cosine_similarity: float) -> float:
    """Clamp FAISS cosine similarity safely into [0, 1]."""
    return round(_clamp01(raw_cosine_similarity), 6)


def compute_budget_score(
    price_aed: int,
    budget_min: int | None,
    budget_max: int | None,
) -> float:
    """Score how well property price fits the user's budget preference in [0, 1]."""
    if budget_max is not None:
        if price_aed > budget_max:
            overshoot_ratio = (price_aed - budget_max) / max(budget_max * 0.30, 1.0)
            return round(_clamp01(1.0 - overshoot_ratio), 6)
        if budget_min is not None and price_aed < budget_min:
            undershoot_ratio = (budget_min - price_aed) / max(budget_min * 0.50, 1.0)
            return round(_clamp01(1.0 - undershoot_ratio), 6)
        return 1.0

    if budget_min is not None:
        if price_aed >= budget_min:
            return 1.0
        return round(_clamp01(price_aed / max(budget_min, 1)), 6)

    return 1.0


def compute_metro_score(
    metro_distance_m: int,
    target_metro_distance_m: int,
) -> float:
    """Score closer metro proximity higher in [0, 1]."""
    cutoff = max(100, target_metro_distance_m)
    if metro_distance_m <= cutoff:
        return round(_clamp01(1.0 - 0.30 * (metro_distance_m / cutoff)), 6)
    excess_ratio = (metro_distance_m - cutoff) / (2.0 * cutoff)
    return round(_clamp01(0.70 * (1.0 - excess_ratio)), 6)


def compute_yield_score(
    rental_yield: float,
    preferred_yield: float | None,
) -> float:
    """Score gross rental yield relative to user's investment target or Dubai yield band."""
    if preferred_yield is not None and preferred_yield > 0:
        if rental_yield >= preferred_yield:
            bonus = min(1.0, (rental_yield - preferred_yield) / 2.0)
            return round(_clamp01(0.85 + 0.15 * bonus), 6)
        return round(_clamp01(0.85 * (rental_yield / preferred_yield)), 6)

    # General investment preference without explicit percentage: normalize over 3.5% - 8.5%.
    return round(_clamp01((rental_yield - 3.5) / 5.0), 6)


def _match_lifestyle_tag(tag: str, prop: Property) -> bool:
    tag_lower = tag.lower().strip()
    haystack = " ".join(
        [
            prop.community,
            prop.location,
            prop.property_type,
            prop.noise_level,
            prop.investment_category or "",
            prop.lifestyle_description or "",
            " ".join(prop.nearby_facilities),
        ]
    ).lower()

    if "family" in tag_lower:
        return (
            prop.property_type in ("Villa", "Townhouse")
            or any(
                k in haystack
                for k in ("family", "school", "park", "nursery", "playground", "trail")
            )
        )
    if "metro" in tag_lower:
        return prop.metro_distance_m <= 1000 or "metro" in haystack
    if "yield" in tag_lower or "return" in tag_lower or "investment" in tag_lower:
        return (prop.rental_yield or 0.0) >= 6.0 or prop.investment_category in (
            "High Yield",
            "Balanced Growth",
        )
    if "quiet" in tag_lower or "peaceful" in tag_lower:
        return prop.noise_level == "Quiet"

    tokens = [t for t in tag_lower.replace("-", " ").split() if len(t) >= 3]
    if not tokens:
        return False
    return any(token in haystack for token in tokens)


def compute_lifestyle_score(
    prop: Property,
    preferences: ExtractedPreferences,
) -> float:
    """Score noise-level suitability and lifestyle/facility overlap in [0, 1]."""
    has_noise = preferences.preferred_noise_level is not None
    tags = [
        t
        for t in preferences.lifestyle_tags
        if not any(
            skip in t.lower()
            for skip in ("yield", "return", "roi")
        )
    ]
    has_tags = len(tags) > 0

    noise_score = 0.5
    if has_noise:
        pref_rank = _NOISE_RANK.get(preferences.preferred_noise_level or "", 2)
        prop_rank = _NOISE_RANK.get(prop.noise_level, 2)
        diff = abs(pref_rank - prop_rank)
        noise_score = 1.0 if diff == 0 else (0.55 if diff == 1 else 0.10)

    tag_score = 0.5
    if has_tags:
        matched = sum(1 for tag in tags if _match_lifestyle_tag(tag, prop))
        tag_score = matched / len(tags)

    if has_noise and has_tags:
        return round(_clamp01(0.45 * noise_score + 0.55 * tag_score), 6)
    if has_noise:
        return round(_clamp01(noise_score), 6)
    if has_tags:
        return round(_clamp01(tag_score), 6)
    return 0.5


def _has_metro_preference(preferences: ExtractedPreferences) -> bool:
    if preferences.max_metro_distance_m is not None:
        return True
    combined = " ".join(
        preferences.must_have
        + preferences.nice_to_have
        + preferences.high_priority
        + preferences.lifestyle_tags
    ).lower()
    return "metro" in combined


def _has_yield_preference(preferences: ExtractedPreferences) -> bool:
    if preferences.preferred_yield is not None:
        return True
    combined = " ".join(
        preferences.must_have
        + preferences.nice_to_have
        + preferences.high_priority
        + preferences.lifestyle_tags
    ).lower()
    return any(
        token in combined
        for token in ("yield", "return", "roi", "investment", "rental_yield")
    )


def _has_lifestyle_preference(preferences: ExtractedPreferences) -> bool:
    if preferences.preferred_noise_level is not None:
        return True
    non_yield_tags = [
        t
        for t in preferences.lifestyle_tags
        if not any(skip in t.lower() for skip in ("yield", "return", "roi"))
    ]
    return bool(non_yield_tags)


def _priority_boost_components(preferences: ExtractedPreferences) -> set[str]:
    boosted: set[str] = set()
    for token in preferences.high_priority:
        low = token.lower()
        if any(k in low for k in ("yield", "return", "roi", "invest")):
            boosted.add("yield")
        if "metro" in low or "transit" in low or "commute" in low:
            boosted.add("metro")
        if "budget" in low or "price" in low or "value" in low:
            boosted.add("budget")
        if any(k in low for k in ("lifestyle", "family", "quiet", "noise", "beach", "park")):
            boosted.add("lifestyle")
        if "semantic" in low or "atmosphere" in low:
            boosted.add("semantic")
    return boosted


_PAYMENT_CADENCE_ORDER: dict[str, int] = {
    "monthly": 0,
    "quarterly": 1,
    "semi_annual": 2,
    "annual": 3,
}

_RENTAL_LIFESTYLE_EXCLUDE_TOKENS: tuple[str, ...] = (
    "yield",
    "return",
    "roi",
    "furnished",
    "unfurnished",
    "short-term",
    "long-term",
    "flexible lease",
    "cheque",
    "payment",
    "metro",
)


def compute_rental_budget_score(
    prop: Property,
    preferences: ExtractedPreferences,
) -> float:
    """Score monthly or annual rent against strictly matching period bounds in [0, 1]."""
    period = preferences.rental_budget_period
    if period == "monthly":
        rent_value = prop.monthly_rent
        rmin = preferences.monthly_budget_min
        rmax = preferences.monthly_budget_max
    elif period == "annual":
        rent_value = prop.annual_rent
        rmin = preferences.annual_budget_min
        rmax = preferences.annual_budget_max
    else:
        return 1.0

    if rent_value is None or rent_value <= 0:
        return 0.0
    if rmin is None and rmax is None:
        return 1.0
    if rmin is not None and rmax is not None and rmin > rmax:
        rmin, rmax = rmax, rmin
    return compute_budget_score(rent_value, rmin, rmax)


def compute_rental_spec_score(
    prop: Property,
    preferences: ExtractedPreferences,
) -> float:
    """Score community, property_type, bedrooms, and bathrooms alignment in [0, 1]."""
    sub_scores: list[float] = []

    if preferences.communities:
        lowered = {c.lower() for c in preferences.communities}
        sub_scores.append(1.0 if prop.community.lower() in lowered else 0.0)

    if preferences.property_type:
        req_type = preferences.property_type.lower()
        prop_type = prop.property_type.lower()
        if prop_type == req_type:
            sub_scores.append(1.0)
        elif {prop_type, req_type} <= {"villa", "townhouse"}:
            sub_scores.append(0.55)
        else:
            sub_scores.append(0.0)

    if preferences.bedrooms is not None:
        diff = abs(prop.bedrooms - preferences.bedrooms)
        if diff == 0:
            sub_scores.append(1.0)
        elif diff == 1:
            sub_scores.append(0.60)
        elif diff == 2:
            sub_scores.append(0.20)
        else:
            sub_scores.append(0.0)

    if preferences.bathrooms is not None:
        if prop.bathrooms == preferences.bathrooms:
            sub_scores.append(1.0)
        elif prop.bathrooms > preferences.bathrooms:
            sub_scores.append(0.85)
        elif prop.bathrooms == preferences.bathrooms - 1:
            sub_scores.append(0.40)
        else:
            sub_scores.append(0.10)

    if not sub_scores:
        return 1.0
    return round(_clamp01(sum(sub_scores) / len(sub_scores)), 6)


def compute_lease_compatibility_score(
    prop: Property,
    preferences: ExtractedPreferences,
) -> float:
    """Score rental lease duration type and min/max month range compatibility in [0, 1]."""
    sub_scores: list[float] = []

    req_type = preferences.lease_duration_type
    prop_type = prop.lease_duration_type
    if req_type is not None:
        if prop_type is None:
            sub_scores.append(0.25)
        elif prop_type == req_type:
            sub_scores.append(1.0)
        elif prop_type == "flexible" and req_type in ("short_term", "long_term"):
            sub_scores.append(0.75)
        elif req_type == "flexible" and prop_type in ("short_term", "long_term"):
            sub_scores.append(0.45)
        else:
            sub_scores.append(0.05)

    req_min = preferences.min_lease_months
    req_max = preferences.max_lease_months
    if req_min is not None or req_max is not None:
        prop_min = prop.minimum_lease_months
        prop_max = prop.maximum_lease_months
        if prop_min is None or prop_max is None:
            sub_scores.append(0.25)
        elif req_min is not None and req_max is not None:
            if req_min > req_max:
                req_min, req_max = req_max, req_min
            if prop_min <= req_max and prop_max >= req_min:
                if prop_min <= req_min and prop_max >= req_max:
                    sub_scores.append(1.0)
                else:
                    sub_scores.append(0.90)
            else:
                gap = max(prop_min - req_max, req_min - prop_max, 0)
                sub_scores.append(round(_clamp01(0.60 * max(0.0, 1.0 - gap / 6.0)), 6))
        elif req_min is not None:
            if prop_max >= req_min:
                sub_scores.append(1.0 if prop_min <= req_min else 0.85)
            else:
                gap = req_min - prop_max
                sub_scores.append(round(_clamp01(0.55 * max(0.0, 1.0 - gap / 6.0)), 6))
        elif req_max is not None:
            if prop_min <= req_max:
                sub_scores.append(1.0 if prop_max <= req_max else 0.85)
            else:
                gap = prop_min - req_max
                sub_scores.append(round(_clamp01(0.55 * max(0.0, 1.0 - gap / 6.0)), 6))

    if not sub_scores:
        return 1.0
    return round(_clamp01(sum(sub_scores) / len(sub_scores)), 6)


def compute_furnishing_score(
    prop_furnishing: str | None,
    requested_furnishing: str | None,
) -> float:
    """Score furnishing compatibility in [0, 1]."""
    if requested_furnishing is None:
        return 1.0
    if prop_furnishing is None:
        return 0.25
    prop_clean = prop_furnishing.lower().strip()
    req_clean = requested_furnishing.lower().strip()
    if prop_clean == req_clean:
        return 1.0
    if "semi_furnished" in (prop_clean, req_clean):
        return 0.55
    return 0.10


def compute_payment_frequency_score(
    prop_payment: str | None,
    requested_payment: str | None,
) -> float:
    """Score payment frequency compatibility in [0, 1] without conflating lease length."""
    if requested_payment is None:
        return 1.0
    if prop_payment is None:
        return 0.25
    prop_idx = _PAYMENT_CADENCE_ORDER.get(prop_payment.lower().strip())
    req_idx = _PAYMENT_CADENCE_ORDER.get(requested_payment.lower().strip())
    if prop_idx is None or req_idx is None:
        return 0.5
    diff = abs(prop_idx - req_idx)
    if diff == 0:
        return 1.0
    if diff == 1:
        return 0.60
    if diff == 2:
        return 0.30
    return 0.10


def compute_rental_lifestyle_score(
    prop: Property,
    preferences: ExtractedPreferences,
) -> float:
    """Score noise level and non-overlapping lifestyle tags for rentals in [0, 1]."""
    has_noise = preferences.preferred_noise_level is not None
    tags = [
        t
        for t in preferences.lifestyle_tags
        if not any(tok in t.lower() for tok in _RENTAL_LIFESTYLE_EXCLUDE_TOKENS)
    ]
    has_tags = len(tags) > 0

    noise_score = 0.5
    if has_noise:
        pref_rank = _NOISE_RANK.get(preferences.preferred_noise_level or "", 2)
        prop_rank = _NOISE_RANK.get(prop.noise_level, 2)
        diff = abs(pref_rank - prop_rank)
        noise_score = 1.0 if diff == 0 else (0.55 if diff == 1 else 0.10)

    tag_score = 0.5
    if has_tags:
        matched = sum(1 for tag in tags if _match_lifestyle_tag(tag, prop))
        tag_score = matched / len(tags)

    if has_noise and has_tags:
        return round(_clamp01(0.45 * noise_score + 0.55 * tag_score), 6)
    if has_noise:
        return round(_clamp01(noise_score), 6)
    if has_tags:
        return round(_clamp01(tag_score), 6)
    return 0.5


def _has_rental_budget_preference(preferences: ExtractedPreferences) -> bool:
    if preferences.rental_budget_period == "monthly":
        return (
            preferences.monthly_budget_min is not None
            or preferences.monthly_budget_max is not None
        )
    if preferences.rental_budget_period == "annual":
        return (
            preferences.annual_budget_min is not None
            or preferences.annual_budget_max is not None
        )
    return False


def _has_rental_spec_preference(preferences: ExtractedPreferences) -> bool:
    return bool(
        preferences.communities
        or preferences.property_type is not None
        or preferences.bedrooms is not None
        or preferences.bathrooms is not None
    )


def _has_rental_lease_preference(preferences: ExtractedPreferences) -> bool:
    return (
        preferences.lease_duration_type is not None
        or preferences.min_lease_months is not None
        or preferences.max_lease_months is not None
    )


def _has_rental_lifestyle_preference(preferences: ExtractedPreferences) -> bool:
    if preferences.preferred_noise_level is not None:
        return True
    filtered_tags = [
        t
        for t in preferences.lifestyle_tags
        if not any(tok in t.lower() for tok in _RENTAL_LIFESTYLE_EXCLUDE_TOKENS)
    ]
    return bool(filtered_tags)


def _rental_priority_boost_components(preferences: ExtractedPreferences) -> set[str]:
    boosted: set[str] = set()
    for token in preferences.high_priority:
        low = token.lower()
        if any(k in low for k in ("budget", "rent", "price", "value")):
            boosted.add("rental_budget")
        if any(k in low for k in ("community", "property", "bed", "bath", "location")):
            boosted.add("property_match")
        if "lease" in low or "duration" in low or "term" in low:
            boosted.add("lease")
        if "furnish" in low:
            boosted.add("furnishing")
        if "payment" in low or "cheque" in low:
            boosted.add("payment")
        if "metro" in low or "transit" in low or "commute" in low:
            boosted.add("metro")
        if any(k in low for k in ("lifestyle", "family", "quiet", "noise", "beach", "park")):
            boosted.add("lifestyle")
        if "semantic" in low or "atmosphere" in low:
            boosted.add("semantic")
    return boosted


def _normalize_weights_with_personalization(
    active_raw: dict[str, float],
    boosted: set[str],
    has_personalization: bool,
    cfg: Settings,
) -> dict[str, float]:
    for comp in list(active_raw.keys()):
        if comp in boosted:
            active_raw[comp] *= cfg.RANKING_HIGH_PRIORITY_BOOST

    raw_non_pers_total = sum(active_raw.values())

    if has_personalization and cfg.RANKING_WEIGHT_PERSONALIZATION > 0:
        raw_pers = min(0.10, cfg.RANKING_WEIGHT_PERSONALIZATION)
        prelim_total = raw_non_pers_total + raw_pers
        pers_weight = min(0.10, raw_pers / prelim_total)
        remaining_share = 1.0 - pers_weight
        normalized = {
            comp: round((weight / raw_non_pers_total) * remaining_share, 6)
            for comp, weight in active_raw.items()
        }
        normalized["personalization"] = round(pers_weight, 6)
    else:
        normalized = {
            comp: round(weight / raw_non_pers_total, 6)
            for comp, weight in active_raw.items()
        }

    residual = round(1.0 - sum(normalized.values()), 6)
    if residual != 0.0:
        non_pers_keys = [k for k in normalized if k != "personalization"]
        target_key = max(non_pers_keys, key=lambda k: normalized[k])
        normalized[target_key] = round(normalized[target_key] + residual, 6)

    return normalized


def _compute_rental_dynamic_weights(
    preferences: ExtractedPreferences,
    has_semantic: bool,
    has_personalization: bool,
    cfg: Settings,
) -> dict[str, float]:
    active_raw: dict[str, float] = {}
    if has_semantic:
        active_raw["semantic"] = cfg.RENT_WEIGHT_SEMANTIC
    if _has_rental_budget_preference(preferences):
        active_raw["rental_budget"] = cfg.RENT_WEIGHT_BUDGET
    if _has_rental_spec_preference(preferences):
        active_raw["property_match"] = cfg.RENT_WEIGHT_SPEC_MATCH
    if _has_rental_lease_preference(preferences):
        active_raw["lease"] = cfg.RENT_WEIGHT_LEASE
    if preferences.furnishing_status is not None:
        active_raw["furnishing"] = cfg.RENT_WEIGHT_FURNISHING
    if preferences.payment_frequency is not None:
        active_raw["payment"] = cfg.RENT_WEIGHT_PAYMENT
    if _has_metro_preference(preferences):
        active_raw["metro"] = cfg.RENT_WEIGHT_METRO
    if _has_rental_lifestyle_preference(preferences):
        active_raw["lifestyle"] = cfg.RENT_WEIGHT_LIFESTYLE

    if not active_raw:
        active_raw["semantic"] = cfg.RENT_WEIGHT_SEMANTIC

    return _normalize_weights_with_personalization(
        active_raw=active_raw,
        boosted=_rental_priority_boost_components(preferences),
        has_personalization=has_personalization,
        cfg=cfg,
    )


def compute_dynamic_weights(
    preferences: ExtractedPreferences,
    has_semantic: bool,
    has_personalization: bool,
    settings: Settings | None = None,
) -> dict[str, float]:
    """Activate relevant components, apply priority boosts, cap personalization <=10%, and renormalize to 1.0."""
    cfg = settings or get_settings()

    if preferences.listing_purpose == "rent":
        return _compute_rental_dynamic_weights(
            preferences=preferences,
            has_semantic=has_semantic,
            has_personalization=has_personalization,
            cfg=cfg,
        )

    active_raw: dict[str, float] = {}
    if has_semantic:
        active_raw["semantic"] = cfg.RANKING_WEIGHT_SEMANTIC
    if preferences.budget_max is not None or preferences.budget_min is not None:
        active_raw["budget"] = cfg.RANKING_WEIGHT_BUDGET
    if _has_metro_preference(preferences):
        active_raw["metro"] = cfg.RANKING_WEIGHT_METRO
    if _has_yield_preference(preferences):
        active_raw["yield"] = cfg.RANKING_WEIGHT_YIELD
    if _has_lifestyle_preference(preferences):
        active_raw["lifestyle"] = cfg.RANKING_WEIGHT_LIFESTYLE

    # Guarantee at least one non-personalization component so personalization never exceeds 10%.
    if not active_raw:
        active_raw["semantic"] = cfg.RANKING_WEIGHT_SEMANTIC

    return _normalize_weights_with_personalization(
        active_raw=active_raw,
        boosted=_priority_boost_components(preferences),
        has_personalization=has_personalization,
        cfg=cfg,
    )


def _rental_tie_breaker_amount(prop: Property, preferences: ExtractedPreferences) -> int:
    if preferences.rental_budget_period == "monthly":
        return prop.monthly_rent if prop.monthly_rent is not None else (prop.annual_rent or 0)
    if preferences.rental_budget_period == "annual":
        return prop.annual_rent if prop.annual_rent is not None else (prop.monthly_rent or 0)
    return prop.monthly_rent if prop.monthly_rent is not None else (prop.annual_rent or 0)


def _rank_rental_candidates(
    properties_with_similarity: list[tuple[Property, float]],
    preferences: ExtractedPreferences,
    user_preference_vector: np.ndarray | None,
    property_embedding_lookup: dict[str, np.ndarray] | None,
    threshold: float | None,
    cfg: Settings,
) -> HybridRankingOutput:
    has_semantic = any(sim > 0.0 for _, sim in properties_with_similarity) or bool(
        preferences.soft_preference_text
    )
    has_personalization = (
        user_preference_vector is not None and property_embedding_lookup is not None
    )

    active_weights = _compute_rental_dynamic_weights(
        preferences=preferences,
        has_semantic=has_semantic,
        has_personalization=has_personalization,
        cfg=cfg,
    )

    target_metro_m = preferences.max_metro_distance_m or 1000
    scored_candidates: list[RankedCandidateInternal] = []

    for prop, raw_cosine in properties_with_similarity:
        # Strict safety guard: never score non-rent rows in rental ranker.
        if prop.listing_purpose != "rent":
            continue

        component_scores: dict[str, float] = {}
        if "semantic" in active_weights:
            component_scores["semantic"] = compute_semantic_score(raw_cosine)
        if "rental_budget" in active_weights:
            component_scores["rental_budget"] = compute_rental_budget_score(prop, preferences)
        if "property_match" in active_weights:
            component_scores["property_match"] = compute_rental_spec_score(prop, preferences)
        if "lease" in active_weights:
            component_scores["lease"] = compute_lease_compatibility_score(prop, preferences)
        if "furnishing" in active_weights:
            component_scores["furnishing"] = compute_furnishing_score(
                prop.furnishing_status,
                preferences.furnishing_status,
            )
        if "payment" in active_weights:
            component_scores["payment"] = compute_payment_frequency_score(
                prop.payment_frequency,
                preferences.payment_frequency,
            )
        if "metro" in active_weights:
            component_scores["metro"] = compute_metro_score(
                prop.metro_distance_m,
                target_metro_m,
            )
        if "lifestyle" in active_weights:
            component_scores["lifestyle"] = compute_rental_lifestyle_score(prop, preferences)
        if (
            "personalization" in active_weights
            and user_preference_vector is not None
            and property_embedding_lookup is not None
        ):
            prop_vec = property_embedding_lookup.get(prop.id)
            if prop_vec is not None:
                component_scores["personalization"] = round(
                    score_personalization_similarity(user_preference_vector, prop_vec),
                    6,
                )
            else:
                component_scores["personalization"] = 0.5

        contributions = {
            comp: round(active_weights[comp] * component_scores[comp], 6)
            for comp in active_weights
        }
        final_score = round(_clamp01(sum(contributions.values())), 4)
        match_percentage = round(final_score * 100.0, 1)

        scored_candidates.append(
            RankedCandidateInternal(
                property=prop,
                final_score=final_score,
                match_percentage=match_percentage,
                component_scores=component_scores,
                active_weights=active_weights,
                weighted_contributions=contributions,
            )
        )

    scored_candidates.sort(
        key=lambda c: (
            -c.final_score,
            -c.component_scores.get("semantic", 0.0),
            _rental_tie_breaker_amount(c.property, preferences),
            c.property.id,
        )
    )

    filtered_out_ids: list[str] = []
    if threshold is not None:
        kept: list[RankedCandidateInternal] = []
        for item in scored_candidates:
            if item.final_score >= threshold:
                kept.append(item)
            else:
                filtered_out_ids.append(item.property.id)
        scored_candidates = kept

    return HybridRankingOutput(
        ranked=scored_candidates,
        active_weights=active_weights,
        threshold_enabled=threshold is not None,
        min_score=threshold,
        filtered_out_ids=filtered_out_ids,
    )


def rank_property_candidates(
    properties_with_similarity: list[tuple[Property, float]],
    preferences: ExtractedPreferences,
    user_preference_vector: np.ndarray | None = None,
    property_embedding_lookup: dict[str, np.ndarray] | None = None,
    min_score: float | None = None,
    settings: Settings | None = None,
) -> HybridRankingOutput:
    """Compute normalized component scores, dynamic weights, and final hybrid ranking."""
    cfg = settings or get_settings()
    threshold = min_score if min_score is not None else cfg.MIN_RECOMMENDATION_SCORE

    if preferences.listing_purpose == "rent":
        return _rank_rental_candidates(
            properties_with_similarity=properties_with_similarity,
            preferences=preferences,
            user_preference_vector=user_preference_vector,
            property_embedding_lookup=property_embedding_lookup,
            threshold=threshold,
            cfg=cfg,
        )

    has_semantic = any(sim > 0.0 for _, sim in properties_with_similarity) or bool(
        preferences.soft_preference_text
    )
    has_personalization = (
        user_preference_vector is not None and property_embedding_lookup is not None
    )

    active_weights = compute_dynamic_weights(
        preferences=preferences,
        has_semantic=has_semantic,
        has_personalization=has_personalization,
        settings=cfg,
    )

    metro_active = "metro" in active_weights
    yield_active = "yield" in active_weights
    budget_active = "budget" in active_weights
    lifestyle_active = "lifestyle" in active_weights
    semantic_active = "semantic" in active_weights
    pers_active = "personalization" in active_weights

    target_metro_m = preferences.max_metro_distance_m or 1000

    scored_candidates: list[RankedCandidateInternal] = []
    for prop, raw_cosine in properties_with_similarity:
        component_scores: dict[str, float] = {}

        if semantic_active:
            component_scores["semantic"] = compute_semantic_score(raw_cosine)
        if budget_active:
            component_scores["budget"] = compute_budget_score(
                prop.price_aed,
                preferences.budget_min,
                preferences.budget_max,
            )
        if metro_active:
            component_scores["metro"] = compute_metro_score(
                prop.metro_distance_m,
                target_metro_m,
            )
        if yield_active:
            component_scores["yield"] = compute_yield_score(
                prop.rental_yield,
                preferences.preferred_yield,
            )
        if lifestyle_active:
            component_scores["lifestyle"] = compute_lifestyle_score(
                prop,
                preferences,
            )
        if pers_active and user_preference_vector is not None and property_embedding_lookup is not None:
            prop_vec = property_embedding_lookup.get(prop.id)
            if prop_vec is not None:
                component_scores["personalization"] = round(
                    score_personalization_similarity(user_preference_vector, prop_vec),
                    6,
                )
            else:
                component_scores["personalization"] = 0.5

        contributions = {
            comp: round(active_weights[comp] * component_scores[comp], 6)
            for comp in active_weights
        }
        final_score = round(_clamp01(sum(contributions.values())), 4)
        match_percentage = round(final_score * 100.0, 1)

        scored_candidates.append(
            RankedCandidateInternal(
                property=prop,
                final_score=final_score,
                match_percentage=match_percentage,
                component_scores=component_scores,
                active_weights=active_weights,
                weighted_contributions=contributions,
            )
        )

    # Deterministic sort: highest final_score, then higher semantic score, then lower price, then ID.
    scored_candidates.sort(
        key=lambda c: (
            -c.final_score,
            -c.component_scores.get("semantic", 0.0),
            c.property.price_aed,
            c.property.id,
        )
    )

    filtered_out_ids: list[str] = []
    if threshold is not None:
        kept: list[RankedCandidateInternal] = []
        for item in scored_candidates:
            if item.final_score >= threshold:
                kept.append(item)
            else:
                filtered_out_ids.append(item.property.id)
        scored_candidates = kept

    return HybridRankingOutput(
        ranked=scored_candidates,
        active_weights=active_weights,
        threshold_enabled=threshold is not None,
        min_score=threshold,
        filtered_out_ids=filtered_out_ids,
    )
