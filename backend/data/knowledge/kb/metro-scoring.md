# Metro Proximity Scoring

Demo knowledge base – not official property or investment guidance.

Metro Proximity scoring activates only when the user expresses a transit preference, such as specifying max_metro_distance_m or requesting metro access. It carries a configurable default weight of 0.15 before dynamic renormalization.

Using target cutoff D = max(100, max_metro_distance_m or 1000), properties within D receive a score between 0.70 and 1.00 computed as 1.0 - 0.30 * (metro_distance_m / D), rewarding shorter walks. If a strict metro filter was relaxed during SQL filtering, properties beyond D decay smoothly across [D, 3D] via clamp(0.70 * (1.0 - (metro_distance_m - D) / (2 * D)), 0, 1). When no metro preference is stated, this component is deactivated.
