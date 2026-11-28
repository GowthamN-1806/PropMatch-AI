"""M3: Structured preference validation, normalization, and safe repair service."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from pydantic import ValidationError

from app.schemas.preferences import ExtractedPreferences

DEFAULT_CANONICAL_COMMUNITIES: tuple[str, ...] = (
    "Arabian Ranches",
    "Business Bay",
    "Downtown Dubai",
    "Dubai Creek Harbour",
    "Dubai Hills Estate",
    "Dubai Islands",
    "Dubai Marina",
    "Jumeirah Lake Towers (JLT)",
    "Jumeirah Village Circle (JVC)",
    "Palm Jumeirah",
)

COMMUNITY_ALIASES: dict[str, str] = {
    "jvc": "Jumeirah Village Circle (JVC)",
    "jumeirah village circle": "Jumeirah Village Circle (JVC)",
    "jumeirah village circle (jvc)": "Jumeirah Village Circle (JVC)",
    "marina": "Dubai Marina",
    "dubai marina": "Dubai Marina",
    "downtown": "Downtown Dubai",
    "downtown dubai": "Downtown Dubai",
    "business bay": "Business Bay",
    "dubai hills": "Dubai Hills Estate",
    "dubai hills estate": "Dubai Hills Estate",
    "creek harbour": "Dubai Creek Harbour",
    "dubai creek": "Dubai Creek Harbour",
    "dubai creek harbour": "Dubai Creek Harbour",
    "jlt": "Jumeirah Lake Towers (JLT)",
    "jumeirah lake towers": "Jumeirah Lake Towers (JLT)",
    "jumeirah lake towers (jlt)": "Jumeirah Lake Towers (JLT)",
    "palm": "Palm Jumeirah",
    "the palm": "Palm Jumeirah",
    "palm jumeirah": "Palm Jumeirah",
    "arabian ranches": "Arabian Ranches",
    "ranches": "Arabian Ranches",
    "dubai islands": "Dubai Islands",
    "islands": "Dubai Islands",
}

CANONICAL_PROPERTY_TYPES: tuple[str, ...] = (
    "Studio",
    "Apartment",
    "Townhouse",
    "Villa",
)

PROPERTY_TYPE_ALIASES: dict[str, str] = {
    "studio": "Studio",
    "studios": "Studio",
    "studio apartment": "Studio",
    "apartment": "Apartment",
    "apartments": "Apartment",
    "apt": "Apartment",
    "flat": "Apartment",
    "flats": "Apartment",
    "condo": "Apartment",
    "condominium": "Apartment",
    "penthouse": "Apartment",
    "duplex": "Apartment",
    "townhouse": "Townhouse",
    "townhouses": "Townhouse",
    "townhome": "Townhouse",
    "villa": "Villa",
    "villas": "Villa",
    "house": "Villa",
}

NOISE_LEVEL_ALIASES: dict[str, str] = {
    "quiet": "Quiet",
    "peaceful": "Quiet",
    "calm": "Quiet",
    "tranquil": "Quiet",
    "serene": "Quiet",
    "low": "Quiet",
    "not busy": "Quiet",
    "not too busy": "Quiet",
    "not noisy": "Quiet",
    "moderate": "Moderate",
    "balanced": "Moderate",
    "medium": "Moderate",
    "lively": "Lively",
    "vibrant": "Lively",
    "busy": "Lively",
    "bustling": "Lively",
    "high": "Lively",
}

_BUDGET_TOKEN_RE = re.compile(
    r"^\s*(?:aed\s*)?(\d+(?:[.,]\d+)?|\d{1,3}(?:,\d{3})+)\s*(million|mn|m|thousand|k)?\s*(?:aed|dhs?)?\s*$",
    re.IGNORECASE,
)
_BHK_RE = re.compile(r"(\d+)\s*(?:bhk|br|bed(?:room)?s?)", re.IGNORECASE)


@dataclass
class ValidationResult:
    """Result of validating and normalizing raw preference extraction output."""

    preferences: ExtractedPreferences
    warnings: list[str] = field(default_factory=list)
    repairs: list[str] = field(default_factory=list)
    is_structurally_valid: bool = True


def parse_budget_to_aed(raw_value: Any) -> int | None:
    """Convert numeric or formatted budget strings (e.g. '1.5M', '1500K') to integer AED."""
    if raw_value is None or isinstance(raw_value, bool):
        return None
    if isinstance(raw_value, (int, float)):
        return int(round(raw_value))
    if isinstance(raw_value, str):
        cleaned = raw_value.strip()
        if not cleaned:
            return None
        match = _BUDGET_TOKEN_RE.match(cleaned)
        if not match:
            return None
        num_str = match.group(1).replace(",", "")
        multiplier_token = (match.group(2) or "").lower()
        try:
            base_num = float(num_str)
        except ValueError:
            return None
        if multiplier_token in ("m", "mn", "million"):
            return int(round(base_num * 1_000_000))
        if multiplier_token in ("k", "thousand"):
            return int(round(base_num * 1_000))
        return int(round(base_num))
    return None


def normalize_bedrooms(raw_value: Any) -> int | None:
    """Convert numeric, BHK, or studio representations to an integer bedroom count."""
    if raw_value is None or isinstance(raw_value, bool):
        return None
    if isinstance(raw_value, int):
        return raw_value
    if isinstance(raw_value, float):
        return int(raw_value)
    if isinstance(raw_value, str):
        cleaned = raw_value.strip().lower()
        if not cleaned:
            return None
        if "studio" in cleaned:
            return 0
        bhk_match = _BHK_RE.search(cleaned)
        if bhk_match:
            return int(bhk_match.group(1))
        if cleaned.lstrip("-").isdigit():
            return int(cleaned)
    return None


def _dedupe_preserve_order(items: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        stripped = item.strip()
        if not stripped:
            continue
        key = stripped.lower()
        if key not in seen:
            seen.add(key)
            result.append(stripped)
    return result


def _append_soft_term(existing: str | None, addition: str) -> str:
    addition_clean = addition.strip()
    if not addition_clean:
        return existing or ""
    if not existing or not existing.strip():
        return addition_clean
    if addition_clean.lower() in existing.lower():
        return existing
    return f"{existing.rstrip('. ')}; {addition_clean}"


def validate_and_normalize_preferences(
    raw_data: dict[str, Any] | ExtractedPreferences,
    known_communities: list[str] | tuple[str, ...] | None = None,
    known_property_types: list[str] | tuple[str, ...] | None = None,
) -> ValidationResult:
    """Validate raw structured preferences via Pydantic and normalize against DB domains."""
    warnings: list[str] = []
    repairs: list[str] = []

    if isinstance(raw_data, ExtractedPreferences):
        data = raw_data.model_dump()
    elif isinstance(raw_data, dict):
        data = dict(raw_data)
    else:
        return ValidationResult(
            preferences=ExtractedPreferences(),
            warnings=["Structured output was not a JSON object."],
            is_structurally_valid=False,
        )

    valid_communities_list = list(known_communities or DEFAULT_CANONICAL_COMMUNITIES)
    valid_communities_lookup = {c.lower(): c for c in valid_communities_list}
    valid_types_list = list(known_property_types or CANONICAL_PROPERTY_TYPES)
    valid_types_lookup = {t.lower(): t for t in valid_types_list}

    # 1. Budget normalization and contradiction repair
    raw_bmin = data.get("budget_min")
    raw_bmax = data.get("budget_max")
    bmin = parse_budget_to_aed(raw_bmin)
    bmax = parse_budget_to_aed(raw_bmax)

    if raw_bmin is not None and bmin is None:
        warnings.append(f"Could not parse budget_min '{raw_bmin}'; reset to null.")
    if raw_bmax is not None and bmax is None:
        warnings.append(f"Could not parse budget_max '{raw_bmax}'; reset to null.")

    if bmin is not None and bmin <= 0:
        warnings.append(f"Invalid non-positive budget_min ({bmin}); reset to null.")
        bmin = None
    if bmax is not None and bmax <= 0:
        warnings.append(f"Invalid non-positive budget_max ({bmax}); reset to null.")
        bmax = None

    if bmin is not None and bmax is not None and bmin > bmax:
        warnings.append(
            f"Contradictory budget range detected (budget_min={bmin} > budget_max={bmax})."
        )
        repairs.append(f"Swapped contradictory budget_min ({bmin}) and budget_max ({bmax}).")
        bmin, bmax = bmax, bmin

    data["budget_min"] = bmin
    data["budget_max"] = bmax

    # 2. Bedroom normalization & bounds check
    raw_bedrooms = data.get("bedrooms")
    bedrooms = normalize_bedrooms(raw_bedrooms)
    if raw_bedrooms is not None and bedrooms is None:
        warnings.append(f"Unrecognized bedrooms value '{raw_bedrooms}'; reset to null.")
    elif bedrooms is not None and (bedrooms < 0 or bedrooms > 10):
        warnings.append(
            f"Out-of-range bedrooms value ({bedrooms}); expected 0..10, reset to null."
        )
        bedrooms = None
    data["bedrooms"] = bedrooms

    # 3. Property type normalization against database values
    soft_text: str | None = data.get("soft_preference_text")
    residual_intent: str | None = data.get("residual_intent")
    raw_type = data.get("property_type")
    normalized_type: str | None = None
    if isinstance(raw_type, str) and raw_type.strip():
        type_key = raw_type.strip().lower()
        mapped_type = PROPERTY_TYPE_ALIASES.get(type_key, raw_type.strip())
        canonical_type = valid_types_lookup.get(mapped_type.lower())
        if canonical_type is not None:
            normalized_type = canonical_type
            if canonical_type.lower() != type_key:
                repairs.append(
                    f"Normalized property_type '{raw_type}' -> '{canonical_type}'."
                )
        else:
            warnings.append(
                f"Unknown property_type '{raw_type}' not in database; moved to soft preference context."
            )
            soft_text = _append_soft_term(soft_text, raw_type.strip())
            residual_intent = _append_soft_term(residual_intent, raw_type.strip())
    elif raw_type is not None and not isinstance(raw_type, str):
        warnings.append(f"Invalid property_type '{raw_type}'; reset to null.")
    data["property_type"] = normalized_type

    # Align Studio <-> bedrooms=0 consistency
    if normalized_type == "Studio" and bedrooms is None:
        data["bedrooms"] = 0
        repairs.append("Inferred bedrooms=0 for property_type='Studio'.")
    elif bedrooms == 0 and normalized_type is None:
        data["property_type"] = valid_types_lookup.get("studio", "Studio")
        repairs.append("Inferred property_type='Studio' for bedrooms=0.")

    # 4. Community alias normalization and validation against DB values
    raw_communities = data.get("communities") or []
    if isinstance(raw_communities, str):
        raw_communities = [raw_communities]
    normalized_communities: list[str] = []
    if isinstance(raw_communities, list):
        for entry in raw_communities:
            if not isinstance(entry, str) or not entry.strip():
                continue
            token = entry.strip()
            alias_target = COMMUNITY_ALIASES.get(token.lower(), token)
            canonical_comm = valid_communities_lookup.get(alias_target.lower())
            if canonical_comm is not None:
                if canonical_comm not in normalized_communities:
                    normalized_communities.append(canonical_comm)
                if canonical_comm.lower() != token.lower():
                    repairs.append(
                        f"Normalized community alias '{token}' -> '{canonical_comm}'."
                    )
            else:
                warnings.append(
                    f"Unknown community '{token}' not in database; kept as soft semantic term."
                )
                soft_text = _append_soft_term(soft_text, f"near {token}")
                residual_intent = _append_soft_term(residual_intent, token)
    data["communities"] = normalized_communities

    # 5. Metro distance validation
    raw_metro = data.get("max_metro_distance_m")
    if raw_metro is not None:
        try:
            metro_m = int(round(float(raw_metro)))
            if metro_m <= 0:
                warnings.append(
                    f"Invalid non-positive max_metro_distance_m ({metro_m}); reset to null."
                )
                metro_m = None
        except (TypeError, ValueError):
            warnings.append(
                f"Invalid max_metro_distance_m '{raw_metro}'; reset to null."
            )
            metro_m = None
        data["max_metro_distance_m"] = metro_m

    # 6. Noise level normalization
    raw_noise = data.get("preferred_noise_level")
    if isinstance(raw_noise, str) and raw_noise.strip():
        noise_key = raw_noise.strip().lower()
        mapped_noise = NOISE_LEVEL_ALIASES.get(noise_key)
        if mapped_noise is not None:
            data["preferred_noise_level"] = mapped_noise
            if mapped_noise.lower() != noise_key:
                repairs.append(
                    f"Normalized preferred_noise_level '{raw_noise}' -> '{mapped_noise}'."
                )
        else:
            warnings.append(
                f"Unrecognized preferred_noise_level '{raw_noise}'; kept in soft preference text."
            )
            soft_text = _append_soft_term(soft_text, raw_noise.strip())
            data["preferred_noise_level"] = None
    else:
        data["preferred_noise_level"] = None

    # 7. Rental yield validation
    raw_yield = data.get("preferred_yield")
    if raw_yield is not None:
        try:
            yield_val = round(float(raw_yield), 2)
            if yield_val <= 0 or yield_val > 25:
                warnings.append(
                    f"Out-of-range preferred_yield ({yield_val}); reset to null."
                )
                yield_val = None
        except (TypeError, ValueError):
            warnings.append(f"Invalid preferred_yield '{raw_yield}'; reset to null.")
            yield_val = None
        data["preferred_yield"] = yield_val

    # 8. List fields cleanup
    for list_field in ("lifestyle_tags", "must_have", "nice_to_have", "high_priority"):
        raw_list = data.get(list_field)
        if isinstance(raw_list, list):
            data[list_field] = _dedupe_preserve_order(
                [str(item) for item in raw_list if item is not None]
            )
        elif isinstance(raw_list, str) and raw_list.strip():
            data[list_field] = [raw_list.strip()]
        else:
            data[list_field] = []

    data["soft_preference_text"] = soft_text.strip() if isinstance(soft_text, str) and soft_text.strip() else None
    data["residual_intent"] = residual_intent.strip() if isinstance(residual_intent, str) and residual_intent.strip() else None

    try:
        validated = ExtractedPreferences.model_validate(data)
    except ValidationError as exc:
        return ValidationResult(
            preferences=ExtractedPreferences(),
            warnings=[f"Pydantic validation failed: {exc}"],
            repairs=repairs,
            is_structurally_valid=False,
        )

    return ValidationResult(
        preferences=validated,
        warnings=warnings,
        repairs=repairs,
        is_structurally_valid=True,
    )
