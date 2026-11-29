"""M5: Semantic document builder for property embeddings.

Constructs qualitative property text strictly excluding numerical price,
bedroom count, square footage, and rental yield attributes.
"""

from __future__ import annotations

import re

from app.models.property import Property

_NOISE_DESCRIPTIONS: dict[str, str] = {
    "Quiet": "Quiet, peaceful, and calm residential atmosphere away from heavy traffic.",
    "Moderate": "Moderate, balanced urban atmosphere with convenient neighborhood energy.",
    "Lively": "Lively, vibrant, and bustling city atmosphere near active dining and retail strips.",
}

_INVESTMENT_DESCRIPTIONS: dict[str, str] = {
    "High Yield": "Strong rental demand profile suited to yield-focused property investors.",
    "Balanced Growth": "Balanced lifestyle appeal paired with steady long-term tenant demand.",
    "Luxury Lifestyle": "Prime luxury residential positioning focused on prestige and lifestyle quality.",
    "Capital Appreciation": "Long-term capital appreciation positioning in an evolving residential district.",
}

_NUMERIC_ATTRIBUTE_RE = re.compile(
    r"\b\d[\d,\.]*\s*(?:-|to)?\s*(?:sq\s*ft|sqft|aed|dhs?|%|percent|bed(?:room)?s?|bhk|br|bathrooms?|m|km)\b",
    re.IGNORECASE,
)


def _qualitative_metro_phrase(metro_distance_m: int) -> str:
    if metro_distance_m <= 1000:
        return "Easy walking distance to Dubai Metro transit."
    if metro_distance_m <= 2500:
        return "Accessible metro connectivity via a short commute."
    return "Quiet suburban setting connected primarily via major road networks."


def _family_characteristic_phrase(prop: Property) -> str:
    facilities_lower = " ".join(prop.nearby_facilities).lower()
    has_family_amenities = any(
        token in facilities_lower
        for token in ("school", "park", "nursery", "playground", "splash", "trail", "beach")
    )
    if prop.property_type in ("Villa", "Townhouse") or (
        has_family_amenities and prop.noise_level in ("Quiet", "Moderate")
    ):
        return "Family-friendly environment with nearby schools, parks, and community recreation."
    return "Well-suited for urban professionals, couples, or lifestyle-driven tenants."


def _sanitize_lifestyle_text(text: str) -> str:
    """Remove any numerical price, size, bedroom, distance, or yield fragments."""
    cleaned = _NUMERIC_ATTRIBUTE_RE.sub("", text)
    cleaned = re.sub(r"\ba\s+in\s+", "in ", cleaned)
    cleaned = re.sub(r"\s{2,}", " ", cleaned)
    return cleaned.strip(" ,.")


def build_property_semantic_document(prop: Property) -> str:
    """Build a purely qualitative semantic text representation for a Property."""
    sub_location = prop.location.split(",")[0].strip() if prop.location else prop.community
    noise_sentence = _NOISE_DESCRIPTIONS.get(
        prop.noise_level,
        f"{prop.noise_level} ambient neighborhood environment.",
    )
    if prop.listing_purpose == "rent":
        furnishing = (prop.furnishing_status or "unfurnished").replace("_", " ")
        lease_type = (prop.lease_duration_type or "long_term").replace("_", " ")
        positioning_sentence = (
            f"Offered as a {furnishing} {lease_type} residential rental residence."
        )
    elif prop.investment_category:
        positioning_sentence = _INVESTMENT_DESCRIPTIONS.get(
            prop.investment_category,
            f"Positioned as a {prop.investment_category.lower()} residential asset.",
        )
    else:
        positioning_sentence = ""
    metro_sentence = _qualitative_metro_phrase(prop.metro_distance_m)
    family_sentence = _family_characteristic_phrase(prop)
    facilities_text = ", ".join(prop.nearby_facilities) if prop.nearby_facilities else "community amenities"
    qualitative_prose = _sanitize_lifestyle_text(prop.lifestyle_description)

    sections = [
        f"{prop.property_type} residence in {sub_location}, {prop.community}, Dubai.",
        noise_sentence,
        metro_sentence,
        f"Nearby facilities and amenities: {facilities_text}.",
        family_sentence,
        positioning_sentence,
        qualitative_prose,
    ]
    return " ".join(part for part in sections if part).strip()
