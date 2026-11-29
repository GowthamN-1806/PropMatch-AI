"""M12: User preference vector computation and personalized recommendations."""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import numpy as np
from fastapi import status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.embeddings.index_manager import (
    build_property_embeddings_and_index,
    check_index_status,
)
from app.core.config import Settings, get_settings
from app.core.exceptions import AppException
from app.models.feedback import Feedback
from app.models.property import Property
from app.models.user import User
from app.schemas.personalization import (
    PersonalizedItem,
    PersonalizedRecommendationsResponse,
)
from app.schemas.property import PropertyResponse


@dataclass
class UserReactionProfile:
    """Loaded user reaction sets, bookmark count, and normalized 384-dim preference vector."""

    user_id: str
    liked_ids: list[str]
    disliked_ids: list[str]
    saved_ids: list[str]
    preference_vector: np.ndarray | None


def _user_vector_cache_path(settings: Settings, user_id: str) -> Path:
    clean_id = user_id.strip()
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", clean_id):
        raise ValueError("Invalid user identifier for preference vector cache.")
    if os.environ.get("VERCEL"):
        base_dir = Path("/tmp/propmatch_user_vectors").resolve()
    else:
        base_dir = (settings.INDEX_DIR.parent / "processed" / "user_vectors").resolve()
    target = (base_dir / f"{clean_id}.json").resolve()
    if target.parent != base_dir:
        raise ValueError("Invalid user vector cache path.")
    return target


def load_embedding_lookup(
    db: Session,
    settings: Settings | None = None,
) -> dict[str, np.ndarray]:
    """Load property_id -> 384-dim normalized float32 embedding lookup from disk."""
    cfg = settings or get_settings()
    status_info = check_index_status(db, settings=cfg)
    if not status_info.is_ready:
        build_property_embeddings_and_index(db=db, force=True, settings=cfg)

    embeddings = np.load(cfg.property_embeddings_path)
    id_map_payload = json.loads(cfg.property_id_map_path.read_text(encoding="utf-8"))
    property_ids: list[str] = id_map_payload.get("property_ids", [])

    return {
        prop_id: np.asarray(embeddings[idx], dtype=np.float32)
        for idx, prop_id in enumerate(property_ids)
        if idx < len(embeddings)
    }


def compute_user_reaction_profile(
    db: Session,
    user_id: str,
    embedding_lookup: dict[str, np.ndarray] | None = None,
    settings: Settings | None = None,
    persist_vector: bool = False,
) -> UserReactionProfile:
    """Compute a user's normalized 384-dim preference vector from like/dislike reactions only.

    Save/unsave bookmark signals are intentionally excluded from the preference vector.
    """
    cfg = settings or get_settings()
    feedback_rows = list(
        db.scalars(
            select(Feedback)
            .where(Feedback.user_id == user_id)
            .order_by(Feedback.updated_at.asc())
        ).all()
    )

    liked_ids = [row.property_id for row in feedback_rows if row.feedback_type == "like"]
    disliked_ids = [
        row.property_id for row in feedback_rows if row.feedback_type == "dislike"
    ]
    saved_ids = [row.property_id for row in feedback_rows if row.feedback_type == "save"]

    if not liked_ids and not disliked_ids:
        if persist_vector:
            cache_path = _user_vector_cache_path(cfg, user_id)
            if cache_path.exists():
                cache_path.unlink()
        return UserReactionProfile(
            user_id=user_id,
            liked_ids=liked_ids,
            disliked_ids=disliked_ids,
            saved_ids=saved_ids,
            preference_vector=None,
        )

    lookup = embedding_lookup if embedding_lookup is not None else load_embedding_lookup(db, cfg)
    acc = np.zeros(cfg.EMBEDDING_DIMENSION, dtype=np.float32)
    contributing = 0

    for prop_id in liked_ids:
        vec = lookup.get(prop_id)
        if vec is not None:
            acc += vec
            contributing += 1

    for prop_id in disliked_ids:
        vec = lookup.get(prop_id)
        if vec is not None:
            acc -= vec
            contributing += 1

    norm = float(np.linalg.norm(acc))
    if contributing == 0 or norm <= 1e-8:
        pref_vector = None
    else:
        pref_vector = (acc / norm).astype(np.float32)

    if persist_vector:
        cache_path = _user_vector_cache_path(cfg, user_id)
        if pref_vector is None:
            if cache_path.exists():
                cache_path.unlink()
        else:
            cache_path.parent.mkdir(parents=True, exist_ok=True)
            cache_path.write_text(
                json.dumps(
                    {
                        "user_id": user_id,
                        "liked_ids": liked_ids,
                        "disliked_ids": disliked_ids,
                        "dimension": cfg.EMBEDDING_DIMENSION,
                        "vector": [round(float(x), 8) for x in pref_vector.tolist()],
                    }
                )
                + "\n",
                encoding="utf-8",
            )

    return UserReactionProfile(
        user_id=user_id,
        liked_ids=liked_ids,
        disliked_ids=disliked_ids,
        saved_ids=saved_ids,
        preference_vector=pref_vector,
    )


def score_personalization_similarity(
    user_vector: np.ndarray,
    property_vector: np.ndarray,
) -> float:
    """Map dot product similarity [-1, 1] of normalized vectors into [0, 1]."""
    raw_dot = float(np.dot(user_vector, property_vector))
    return max(0.0, min(1.0, (raw_dot + 1.0) / 2.0))


def get_personalized_recommendations(
    db: Session,
    user_id: str,
    top_k: int = 10,
    listing_purpose: Literal["buy", "rent"] | None = None,
    settings: Settings | None = None,
    embedding_lookup: dict[str, np.ndarray] | None = None,
) -> PersonalizedRecommendationsResponse:
    """Return top-N personalized or cold-start property recommendations for an anonymous user."""
    user = db.get(User, user_id)
    if user is None:
        raise AppException(
            message=f"Anonymous user '{user_id}' was not found.",
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="USER_NOT_FOUND",
        )

    target_purpose: Literal["buy", "rent"] = listing_purpose if listing_purpose in ("buy", "rent") else "buy"
    cfg = settings or get_settings()
    lookup = embedding_lookup if embedding_lookup is not None else load_embedding_lookup(db, cfg)
    profile = compute_user_reaction_profile(
        db=db,
        user_id=user_id,
        embedding_lookup=lookup,
        settings=cfg,
        persist_vector=False,
    )

    disliked_set = set(profile.disliked_ids)
    all_properties = list(
        db.scalars(
            select(Property)
            .where(Property.listing_purpose == target_purpose)
            .order_by(Property.id.asc())
        ).all()
    )
    eligible = [prop for prop in all_properties if prop.id not in disliked_set]

    if profile.preference_vector is None:
        if target_purpose == "rent":
            eligible.sort(
                key=lambda p: (
                    p.metro_distance_m if p.metro_distance_m is not None else 99999,
                    p.monthly_rent if p.monthly_rent is not None else (p.annual_rent or 9999999),
                    p.id,
                )
            )
            selected = eligible[:top_k]
            recommendations = []
            for prop in selected:
                metro_m = prop.metro_distance_m if prop.metro_distance_m is not None else 1500
                score = round(max(0.35, min(1.0, 1.0 - (metro_m / 3000.0))), 4)
                recommendations.append(
                    PersonalizedItem(
                        property=PropertyResponse.model_validate(prop),
                        personalization_score=score,
                        match_percentage=round(score * 100.0, 1),
                        explanation=(
                            f"Cold-start rental highlight in {prop.community} "
                            f"({metro_m}m to metro)."
                        ),
                    )
                )
        else:
            # Cold-start fallback: deterministic ordering by rental_yield desc, price_aed asc.
            eligible.sort(key=lambda p: (-(p.rental_yield or 0.0), p.price_aed or 0, p.id))
            selected = eligible[:top_k]
            max_yield = max(((p.rental_yield or 0.0) for p in eligible), default=8.0) or 8.0
            recommendations = [
                PersonalizedItem(
                    property=PropertyResponse.model_validate(prop),
                    personalization_score=round(
                        max(0.0, min(1.0, (prop.rental_yield or 0.0) / max_yield)), 4
                    ),
                    match_percentage=round(
                        max(0.0, min(100.0, ((prop.rental_yield or 0.0) / max_yield) * 100.0)), 1
                    ),
                    explanation=(
                        f"Cold-start highlight in {prop.community} offering a "
                        f"{(prop.rental_yield or 0.0):.2f}% estimated gross rental yield."
                    ),
                )
                for prop in selected
            ]
        return PersonalizedRecommendationsResponse(
            user_id=user_id,
            is_cold_start=True,
            liked_count=len(profile.liked_ids),
            disliked_count=len(profile.disliked_ids),
            saved_count=len(profile.saved_ids),
            excluded_disliked_ids=profile.disliked_ids,
            recommendations=recommendations,
            total_recommendations=len(recommendations),
        )

    liked_properties = (
        list(db.scalars(select(Property).where(Property.id.in_(profile.liked_ids))).all())
        if profile.liked_ids
        else []
    )
    liked_communities = list(dict.fromkeys(p.community for p in liked_properties))
    liked_types = list(dict.fromkeys(p.property_type for p in liked_properties))

    scored_items: list[tuple[float, Property]] = []
    for prop in eligible:
        prop_vec = lookup.get(prop.id)
        if prop_vec is None:
            continue
        sim_score = score_personalization_similarity(profile.preference_vector, prop_vec)
        scored_items.append((sim_score, prop))

    scored_items.sort(key=lambda pair: (-pair[0], pair[1].id))
    top_items = scored_items[:top_k]

    if liked_communities:
        community_hint = ", ".join(liked_communities[:2])
        type_hint = f" ({', '.join(liked_types[:2])})" if liked_types else ""
        reason_template = (
            f"Because you liked properties{type_hint} with similar lifestyle features in {community_hint}."
        )
    else:
        reason_template = (
            "Ranked away from properties with characteristics you disliked."
        )

    recommendations = [
        PersonalizedItem(
            property=PropertyResponse.model_validate(prop),
            personalization_score=round(score, 4),
            match_percentage=round(score * 100.0, 1),
            explanation=reason_template,
        )
        for score, prop in top_items
    ]

    return PersonalizedRecommendationsResponse(
        user_id=user_id,
        is_cold_start=False,
        liked_count=len(profile.liked_ids),
        disliked_count=len(profile.disliked_ids),
        saved_count=len(profile.saved_ids),
        excluded_disliked_ids=profile.disliked_ids,
        recommendations=recommendations,
        total_recommendations=len(recommendations),
    )
