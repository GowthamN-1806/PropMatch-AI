"""Hybrid ranking, explainable scoring, and personalization modules (M8, M9, M12)."""

from app.ai.ranking.explanation_service import (
    build_deterministic_explanations,
    build_ranked_result,
)
from app.ai.ranking.hybrid_ranker import (
    HybridRankingOutput,
    RankedCandidateInternal,
    compute_budget_score,
    compute_dynamic_weights,
    compute_lifestyle_score,
    compute_metro_score,
    compute_semantic_score,
    compute_yield_score,
    rank_property_candidates,
)
from app.ai.ranking.personalization_service import (
    UserReactionProfile,
    compute_user_reaction_profile,
    get_personalized_recommendations,
    load_embedding_lookup,
    score_personalization_similarity,
)

__all__ = [
    "HybridRankingOutput",
    "RankedCandidateInternal",
    "UserReactionProfile",
    "build_deterministic_explanations",
    "build_ranked_result",
    "compute_budget_score",
    "compute_dynamic_weights",
    "compute_lifestyle_score",
    "compute_metro_score",
    "compute_semantic_score",
    "compute_user_reaction_profile",
    "compute_yield_score",
    "get_personalized_recommendations",
    "load_embedding_lookup",
    "rank_property_candidates",
    "score_personalization_similarity",
]
