"""Complete Phase 4 search pipeline integrating M2, M3, M7, M6, M12, M8, and M9."""

from __future__ import annotations

import time
import uuid

import numpy as np
from fastapi import status
from sqlalchemy.orm import Session

from app.ai.embeddings.embedding_service import EmbeddingUnavailableError
from app.ai.extraction.preference_service import (
    PreferenceExtractorProtocol,
    extract_and_validate_preferences,
)
from app.ai.ranking.explanation_service import build_ranked_result
from app.ai.ranking.hybrid_ranker import rank_property_candidates
from app.ai.ranking.personalization_service import (
    compute_user_reaction_profile,
    load_embedding_lookup,
)
from app.ai.retrieval.faiss_retriever import (
    PropertyFaissRetriever,
    resolve_property_retriever,
)
from app.core.config import Settings, get_settings
from app.core.exceptions import AppException
from app.models.search import Search
from app.models.user import User
from app.schemas.preferences import ListingPurpose
from app.schemas.ranking import HybridSearchResponse, ScoreThresholdMetadata
from app.services.filtering_service import filter_properties_with_relaxation


def execute_hybrid_search(
    query: str,
    db: Session,
    user_id: str | None = None,
    top_k: int = 10,
    min_score: float | None = None,
    enhance_explanations: bool = False,
    listing_purpose: ListingPurpose | None = None,
    settings: Settings | None = None,
    extractor: PreferenceExtractorProtocol | None = None,
    retriever: PropertyFaissRetriever | None = None,
    embedding_lookup: dict[str, np.ndarray] | None = None,
) -> HybridSearchResponse:
    """Run the full Phase 4 extraction, SQL filtering, FAISS retrieval, and hybrid ranking pipeline."""
    started = time.perf_counter()
    active_settings = settings or get_settings()

    validated_user_id: str | None = None
    if user_id is not None and user_id.strip():
        try:
            validated_user_id = str(uuid.UUID(user_id.strip()))
        except ValueError as exc:
            raise AppException(
                message="Invalid UUID format for 'user_id'.",
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                error_code="INVALID_UUID",
            ) from exc
        if db.get(User, validated_user_id) is None:
            raise AppException(
                message=f"User '{validated_user_id}' was not found.",
                status_code=status.HTTP_404_NOT_FOUND,
                error_code="USER_NOT_FOUND",
            )

    # 1-3. Extract and validate preferences (M2 + M3)
    extraction = extract_and_validate_preferences(
        query=query,
        db=db,
        settings=active_settings,
        extractor=extractor,
        listing_purpose=listing_purpose,
    )

    # 4. SQL hard filtering with transparent relaxation ladder (M7)
    sql_result = filter_properties_with_relaxation(
        db=db,
        preferences=extraction.preferences,
        min_survivors=active_settings.MIN_SQL_SURVIVORS,
        allow_relaxation=True,
    )

    resolved_purpose = extraction.preferences.listing_purpose
    survivor_map = {
        prop.id: prop
        for prop in sql_result.properties
        if prop.listing_purpose == resolved_purpose
    }
    active_retriever = resolve_property_retriever(
        active_settings=active_settings,
        explicit_retriever=retriever,
        explicit_settings=settings,
    )

    # 5. FAISS semantic retrieval across all indexed vectors, intersected with SQL survivors (M6)
    try:
        semantic_matches = active_retriever.search_and_intersect(
            preferences=extraction.preferences,
            allowed_property_ids=set(survivor_map.keys()),
            top_k=max(len(survivor_map), 1),
            db=db,
        )
        properties_with_similarity = [
            (survivor_map[match.property_id], match.similarity_score)
            for match in semantic_matches
            if match.property_id in survivor_map
        ]
    except EmbeddingUnavailableError:
        extraction.warnings.append(
            "Semantic query embeddings unavailable (HF_TOKEN missing or inference API unreachable); "
            "ranked using SQL filters and deterministic attribute scoring."
        )
        properties_with_similarity = [(prop, 0.0) for prop in survivor_map.values()]

    # 6. Personalization profile & embedding lookup if anonymous user_id supplied (M12)
    user_pref_vector: np.ndarray | None = None
    active_lookup = embedding_lookup
    if validated_user_id is not None:
        if active_lookup is None:
            active_lookup = load_embedding_lookup(db, active_settings)
        profile = compute_user_reaction_profile(
            db=db,
            user_id=validated_user_id,
            embedding_lookup=active_lookup,
            settings=active_settings,
            persist_vector=False,
        )
        user_pref_vector = profile.preference_vector

    # 7-9. Hybrid scoring, dynamic weights, threshold filtering (M8)
    ranking_output = rank_property_candidates(
        properties_with_similarity=properties_with_similarity,
        preferences=extraction.preferences,
        user_preference_vector=user_pref_vector,
        property_embedding_lookup=active_lookup,
        min_score=min_score,
        settings=active_settings,
    )

    # 10. Deterministic explainable results (M9)
    top_candidates = ranking_output.ranked[:top_k]
    ranked_results = [
        build_ranked_result(
            candidate=cand,
            preferences=extraction.preferences,
            relaxed_filters=sql_result.relaxed_filters,
        )
        for cand in top_candidates
    ]

    # Optional post-ranking RAG explanation enhancement (never changes scores or order).
    if enhance_explanations and ranked_results:
        from app.ai.rag.rag_pipeline import enhance_ranked_results_with_rag

        ranked_results = enhance_ranked_results_with_rag(
            query=query,
            ranked_results=ranked_results,
            db=db,
            settings=active_settings,
        )

    # Persist Search audit record with score lookup for optional /compare?search_id=...
    scores_by_property_id = {
        cand.property.id: cand.final_score for cand in ranking_output.ranked
    }
    search_row = Search(
        user_id=validated_user_id,
        raw_query=query,
        extracted_filters={
            "preferences": extraction.preferences.model_dump(),
            "applied_filters": sql_result.applied_filters,
            "relaxed_filters": sql_result.relaxed_filters,
            "scores_by_property_id": scores_by_property_id,
        },
        result_count=len(ranked_results),
    )
    db.add(search_row)
    db.commit()
    db.refresh(search_row)

    total_latency_ms = round((time.perf_counter() - started) * 1000.0, 2)

    return HybridSearchResponse(
        search_id=search_row.id,
        listing_purpose=resolved_purpose,
        query=query,
        preferences=extraction.preferences,
        extraction_source=extraction.extraction_source,
        applied_filters=sql_result.applied_filters,
        relaxed_filters=sql_result.relaxed_filters,
        active_weights=ranking_output.active_weights,
        threshold_metadata=ScoreThresholdMetadata(
            threshold_enabled=ranking_output.threshold_enabled,
            min_score=ranking_output.min_score,
            filtered_out_count=len(ranking_output.filtered_out_ids),
            filtered_out_ids=ranking_output.filtered_out_ids,
        ),
        results=ranked_results,
        total_results=len(ranked_results),
        latency_ms=total_latency_ms,
        warnings=extraction.warnings,
        repairs=extraction.repairs,
        token_usage=extraction.token_usage,
    )
