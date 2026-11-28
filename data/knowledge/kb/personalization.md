# Personalization & Feedback Signals

Demo knowledge base – not official property or investment guidance.

PropMatch AI supports anonymous UUID-based personalization without login or credentials. Users may submit four feedback signals per property: reaction signals (like, dislike) and bookmark signals (save, unsave). Only reaction signals update the user's 384-dimensional preference vector, adding liked property embeddings (+1.0) and subtracting disliked property embeddings (-1.0) before L2 normalization.

Save and unsave signals never modify the preference vector. In hybrid search, personalization is strictly capped at <= 10% (0.10) of active ranking weight (default 0.08) so explicit search requirements always dominate. In standalone personalized recommendations, disliked properties are excluded and users without reaction history receive yield-ordered cold-start results.
