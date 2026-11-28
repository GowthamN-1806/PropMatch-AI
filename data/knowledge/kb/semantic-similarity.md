# Semantic Similarity Scoring

Demo knowledge base – not official property or investment guidance.

PropMatch AI measures qualitative lifestyle alignment between a user's soft preference text and each property's semantic profile using sentence-transformers/all-MiniLM-L6-v2 running on CPU. Property semantic documents are built solely from qualitative traits—community character, ambient noise level in natural language, nearby facilities, family suitability, and qualitative transit convenience—strictly excluding numerical price, bedroom counts, square footage, and rental yields.

Both query and property embeddings are 384-dimensional float32 vectors normalized to unit L2 length and indexed in FAISS IndexFlatIP. During hybrid ranking, raw cosine similarity is clamped into [0.0, 1.0] via clamp(cosine_similarity, 0.0, 1.0), carrying a configurable default base weight of 0.30.
