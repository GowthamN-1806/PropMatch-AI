# Constraint Relaxation Ladder

Demo knowledge base – not official property or investment guidance.

When strict SQL hard filters yield fewer than MIN_SQL_SURVIVORS (default 3) properties, PropMatch AI executes a transparent, five-step relaxation ladder while recording every relaxed constraint in relaxed_filters:

Step 1 expands or removes max_metro_distance_m. Step 2 widens exact bedrooms to a +/- 1 bedroom range. Step 3 relaxes property_type. Step 4 relaxes the communities filter. Step 5 relaxes budget_min. Crucially, an explicitly specified budget_max is never relaxed automatically. If zero properties exist within an explicit budget_max, an empty candidate set is returned rather than violating the buyer's ceiling.
