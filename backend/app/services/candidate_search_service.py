"""Candidate retrieval pipeline combining M2/M3 extraction, M7 SQL filtering, and M6 FAISS."""

from __future__ import annotations

import time

from sqlalchemy.orm import Session

from app.ai.extraction.preference_service import (
    PreferenceExtractorProtocol,
    extract_and_validate_preferences,
)
from app.ai.retrieval.faiss_retriever import (
    PropertyFaissRetriever,
    resolve_property_retriever,
)
from app.core.config import Settings, get_settings
from app.schemas.preferences import ListingPurpose
from app.schemas.property import PropertyResponse
from app.schemas.retrieval import CandidateSearchResponse, PropertyCandidate
from app.services.filtering_service import filter_properties_with_relaxation


def search_property_candidates(
    query: str,
    db: Session,
    top_k: int = 20,
    listing_purpose: ListingPurpose | None = None,
    settings: Settings | None = None,
    extractor: PreferenceExtractorProtocol | None = None,
    retriever: PropertyFaissRetriever | None = None,
) -> CandidateSearchResponse:
    """Execute Phases M2 -> M3 -> M7 -> M6 candidate retrieval without hybrid ranking."""
    started = time.perf_counter()
    active_settings = settings or get_settings()

    extraction = extract_and_validate_preferences(
        query=query,
        db=db,
        settings=active_settings,
        extractor=extractor,
        listing_purpose=listing_purpose,
    )

    sql_result = filter_properties_with_relaxation(
        db=db,
        preferences=extraction.preferences,
        min_survivors=active_settings.MIN_SQL_SURVIVORS,
        allow_relaxation=True,
    )

    active_retriever = resolve_property_retriever(
        active_settings=active_settings,
        explicit_retriever=retriever,
        explicit_settings=settings,
    )
    resolved_purpose = extraction.preferences.listing_purpose
    survivor_map = {
        prop.id: prop
        for prop in sql_result.properties
        if prop.listing_purpose == resolved_purpose
    }

    semantic_matches = active_retriever.search_and_intersect(
        preferences=extraction.preferences,
        allowed_property_ids=set(survivor_map.keys()),
        top_k=top_k,
        db=db,
    )

    candidates = [
        PropertyCandidate(
            property=PropertyResponse.model_validate(survivor_map[match.property_id]),
            semantic_similarity=match.similarity_score,
        )
        for match in semantic_matches
        if match.property_id in survivor_map
    ]

    total_latency_ms = round((time.perf_counter() - started) * 1000.0, 2)
    return CandidateSearchResponse(
        listing_purpose=resolved_purpose,
        query=query,
        preferences=extraction.preferences,
        candidates=candidates,
        total_candidates=len(candidates),
        applied_filters=sql_result.applied_filters,
        relaxed_filters=sql_result.relaxed_filters,
        extraction_source=extraction.extraction_source,
        warnings=extraction.warnings,
        repairs=extraction.repairs,
        latency_ms=total_latency_ms,
        token_usage=extraction.token_usage,
    )
