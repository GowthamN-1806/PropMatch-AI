"""Grounded RAG modules (M16-M23)."""

from app.ai.rag.chunk_index_manager import (
    ChunkIndexBuildResult,
    ChunkIndexStatus,
    build_rag_chunk_index,
    check_chunk_index_status,
)
from app.ai.rag.context_builder import (
    ContextSource,
    GroundedContextPack,
    build_grounded_context,
)
from app.ai.rag.grounded_generator import (
    GeminiGroundedClient,
    GroundedAnswerDraft,
    GroundedAnswerGenerator,
    GroundedStatementDraft,
    build_deterministic_fallback_draft,
)
from app.ai.rag.grounding_guard import (
    GuardedAnswerResult,
    GroundingMetadata,
    VerifiedStatement,
    verify_and_render_answer,
)
from app.ai.rag.kb_builder import (
    KBBuildResult,
    build_and_seed_knowledge_base,
)
from app.ai.rag.rag_pipeline import (
    RAGPipelineOutput,
    enhance_ranked_results_with_rag,
    run_grounded_rag,
)
from app.ai.rag.rag_retriever import (
    RAGRetrievalResult,
    RagChunkRetriever,
    RetrievedChunk,
)

__all__ = [
    "ChunkIndexBuildResult",
    "ChunkIndexStatus",
    "ContextSource",
    "GeminiGroundedClient",
    "GroundedAnswerDraft",
    "GroundedAnswerGenerator",
    "GroundedContextPack",
    "GroundedStatementDraft",
    "GuardedAnswerResult",
    "GroundingMetadata",
    "KBBuildResult",
    "RAGPipelineOutput",
    "RAGRetrievalResult",
    "RagChunkRetriever",
    "RetrievedChunk",
    "VerifiedStatement",
    "build_and_seed_knowledge_base",
    "build_deterministic_fallback_draft",
    "build_grounded_context",
    "build_rag_chunk_index",
    "check_chunk_index_status",
    "enhance_ranked_results_with_rag",
    "run_grounded_rag",
    "verify_and_render_answer",
]
