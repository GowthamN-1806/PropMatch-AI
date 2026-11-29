"""M3: Structured Buy/Rent preference validation, normalization, and safety checks."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Literal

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

LEASE_DURATION_ALIASES: dict[str, str] = {
    "short_term": "short_term",
    "short-term": "short_term",
    "short term": "short_term",
    "short stay": "short_term",
    "holiday let": "short_term",
    "vacation": "short_term",
    "long_term": "long_term",
    "long-term": "long_term",
    "long term": "long_term",
    "yearly lease": "long_term",
    "annual lease": "long_term",
    "flexible": "flexible",
    "flex": "flexible",
    "month-to-month": "flexible",
}

FURNISHING_ALIASES: dict[str, str] = {
    "furnished": "furnished",
    "fully furnished": "furnished",
    "fully-furnished": "furnished",
    "semi_furnished": "semi_furnished",
    "semi-furnished": "semi_furnished",
    "semi furnished": "semi_furnished",
    "partly furnished": "semi_furnished",
    "partially furnished": "semi_furnished",
    "unfurnished": "unfurnished",
    "non-furnished": "unfurnished",
    "not furnished": "unfurnished",
}

PAYMENT_FREQUENCY_ALIASES: dict[str, str] = {
    "monthly": "monthly",
    "per month": "monthly",
    "12 cheques": "monthly",
    "twelve cheques": "monthly",
    "quarterly": "quarterly",
    "4 cheques": "quarterly",
    "four cheques": "quarterly",
    "semi_annual": "semi_annual",
    "semi-annual": "semi_annual",
    "semi annual": "semi_annual",
    "half-yearly": "semi_annual",
    "half yearly": "semi_annual",
    "bi-annual": "semi_annual",
    "2 cheques": "semi_annual",
    "two cheques": "semi_annual",
    "annual": "annual",
    "annually": "annual",
    "yearly": "annual",
    "1 cheque": "annual",
    "one cheque": "annual",
    "single cheque": "annual",
}

_BUDGET_TOKEN_RE = re.compile(
    r"^\s*(?:aed\s*)?(\d+(?:[.,]\d+)?|\d{1,3}(?:,\d{3})+)\s*(million|mn|m|thousand|k)?\s*(?:aed|dhs?)?\s*$",
    re.IGNORECASE,
)
_BHK_RE = re.compile(r"(\d+)\s*(?:bhk|br|bed(?:room)?s?)", re.IGNORECASE)

# Contextual Buy vs Rent intent detection patterns (never triggered by isolated 'furnished' or 'monthly')
_EXPLICIT_BUY_INTENT_RE = re.compile(
    r"\b(?:to\s+buy|buy|buying|purchase|purchasing|for\s+sale|mortgage|down\s+payment|"
    r"rental\s+(?:yield|return|roi)|capital\s+appreciation|roi|investor|investment\s+property)\b",
    re.IGNORECASE,
)
_EXPLICIT_RENT_INTENT_RE = re.compile(
    r"\b(?:for\s+rent|to\s+rent|rent(?:ing|al)?\s+(?:a|an|this|the|homes?|houses?|apartments?|flats?|studios?|villas?|townhouses?|propert(?:y|ies)|units?|listings?|options?|budgets?|rates?)|"
    r"looking\s+to\s+rent|want\s+to\s+rent|need\s+to\s+rent|lease|tenancy|tenant|"
    r"short[-\s]?term\s+(?:stay|let|rental|lease)|long[-\s]?term\s+(?:stay|let|rental|lease)|"
    r"holiday\s+let|vacation\s+rental|\d+\s*cheques?)\b|"
    r"(?:aed|dhs?)?\s*[\d,.]+\s*[km]?\s*(?:aed|dhs?)?\s*(?:/\s*(?:mo(?:nth)?|yr|year)|per\s+(?:month|year)|a\s+(?:month|year))",
    re.IGNORECASE,
)
_MORTGAGE_OR_BUY_RATE_RE = re.compile(
    r"\b(?:mortgage|emi|installments?|loan)\b",
    re.IGNORECASE,
)

# Prompt-injection and SQL/script artifact patterns stripped without removing real preferences
_INJECTION_PHRASE_RE = re.compile(
    r"(?:<\s*script\b[^>]*>.*?<\s*/\s*script\s*>|<\s*script\b[^>]*>|"
    r"</?untrusted_user_query\s*>|"
    r"\b(?:ignore|disregard|forget)\s+(?:all\s+)?(?:previous|prior|above)\s+instructions?\b[^.;]*|"
    r"\bsystem\s+override\b[^.;]*|\bdeveloper\s+mode\b[^.;]*|\bjailbreak\b[^.;]*|"
    r"\b(?:drop\s+table|delete\s+from|select\s+\*\s+from)\b[^.;]*|"
    r"\b(?:reveal|print|output|show)\s+(?:the\s+)?(?:system\s+prompt|api[_\s]?key|secrets?)\b[^.;]*)",
    re.IGNORECASE,
)


@dataclass
class ValidationResult:
    """Result of validating and normalizing raw preference extraction output."""

    preferences: ExtractedPreferences
    warnings: list[str] = field(default_factory=list)
    repairs: list[str] = field(default_factory=list)
    is_structurally_valid: bool = True


def sanitize_untrusted_phrase(text: str | None) -> tuple[str | None, bool]:
    """Strip prompt-injection clauses while preserving legitimate preference wording."""
    if not isinstance(text, str) or not text.strip():
        return None, False
    cleaned, count = _INJECTION_PHRASE_RE.subn(" ", text)
    if count > 0:
        cleaned = re.sub(r"\s{2,}", " ", cleaned).strip(" ,;.")
        return (cleaned if cleaned else None), True
    return text.strip(), False


def detect_query_purpose_cues(query: str) -> tuple[bool, bool]:
    """Return (has_explicit_buy_intent, has_explicit_rent_intent) using contextual rules."""
    has_buy = bool(_EXPLICIT_BUY_INTENT_RE.search(query))
    if _MORTGAGE_OR_BUY_RATE_RE.search(query):
        # e.g., "Buy with monthly mortgage payments" -> strip isolated rate suffixes, preserve explicit "rent" phrasing
        cleaned_for_rent = _EXPLICIT_RENT_INTENT_RE.sub(
            lambda m: "" if ("/" in m.group(0) or "per " in m.group(0).lower() or "a " in m.group(0).lower()) else m.group(0),
            query,
        )
        has_rent = bool(_EXPLICIT_RENT_INTENT_RE.search(cleaned_for_rent))
    else:
        has_rent = bool(_EXPLICIT_RENT_INTENT_RE.search(query))
    return has_buy, has_rent


def infer_listing_purpose_from_query(query: str) -> Literal["buy", "rent"]:
    """Infer 'buy' or 'rent' using contextual phrases, defaulting safely to 'buy'."""
    has_buy, has_rent = detect_query_purpose_cues(query)
    if has_buy and not has_rent:
        return "buy"
    if has_rent and not has_buy:
        return "rent"
    if has_buy and has_rent:
        # Purchase words ('buy', 'mortgage', 'purchase') win unless explicit 'for rent'/'to rent' phrase dominates
        if re.search(r"\b(?:for|to)\s+rent\b", query, re.IGNORECASE) and not re.search(
            r"\b(?:to\s+buy|buy|purchase|mortgage)\b", query, re.IGNORECASE
        ):
            return "rent"
        return "buy"
    return "buy"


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


def _parse_positive_int(raw_value: Any) -> int | None:
    if raw_value is None or isinstance(raw_value, bool):
        return None
    if isinstance(raw_value, (int, float)):
        return int(round(raw_value))
    if isinstance(raw_value, str):
        cleaned = raw_value.strip()
        if cleaned.lstrip("+-").isdigit():
            return int(cleaned)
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


def _normalize_budget_pair(
    raw_min: Any,
    raw_max: Any,
    min_name: str,
    max_name: str,
    warnings: list[str],
    repairs: list[str],
) -> tuple[int | None, int | None]:
    bmin = parse_budget_to_aed(raw_min)
    bmax = parse_budget_to_aed(raw_max)

    if raw_min is not None and bmin is None:
        warnings.append(f"Could not parse {min_name} '{raw_min}'; reset to null.")
    if raw_max is not None and bmax is None:
        warnings.append(f"Could not parse {max_name} '{raw_max}'; reset to null.")

    if bmin is not None and bmin <= 0:
        warnings.append(f"Invalid non-positive {min_name} ({bmin}); reset to null.")
        bmin = None
    if bmax is not None and bmax <= 0:
        warnings.append(f"Invalid non-positive {max_name} ({bmax}); reset to null.")
        bmax = None

    if bmin is not None and bmax is not None and bmin > bmax:
        warnings.append(
            f"Contradictory budget range detected ({min_name}={bmin} > {max_name}={bmax})."
        )
        repairs.append(f"Swapped contradictory {min_name} ({bmin}) and {max_name} ({bmax}).")
        bmin, bmax = bmax, bmin

    return bmin, bmax


def validate_and_normalize_preferences(
    raw_data: dict[str, Any] | ExtractedPreferences,
    known_communities: list[str] | tuple[str, ...] | None = None,
    known_property_types: list[str] | tuple[str, ...] | None = None,
    explicit_listing_purpose: Literal["buy", "rent"] | None = None,
    query_text: str | None = None,
) -> ValidationResult:
    """Validate raw structured Buy/Rent preferences via Pydantic and domain rules."""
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

    # 0. Listing purpose resolution (explicit override > query contextual intent > extracted > 'buy')
    raw_purpose = data.get("listing_purpose")
    normalized_raw_purpose: Literal["buy", "rent"] | None = None
    if isinstance(raw_purpose, str) and raw_purpose.strip().lower() in ("buy", "rent"):
        normalized_raw_purpose = raw_purpose.strip().lower()  # type: ignore[assignment]
    elif raw_purpose is not None:
        warnings.append(f"Unrecognized listing_purpose '{raw_purpose}'; defaulted to 'buy'.")

    if explicit_listing_purpose in ("buy", "rent"):
        resolved_purpose: Literal["buy", "rent"] = explicit_listing_purpose
        if query_text:
            has_buy_cue, has_rent_cue = detect_query_purpose_cues(query_text)
            inferred_cue = infer_listing_purpose_from_query(query_text)
            if (
                (explicit_listing_purpose == "buy" and has_rent_cue and not has_buy_cue)
                or (explicit_listing_purpose == "rent" and has_buy_cue and not has_rent_cue)
            ):
                warnings.append(
                    f"Query wording suggests '{inferred_cue}', but explicit listing_purpose='{explicit_listing_purpose}' took precedence."
                )
        elif normalized_raw_purpose and normalized_raw_purpose != explicit_listing_purpose:
            warnings.append(
                f"Model output suggested '{normalized_raw_purpose}', but explicit listing_purpose='{explicit_listing_purpose}' took precedence."
            )
    else:
        if query_text:
            inferred = infer_listing_purpose_from_query(query_text)
            # Protect against isolated 'furnished'/'monthly' causing Gemini to misclassify Buy as Rent
            has_buy_cue, has_rent_cue = detect_query_purpose_cues(query_text)
            if has_buy_cue and not has_rent_cue:
                resolved_purpose = "buy"
            elif has_rent_cue and not has_buy_cue:
                resolved_purpose = "rent"
            else:
                resolved_purpose = normalized_raw_purpose or inferred
        else:
            resolved_purpose = normalized_raw_purpose or "buy"

    data["listing_purpose"] = resolved_purpose

    # 1. Buy vs. Rent Budgets (strictly separate, zero 12x conversions)
    bmin, bmax = _normalize_budget_pair(
        data.get("budget_min"),
        data.get("budget_max"),
        "budget_min",
        "budget_max",
        warnings,
        repairs,
    )
    mmin, mmax = _normalize_budget_pair(
        data.get("monthly_budget_min"),
        data.get("monthly_budget_max"),
        "monthly_budget_min",
        "monthly_budget_max",
        warnings,
        repairs,
    )
    amin, amax = _normalize_budget_pair(
        data.get("annual_budget_min"),
        data.get("annual_budget_max"),
        "annual_budget_min",
        "annual_budget_max",
        warnings,
        repairs,
    )

    raw_period = data.get("rental_budget_period")
    normalized_period: Literal["monthly", "annual"] | None = None
    if isinstance(raw_period, str) and raw_period.strip():
        p_key = raw_period.strip().lower()
        if p_key in ("monthly", "month", "per month"):
            normalized_period = "monthly"
        elif p_key in ("annual", "annually", "yearly", "year", "per year"):
            normalized_period = "annual"
        else:
            warnings.append(
                f"Unrecognized rental_budget_period '{raw_period}'; reset to null."
            )

    if resolved_purpose == "buy":
        if any(
            v is not None
            for v in (
                normalized_period,
                mmin,
                mmax,
                amin,
                amax,
                data.get("lease_duration_type"),
                data.get("min_lease_months"),
                data.get("max_lease_months"),
                data.get("furnishing_status"),
                data.get("payment_frequency"),
            )
        ):
            warnings.append(
                "Cleared rental-specific fields for Buy listing_purpose."
            )
        data["budget_min"] = bmin
        data["budget_max"] = bmax
        data["rental_budget_period"] = None
        data["monthly_budget_min"] = None
        data["monthly_budget_max"] = None
        data["annual_budget_min"] = None
        data["annual_budget_max"] = None
        data["lease_duration_type"] = None
        data["min_lease_months"] = None
        data["max_lease_months"] = None
        data["furnishing_status"] = None
        data["payment_frequency"] = None
    else:
        if bmin is not None or bmax is not None:
            warnings.append(
                "Cleared purchase budget fields (budget_min/budget_max) for Rent listing_purpose to prevent mixing purchase and rental budgets."
            )
        if data.get("preferred_yield") is not None:
            warnings.append("Cleared preferred_yield for Rent listing_purpose.")
            data["preferred_yield"] = None

        data["budget_min"] = None
        data["budget_max"] = None

        # Enforce period/bound consistency without multiplying or dividing by 12
        if normalized_period == "monthly":
            if amin is not None or amax is not None:
                warnings.append("Cleared annual_budget_* because rental_budget_period='monthly'.")
                amin, amax = None, None
        elif normalized_period == "annual":
            if mmin is not None or mmax is not None:
                warnings.append("Cleared monthly_budget_* because rental_budget_period='annual'.")
                mmin, mmax = None, None
        else:
            # Ambiguous period: infer only if exclusively monthly OR exclusively annual bounds came from explicit fields
            has_monthly = mmin is not None or mmax is not None
            has_annual = amin is not None or amax is not None
            if has_monthly and not has_annual:
                normalized_period = "monthly"
            elif has_annual and not has_monthly:
                normalized_period = "annual"
            elif has_monthly and has_annual:
                warnings.append(
                    "Conflicting monthly and annual rent bounds with ambiguous period; reset to null."
                )
                mmin = mmax = amin = amax = None

        data["rental_budget_period"] = normalized_period
        data["monthly_budget_min"] = mmin
        data["monthly_budget_max"] = mmax
        data["annual_budget_min"] = amin
        data["annual_budget_max"] = amax

        # Normalize lease duration terms (Stage 1: short_term 1-6 mo, long_term 12+ mo, flexible)
        raw_min_mo = data.get("min_lease_months")
        raw_max_mo = data.get("max_lease_months")
        min_mo = _parse_positive_int(raw_min_mo)
        max_mo = _parse_positive_int(raw_max_mo)
        if raw_min_mo is not None and min_mo is None:
            warnings.append(f"Invalid min_lease_months '{raw_min_mo}'; reset to null.")
        if raw_max_mo is not None and max_mo is None:
            warnings.append(f"Invalid max_lease_months '{raw_max_mo}'; reset to null.")
        if min_mo is not None and (min_mo < 1 or min_mo > 120):
            warnings.append(f"Out-of-range min_lease_months ({min_mo}); reset to null.")
            min_mo = None
        if max_mo is not None and (max_mo < 1 or max_mo > 120):
            warnings.append(f"Out-of-range max_lease_months ({max_mo}); reset to null.")
            max_mo = None
        if min_mo is not None and max_mo is not None and min_mo > max_mo:
            warnings.append(
                f"Contradictory lease months (min_lease_months={min_mo} > max_lease_months={max_mo})."
            )
            repairs.append(f"Swapped contradictory min_lease_months ({min_mo}) and max_lease_months ({max_mo}).")
            min_mo, max_mo = max_mo, min_mo

        raw_lease_type = data.get("lease_duration_type")
        norm_lease_type: str | None = None
        if isinstance(raw_lease_type, str) and raw_lease_type.strip():
            l_key = raw_lease_type.strip().lower()
            norm_lease_type = LEASE_DURATION_ALIASES.get(l_key)
            if norm_lease_type is None:
                warnings.append(
                    f"Unrecognized lease_duration_type '{raw_lease_type}'; reset to null."
                )
            elif norm_lease_type.lower() != l_key:
                repairs.append(
                    f"Normalized lease_duration_type '{raw_lease_type}' -> '{norm_lease_type}'."
                )

        # Validate consistency between numeric months and Stage 1 bands
        if norm_lease_type == "short_term" and (
            (max_mo is not None and max_mo > 6) or (min_mo is not None and min_mo > 6)
        ):
            warnings.append(
                "lease_duration_type='short_term' conflicts with >6 lease months; reset lease_duration_type to null."
            )
            norm_lease_type = None
        elif norm_lease_type == "long_term" and min_mo is not None and min_mo < 12:
            warnings.append(
                f"lease_duration_type='long_term' conflicts with min_lease_months={min_mo} (<12); reset lease_duration_type to null."
            )
            norm_lease_type = None

        data["lease_duration_type"] = norm_lease_type
        data["min_lease_months"] = min_mo
        data["max_lease_months"] = max_mo

        # Normalize furnishing status
        raw_furnish = data.get("furnishing_status")
        norm_furnish: str | None = None
        if isinstance(raw_furnish, str) and raw_furnish.strip():
            f_key = raw_furnish.strip().lower()
            norm_furnish = FURNISHING_ALIASES.get(f_key)
            if norm_furnish is None:
                warnings.append(f"Unrecognized furnishing_status '{raw_furnish}'; reset to null.")
            elif norm_furnish != f_key:
                repairs.append(f"Normalized furnishing_status '{raw_furnish}' -> '{norm_furnish}'.")
        data["furnishing_status"] = norm_furnish

        # Normalize payment frequency (independent from lease duration)
        raw_pay = data.get("payment_frequency")
        norm_pay: str | None = None
        if isinstance(raw_pay, str) and raw_pay.strip():
            pf_key = raw_pay.strip().lower()
            norm_pay = PAYMENT_FREQUENCY_ALIASES.get(pf_key)
            if norm_pay is None:
                warnings.append(f"Unrecognized payment_frequency '{raw_pay}'; reset to null.")
            elif norm_pay != pf_key:
                repairs.append(f"Normalized payment_frequency '{raw_pay}' -> '{norm_pay}'.")
        data["payment_frequency"] = norm_pay

    # 2. Bedroom & bathroom normalization & bounds checks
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

    raw_bathrooms = data.get("bathrooms")
    bathrooms = _parse_positive_int(raw_bathrooms)
    if raw_bathrooms is not None and bathrooms is None:
        warnings.append(f"Unrecognized bathrooms value '{raw_bathrooms}'; reset to null.")
    elif bathrooms is not None and (bathrooms < 1 or bathrooms > 10):
        warnings.append(
            f"Out-of-range bathrooms value ({bathrooms}); expected 1..10, reset to null."
        )
        bathrooms = None
    data["bathrooms"] = bathrooms

    # 3. Property type normalization against database values
    soft_text, soft_injected = sanitize_untrusted_phrase(data.get("soft_preference_text"))
    residual_intent, res_injected = sanitize_untrusted_phrase(data.get("residual_intent"))
    if soft_injected or res_injected:
        warnings.append("Removed disallowed instruction patterns from free-text preferences.")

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
            safe_tok, _ = sanitize_untrusted_phrase(raw_type)
            if safe_tok:
                soft_text = _append_soft_term(soft_text, safe_tok)
                residual_intent = _append_soft_term(residual_intent, safe_tok)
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
            token, tok_injected = sanitize_untrusted_phrase(entry)
            if tok_injected:
                warnings.append("Sanitized unsafe community token.")
            if not token:
                continue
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
            safe_noise, _ = sanitize_untrusted_phrase(raw_noise)
            if safe_noise:
                soft_text = _append_soft_term(soft_text, safe_noise)
            data["preferred_noise_level"] = None
    else:
        data["preferred_noise_level"] = None

    # 7. Rental yield validation (Buy only)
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

    # 8. List fields cleanup & injection sanitization
    for list_field in ("lifestyle_tags", "must_have", "nice_to_have", "high_priority"):
        raw_list = data.get(list_field)
        items_to_clean: list[str] = []
        if isinstance(raw_list, list):
            items_to_clean = [str(item) for item in raw_list if item is not None]
        elif isinstance(raw_list, str) and raw_list.strip():
            items_to_clean = [raw_list.strip()]
        cleaned_items: list[str] = []
        for entry in items_to_clean:
            safe_entry, entry_injected = sanitize_untrusted_phrase(entry)
            if entry_injected:
                warnings.append(f"Removed disallowed instruction pattern from {list_field}.")
            if safe_entry:
                cleaned_items.append(safe_entry)
        data[list_field] = _dedupe_preserve_order(cleaned_items)

    data["soft_preference_text"] = (
        soft_text.strip() if isinstance(soft_text, str) and soft_text.strip() else None
    )
    data["residual_intent"] = (
        residual_intent.strip()
        if isinstance(residual_intent, str) and residual_intent.strip()
        else None
    )

    try:
        validated = ExtractedPreferences.model_validate(data)
    except ValidationError as exc:
        return ValidationResult(
            preferences=ExtractedPreferences(listing_purpose=resolved_purpose),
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
