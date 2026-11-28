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


def _metro_is_must_have(preferences: ExtractedPreferences) -> bool:
    return any("metro" in item.lower() for item in preferences.must_have)


def _execute_filter_query(db: Session, state: _FilterState) -> list[Property]:
    stmt: Select[tuple[Property]] = select(Property)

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


def filter_properties_with_relaxation(
    db: Session,
    preferences: ExtractedPreferences,
    min_survivors: int | None = None,
    allow_relaxation: bool = True,
) -> SQLFilterResult:
    """Apply SQL hard filters and execute a documented relaxation ladder if < min_survivors.

    Critical constraints—especially an explicit ``budget_max``—are NEVER relaxed.
    """
    threshold = min_survivors if min_survivors is not None else get_settings().MIN_SQL_SURVIVORS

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
