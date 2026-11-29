# Hybrid Property Ranking Engine

Demo knowledge base – not official property or investment guidance.

The hybrid ranking engine (M8) combines up to six normalized component scores, each bounded within [0.0, 1.0]: Semantic Similarity (default 0.30), Budget Fit (default 0.25), Metro Proximity (default 0.15), Rental Yield (default 0.10), Lifestyle Suitability (default 0.12), and Personalization (default 0.08, strictly capped at <= 0.10).

Only components relevant to the user's extracted preferences are activated. Active components listed in high_priority receive a configurable boost multiplier of 1.35. Remaining active weights are renormalized so that their sum equals 1.0. Final match score equals the weighted sum across active components, and Match % equals 100 multiplied by the final score.
