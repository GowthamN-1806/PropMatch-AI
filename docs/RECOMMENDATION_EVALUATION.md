# Recommendation Engine Evaluation — PropMatch AI

## 1. Evaluation Design & Ground-Truth Methodology

PropMatch AI evaluates hybrid property retrieval, SQL constraint filtering, deterministic hybrid ranking (M8), and feedback-driven personalization (M12) against the 150-property synthetic Dubai catalog stored in SQLite (`backend/propmatch.db` copied into an isolated temporary database during evaluation runs).

- **Dataset**: `data/knowledge/rec_eval_dataset.json` (16 structured search scenarios covering all 10 communities, studios to 5BR villas/townhouses, transit proximity, rental yield investors, quiet lifestyle buyers, broad un-constrained queries, constraint relaxation, and an impossible-budget empty-result scenario) plus an automated cold-start vs. warm personalization & disliked-exclusion probe.
- **Reproducible Execution**:
  ```powershell
  .\backend\.venv\Scripts\python.exe scripts\evaluate_recommendation.py
  ```
  Generates `data/processed/recommendation_eval_results.json` using deterministic fallback preference extraction (`GEMINI_API_KEY=""`) so metrics are 100% reproducible without external API variance.
- **Rule-Defined Relevance Labels (No Fabricated Human Judgments)**:
  - `2` (Ideal match): Satisfies all strict `criteria` AND all `bonus_criteria` (e.g., closer metro <= 500 m or yield >= 6.0–6.5%).
  - `1` (Relevant match): Satisfies all strict `criteria` (community, property type, bedrooms, budget ceiling, metro/noise thresholds).
  - `0` (Non-match): Fails one or more strict scenario criteria.

---

## 2. Aggregate Metrics (Measured Results)

| Metric | Value | Scope / Interpretation |
|---|---:|---|
| Search scenarios evaluated | `16` (`14` IR-scored with strict matches > 0) | `rec-12` (triggers full relaxation) & `rec-13` (0 results) tested separately for relaxation & empty safety |
| Mean Precision@5 | **0.6571** | Raw hits in top-5 divided by 5; bounded when fewer than 5 strict catalog matches exist |
| Mean Recall@5 | **0.9500** | Fraction of `min(relevant_count, 5)` retrieved in top-5 |
| Mean NDCG@5 | **0.8845** | Graded relevance ordering quality at rank 5 |
| Mean Precision@10 | **0.4286** | Raw hits in top-10 divided by 10 (most narrow sub-filters contain 1–8 catalog listings) |
| Mean Recall@10 | **1.0000** | All strict catalog matches retrieved within top-10 |
| Mean NDCG@10 | **0.9012** | Graded relevance ordering quality at rank 10 |
| Mean MRR | **0.9048** | Average reciprocal rank of the first strict match |
| Ranking Stability Rate | **1.0000** (`16/16`) | Identical ordered property IDs and `final_score` across repeat executions |
| Objective Filter Correctness Rate | **1.0000** (`16/16`) | 100% of returned results satisfy `applied_filters` and strictly obey `budget_max` invariance |
| Empty-Result Handling Rate | **1.0000** (`1/1`) | Impossible AED 500k Palm Villa query gracefully returns `0` matches without breaching budget |

---

## 3. Scenario Behavior Highlights

1. **Exact Multi-Constraint Ranking (`rec-01`, `rec-02`, `rec-03`, `rec-05`, `rec-09`, `rec-10`, `rec-14`, `rec-15`)**:
   - Achieved `NDCG@5 = 1.0000` and `MRR = 1.0000` across core searches (e.g., `pm-dxb-008` at 230 m metro and `pm-dxb-006` at 360 m ranked #1 and #2 ahead of `pm-dxb-001` at 870 m for Dubai Marina 1BR metro search).
2. **Constraint Relaxation Safety (`rec-04`, `rec-06`, `rec-07`, `rec-08`, `rec-12`)**:
   - When strict survivors fall below `MIN_SQL_SURVIVORS` (`3`), `filtering_service.py` relaxes in order: `max_metro_distance_m` -> `bedrooms` -> `property_type` -> `communities`.
   - `budget_max` is **never** relaxed: in `rec-12` (`"3 bedroom apartment in Palm Jumeirah under 4M near metro"`), zero Palm 3BR units sit below AED 4M, so the ladder relaxed `max_metro_distance_m`, `bedrooms`, `property_type`, and `communities` while preserving `price_aed <= 4,000,000` across all 10 returned alternatives.
3. **Graceful Empty-Result Handling (`rec-13`)**:
   - Query `"4 bedroom villa in Palm Jumeirah under 500k"` exhausted relaxation (`bedrooms`, `property_type`, `communities`) and returned `total_results = 0` cleanly because the catalog minimum price is AED 640,000 and `budget_max` remained locked.
4. **Broad Qualitative Queries (`rec-11`)**:
   - `"Waterfront apartment with relaxing lifestyle amenities"` had 83 matching catalog apartments and scored `Precision@5 = 1.0`, `Precision@10 = 1.0`, `MRR = 1.0` without requiring explicit price/community hard filters.

---

## 4. Cold-Start vs. Warm Personalization & Disliked Exclusion

Verified via `evaluate_recommendation.py` (`personalization_checks` in `recommendation_eval_results.json`):
- **Cold-start detection**: Newly created anonymous UUID with zero reaction signals returned `is_cold_start = true` and `10` deterministic cold-start recommendations.
- **Warm vector activation**: After recording two `like` signals on Dubai Marina 1BR units and one `dislike` signal on a Palm Jumeirah listing, subsequent calls returned `is_cold_start = false` and updated the top-5 ordering (`top_recommendations_changed_after_likes = true`).
- **Disliked exclusion**: `100%` exclusion — the disliked property ID never appeared in personalized results and was listed in `excluded_disliked_ids`.

---

## 5. Limitations & Honest Caveats

- **Synthetic Catalog & Rule-Based Ground Truth**: Because PropMatch AI operates on a 150-property synthetic portfolio, relevance labels (`0/1/2`) are derived from deterministic catalog attributes rather than large-scale human click logs or production conversion data.
- **Narrow Sub-Segment Precision@K Bounds**: Many specific community + bedroom + budget buckets in a 150-item inventory contain only `1–4` listings, mathematically bounding raw `Precision@5` and `Precision@10` below `1.0` whenever relaxation supplements sparse buckets (`rec-04`, `rec-07`) or fewer than `K` strict matches exist (`rec-01` has 2–3 total units).
- **Deterministic Extractor Mode**: Offline evaluation uses the regex/heuristic fallback parser (`GEMINI_API_KEY=""`) to guarantee repeatability; live Gemini extraction may interpret softer synonyms differently while still passing Pydantic validation and SQL hard filters.
