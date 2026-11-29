"""Deterministic rule-based fallback parser for Buy & Rent natural-language queries."""

from __future__ import annotations

import re
from typing import Literal

from app.ai.extraction.validator import (
    COMMUNITY_ALIASES,
    ValidationResult,
    detect_query_purpose_cues,
    infer_listing_purpose_from_query,
    parse_budget_to_aed,
    sanitize_untrusted_phrase,
    validate_and_normalize_preferences,
)

_NON_BUDGET_UNIT_LOOKAHEAD = (
    r"(?!\s*-?\s*(?:months?|mo\b|years?|yrs?\b|weeks?|days?|cheques?|"
    r"bhk\b|br\b|beds?\b|bedrooms?\b|baths?\b|bathrooms?\b|"
    r"km\b|meters?\b|metres?\b|%|(?:of|from|to)\s+(?:the\s+)?metro\b))"
)
_BUDGET_RANGE_RE = re.compile(
    rf"(?:between|from)\s+((?:aed\s*)?\d+(?:[.,]\d+)?(?:\s*(?:million|mn|m|thousand|k)\b)?)\s*(?:and|to|-)\s*((?:aed\s*)?\d+(?:[.,]\d+)?(?:\s*(?:million|mn|m|thousand|k)\b)?(?:\s*aed)?){_NON_BUDGET_UNIT_LOOKAHEAD}",
    re.IGNORECASE,
)
_BUDGET_DASH_RANGE_RE = re.compile(
    rf"((?:aed\s*)?\d+(?:[.,]\d+)?\s*(?:million|mn|m|thousand|k)\b)\s*(?:-|to)\s*((?:aed\s*)?\d+(?:[.,]\d+)?\s*(?:million|mn|m|thousand|k)\b)(?:\s*aed)?{_NON_BUDGET_UNIT_LOOKAHEAD}",
    re.IGNORECASE,
)
_MAX_BUDGET_RE = re.compile(
    rf"(?:under|below|max(?:imum)?|up\s+to|less\s+than|within|budget(?:\s+of)?|for)\s+(?:aed\s*)?(\d+(?:[.,]\d+)?|\d{{1,3}}(?:,\d{{3}})+)(?!\d|[.,]\d)(?:\s*(million|mn|m|thousand|k)\b)?{_NON_BUDGET_UNIT_LOOKAHEAD}\s*(?:aed|dhs?)?",
    re.IGNORECASE,
)
_MIN_BUDGET_RE = re.compile(
    rf"(?:above|over|min(?:imum)?|at\s+least|starting\s+(?:at|from))\s+(?:aed\s*)?(\d+(?:[.,]\d+)?|\d{{1,3}}(?:,\d{{3}})+)(?!\d|[.,]\d)(?:\s*(million|mn|m|thousand|k)\b)?{_NON_BUDGET_UNIT_LOOKAHEAD}\s*(?:aed|dhs?)?",
    re.IGNORECASE,
)
_MONTHLY_PERIOD_CUE_RE = re.compile(
    r"(?:per\s+month|/\s*mo(?:nth)?\b|\ba\s+month\b|\bmonthly\s+(?:rent|budget|rate|stay)\b)",
    re.IGNORECASE,
)
_ANNUAL_PERIOD_CUE_RE = re.compile(
    r"(?:per\s+(?:year|annum)|/\s*(?:yr|year)\b|\ba\s+year\b|\byearly\b|\bannually\b|\bannual\s+(?:rent|budget|rate)\b)",
    re.IGNORECASE,
)
_BHK_RE = re.compile(
    r"\b(\d+)\s*(?:bhk|br|bed(?:room)?s?)\b",
    re.IGNORECASE,
)
_BATH_RE = re.compile(
    r"\b(\d+)\s*(?:ba|baths?|bathrooms?)\b",
    re.IGNORECASE,
)
_METRO_DISTANCE_RE = re.compile(
    r"(?:within|under|less\s+than)\s*(\d+(?:\.\d+)?)\s*(km|m|meters?|metres?)\s*(?:of|from|to)?\s*(?:the\s*)?metro",
    re.IGNORECASE,
)
_YIELD_RE = re.compile(
    r"(\d+(?:\.\d+)?)\s*%\s*(?:rental\s*)?(?:yield|return|roi)?",
    re.IGNORECASE,
)

# Lease months extraction (avoids billing phrases like 'every 3 months')
_LEASE_MONTH_RANGE_RE = re.compile(
    r"(?<!every\s)\b(\d{1,2})\s*(?:-|to)\s*(\d{1,2})\s*months?\b",
    re.IGNORECASE,
)
_LEASE_MONTH_SINGLE_RE = re.compile(
    r"(?<!every\s)(?:\b(minimum|min|at\s+least|maximum|max|up\s+to)\s+)?\b(\d{1,2})[-\s]*(?:months?|mo)\b(?:\s*(?:lease|contract|stay|tenancy))?(?:\s*(minimum|min))?",
    re.IGNORECASE,
)
_LEASE_YEAR_SINGLE_RE = re.compile(
    r"\b(\d{1,2})[-\s]*years?\s*(?:lease|contract|tenancy)\b",
    re.IGNORECASE,
)

_LIFESTYLE_KEYWORDS: tuple[tuple[str, str], ...] = (
    ("family", "family-friendly"),
    ("kids", "family-friendly"),
    ("school", "near schools"),
    ("park", "green parks"),
    ("green", "green spaces"),
    ("waterfront", "waterfront living"),
    ("marina", "waterfront promenade"),
    ("beach", "beach access"),
    ("sea view", "sea views"),
    ("golf", "golf course"),
    ("walkable", "walkable neighborhood"),
    ("gym", "fitness facilities"),
    ("pool", "swimming pool"),
    ("co-working", "co-working spaces"),
    ("coworking", "co-working spaces"),
    ("good rental returns", "high rental yield"),
    ("rental return", "strong rental returns"),
    ("rental yield", "rental yield focus"),
    ("investment", "investment-oriented"),
    ("roi", "investment-oriented"),
    ("luxury", "luxury lifestyle"),
)


def _extract_lease_terms(
    text: str,
    lowered: str,
) -> tuple[str | None, int | None, int | None, list[str]]:
    """Extract Stage 1-aligned lease duration terms without inventing ambiguous labels."""
    warnings: list[str] = []
    min_months: int | None = None
    max_months: int | None = None

    range_match = _LEASE_MONTH_RANGE_RE.search(text)
    if range_match:
        min_months = int(range_match.group(1))
        max_months = int(range_match.group(2))
        if min_months > max_months:
            min_months, max_months = max_months, min_months
    else:
        year_match = _LEASE_YEAR_SINGLE_RE.search(text)
        if year_match:
            months = int(year_match.group(1)) * 12
            min_months = months
            max_months = None
        else:
            single_match = _LEASE_MONTH_SINGLE_RE.search(text)
            if single_match:
                prefix_bound = (single_match.group(1) or "").lower()
                months = int(single_match.group(2))
                suffix_bound = (single_match.group(3) or "").lower()
                if prefix_bound in ("minimum", "min", "at least") or suffix_bound in ("minimum", "min"):
                    min_months = months
                    max_months = None
                elif prefix_bound in ("maximum", "max", "up to"):
                    min_months = None
                    max_months = months
                else:
                    min_months = months
                    max_months = months

    lease_type: str | None = None
    if re.search(r"\bflexible\b|\bflex\s+lease\b|\brolling\s+lease\b", lowered):
        lease_type = "flexible"
    elif re.search(r"\bshort[-\s]?term\b|\bholiday\s+let\b|\bvacation\s+rental\b|\bmonth[-\s]?to[-\s]?month\b", lowered):
        lease_type = "short_term"
    elif re.search(r"\blong[-\s]?term\b|\byearly\s+lease\b|\bannual\s+lease\b", lowered):
        lease_type = "long_term"
    elif min_months is not None and max_months is not None:
        if 1 <= min_months and max_months <= 6:
            lease_type = "short_term"
        elif min_months >= 12:
            lease_type = "long_term"
        else:
            warnings.append(
                f"Lease duration ({min_months} months) falls outside fixed short-term (1-6 mo) "
                "and long-term (12+ mo) bands; lease_duration_type left null."
            )
    elif min_months is not None:
        if min_months >= 12:
            lease_type = "long_term"
        elif 7 <= min_months <= 11:
            warnings.append(
                f"Lease duration ({min_months} months) falls outside fixed short-term (1-6 mo) "
                "and long-term (12+ mo) bands; lease_duration_type left null."
            )
    elif max_months is not None and 1 <= max_months <= 6:
        lease_type = "short_term"

    return lease_type, min_months, max_months, warnings


def _extract_furnishing_status(lowered: str) -> str | None:
    if re.search(r"\bsemi[-\s]?furnished\b|\bpart(?:ly|ially)\s+furnished\b", lowered):
        return "semi_furnished"
    if re.search(r"\bunfurnished\b|\bnon[-\s]?furnished\b|\bnot\s+furnished\b", lowered):
        return "unfurnished"
    if re.search(r"\bfurnished\b", lowered):
        return "furnished"
    return None


def _extract_payment_frequency(lowered: str) -> str | None:
    if re.search(r"\b(?:quarterly|4\s*cheques?|four\s*cheques?|every\s+3\s+months)\b", lowered):
        return "quarterly"
    if re.search(r"\b(?:semi[-\s]?annual|half[-\s]?yearly|bi[-\s]?annual|2\s*cheques?|two\s*cheques?|every\s+6\s+months)\b", lowered):
        return "semi_annual"
    if re.search(
        r"\b(?:12\s*cheques?|twelve\s*cheques?|monthly\s+payments?|paying\s+monthly|paid\s+monthly|pay\s+monthly|every\s+month)\b",
        lowered,
    ):
        return "monthly"
    if re.search(
        r"\b(?:1\s*cheque|one\s*cheque|single\s*cheque|annual\s+payment|paying\s+annually|paid\s+annually|paying\s+yearly|paid\s+yearly)\b",
        lowered,
    ):
        return "annual"
    return None


def parse_preferences_fallback(
    query: str,
    known_communities: list[str] | tuple[str, ...] | None = None,
    known_property_types: list[str] | tuple[str, ...] | None = None,
    explicit_listing_purpose: Literal["buy", "rent"] | None = None,
) -> ValidationResult:
    """Parse Buy or Rent property constraints deterministically without calling an LLM."""
    raw_text = query.strip()
    sanitized_text, injected = sanitize_untrusted_phrase(raw_text)
    text = sanitized_text or raw_text
    lowered = text.lower()
    extra_warnings: list[str] = []
    if injected:
        extra_warnings.append("Removed disallowed instruction patterns from query.")

    resolved_purpose = explicit_listing_purpose or infer_listing_purpose_from_query(text)

    must_have: list[str] = []
    nice_to_have: list[str] = []
    high_priority: list[str] = []

    # 1. Budgets (strict Buy vs Rent period isolation, never multiplying/dividing by 12)
    raw_bmin: int | None = None
    raw_bmax: int | None = None
    range_match = _BUDGET_RANGE_RE.search(text) or _BUDGET_DASH_RANGE_RE.search(text)
    if range_match:
        raw_bmin = parse_budget_to_aed(range_match.group(1))
        raw_bmax = parse_budget_to_aed(range_match.group(2))
    else:
        max_match = _MAX_BUDGET_RE.search(text)
        if max_match:
            token = f"{max_match.group(1)}{max_match.group(2) or ''}"
            raw_bmax = parse_budget_to_aed(token)
        min_match = _MIN_BUDGET_RE.search(text)
        if min_match:
            token = f"{min_match.group(1)}{min_match.group(2) or ''}"
            raw_bmin = parse_budget_to_aed(token)

    budget_min: int | None = None
    budget_max: int | None = None
    rental_budget_period: str | None = None
    monthly_budget_min: int | None = None
    monthly_budget_max: int | None = None
    annual_budget_min: int | None = None
    annual_budget_max: int | None = None

    if resolved_purpose == "buy":
        budget_min = raw_bmin
        budget_max = raw_bmax
        if budget_max is not None:
            must_have.append("budget_max")
    else:
        has_monthly_cue = bool(_MONTHLY_PERIOD_CUE_RE.search(text))
        has_annual_cue = bool(_ANNUAL_PERIOD_CUE_RE.search(text))
        if raw_bmin is not None or raw_bmax is not None:
            if has_monthly_cue and not has_annual_cue:
                rental_budget_period = "monthly"
                monthly_budget_min = raw_bmin
                monthly_budget_max = raw_bmax
                if monthly_budget_max is not None:
                    must_have.append("monthly_budget_max")
            elif has_annual_cue and not has_monthly_cue:
                rental_budget_period = "annual"
                annual_budget_min = raw_bmin
                annual_budget_max = raw_bmax
                if annual_budget_max is not None:
                    must_have.append("annual_budget_max")
            else:
                extra_warnings.append(
                    "Rental budget period is ambiguous (monthly vs annual not specified); rental budget bounds left null."
                )

    # 2. Bedrooms, bathrooms, and property type
    bedrooms: int | None = None
    bathrooms: int | None = None
    property_type: str | None = None

    if re.search(r"\bstudio\b", lowered):
        bedrooms = 0
        property_type = "Studio"
        must_have.append("property_type")
    else:
        bhk_match = _BHK_RE.search(text)
        if bhk_match:
            bedrooms = int(bhk_match.group(1))
            must_have.append("bedrooms")

    bath_match = _BATH_RE.search(text)
    if bath_match:
        bathrooms = int(bath_match.group(1))

    if property_type is None:
        if re.search(r"\bvillas?\b", lowered):
            property_type = "Villa"
        elif re.search(r"\btownhouse(?:s)?\b|\btownhome(?:s)?\b", lowered):
            property_type = "Townhouse"
        elif re.search(r"\bapartments?\b|\bflats?\b|\bcondos?\b|\bpenthouse\b", lowered):
            property_type = "Apartment"

    # 3. Communities (longest aliases first)
    communities: list[str] = []
    for alias in sorted(COMMUNITY_ALIASES.keys(), key=len, reverse=True):
        pattern = rf"(?<!\w){re.escape(alias)}(?!\w)"
        if re.search(pattern, lowered):
            canonical = COMMUNITY_ALIASES[alias]
            if canonical not in communities:
                communities.append(canonical)
    if communities:
        must_have.append("community")

    # 4. Metro distance
    max_metro_distance_m: int | None = None
    metro_dist_match = _METRO_DISTANCE_RE.search(text)
    if metro_dist_match:
        dist_val = float(metro_dist_match.group(1))
        unit = metro_dist_match.group(2).lower()
        max_metro_distance_m = int(round(dist_val * 1000)) if unit == "km" else int(round(dist_val))
        must_have.append("near_metro")
    elif any(
        phrase in lowered
        for phrase in ("near metro", "close to metro", "near the metro", "metro access", "walking distance to metro")
    ) and not any(
        neg in lowered for neg in ("not near metro", "away from metro")
    ):
        max_metro_distance_m = 1000
        must_have.append("near_metro")

    # 5. Noise preference with negation awareness
    preferred_noise_level: str | None = None
    if any(
        phrase in lowered
        for phrase in (
            "peaceful",
            "quiet",
            "calm",
            "tranquil",
            "not too busy",
            "not busy",
            "not noisy",
            "away from noise",
            "low noise",
        )
    ):
        preferred_noise_level = "Quiet"
        nice_to_have.append("quiet environment")
    elif any(phrase in lowered for phrase in ("lively", "vibrant", "bustling")):
        preferred_noise_level = "Lively"
        nice_to_have.append("lively atmosphere")
    elif "moderate" in lowered:
        preferred_noise_level = "Moderate"

    # 6. Yield (Buy only), furnishing, lease terms, payment frequency, and lifestyle tags
    preferred_yield: float | None = None
    if resolved_purpose == "buy":
        yield_match = _YIELD_RE.search(text)
        if yield_match:
            preferred_yield = float(yield_match.group(1))
            high_priority.append("rental_yield")
        elif any(phrase in lowered for phrase in ("good rental return", "high yield", "strong yield", "good roi")):
            high_priority.append("rental_yield")
            nice_to_have.append("strong rental returns")

    lease_duration_type: str | None = None
    min_lease_months: int | None = None
    max_lease_months: int | None = None
    furnishing_status: str | None = None
    payment_frequency: str | None = None

    if resolved_purpose == "rent":
        lease_duration_type, min_lease_months, max_lease_months, lease_warnings = _extract_lease_terms(
            text, lowered
        )
        extra_warnings.extend(lease_warnings)
        furnishing_status = _extract_furnishing_status(lowered)
        payment_frequency = _extract_payment_frequency(lowered)
        if furnishing_status:
            must_have.append("furnishing_status")
        if lease_duration_type:
            must_have.append("lease_duration_type")
        if payment_frequency:
            nice_to_have.append(f"{payment_frequency.replace('_', '-')} payments")

    lifestyle_tags: list[str] = []
    for kw, tag in _LIFESTYLE_KEYWORDS:
        if kw in lowered and tag not in lifestyle_tags:
            lifestyle_tags.append(tag)
            if tag not in nice_to_have:
                nice_to_have.append(tag)
    if resolved_purpose == "buy" and "furnished" in lowered and "furnished interior" not in lifestyle_tags:
        lifestyle_tags.append("furnished interior")

    # 7. Qualitative soft_preference_text (excluding explicit budget/rent numbers)
    soft_parts: list[str] = []
    if preferred_noise_level:
        soft_parts.append(f"{preferred_noise_level.lower()} residential atmosphere")
    if resolved_purpose == "rent":
        if furnishing_status:
            soft_parts.append(furnishing_status.replace("_", " "))
        if lease_duration_type:
            soft_parts.append(f"{lease_duration_type.replace('_', '-')} lease")
    if lifestyle_tags:
        soft_parts.append(", ".join(lifestyle_tags))
    if max_metro_distance_m is not None:
        soft_parts.append("convenient metro connectivity")
    if communities:
        soft_parts.append(f"in {', '.join(communities)}")
    soft_preference_text = "; ".join(soft_parts) if soft_parts else text

    # Check if explicit override conflicts with query text cues
    if explicit_listing_purpose in ("buy", "rent"):
        _, _ = detect_query_purpose_cues(text)

    raw_payload = {
        "listing_purpose": resolved_purpose,
        "budget_min": budget_min,
        "budget_max": budget_max,
        "bedrooms": bedrooms,
        "bathrooms": bathrooms,
        "property_type": property_type,
        "communities": communities,
        "max_metro_distance_m": max_metro_distance_m,
        "preferred_noise_level": preferred_noise_level,
        "lifestyle_tags": lifestyle_tags,
        "preferred_yield": preferred_yield,
        "rental_budget_period": rental_budget_period,
        "monthly_budget_min": monthly_budget_min,
        "monthly_budget_max": monthly_budget_max,
        "annual_budget_min": annual_budget_min,
        "annual_budget_max": annual_budget_max,
        "lease_duration_type": lease_duration_type,
        "min_lease_months": min_lease_months,
        "max_lease_months": max_lease_months,
        "furnishing_status": furnishing_status,
        "payment_frequency": payment_frequency,
        "must_have": must_have,
        "nice_to_have": nice_to_have,
        "high_priority": high_priority,
        "soft_preference_text": soft_preference_text,
        "residual_intent": None,
    }

    result = validate_and_normalize_preferences(
        raw_payload,
        known_communities=known_communities,
        known_property_types=known_property_types,
        explicit_listing_purpose=explicit_listing_purpose,
        query_text=text,
    )
    combined_warnings = extra_warnings + [
        w for w in result.warnings if w not in extra_warnings
    ]
    return ValidationResult(
        preferences=result.preferences,
        warnings=combined_warnings,
        repairs=result.repairs,
        is_structurally_valid=result.is_structurally_valid,
    )
