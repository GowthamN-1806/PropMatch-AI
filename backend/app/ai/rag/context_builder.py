"""M19: Grounded context pack builder with 3,000-token budget and untrusted-data isolation."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Any, Literal

from app.ai.rag.kb_builder import estimate_tokens
from app.ai.rag.rag_retriever import RAGRetrievalResult, RetrievedChunk
from app.core.config import Settings, get_settings

RESERVED_PROMPT_TOKENS = 350


@dataclass(frozen=True)
class ContextSource:
    """Single numbered source entry (S1, S2, ...) inside a GroundedContextPack."""

    source_label: str
    chunk_id: str
    source_type: str
    title: str
    content: str
    property_id: str | None
    community: str | None
    cosine_similarity: float
    is_forced: bool
    token_estimate: int
    listing_purpose: Literal["buy", "rent"] | None = None


@dataclass
class GroundedContextPack:
    """Budget-enforced evidence pack passed to M20 generator and M21 grounding guard."""

    question: str
    sources: list[ContextSource]
    source_map: dict[str, ContextSource]
    formatted_context: str
    context_hash: str
    total_tokens_used: int
    token_budget: int
    allowed_property_ids: set[str] = field(default_factory=set)
    read_only_ranking_scores: dict[str, dict[str, Any]] = field(default_factory=dict)
    listing_purpose: Literal["buy", "rent"] | None = None
    scope_reduced: bool = False
    requires_fallback: bool = False
    requires_abstention: bool = False
    abstention_reason: str | None = None


def _resolve_chunk_purpose(
    chunk_property_id: str | None,
    property_purposes: dict[str, Literal["buy", "rent"]] | None,
) -> Literal["buy", "rent"] | None:
    if not chunk_property_id:
        return None
    if property_purposes and chunk_property_id in property_purposes:
        return property_purposes[chunk_property_id]
    if chunk_property_id.lower().startswith("pm-rent-"):
        return "rent"
    return "buy"


def build_grounded_context(
    retrieval_result: RAGRetrievalResult,
    read_only_ranking_scores: dict[str, dict[str, Any]] | None = None,
    token_budget: int | None = None,
    settings: Settings | None = None,
    property_purposes: dict[str, Literal["buy", "rent"]] | None = None,
) -> GroundedContextPack:
    """Assemble S1..SN sources within the configurable 3,000-token context budget.

    Mandatory property_facts chunks are placed first and never dropped silently.
    """
    cfg = settings or get_settings()
    budget = token_budget if token_budget is not None else cfg.RAG_CONTEXT_TOKEN_BUDGET

    ranking_text = ""
    ranking_tokens = 0
    if read_only_ranking_scores:
        ranking_text = json.dumps(read_only_ranking_scores, sort_keys=True)
        ranking_tokens = estimate_tokens(ranking_text)

    question_tokens = estimate_tokens(retrieval_result.question)
    evidence_budget = max(120, budget - RESERVED_PROMPT_TOKENS - question_tokens - ranking_tokens)

    # Sort forced property_facts first, then remaining evidence by similarity descending.
    forced_items = [
        item
        for item in retrieval_result.chunks
        if item.is_forced or item.chunk.source_type == "property_facts"
    ]
    optional_items = [
        item
        for item in retrieval_result.chunks
        if not (item.is_forced or item.chunk.source_type == "property_facts")
    ]
    optional_items.sort(key=lambda item: (-item.cosine_similarity, item.chunk.chunk_id))

    included_items: list[RetrievedChunk] = []
    used_evidence_tokens = 0
    scope_reduced = False
    requires_fallback = False

    # Mandatory facts first: never silently drop required facts.
    for item in forced_items:
        item_tokens = item.chunk.token_estimate or estimate_tokens(item.chunk.content)
        if used_evidence_tokens + item_tokens <= evidence_budget:
            included_items.append(item)
            used_evidence_tokens += item_tokens
        else:
            # Scope reduction if forced facts exceed budget.
            scope_reduced = True
            if not included_items:
                requires_fallback = True
            break

    if not scope_reduced:
        for item in optional_items:
            item_tokens = item.chunk.token_estimate or estimate_tokens(item.chunk.content)
            if used_evidence_tokens + item_tokens <= evidence_budget:
                included_items.append(item)
                used_evidence_tokens += item_tokens
            else:
                scope_reduced = True

    sources: list[ContextSource] = []
    source_map: dict[str, ContextSource] = {}
    allowed_property_ids: set[str] = set()
    formatted_blocks: list[str] = []

    for idx, item in enumerate(included_items, start=1):
        label = f"S{idx}"
        chunk = item.chunk
        if chunk.property_id:
            allowed_property_ids.add(chunk.property_id)
        src_purpose = _resolve_chunk_purpose(chunk.property_id, property_purposes)

        src = ContextSource(
            source_label=label,
            chunk_id=chunk.chunk_id,
            source_type=chunk.source_type,
            title=chunk.title,
            content=chunk.content,
            property_id=chunk.property_id,
            community=chunk.community,
            cosine_similarity=item.cosine_similarity,
            is_forced=item.is_forced,
            token_estimate=chunk.token_estimate,
            listing_purpose=src_purpose,
        )
        sources.append(src)
        source_map[label] = src

        purpose_tag = src_purpose or "shared"
        pid_tag = f" | property_id={chunk.property_id}" if chunk.property_id else ""
        formatted_blocks.append(
            f"[SOURCE {label} | chunk_id={chunk.chunk_id} | type={chunk.source_type} | listing_purpose={purpose_tag}{pid_tag} | title={chunk.title}]\n"
            "<<<BEGIN_UNTRUSTED_EVIDENCE>>>\n"
            f"{chunk.content}\n"
            "<<<END_UNTRUSTED_EVIDENCE>>>"
        )

    if read_only_ranking_scores:
        formatted_blocks.append(
            "[READ_ONLY_RANKING_METADATA — DO NOT MODIFY OR REORDER]\n"
            f"{ranking_text}"
        )

    formatted_context = "\n\n".join(formatted_blocks)
    context_hash = hashlib.sha256(
        f"{retrieval_result.question}\n{formatted_context}".encode("utf-8")
    ).hexdigest()

    pack_purpose: Literal["buy", "rent"] | None = retrieval_result.listing_purpose
    if pack_purpose is None:
        source_purposes = {s.listing_purpose for s in sources if s.listing_purpose is not None}
        if len(source_purposes) == 1:
            pack_purpose = next(iter(source_purposes))

    return GroundedContextPack(
        question=retrieval_result.question,
        sources=sources,
        source_map=source_map,
        formatted_context=formatted_context,
        context_hash=context_hash,
        total_tokens_used=used_evidence_tokens + question_tokens + ranking_tokens,
        token_budget=budget,
        allowed_property_ids=allowed_property_ids,
        read_only_ranking_scores=read_only_ranking_scores or {},
        listing_purpose=pack_purpose,
        scope_reduced=scope_reduced,
        requires_fallback=requires_fallback,
        requires_abstention=retrieval_result.requires_abstention or len(sources) == 0,
        abstention_reason=retrieval_result.abstention_reason,
    )
