"""M10: Deterministic side-by-side property comparison service."""

from __future__ import annotations

from typing import Any

from fastapi import status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import AppException
from app.models.property import Property
from app.models.search import Search
from app.schemas.comparison import (
    ComparisonPropertyItem,
    ComparisonWinners,
    PropertyCompareResponse,
)

_NOISE_ORDER: dict[str, int] = {
    "quiet": 1,
    "moderate": 2,
    "lively": 3,
}


def _pick_min_winners(items: list[ComparisonPropertyItem], attr: str) -> list[str]:
    pairs = [(item.id, getattr(item, attr)) for item in items if getattr(item, attr) is not None]
    if not pairs:
        return []
    best_val = min(val for _, val in pairs)
    return [prop_id for prop_id, val in pairs if val == best_val]


def _pick_max_winners(items: list[ComparisonPropertyItem], attr: str) -> list[str]:
    pairs = [(item.id, getattr(item, attr)) for item in items if getattr(item, attr) is not None]
    if not pairs:
        return []
    best_val = max(val for _, val in pairs)
    return [prop_id for prop_id, val in pairs if val == best_val]


def _pick_quietest_winners(items: list[ComparisonPropertyItem]) -> list[str]:
    ranked_pairs = [
        (item.id, _NOISE_ORDER[item.noise_level.strip().lower()])
        for item in items
        if item.noise_level and item.noise_level.strip().lower() in _NOISE_ORDER
    ]
    if not ranked_pairs:
        return []
    best_rank = min(rank for _, rank in ranked_pairs)
    return [prop_id for prop_id, rank in ranked_pairs if rank == best_rank]


def _build_verdict(
    items: list[ComparisonPropertyItem],
    winners: ComparisonWinners,
) -> str:
    by_id = {item.id: item for item in items}
    parts: list[str] = []

    if winners.best_value:
        lead = by_id[winners.best_value[0]]
        if lead.price_per_sqft is not None:
            parts.append(
                f"Best value per sq ft: {lead.title} (AED {lead.price_per_sqft:,.2f}/sq ft)"
            )
    if winners.best_yield:
        lead = by_id[winners.best_yield[0]]
        if lead.rental_yield is not None:
            parts.append(
                f"Highest estimated yield: {lead.title} ({lead.rental_yield:.2f}%)"
            )
    if winners.closest_to_metro:
        lead = by_id[winners.closest_to_metro[0]]
        if lead.metro_distance_m is not None:
            parts.append(
                f"Closest to metro: {lead.title} ({lead.metro_distance_m:,}m)"
            )
    if winners.quietest:
        lead = by_id[winners.quietest[0]]
        if lead.noise_level is not None:
            parts.append(
                f"Quietest environment: {lead.title} ({lead.noise_level})"
            )

    if not parts:
        return "Comparison complete across selected properties."
    return ". ".join(parts) + "."


def compare_properties(
    db: Session,
    property_ids: list[str],
    search_id: str | None = None,
) -> PropertyCompareResponse:
    """Compare 2 to 4 unique properties side-by-side with deterministic winner flags."""
    cleaned_ids = [pid.strip() for pid in property_ids if pid and pid.strip()]

    if len(cleaned_ids) != len(set(cleaned_ids)):
        raise AppException(
            message="Duplicate property IDs are not allowed in comparison.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            error_code="DUPLICATE_PROPERTY_IDS",
        )

    if len(cleaned_ids) < 2 or len(cleaned_ids) > 4:
        raise AppException(
            message="Comparison requires between 2 and 4 unique property IDs.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            error_code="INVALID_COMPARISON_COUNT",
        )

    rows = list(db.scalars(select(Property).where(Property.id.in_(cleaned_ids))).all())
    by_id = {prop.id: prop for prop in rows}
    missing_ids = [pid for pid in cleaned_ids if pid not in by_id]
    if missing_ids:
        raise AppException(
            message=f"Property ID(s) not found: {', '.join(missing_ids)}.",
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="PROPERTY_NOT_FOUND",
        )

    score_lookup: dict[str, float] = {}
    if search_id:
        search_record = db.get(Search, search_id)
        if search_record is None:
            raise AppException(
                message=f"Search '{search_id}' was not found.",
                status_code=status.HTTP_404_NOT_FOUND,
                error_code="SEARCH_NOT_FOUND",
            )
        if isinstance(search_record.extracted_filters, dict):
            raw_scores: Any = search_record.extracted_filters.get(
                "scores_by_property_id"
            )
            if isinstance(raw_scores, dict):
                score_lookup = {
                    str(k): float(v)
                    for k, v in raw_scores.items()
                    if isinstance(v, (int, float))
                }

    items: list[ComparisonPropertyItem] = []
    for pid in cleaned_ids:
        prop = by_id[pid]
        price_per_sqft = (
            round(prop.price_aed / prop.size_sqft, 2)
            if prop.price_aed is not None and prop.size_sqft is not None and prop.size_sqft > 0
            else None
        )
        items.append(
            ComparisonPropertyItem(
                id=prop.id,
                title=prop.title,
                community=prop.community,
                property_type=prop.property_type,
                bedrooms=prop.bedrooms,
                price_aed=prop.price_aed,
                price_per_sqft=price_per_sqft,
                size_sqft=prop.size_sqft,
                metro_distance_m=prop.metro_distance_m,
                rental_yield=prop.rental_yield,
                estimated_annual_rent=prop.estimated_annual_rent,
                noise_level=prop.noise_level,
                nearby_facilities=list(prop.nearby_facilities or []),
                recommendation_score=score_lookup.get(prop.id),
            )
        )

    winners = ComparisonWinners(
        best_value=_pick_min_winners(items, "price_per_sqft"),
        best_yield=_pick_max_winners(items, "rental_yield"),
        closest_to_metro=_pick_min_winners(items, "metro_distance_m"),
        quietest=_pick_quietest_winners(items),
    )

    return PropertyCompareResponse(
        search_id=search_id,
        properties=items,
        winners=winners,
        verdict=_build_verdict(items, winners),
    )
