"""Unified M18 -> M19 -> M20 -> M21 RAG pipeline and optional search explanation enhancer."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.embeddings.embedding_service import TextEncoderProtocol
from app.ai.rag.context_builder import GroundedContextPack, build_grounded_context
from app.ai.rag.grounded_generator import (
    GroundedAnswerGenerator,
    GroundedGeneratorProtocol,
)
from app.ai.rag.grounding_guard import GuardedAnswerResult, verify_and_render_answer
from app.ai.rag.rag_retriever import RAGRetrievalResult, RagChunkRetriever
from app.core.config import Settings, get_settings
from app.models.property import Property
from app.schemas.ranking import RankedPropertyResult


@dataclass
class RAGPipelineOutput:
    """Complete RAG retrieval, context pack, and grounded answer result."""

    retrieval: RAGRetrievalResult
    context_pack: GroundedContextPack
    guarded_answer: GuardedAnswerResult


def run_grounded_rag(
    question: str,
    db: Session,
    property_ids: list[str] | None = None,
    communities: list[str] | None = None,
    source_types: list[str] | None = None,
    top_k: int | None = None,
    similarity_threshold: float | None = None,
    read_only_ranking_scores: dict[str, dict[str, Any]] | None = None,
    settings: Settings | None = None,
    retriever: RagChunkRetriever | None = None,
    generator: GroundedAnswerGenerator | None = None,
    llm_client: GroundedGeneratorProtocol | None = None,
    encoder: TextEncoderProtocol | None = None,
) -> RAGPipelineOutput:
    """Execute M18 scoped retrieval, M19 context build, M20 generation, and M21 guard."""
    cfg = settings or get_settings()
    active_retriever = retriever or RagChunkRetriever(settings=cfg, encoder=encoder)
    retrieval = active_retriever.retrieve(
        question=question,
        db=db,
        property_ids=property_ids,
        communities=communities,
        source_types=source_types,
        top_k=top_k,
        similarity_threshold=similarity_threshold,
    )

    context_pack = build_grounded_context(
        retrieval_result=retrieval,
        read_only_ranking_scores=read_only_ranking_scores,
        settings=cfg,
    )

    needed_pids = set(context_pack.allowed_property_ids)
    for pid in property_ids or []:
        if pid:
            needed_pids.add(pid)
    properties_by_id = (
        {
            p.id: p
            for p in db.scalars(
                select(Property).where(Property.id.in_(list(needed_pids)))
            ).all()
        }
        if needed_pids
        else {}
    )

    active_generator = generator or GroundedAnswerGenerator(
        settings=cfg,
        client=llm_client,
    )
    gen_res = active_generator.generate_draft(
        context_pack=context_pack,
        properties_by_id=properties_by_id,
    )

    guarded = verify_and_render_answer(
        draft=gen_res.draft,
        context_pack=context_pack,
        properties_by_id=properties_by_id,
        initial_fallback_used=gen_res.fallback_used,
    )

    return RAGPipelineOutput(
        retrieval=retrieval,
        context_pack=context_pack,
        guarded_answer=guarded,
    )


def enhance_ranked_results_with_rag(
    query: str,
    ranked_results: list[RankedPropertyResult],
    db: Session,
    max_enhance: int = 3,
    settings: Settings | None = None,
    retriever: RagChunkRetriever | None = None,
    llm_client: GroundedGeneratorProtocol | None = None,
) -> list[RankedPropertyResult]:
    """Optionally attach grounded RAG evidence bullets AFTER ranking without changing scores or order."""
    if not ranked_results:
        return ranked_results

    enhanced: list[RankedPropertyResult] = []
    for idx, item in enumerate(ranked_results):
        if idx >= max_enhance:
            enhanced.append(item)
            continue
        try:
            pid = item.property.id
            rag_out = run_grounded_rag(
                question=f"Summarize why property {pid} fits: {query}",
                db=db,
                property_ids=[pid],
                read_only_ranking_scores={
                    pid: {
                        "final_score": item.final_score,
                        "match_percentage": item.match_percentage,
                    }
                },
                settings=settings,
                retriever=retriever,
                llm_client=llm_client,
            )
            if (
                not rag_out.guarded_answer.grounding_metadata.abstained
                and rag_out.guarded_answer.statements
            ):
                rag_reason = rag_out.guarded_answer.statements[0].text
                updated_reasons = list(item.positive_reasons)
                if rag_reason not in updated_reasons:
                    updated_reasons = (updated_reasons[:2] + [rag_reason])[:3]
                enhanced.append(
                    item.model_copy(update={"positive_reasons": updated_reasons})
                )
            else:
                enhanced.append(item)
        except Exception:
            # Never break normal search if optional RAG enhancement fails.
            enhanced.append(item)

    return enhanced
