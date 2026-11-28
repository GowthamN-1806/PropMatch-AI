# SQL Hard Filtering Rules

Demo knowledge base – not official property or investment guidance.

Before semantic retrieval or ranking runs, PropMatch AI applies parameterized SQLAlchemy hard filters (M7) directly against SQLite. Supported hard constraints include budget_min, budget_max, exact bedrooms, normalized property_type, validated canonical communities, and max_metro_distance_m (applied only when metro access is explicitly marked in must_have).

Unknown communities or unrecognized property types are never turned into unsafe SQL filters; instead, they are routed into soft_preference_text for semantic matching. Gemini never writes SQL queries, and FAISS semantic results are intersected strictly with the surviving SQL candidate IDs.
