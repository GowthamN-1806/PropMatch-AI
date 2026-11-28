"""Deterministic rule-based fallback parser for natural-language property queries."""

from __future__ import annotations

import re

from app.ai.extraction.validator import (
    COMMUNITY_ALIASES,
    ValidationResult,
    parse_budget_to_aed,
    validate_and_normalize_preferences,
)

_BUDGET_RANGE_RE = re.compile(
    r"(?:between|from)\s+((?:aed\s*)?\d+(?:[.,]\d+)?(?:\s*(?:million|mn|m|thousand|k))?)\s*(?:and|to|-)\s*((?:aed\s*)?\d+(?:[.,]\d+)?(?:\s*(?:million|mn|m|thousand|k))?(?:\s*aed)?)",
    re.IGNORECASE,
)
_BUDGET_DASH_RANGE_RE = re.compile(
    r"((?:aed\s*)?\d+(?:[.,]\d+)?\s*(?:million|mn|m|thousand|k))\s*(?:-|to)\s*((?:aed\s*)?\d+(?:[.,]\d+)?\s*(?:million|mn|m|thousand|k))(?:\s*aed)?",
    re.IGNORECASE,
)
_MAX_BUDGET_RE = re.compile(
    r"(?:under|below|max(?:imum)?|up\s+to|less\s+than|within|budget(?:\s+of)?)\s+(?:aed\s*)?(\d+(?:[.,]\d+)?|\d{1,3}(?:,\d{3})+)\s*(million|mn|m|thousand|k)?\s*(?:aed|dhs?)?",
    re.IGNORECASE,
)
_MIN_BUDGET_RE = re.compile(
    r"(?:above|over|min(?:imum)?|at\s+least|starting\s+(?:at|from))\s+(?:aed\s*)?(\d+(?:[.,]\d+)?|\d{1,3}(?:,\d{3})+)\s*(million|mn|m|thousand|k)?\s*(?:aed|dhs?)?",
    re.IGNORECASE,
)
_BHK_RE = re.compile(
    r"\b(\d+)\s*(?:bhk|br|bed(?:room)?s?)\b",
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


def parse_preferences_fallback(
    query: str,
    known_communities: list[str] | tuple[str, ...] | None = None,
    known_property_types: list[str] | tuple[str, ...] | None = None,
) -> ValidationResult:
    """Parse property constraints deterministically without calling an LLM."""
    text = query.strip()
    lowered = text.lower()

    budget_min: int | None = None
    budget_max: int | None = None
    must_have: list[str] = []
    nice_to_have: list[str] = []
    high_priority: list[str] = []

    # 1. Budget range or bounds
    range_match = _BUDGET_RANGE_RE.search(text) or _BUDGET_DASH_RANGE_RE.search(text)
    if range_match:
        budget_min = parse_budget_to_aed(range_match.group(1))
        budget_max = parse_budget_to_aed(range_match.group(2))
        if budget_max is not None:
            must_have.append("budget_max")
    else:
        max_match = _MAX_BUDGET_RE.search(text)
        if max_match:
            token = f"{max_match.group(1)}{max_match.group(2) or ''}"
            budget_max = parse_budget_to_aed(token)
            if budget_max is not None:
                must_have.append("budget_max")
        min_match = _MIN_BUDGET_RE.search(text)
        if min_match:
            token = f"{min_match.group(1)}{min_match.group(2) or ''}"
            budget_min = parse_budget_to_aed(token)

    # 2. Bedrooms & property type
    bedrooms: int | None = None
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

    if property_type is None:
        if re.search(r"\bvillas?\b", lowered):
            property_type = "Villa"
        elif re.search(r"\btownhouse(?:s)?\b|\btownhome(?:s)?\b", lowered):
            property_type = "Townhouse"
        elif re.search(r"\bapartments?\b|\bflats?\b|\bcondos?\b|\bpenthouse\b", lowered):
            property_type = "Apartment"

    # 3. Communities (sort aliases longest-first to avoid partial matches)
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

    # 6. Yield & lifestyle tags
    preferred_yield: float | None = None
    yield_match = _YIELD_RE.search(text)
    if yield_match:
        preferred_yield = float(yield_match.group(1))
        high_priority.append("rental_yield")
    elif any(phrase in lowered for phrase in ("good rental return", "high yield", "strong yield", "good roi")):
        high_priority.append("rental_yield")
        nice_to_have.append("strong rental returns")

    lifestyle_tags: list[str] = []
    for kw, tag in _LIFESTYLE_KEYWORDS:
        if kw in lowered and tag not in lifestyle_tags:
            lifestyle_tags.append(tag)
            if tag not in nice_to_have:
                nice_to_have.append(tag)

    # 7. Qualitative soft_preference_text (excluding explicit budget numbers)
    soft_parts: list[str] = []
    if preferred_noise_level:
        soft_parts.append(f"{preferred_noise_level.lower()} residential atmosphere")
    if lifestyle_tags:
        soft_parts.append(", ".join(lifestyle_tags))
    if max_metro_distance_m is not None:
        soft_parts.append("convenient metro connectivity")
    if communities:
        soft_parts.append(f"in {', '.join(communities)}")
    soft_preference_text = "; ".join(soft_parts) if soft_parts else text

    raw_payload = {
        "budget_min": budget_min,
        "budget_max": budget_max,
        "bedrooms": bedrooms,
        "property_type": property_type,
        "communities": communities,
        "max_metro_distance_m": max_metro_distance_m,
        "preferred_noise_level": preferred_noise_level,
        "lifestyle_tags": lifestyle_tags,
        "preferred_yield": preferred_yield,
        "must_have": must_have,
        "nice_to_have": nice_to_have,
        "high_priority": high_priority,
        "soft_preference_text": soft_preference_text,
        "residual_intent": None,
    }

    return validate_and_normalize_preferences(
        raw_payload,
        known_communities=known_communities,
        known_property_types=known_property_types,
    )
