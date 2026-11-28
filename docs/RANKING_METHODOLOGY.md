# PropMatch AI — Hybrid Ranking & Scoring Methodology (M8 / M9 / M12)

This document defines the scoring formulas, configurable default weights, dynamic weight activation, and explainability rules implemented in `backend/app/ai/ranking/`.

> **Note:** `docs/BLUEPRINT.md` specifies the six ranking components and dynamic renormalization behavior, while exact numerical parameters below are transparent, configurable defaults exposed via `Settings` in `backend/app/core/config.py`.

---

## 1. Configurable Default Base Weights

| Component | Config Key | Default Weight | Activation Condition |
| :--- | :--- | :---: | :--- |
| Semantic Similarity | `RANKING_WEIGHT_SEMANTIC` | `0.30` | Active when `soft_preference_text` or positive FAISS similarity exists (also acts as safe anchor if no structured preferences are supplied). |
| Budget Fit | `RANKING_WEIGHT_BUDGET` | `0.25` | Active when `budget_max` or `budget_min` is present. |
| Metro Proximity | `RANKING_WEIGHT_METRO` | `0.15` | Active only when user expresses a metro preference (`max_metro_distance_m` or metro keywords in `must_have`/`nice_to_have`/`high_priority`/`lifestyle_tags`). |
| Rental Yield | `RANKING_WEIGHT_YIELD` | `0.10` | Active only when user expresses investment/yield intent (`preferred_yield` or yield/ROI keywords). |
| Lifestyle Suitability | `RANKING_WEIGHT_LIFESTYLE` | `0.12` | Active when `preferred_noise_level` or non-yield `lifestyle_tags` are present. |
| Personalization | `RANKING_WEIGHT_PERSONALIZATION` | `0.08` | Active only when an anonymous user has a non-zero reaction preference vector (strictly capped `<= 0.10`). |

**Rationale:** Semantic alignment (`0.30`) and budget adherence (`0.25`) carry the largest baseline influence because qualitative lifestyle fit and affordability drive real estate relevance, while transit (`0.15`), lifestyle tags/noise (`0.12`), yield (`0.10`), and bounded personalization (`0.08`, capped at `<= 0.10`) refine the ranking without overpowering explicit search intent.

---

## 2. Component Scoring Formulas (All Normalized to `[0, 1]`)

### A. Semantic Score (`compute_semantic_score`)
Uses precomputed FAISS `IndexFlatIP` cosine similarity $s_{\text{cos}}$ without recomputing property embeddings:
$$S_{\text{semantic}} = \operatorname{clamp}(s_{\text{cos}}, 0.0, 1.0)$$

### B. Budget Score (`compute_budget_score`)
When `budget_max` ($B_{\max}$) is set:
- If $\text{price} \le B_{\max}$ and ($\text{price} \ge B_{\min}$ or $B_{\min}$ is null): $S_{\text{budget}} = 1.0$.
- If $\text{price} < B_{\min}$: $S_{\text{budget}} = \operatorname{clamp}\!\left(1.0 - \frac{B_{\min} - \text{price}}{\max(0.5 \cdot B_{\min}, 1)}, 0, 1\right)$.
- If $\text{price} > B_{\max}$ (only possible if `budget_max` was soft/unfiltered): $S_{\text{budget}} = \operatorname{clamp}\!\left(1.0 - \frac{\text{price} - B_{\max}}{\max(0.30 \cdot B_{\max}, 1)}, 0, 1\right)$.
- Note: SQL hard filtering (M7) guarantees no candidate exceeding an explicit `budget_max` enters the ranking pool.

### C. Metro Score (`compute_metro_score`)
Activated only when a metro preference is expressed, using target distance $D = \max(100, \text{max\_metro\_distance\_m or } 1000)$:
- If $d_{\text{metro}} \le D$: $S_{\text{metro}} = 1.0 - 0.30 \cdot \frac{d_{\text{metro}}}{D} \in [0.70, 1.00]$.
- If $d_{\text{metro}} > D$ (relaxed metro filter): $S_{\text{metro}} = \operatorname{clamp}\!\left(0.70 \cdot \left(1.0 - \frac{d_{\text{metro}} - D}{2D}\right), 0, 1\right)$.

### D. Yield Score (`compute_yield_score`)
Activated only for investment/yield-oriented queries:
- When `preferred_yield` ($Y_{\text{target}}$) is specified:
  - If $Y \ge Y_{\text{target}}$: $S_{\text{yield}} = \min\!\left(1.0,\; 0.85 + 0.15 \cdot \min\!\left(1.0, \frac{Y - Y_{\text{target}}}{2.0}\right)\right)$.
  - If $Y < Y_{\text{target}}$: $S_{\text{yield}} = \operatorname{clamp}\!\left(0.85 \cdot \frac{Y}{Y_{\text{target}}}, 0, 1\right)$.
- When yield is prioritized without a specific target percentage:
  $$S_{\text{yield}} = \operatorname{clamp}\!\left(\frac{Y - 3.5}{5.0}, 0, 1\right)$$

### E. Lifestyle Score (`compute_lifestyle_score`)
Combines ambient noise distance and lifestyle/facility tag overlap:
- Noise level ranks: `Quiet = 1`, `Moderate = 2`, `Lively = 3`.
  $$S_{\text{noise}} = \begin{cases} 1.0 & \text{if } |\Delta\text{rank}| = 0 \\ 0.55 & \text{if } |\Delta\text{rank}| = 1 \\ 0.10 & \text{if } |\Delta\text{rank}| = 2 \end{cases}$$
- Tag overlap: $S_{\text{tags}} = \frac{\text{matched lifestyle tags}}{\text{total non-yield lifestyle tags}}$.
- When both are active: $S_{\text{lifestyle}} = 0.45 \cdot S_{\text{noise}} + 0.55 \cdot S_{\text{tags}}$.

### F. Personalization Score (`score_personalization_similarity`)
User preference vector $\mathbf{u} \in \mathbb{R}^{384}$ is computed exclusively from reaction signals (`like`: $+1.0$, `dislike`: $-1.0$; `save`/`unsave` are excluded) and L2-normalized ($\|\mathbf{u}\|_2 = 1$). For property embedding $\mathbf{p}_i$:
$$S_{\text{personalization}} = \operatorname{clamp}\!\left(\frac{\mathbf{u} \cdot \mathbf{p}_i + 1.0}{2.0}, 0.0, 1.0\right)$$

---

## 3. Dynamic Weight Activation, Priority Boost & 10% Personalization Cap

1. Only components relevant to the user's extracted preferences (and reaction history) are activated.
2. Active components listed in `high_priority` have their raw weight multiplied by `RANKING_HIGH_PRIORITY_BOOST` (default `1.35`).
3. If personalization is active, its final normalized share $w_{\text{pers}}$ is clamped strictly to $\le 0.10$:
   $$w_{\text{pers}} = \min\!\left(0.10,\; \frac{w_{\text{pers,raw}}}{\sum_{k \in \text{active}} w_{k,\text{raw}}}\right)$$
4. All remaining active weights are renormalized to sum to $1 - w_{\text{pers}}$, guaranteeing:
   $$\sum_{k \in \text{active}} w_k = 1.0 \quad \text{and} \quad w_{\text{pers}} \le 0.10$$
5. Final hybrid score:
   $$S_{\text{final}} = \operatorname{clamp}\!\left(\sum_{k \in \text{active}} w_k \cdot S_k,\; 0.0,\; 1.0\right), \qquad \text{Match \%} = 100 \times S_{\text{final}}$$

---

## 4. Minimum Score Threshold

When `MIN_RECOMMENDATION_SCORE` (or request `min_score`) is set, candidates with $S_{\text{final}} < \text{min\_score}$ are filtered out transparently and reported in `threshold_metadata` (`threshold_enabled`, `min_score`, `filtered_out_count`, `filtered_out_ids`).
