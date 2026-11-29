"""M7: Parameterized SQLAlchemy hard-filtering service with transparent relaxation ladder."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.property import Property
from app.schemas.preferences import ExtractedPreferences


@dataclass
class SQLFilterResult:
    """Survivors and audit metadata produced by M7 SQL hard filtering."""

    properties: list[Property]
    candidate_ids: list[str]
    applied_filters: dict[str, Any] = field(default_factory=dict)
    relaxed_filters: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class _FilterState:
    budget_min: int | None
    budget_max: int | None
    bedrooms_exact: int | None
    bedrooms_range: tuple[int, int] | None
    property_type: str | None
    communities: list[str]
    max_metro_distance_m: int | None

    def to_applied_dict(self) -> dict[str, Any]:
        applied: dict[str, Any] = {}
        if self.budget_min is not None:
            applied["budget_min"] = self.budget_min
        if self.budget_max is not None:
            applied["budget_max"] = self.budget_max
        if self.bedrooms_exact is not None:
            applied["bedrooms"] = self.bedrooms_exact
        elif self.bedrooms_range is not None:
            applied["bedrooms_range"] = {
                "min": self.bedrooms_range[0],
                "max": self.bedrooms_range[1],
            }
        if self.property_type is not None:
            applied["property_type"] = self.property_type
        if self.communities:
            applied["communities"] = list(self.communities)
        if self.max_metro_distance_m is not None:
            applied["max_metro_distance_m"] = self.max_metro_distance_m
        return applied


@dataclass
class _RentalFilterState:
    rental_budget_period: str | None
    monthly_budget_min: int | None
    monthly_budget_max: int | None
    annual_budget_min: int | None
    annual_budget_max: int | None
    bedrooms_exact: int | None
    bedrooms_range: tuple[int, int] | None
    bathrooms_min: int | None
    property_type: str | None
    communities: list[str]
    lease_duration_types: list[str] | None
    min_lease_months: int | None
    max_lease_months: int | None
    furnishing_status: str | None
    payment_frequency: str | None
    max_metro_distance_m: int | None

    def to_applied_dict(self) -> dict[str, Any]:
        applied: dict[str, Any] = {"listing_purpose": "rent"}
        if self.rental_budget_period is not None:
            applied["rental_budget_period"] = self.rental_budget_period
        if self.monthly_budget_min is not None:
            applied["monthly_budget_min"] = self.monthly_budget_min
        if self.monthly_budget_max is not None:
            applied["monthly_budget_max"] = self.monthly_budget_max
        if self.annual_budget_min is not None:
            applied["annual_budget_min"] = self.annual_budget_min
        if self.annual_budget_max is not None:
            applied["annual_budget_max"] = self.annual_budget_max
        if self.bedrooms_exact is not None:
            applied["bedrooms"] = self.bedrooms_exact
        elif self.bedrooms_range is not None:
            applied["bedrooms_range"] = {
                "min": self.bedrooms_range[0],
                "max": self.bedrooms_range[1],
            }
        if self.bathrooms_min is not None:
            applied["bathrooms_min"] = self.bathrooms_min
        if self.property_type is not None:
            applied["property_type"] = self.property_type
        if self.communities:
            applied["communities"] = list(self.communities)
        if self.lease_duration_types:
            if len(self.lease_duration_types) == 1:
                applied["lease_duration_type"] = self.lease_duration_types[0]
            else:
                applied["lease_duration_types"] = list(self.lease_duration_types)
        if self.min_lease_months is not None:
            applied["min_lease_months"] = self.min_lease_months
        if self.max_lease_months is not None:
            applied["max_lease_months"] = self.max_lease_months
        if self.furnishing_status is not None:
            applied["furnishing_status"] = self.furnishing_status
        if self.payment_frequency is not None:
            applied["payment_frequency"] = self.payment_frequency
        if self.max_metro_distance_m is not None:
            applied["max_metro_distance_m"] = self.max_metro_distance_m
        return applied


def _metro_is_must_have(preferences: ExtractedPreferences) -> bool:
    return any("metro" in item.lower() for item in preferences.must_have)


def _execute_filter_query(db: Session, state: _FilterState) -> list[Property]:
    stmt: Select[tuple[Property]] = select(Property).where(
        Property.listing_purpose == "buy"
    )

    if state.budget_min is not None:
        stmt = stmt.where(Property.price_aed >= state.budget_min)
    if state.budget_max is not None:
        stmt = stmt.where(Property.price_aed <= state.budget_max)
    if state.bedrooms_exact is not None:
        stmt = stmt.where(Property.bedrooms == state.bedrooms_exact)
    elif state.bedrooms_range is not None:
        stmt = stmt.where(
            Property.bedrooms >= state.bedrooms_range[0],
            Property.bedrooms <= state.bedrooms_range[1],
        )
    if state.property_type is not None:
        stmt = stmt.where(
            func.lower(Property.property_type) == state.property_type.lower()
        )
    if state.communities:
        lowered_communities = [c.lower() for c in state.communities]
        stmt = stmt.where(func.lower(Property.community).in_(lowered_communities))
    if state.max_metro_distance_m is not None:
        stmt = stmt.where(Property.metro_distance_m <= state.max_metro_distance_m)

    stmt = stmt.order_by(Property.id.asc())
    return list(db.scalars(stmt).all())


def _safe_ordered_bounds(
    low: int | None,
    high: int | None,
    min_allowed: int = 1,
) -> tuple[int | None, int | None]:
    clean_low = low if low is not None and low >= min_allowed else None
    clean_high = high if high is not None and high >= min_allowed else None
    if clean_low is not None and clean_high is not None and clean_low > clean_high:
        return clean_high, clean_low
    return clean_low, clean_high


def _execute_rent_filter_query(db: Session, state: _RentalFilterState) -> list[Property]:
    stmt: Select[tuple[Property]] = select(Property).where(
        Property.listing_purpose == "rent"
    )

    if state.rental_budget_period == "monthly":
        if state.monthly_budget_min is not None or state.monthly_budget_max is not None:
            stmt = stmt.where(Property.monthly_rent.is_not(None))
        if state.monthly_budget_min is not None:
            stmt = stmt.where(Property.monthly_rent >= state.monthly_budget_min)
        if state.monthly_budget_max is not None:
            stmt = stmt.where(Property.monthly_rent <= state.monthly_budget_max)
    elif state.rental_budget_period == "annual":
        if state.annual_budget_min is not None or state.annual_budget_max is not None:
            stmt = stmt.where(Property.annual_rent.is_not(None))
        if state.annual_budget_min is not None:
            stmt = stmt.where(Property.annual_rent >= state.annual_budget_min)
        if state.annual_budget_max is not None:
            stmt = stmt.where(Property.annual_rent <= state.annual_budget_max)

    if state.bedrooms_exact is not None:
        stmt = stmt.where(Property.bedrooms == state.bedrooms_exact)
    elif state.bedrooms_range is not None:
        stmt = stmt.where(
            Property.bedrooms >= state.bedrooms_range[0],
            Property.bedrooms <= state.bedrooms_range[1],
        )
    if state.bathrooms_min is not None:
        stmt = stmt.where(
            Property.bathrooms.is_not(None),
            Property.bathrooms >= state.bathrooms_min,
        )
    if state.property_type is not None:
        stmt = stmt.where(
            func.lower(Property.property_type) == state.property_type.lower()
        )
    if state.communities:
        lowered_communities = [c.lower() for c in state.communities]
        stmt = stmt.where(func.lower(Property.community).in_(lowered_communities))

    if state.lease_duration_types:
        lowered_lease_types = [lt.lower() for lt in state.lease_duration_types]
        stmt = stmt.where(
            Property.lease_duration_type.is_not(None),
            func.lower(Property.lease_duration_type).in_(lowered_lease_types),
        )
    if state.min_lease_months is not None and state.max_lease_months is not None:
        stmt = stmt.where(
            Property.minimum_lease_months.is_not(None),
            Property.maximum_lease_months.is_not(None),
            Property.minimum_lease_months <= state.max_lease_months,
            Property.maximum_lease_months >= state.min_lease_months,
        )
    elif state.min_lease_months is not None:
        stmt = stmt.where(
            Property.maximum_lease_months.is_not(None),
            Property.maximum_lease_months >= state.min_lease_months,
        )
    elif state.max_lease_months is not None:
        stmt = stmt.where(
            Property.minimum_lease_months.is_not(None),
            Property.minimum_lease_months <= state.max_lease_months,
        )

    if state.furnishing_status is not None:
        stmt = stmt.where(
            Property.furnishing_status.is_not(None),
            func.lower(Property.furnishing_status) == state.furnishing_status.lower(),
        )
    if state.payment_frequency is not None:
        stmt = stmt.where(
            Property.payment_frequency.is_not(None),
            func.lower(Property.payment_frequency) == state.payment_frequency.lower(),
        )
    if state.max_metro_distance_m is not None:
        stmt = stmt.where(Property.metro_distance_m <= state.max_metro_distance_m)

    stmt = stmt.order_by(Property.id.asc())
    return list(db.scalars(stmt).all())


def _filter_rental_properties_with_relaxation(
    db: Session,
    preferences: ExtractedPreferences,
    threshold: int,
    allow_relaxation: bool = True,
) -> SQLFilterResult:
    """Apply strict Rent SQL filters with a purpose-safe relaxation ladder."""
    metro_cutoff = (
        preferences.max_metro_distance_m
        if preferences.max_metro_distance_m is not None and _metro_is_must_have(preferences)
        else None
    )

    period = preferences.rental_budget_period
    mmin, mmax = (
        _safe_ordered_bounds(preferences.monthly_budget_min, preferences.monthly_budget_max)
        if period == "monthly"
        else (None, None)
    )
    amin, amax = (
        _safe_ordered_bounds(preferences.annual_budget_min, preferences.annual_budget_max)
        if period == "annual"
        else (None, None)
    )
    min_mo, max_mo = _safe_ordered_bounds(
        preferences.min_lease_months,
        preferences.max_lease_months,
    )
    lease_types = (
        [preferences.lease_duration_type]
        if preferences.lease_duration_type in ("short_term", "long_term", "flexible")
        else None
    )
    bathrooms_min = (
        preferences.bathrooms
        if preferences.bathrooms is not None and preferences.bathrooms >= 1
        else None
    )

    state = _RentalFilterState(
        rental_budget_period=period,
        monthly_budget_min=mmin,
        monthly_budget_max=mmax,
        annual_budget_min=amin,
        annual_budget_max=amax,
        bedrooms_exact=preferences.bedrooms,
        bedrooms_range=None,
        bathrooms_min=bathrooms_min,
        property_type=preferences.property_type,
        communities=list(preferences.communities),
        lease_duration_types=lease_types,
        min_lease_months=min_mo,
        max_lease_months=max_mo,
        furnishing_status=preferences.furnishing_status,
        payment_frequency=preferences.payment_frequency,
        max_metro_distance_m=metro_cutoff,
    )

    survivors = _execute_rent_filter_query(db, state)
    relaxed: list[dict[str, Any]] = []

    if not allow_relaxation or len(survivors) >= threshold:
        return SQLFilterResult(
            properties=survivors,
            candidate_ids=[prop.id for prop in survivors],
            applied_filters=state.to_applied_dict(),
            relaxed_filters=relaxed,
        )

    step = 0

    # 1. Relax strict metro cutoff (expand 50%, then remove if needed).
    if state.max_metro_distance_m is not None and len(survivors) < threshold:
        step += 1
        original_metro = state.max_metro_distance_m
        expanded_metro = int(round(original_metro * 1.5))
        state.max_metro_distance_m = expanded_metro
        survivors = _execute_rent_filter_query(db, state)
        if len(survivors) >= threshold:
            relaxed.append(
                {
                    "step": step,
                    "constraint": "max_metro_distance_m",
                    "original": original_metro,
                    "relaxed_to": expanded_metro,
                    "reason": f"Fewer than {threshold} rental properties matched strict metro cutoff.",
                }
            )
        else:
            state.max_metro_distance_m = None
            survivors = _execute_rent_filter_query(db, state)
            relaxed.append(
                {
                    "step": step,
                    "constraint": "max_metro_distance_m",
                    "original": original_metro,
                    "relaxed_to": None,
                    "reason": f"Fewer than {threshold} rental properties matched metro proximity constraint.",
                }
            )

    # 2. Relax payment_frequency (still scored softly in rental ranking).
    if state.payment_frequency is not None and len(survivors) < threshold:
        step += 1
        original_pay = state.payment_frequency
        state.payment_frequency = None
        survivors = _execute_rent_filter_query(db, state)
        relaxed.append(
            {
                "step": step,
                "constraint": "payment_frequency",
                "original": original_pay,
                "relaxed_to": None,
                "reason": f"Fewer than {threshold} rental properties matched '{original_pay}' payment frequency.",
            }
        )

    # 3. Relax furnishing_status (still scored softly in rental ranking).
    if state.furnishing_status is not None and len(survivors) < threshold:
        step += 1
        original_furnish = state.furnishing_status
        state.furnishing_status = None
        survivors = _execute_rent_filter_query(db, state)
        relaxed.append(
            {
                "step": step,
                "constraint": "furnishing_status",
                "original": original_furnish,
                "relaxed_to": None,
                "reason": f"Fewer than {threshold} rental properties matched '{original_furnish}' furnishing.",
            }
        )

    # 4. Expand short_term / long_term to also include flexible lease listings (never cross short <-> long).
    if (
        state.lease_duration_types is not None
        and len(state.lease_duration_types) == 1
        and state.lease_duration_types[0] in ("short_term", "long_term")
        and len(survivors) < threshold
    ):
        step += 1
        original_lt = state.lease_duration_types[0]
        expanded_lt = [original_lt, "flexible"]
        state.lease_duration_types = expanded_lt
        survivors = _execute_rent_filter_query(db, state)
        relaxed.append(
            {
                "step": step,
                "constraint": "lease_duration_type",
                "original": original_lt,
                "relaxed_to": expanded_lt,
                "reason": f"Included flexible leases compatible with '{original_lt}' stay.",
            }
        )

    # 5. Relax minimum bathroom floor.
    if state.bathrooms_min is not None and len(survivors) < threshold:
        step += 1
        original_baths = state.bathrooms_min
        state.bathrooms_min = None
        survivors = _execute_rent_filter_query(db, state)
        relaxed.append(
            {
                "step": step,
                "constraint": "bathrooms_min",
                "original": original_baths,
                "relaxed_to": None,
                "reason": f"Fewer than {threshold} rental properties matched {original_baths}+ bathrooms.",
            }
        )

    # 6. Relax exact bedrooms to +/- 1 range.
    if state.bedrooms_exact is not None and len(survivors) < threshold:
        step += 1
        original_beds = state.bedrooms_exact
        min_bed = max(0, original_beds - 1)
        max_bed = original_beds + 1
        state.bedrooms_exact = None
        state.bedrooms_range = (min_bed, max_bed)
        survivors = _execute_rent_filter_query(db, state)
        relaxed.append(
            {
                "step": step,
                "constraint": "bedrooms",
                "original": original_beds,
                "relaxed_to": {"min": min_bed, "max": max_bed},
                "reason": f"Fewer than {threshold} rental properties matched exact bedroom count.",
            }
        )

    # 7. Relax property_type.
    if state.property_type is not None and len(survivors) < threshold:
        step += 1
        original_type = state.property_type
        state.property_type = None
        survivors = _execute_rent_filter_query(db, state)
        relaxed.append(
            {
                "step": step,
                "constraint": "property_type",
                "original": original_type,
                "relaxed_to": None,
                "reason": f"Fewer than {threshold} rental properties matched property type '{original_type}'.",
            }
        )

    # 8. Relax communities while preserving rental max budget & lease bounds.
    if state.communities and len(survivors) < threshold:
        step += 1
        original_communities = list(state.communities)
        state.communities = []
        survivors = _execute_rent_filter_query(db, state)
        relaxed.append(
            {
                "step": step,
                "constraint": "communities",
                "original": original_communities,
                "relaxed_to": [],
                "reason": f"Fewer than {threshold} rental properties matched selected communities within budget.",
            }
        )

    # 9. Relax minimum rental budget floor (NEVER relax monthly_budget_max or annual_budget_max).
    if state.monthly_budget_min is not None and len(survivors) < threshold:
        step += 1
        original_mmin = state.monthly_budget_min
        state.monthly_budget_min = None
        survivors = _execute_rent_filter_query(db, state)
        relaxed.append(
            {
                "step": step,
                "constraint": "monthly_budget_min",
                "original": original_mmin,
                "relaxed_to": None,
                "reason": f"Fewer than {threshold} rental properties matched minimum monthly rent floor.",
            }
        )
    if state.annual_budget_min is not None and len(survivors) < threshold:
        step += 1
        original_amin = state.annual_budget_min
        state.annual_budget_min = None
        survivors = _execute_rent_filter_query(db, state)
        relaxed.append(
            {
                "step": step,
                "constraint": "annual_budget_min",
                "original": original_amin,
                "relaxed_to": None,
                "reason": f"Fewer than {threshold} rental properties matched minimum annual rent floor.",
            }
        )

    return SQLFilterResult(
        properties=survivors,
        candidate_ids=[prop.id for prop in survivors],
        applied_filters=state.to_applied_dict(),
        relaxed_filters=relaxed,
    )


def filter_properties_with_relaxation(
    db: Session,
    preferences: ExtractedPreferences,
    min_survivors: int | None = None,
    allow_relaxation: bool = True,
) -> SQLFilterResult:
    """Apply purpose-aware SQL hard filters and relaxation ladder if < min_survivors.

    Critical constraints—especially explicit max budgets (purchase ``budget_max`` or
    rental ``monthly_budget_max`` / ``annual_budget_max``)—are NEVER relaxed.
    """
    threshold = min_survivors if min_survivors is not None else get_settings().MIN_SQL_SURVIVORS

    if preferences.listing_purpose == "rent":
        return _filter_rental_properties_with_relaxation(
            db=db,
            preferences=preferences,
            threshold=threshold,
            allow_relaxation=allow_relaxation,
        )

    metro_cutoff = (
        preferences.max_metro_distance_m
        if preferences.max_metro_distance_m is not None and _metro_is_must_have(preferences)
        else None
    )

    state = _FilterState(
        budget_min=preferences.budget_min,
        budget_max=preferences.budget_max,
        bedrooms_exact=preferences.bedrooms,
        bedrooms_range=None,
        property_type=preferences.property_type,
        communities=list(preferences.communities),
        max_metro_distance_m=metro_cutoff,
    )

    survivors = _execute_filter_query(db, state)
    relaxed: list[dict[str, Any]] = []

    if not allow_relaxation or len(survivors) >= threshold:
        return SQLFilterResult(
            properties=survivors,
            candidate_ids=[prop.id for prop in survivors],
            applied_filters=state.to_applied_dict(),
            relaxed_filters=relaxed,
        )

    # Step 1: Relax strict metro distance constraint (expand 50%, then remove if needed).
    if state.max_metro_distance_m is not None and len(survivors) < threshold:
        original_metro = state.max_metro_distance_m
        expanded_metro = int(round(original_metro * 1.5))
        state.max_metro_distance_m = expanded_metro
        survivors = _execute_filter_query(db, state)
        if len(survivors) >= threshold:
            relaxed.append(
                {
                    "step": 1,
                    "constraint": "max_metro_distance_m",
                    "original": original_metro,
                    "relaxed_to": expanded_metro,
                    "reason": f"Fewer than {threshold} properties matched strict metro cutoff.",
                }
            )
        else:
            state.max_metro_distance_m = None
            survivors = _execute_filter_query(db, state)
            relaxed.append(
                {
                    "step": 1,
                    "constraint": "max_metro_distance_m",
                    "original": original_metro,
                    "relaxed_to": None,
                    "reason": f"Fewer than {threshold} properties matched metro proximity constraint.",
                }
            )

    # Step 2: Relax exact bedroom count to a +/- 1 bedroom range.
    if state.bedrooms_exact is not None and len(survivors) < threshold:
        original_beds = state.bedrooms_exact
        min_bed = max(0, original_beds - 1)
        max_bed = original_beds + 1
        state.bedrooms_exact = None
        state.bedrooms_range = (min_bed, max_bed)
        survivors = _execute_filter_query(db, state)
        relaxed.append(
            {
                "step": 2,
                "constraint": "bedrooms",
                "original": original_beds,
                "relaxed_to": {"min": min_bed, "max": max_bed},
                "reason": f"Fewer than {threshold} properties matched exact bedroom count.",
            }
        )

    # Step 3: Relax property_type constraint.
    if state.property_type is not None and len(survivors) < threshold:
        original_type = state.property_type
        state.property_type = None
        survivors = _execute_filter_query(db, state)
        relaxed.append(
            {
                "step": 3,
                "constraint": "property_type",
                "original": original_type,
                "relaxed_to": None,
                "reason": f"Fewer than {threshold} properties matched property type '{original_type}'.",
            }
        )

    # Step 4: Relax community filter while preserving budget_max.
    if state.communities and len(survivors) < threshold:
        original_communities = list(state.communities)
        state.communities = []
        survivors = _execute_filter_query(db, state)
        relaxed.append(
            {
                "step": 4,
                "constraint": "communities",
                "original": original_communities,
                "relaxed_to": [],
                "reason": f"Fewer than {threshold} properties matched selected communities within budget.",
            }
        )

    # Step 5: Relax budget_min floor (NEVER relax explicit budget_max).
    if state.budget_min is not None and len(survivors) < threshold:
        original_bmin = state.budget_min
        state.budget_min = None
        survivors = _execute_filter_query(db, state)
        relaxed.append(
            {
                "step": 5,
                "constraint": "budget_min",
                "original": original_bmin,
                "relaxed_to": None,
                "reason": f"Fewer than {threshold} properties matched minimum budget floor.",
            }
        )

    return SQLFilterResult(
        properties=survivors,
        candidate_ids=[prop.id for prop in survivors],
        applied_filters=state.to_applied_dict(),
        relaxed_filters=relaxed,
    )
