"""Offline recommendation quality, stability, and personalization evaluation runner.

Evaluates the PropMatch AI hybrid search and personalization pipelines against
reproducible rule-defined ground-truth scenarios derived from the 150-property
synthetic catalog, writing structured results to
``data/processed/recommendation_eval_results.json``.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import shutil
import sys
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

os.environ.setdefault("GEMINI_API_KEY", "")

from app.ai.ranking.personalization_service import get_personalized_recommendations
from app.core.config import Settings, get_settings
from app.models.feedback import Feedback
from app.models.property import Property
from app.models.user import User
from app.services.feedback_service import record_feedback_signal
from app.services.hybrid_search_service import execute_hybrid_search

DEFAULT_REC_DATASET_PATH = REPO_ROOT / "data" / "knowledge" / "rec_eval_dataset.json"
DEFAULT_REC_OUTPUT_PATH = REPO_ROOT / "data" / "processed" / "recommendation_eval_results.json"


def _matches_criteria(prop: Property, criteria: dict[str, Any]) -> bool:
    """Return True if a property satisfies all non-empty objective criteria."""
    communities = criteria.get("communities")
    if communities and prop.community not in communities:
        return False
    property_types = criteria.get("property_types")
    if property_types and prop.property_type not in property_types:
        return False
    bedrooms = criteria.get("bedrooms")
    if bedrooms is not None and prop.bedrooms != bedrooms:
        return False
    budget_max = criteria.get("budget_max")
    if budget_max is not None and prop.price_aed > budget_max:
        return False
    metro_max_m = criteria.get("metro_max_m")
    if metro_max_m is not None and prop.metro_distance_m > metro_max_m:
        return False
    noise_level = criteria.get("noise_level")
    if noise_level and prop.noise_level != noise_level:
        return False
    min_yield = criteria.get("min_yield")
    if min_yield is not None and prop.rental_yield < min_yield:
        return False
    return True


def _graded_relevance(
    prop: Property,
    criteria: dict[str, Any],
    bonus_criteria: dict[str, Any],
) -> int:
    """Compute graded relevance in {0, 1, 2} for NDCG/Precision/Recall/MRR."""
    if not _matches_criteria(prop, criteria):
        return 0
    if bonus_criteria and _matches_criteria(prop, bonus_criteria):
        return 2
    return 1


def _dcg_at_k(rels: list[int], k: int) -> float:
    return sum(
        ((2**rel) - 1) / math.log2(idx + 2)
        for idx, rel in enumerate(rels[:k])
    )


def _compute_ranking_metrics(
    ranked_ids: list[str],
    rel_by_id: dict[str, int],
    k: int,
) -> dict[str, float]:
    """Compute Precision@k, Recall@k, NDCG@k, and MRR for a single query."""
    total_relevant = sum(1 for r in rel_by_id.values() if r > 0)
    top_k_ids = ranked_ids[:k]
    rels_at_k = [rel_by_id.get(pid, 0) for pid in top_k_ids]
    hits_at_k = sum(1 for r in rels_at_k if r > 0)

    precision = hits_at_k / k if k > 0 else 0.0
    recall = (
        hits_at_k / min(total_relevant, k)
        if total_relevant > 0 and k > 0
        else 0.0
    )

    ideal_rels = sorted((r for r in rel_by_id.values() if r > 0), reverse=True)
    idcg = _dcg_at_k(ideal_rels, k)
    ndcg = (_dcg_at_k(rels_at_k, k) / idcg) if idcg > 0 else 0.0

    mrr = 0.0
    for idx, pid in enumerate(ranked_ids):
        if rel_by_id.get(pid, 0) > 0:
            mrr = 1.0 / (idx + 1)
            break

    return {
        "precision": precision,
        "recall": recall,
        "ndcg": ndcg,
        "mrr": mrr,
    }


def run_recommendation_evaluation(
    db: Session,
    dataset_path: Path = DEFAULT_REC_DATASET_PATH,
    output_path: Path | None = DEFAULT_REC_OUTPUT_PATH,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """Run offline recommendation & personalization evaluation and return report."""
    cfg = settings or Settings(GEMINI_API_KEY="")
    scenarios: list[dict[str, Any]] = json.loads(dataset_path.read_text(encoding="utf-8"))
    all_properties = db.scalars(select(Property)).all()

    case_results: list[dict[str, Any]] = []
    scored_metrics_5: list[dict[str, float]] = []
    scored_metrics_10: list[dict[str, float]] = []
    stability_passes = 0
    filter_passes = 0
    empty_handling_expected = 0
    empty_handling_passes = 0

    for scenario in scenarios:
        query = str(scenario["query"])
        criteria = dict(scenario.get("criteria", {}))
        bonus_criteria = dict(scenario.get("bonus_criteria", {}))
        expect_empty = bool(scenario.get("expect_empty", False))

        rel_by_id = {
            prop.id: _graded_relevance(prop, criteria, bonus_criteria)
            for prop in all_properties
        }
        relevant_count = sum(1 for r in rel_by_id.values() if r > 0)

        run_1 = execute_hybrid_search(
            query=query,
            db=db,
            top_k=10,
            settings=cfg,
        )
        run_2 = execute_hybrid_search(
            query=query,
            db=db,
            top_k=10,
            settings=cfg,
        )

        ids_1 = [r.property.id for r in run_1.results]
        ids_2 = [r.property.id for r in run_2.results]
        scores_1 = [round(r.final_score, 6) for r in run_1.results]
        scores_2 = [round(r.final_score, 6) for r in run_2.results]
        stable = (ids_1 == ids_2) and (scores_1 == scores_2)
        if stable:
            stability_passes += 1

        # Hard constraint correctness checks:
        # A) Every applied SQL filter returned by the engine + explicit budget_max must hold 100%
        # B) Strict scenario criteria (informative; metro <= 800m is soft-ranked unless marked must_have)
        budget_max = criteria.get("budget_max")
        budget_ok = (
            all(r.property.price_aed <= budget_max for r in run_1.results)
            if budget_max is not None
            else True
        )
        applied = run_1.applied_filters
        sql_enforced_ok = budget_ok
        if applied.get("budget_min") is not None:
            sql_enforced_ok &= all(r.property.price_aed >= applied["budget_min"] for r in run_1.results)
        if applied.get("budget_max") is not None:
            sql_enforced_ok &= all(r.property.price_aed <= applied["budget_max"] for r in run_1.results)
        if applied.get("bedrooms") is not None:
            sql_enforced_ok &= all(r.property.bedrooms == applied["bedrooms"] for r in run_1.results)
        if applied.get("bedrooms_range") is not None:
            bmin = applied["bedrooms_range"]["min"]
            bmax = applied["bedrooms_range"]["max"]
            sql_enforced_ok &= all(bmin <= r.property.bedrooms <= bmax for r in run_1.results)
        if applied.get("property_type") is not None:
            sql_enforced_ok &= all(
                r.property.property_type.lower() == str(applied["property_type"]).lower()
                for r in run_1.results
            )
        if applied.get("communities"):
            comms = {c.lower() for c in applied["communities"]}
            sql_enforced_ok &= all(r.property.community.lower() in comms for r in run_1.results)
        if applied.get("max_metro_distance_m") is not None:
            sql_enforced_ok &= all(
                r.property.metro_distance_m <= applied["max_metro_distance_m"]
                for r in run_1.results
            )
        filter_ok = sql_enforced_ok
        if filter_ok:
            filter_passes += 1

        if expect_empty:
            empty_handling_expected += 1
            empty_ok = run_1.total_results == 0
            if empty_ok:
                empty_handling_passes += 1
            case_results.append(
                {
                    "id": scenario["id"],
                    "category": scenario["category"],
                    "query": query,
                    "relevant_catalog_count": relevant_count,
                    "returned_count": run_1.total_results,
                    "ranking_stable": stable,
                    "filter_correct": filter_ok,
                    "empty_handled_gracefully": empty_ok,
                    "relaxed_filters": [step.get("constraint") for step in run_1.relaxed_filters],
                }
            )
            continue

        m5 = _compute_ranking_metrics(ids_1, rel_by_id, k=5)
        m10 = _compute_ranking_metrics(ids_1, rel_by_id, k=10)
        if relevant_count > 0:
            scored_metrics_5.append(m5)
            scored_metrics_10.append(m10)

        case_results.append(
            {
                "id": scenario["id"],
                "category": scenario["category"],
                "query": query,
                "relevant_catalog_count": relevant_count,
                "returned_count": run_1.total_results,
                "top_3_ids": ids_1[:3],
                "top_1_score": round(run_1.results[0].final_score, 4) if run_1.results else None,
                "precision_at_5": round(m5["precision"], 4),
                "recall_at_5": round(m5["recall"], 4),
                "ndcg_at_5": round(m5["ndcg"], 4),
                "precision_at_10": round(m10["precision"], 4),
                "recall_at_10": round(m10["recall"], 4),
                "ndcg_at_10": round(m10["ndcg"], 4),
                "mrr": round(m10["mrr"], 4),
                "ranking_stable": stable,
                "filter_correct": filter_ok,
                "relaxed_filters": [step.get("constraint") for step in run_1.relaxed_filters],
            }
        )

    # Cold-start vs. warm personalization & disliked exclusion evaluation
    cold_user_id = str(uuid.uuid4())
    db.add(User(id=cold_user_id))
    db.commit()
    cold_res = get_personalized_recommendations(
        db=db,
        user_id=cold_user_id,
        top_k=10,
        settings=cfg,
    )

    # Build a synthetic Marina 1BR investor profile and dislike a Downtown property
    marina_1br_ids = [
        p.id
        for p in all_properties
        if p.community == "Dubai Marina" and p.bedrooms == 1
    ][:2]
    disliked_target = next(
        p.id for p in all_properties if p.community == "Palm Jumeirah"
    )
    for pid in marina_1br_ids:
        record_feedback_signal(
            db=db,
            user_id=cold_user_id,
            property_id=pid,
            signal="like",
            settings=cfg,
        )
    record_feedback_signal(
        db=db,
        user_id=cold_user_id,
        property_id=disliked_target,
        signal="dislike",
        settings=cfg,
    )
    warm_res = get_personalized_recommendations(
        db=db,
        user_id=cold_user_id,
        top_k=10,
        settings=cfg,
    )
    warm_ids = [item.property.id for item in warm_res.recommendations]
    cold_ids = [item.property.id for item in cold_res.recommendations]
    disliked_excluded = (
        disliked_target not in warm_ids
        and disliked_target in warm_res.excluded_disliked_ids
    )
    # Remove any user vector JSON generated for temp test user
    vec_file = cfg.PROCESSED_DIR / "user_vectors" / f"{cold_user_id}.json"
    if vec_file.exists():
        vec_file.unlink()

    n5 = max(len(scored_metrics_5), 1)
    n10 = max(len(scored_metrics_10), 1)
    total_scenarios = len(scenarios)

    summary_metrics = {
        "total_search_scenarios": total_scenarios,
        "ir_scored_scenarios": len(scored_metrics_5),
        "mean_precision_at_5": round(sum(m["precision"] for m in scored_metrics_5) / n5, 4),
        "mean_recall_at_5": round(sum(m["recall"] for m in scored_metrics_5) / n5, 4),
        "mean_ndcg_at_5": round(sum(m["ndcg"] for m in scored_metrics_5) / n5, 4),
        "mean_precision_at_10": round(sum(m["precision"] for m in scored_metrics_10) / n10, 4),
        "mean_recall_at_10": round(sum(m["recall"] for m in scored_metrics_10) / n10, 4),
        "mean_ndcg_at_10": round(sum(m["ndcg"] for m in scored_metrics_10) / n10, 4),
        "mean_mrr": round(sum(m["mrr"] for m in scored_metrics_10) / n10, 4),
        "ranking_stability_rate": round(stability_passes / max(total_scenarios, 1), 4),
        "objective_filter_correctness_rate": round(filter_passes / max(total_scenarios, 1), 4),
        "empty_result_handling_rate": round(
            empty_handling_passes / max(empty_handling_expected, 1), 4
        ),
        "personalization_checks": {
            "cold_start_detected": cold_res.is_cold_start,
            "cold_start_count": cold_res.total_recommendations,
            "warm_mode_activated": not warm_res.is_cold_start,
            "warm_recommendation_count": warm_res.total_recommendations,
            "top_recommendations_changed_after_likes": cold_ids[:5] != warm_ids[:5],
            "disliked_property_excluded": disliked_excluded,
        },
    }

    report = {
        "evaluated_at": datetime.now(timezone.utc).isoformat(),
        "ground_truth_methodology": (
            "Rule-defined catalog match relevance (0=mismatch, 1=matches strict scenario criteria, "
            "2=matches strict criteria + ideal bonus criteria) evaluated against the 150-property "
            "synthetic SQLite database with deterministic fallback query extraction."
        ),
        "metrics": summary_metrics,
        "scenarios": case_results,
    }

    if output_path is not None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    return report


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run offline recommendation and personalization evaluation."
    )
    parser.add_argument("--dataset", type=Path, default=DEFAULT_REC_DATASET_PATH)
    parser.add_argument("--output", type=Path, default=DEFAULT_REC_OUTPUT_PATH)
    args = parser.parse_args()

    cfg = Settings(GEMINI_API_KEY="")
    source_db = BACKEND_DIR / "propmatch.db"

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_db = Path(tmpdir) / "eval_propmatch.db"
        shutil.copy2(source_db, tmp_db)
        tmp_engine = create_engine(
            f"sqlite:///{tmp_db}",
            connect_args={"check_same_thread": False},
        )
        TmpSession = sessionmaker(bind=tmp_engine, autocommit=False, autoflush=False)
        try:
            with TmpSession() as db:
                report = run_recommendation_evaluation(
                    db=db,
                    dataset_path=args.dataset,
                    output_path=args.output,
                    settings=cfg,
                )
        finally:
            tmp_engine.dispose()

    print(json.dumps(report["metrics"], indent=2))
    print(f"Saved recommendation evaluation report -> {args.output}")


if __name__ == "__main__":
    main()
