"""M22: Conversational Property Assistant & Source Inspection service."""

from __future__ import annotations

import re
import uuid
from dataclasses import asdict
from typing import Any, Literal

from fastapi import status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.embeddings.embedding_service import TextEncoderProtocol
from app.ai.extraction.validator import COMMUNITY_ALIASES, detect_query_purpose_cues
from app.ai.rag.grounded_generator import GroundedGeneratorProtocol
from app.ai.rag.rag_pipeline import RAGPipelineOutput, run_grounded_rag
from app.ai.rag.rag_retriever import RagChunkRetriever
from app.core.config import Settings, get_settings
from app.core.exceptions import AppException
from app.models.assistant_turn import AssistantTurn
from app.models.chunk import Chunk
from app.models.property import Property
from app.models.search import Search
from app.schemas.assistant import (
    AssistantChatResponse,
    ChunkSourceResponse,
    CitationItem,
    GroundingMetadataResponse,
)
from app.schemas.property import PropertyResponse
from app.services.comparison_service import compare_properties
from app.services.hybrid_search_service import execute_hybrid_search

_PROP_ID_RE = re.compile(r"\bpm-(?:dxb|rent)-\d+\b", re.IGNORECASE)
_SAFE_CHUNK_ID_RE = re.compile(r"^[a-zA-Z0-9:_\-#\.]{3,120}$")

_ORDINAL_MAP: tuple[tuple[re.Pattern[str], int], ...] = (
    (re.compile(r"\b(?:first|1st|top)\s*(?:one|property|option|listing|result)?\b", re.I), 0),
    (re.compile(r"\b(?:second|2nd)\s*(?:one|property|option|listing|result)?\b", re.I), 1),
    (re.compile(r"\b(?:third|3rd)\s*(?:one|property|option|listing|result)?\b", re.I), 2),
    (re.compile(r"\b(?:fourth|4th)\s*(?:one|property|option|listing|result)?\b", re.I), 3),
)
_PRONOUN_REF_RE = re.compile(
    r"\b(?:it|its|this one|that one|which one(?:s)?|this property|that property|these|any of them|any of these|both|them)\b",
    re.IGNORECASE,
)
_IMPLICIT_FOLLOWUP_ATTR_RE = re.compile(
    r"\b(?:pay|paying|payment|quarterly|monthly|annually|yearly|semi[-\s]?annual|cheques?|"
    r"furnished|unfurnished|semi[-\s]?furnished|lease|months?|annual\s+rent|monthly\s+rent|"
    r"metro|bathrooms?|bedrooms?|size|sqft|service\s+charge|yield)\b",
    re.IGNORECASE,
)


def _validate_session_uuid(session_id: str) -> str:
    try:
        return str(uuid.UUID(session_id.strip()))
    except (ValueError, AttributeError) as exc:
        raise AppException(
            message="Invalid UUID format for 'session_id'.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            error_code="INVALID_UUID",
        ) from exc


def _extract_communities_from_text(text: str) -> list[str]:
    lowered = text.lower()
    matched: list[str] = []
    for alias in sorted(COMMUNITY_ALIASES.keys(), key=len, reverse=True):
        if re.search(rf"(?<!\w){re.escape(alias)}(?!\w)", lowered):
            canonical = COMMUNITY_ALIASES[alias]
            if canonical not in matched:
                matched.append(canonical)
    return matched


def _load_search_context(
    db: Session,
    active_search_id: str | None,
) -> tuple[list[str], dict[str, dict[str, Any]]]:
    if not active_search_id:
        return [], {}
    search_row = db.get(Search, active_search_id)
    if search_row is None or not isinstance(search_row.extracted_filters, dict):
        return [], {}
    raw_scores = search_row.extracted_filters.get("scores_by_property_id")
    if not isinstance(raw_scores, dict):
        return [], {}
    ordered = sorted(
        (
            (str(pid), float(score))
            for pid, score in raw_scores.items()
            if isinstance(score, (int, float))
        ),
        key=lambda item: (-item[1], item[0]),
    )
    prop_ids = [pid for pid, _ in ordered]
    score_meta = {
        pid: {"final_score": round(score, 4), "match_percentage": round(score * 100.0, 1)}
        for pid, score in ordered
    }
    return prop_ids, score_meta


def _resolve_session_context(
    db: Session,
    session_id: str,
    explicit_search_id: str | None,
    explicit_property_ids: list[str],
) -> tuple[str | None, list[str], dict[str, dict[str, Any]], Literal["buy", "rent"] | None]:
    search_id = explicit_search_id.strip() if explicit_search_id else None
    candidate_ids = [pid.strip() for pid in explicit_property_ids if pid and pid.strip()]

    last_turn = db.scalar(
        select(AssistantTurn)
        .where(AssistantTurn.session_id == session_id)
        .order_by(AssistantTurn.created_at.desc())
        .limit(1)
    )
    if search_id is None and last_turn is not None:
        search_id = last_turn.active_search_id

    search_ids, ranking_scores = _load_search_context(db, search_id)
    if not candidate_ids:
        if last_turn is not None and last_turn.relevant_property_ids:
            candidate_ids = list(last_turn.relevant_property_ids)
            for sid in search_ids:
                if sid not in candidate_ids:
                    candidate_ids.append(sid)
        elif search_ids:
            candidate_ids = list(search_ids)

    session_purpose: Literal["buy", "rent"] | None = None
    if candidate_ids:
        purposes = {
            str(lp)
            for lp in db.scalars(
                select(Property.listing_purpose).where(Property.id.in_(candidate_ids))
            ).all()
        }
        if len(purposes) == 1:
            only_p = next(iter(purposes))
            if only_p in ("buy", "rent"):
                session_purpose = only_p  # type: ignore[assignment]
    if session_purpose is None and search_id:
        search_row = db.get(Search, search_id)
        if search_row and isinstance(search_row.extracted_filters, dict):
            prefs_dict = search_row.extracted_filters.get("preferences")
            if isinstance(prefs_dict, dict):
                raw_lp = prefs_dict.get("listing_purpose")
                if raw_lp in ("buy", "rent"):
                    session_purpose = raw_lp

    return search_id, candidate_ids, ranking_scores, session_purpose


def _resolve_referenced_properties(
    message: str,
    context_property_ids: list[str],
    has_explicit_search_trigger: bool = False,
) -> tuple[list[str], bool]:
    """Resolve explicit property IDs or ordinal/pronoun follow-up references without inventing IDs."""
    explicit_mentions = [m.lower() for m in _PROP_ID_RE.findall(message)]
    if explicit_mentions:
        return list(dict.fromkeys(explicit_mentions)), False

    ordinal_hits: list[str] = []
    for pattern, idx in _ORDINAL_MAP:
        if pattern.search(message) and idx < len(context_property_ids):
            pid = context_property_ids[idx]
            if pid not in ordinal_hits:
                ordinal_hits.append(pid)
    if ordinal_hits:
        return ordinal_hits, True

    if _PRONOUN_REF_RE.search(message):
        low = message.lower()
        if any(w in low for w in ("these", "them", "which one", "any of")) and len(context_property_ids) >= 2:
            return context_property_ids[:4], True
        if "both" in low and len(context_property_ids) >= 2:
            return context_property_ids[:2], True
        if context_property_ids:
            return [context_property_ids[0]], True
        return [], True

    if (
        context_property_ids
        and not has_explicit_search_trigger
        and _IMPLICIT_FOLLOWUP_ATTR_RE.search(message)
        and not any(kw in message.lower() for kw in ("how is", "how are", "methodology", "formula", "calculated"))
    ):
        return context_property_ids[:4], True

    return [], False


_SEARCH_TRIGGER_PHRASES: tuple[str, ...] = (
    "find ",
    "search ",
    "show me",
    "looking for",
    "recommend",
    "rent a ",
    "rent an ",
    "to rent",
    "for rent",
    "rent instead",
    "want to rent",
    "switch to rent",
    "buy instead",
    "want to buy",
    "switch to buy",
    "rental properties",
    "cheaper alternative",
    "more affordable",
    "annual payment",
    "quarterly payment",
    "under ",
    "below ",
    "bhk",
    "studio",
    "villa",
    "townhouse",
    "apartment",
)


def _build_contextual_search_query(
    db: Session,
    message: str,
    search_id: str | None,
    context_pids: list[str],
    explicit_purpose: Literal["buy", "rent"] | None,
    session_purpose: Literal["buy", "rent"] | None,
) -> tuple[str, Literal["buy", "rent"] | None]:
    """Augment follow-up search queries with prior search context without inventing facts."""
    low = message.lower()
    has_buy_cue, has_rent_cue = detect_query_purpose_cues(message)
    if explicit_purpose is not None:
        target_purpose: Literal["buy", "rent"] | None = explicit_purpose
    elif has_rent_cue and not has_buy_cue:
        target_purpose = "rent"
    elif has_buy_cue and not has_rent_cue:
        target_purpose = "buy"
    elif any(kw in low for kw in ("annual payment", "quarterly payment", "cheques", "furnished", "lease")):
        target_purpose = "rent"
    else:
        target_purpose = session_purpose

    parts: list[str] = [message.strip()]

    prev_prefs: dict[str, Any] = {}
    if search_id:
        search_row = db.get(Search, search_id)
        if search_row and isinstance(search_row.extracted_filters, dict):
            raw_prefs = search_row.extracted_filters.get("preferences")
            if isinstance(raw_prefs, dict):
                prev_prefs = raw_prefs

    is_followup_refinement = any(
        kw in low
        for kw in (
            "cheaper",
            "more affordable",
            "lower price",
            "lower rent",
            "less expensive",
            "instead",
            "alternative",
            "annual payment",
            "quarterly",
            "monthly payment",
        )
    )

    if is_followup_refinement and prev_prefs:
        if not _extract_communities_from_text(message):
            prev_comms = prev_prefs.get("communities") or []
            if isinstance(prev_comms, list) and prev_comms:
                parts.append(f"in {prev_comms[0]}")

        if not re.search(r"\b(?:\d+\s*(?:br|bhk|bed|bedroom)|studio|one|two|three|four)\b", low):
            prev_beds = prev_prefs.get("bedrooms")
            if isinstance(prev_beds, int):
                parts.append("studio" if prev_beds == 0 else f"{prev_beds} bedroom")

        if not any(pt in low for pt in ("apartment", "villa", "townhouse", "studio")):
            prev_type = prev_prefs.get("property_type")
            if isinstance(prev_type, str) and prev_type.strip():
                parts.append(prev_type.strip().lower())

    if any(
        kw in low
        for kw in ("cheaper", "more affordable", "lower price", "lower rent", "less expensive")
    ) and not re.search(r"\b\d[\d,\.]*\s*(?:k|m|aed)?\b", low):
        if context_pids:
            rows = list(db.scalars(select(Property).where(Property.id.in_(context_pids))).all())
            if target_purpose == "rent":
                rents = [r.monthly_rent for r in rows if r.monthly_rent is not None and r.monthly_rent > 0]
                if rents:
                    ceiling = int(max(rents) * 0.9) if min(rents) < max(rents) else int(min(rents) * 0.9)
                    if ceiling > 0:
                        parts.append(f"under AED {ceiling} per month")
            else:
                prices = [r.price_aed for r in rows if r.price_aed is not None and r.price_aed > 0]
                if prices:
                    ceiling = int(max(prices) * 0.95) if min(prices) < max(prices) else int(min(prices) * 0.95)
                    if ceiling > 0:
                        parts.append(f"under AED {ceiling}")

    return " ".join(parts), target_purpose


def classify_intent(
    message: str,
    explicit_or_resolved_pids: list[str],
    has_pronoun_or_ordinal: bool,
    communities: list[str],
) -> str:
    """Deterministically classify assistant intent for routing."""
    low = message.lower()

    if any(
        kw in low
        for kw in (
            "compare",
            "versus",
            " vs ",
            "better than",
            "which one has better",
            "which is better",
            "which is cheaper",
            "why is the first one better",
            "difference between",
        )
    ):
        return "comparison"

    if any(
        kw in low
        for kw in (
            "how is",
            "how are",
            "methodology",
            "calculated",
            "formula",
            "service charge",
            "net yield",
            "gross yield",
            "hybrid ranking",
            "personalization",
            "relaxation",
            "hard filter",
            "demo disclaimer",
            "synthetic data",
        )
    ) and not explicit_or_resolved_pids:
        return "methodology_question"

    if explicit_or_resolved_pids and any(
        kw in low for kw in ("why is", "why did", "match score", "match percentage", "ranked", "score")
    ):
        return "ranking_explanation"

    if has_pronoun_or_ordinal:
        return "follow_up"

    if explicit_or_resolved_pids:
        return "property_question"

    if any(trigger in low for trigger in _SEARCH_TRIGGER_PHRASES):
        return "new_search"

    if communities:
        return "community_question"

    return "property_question"


def _citations_from_rag(rag_output: RAGPipelineOutput) -> list[CitationItem]:
    return [
        CitationItem(
            source_label=src.source_label,
            chunk_id=src.chunk_id,
            source_type=src.source_type,
            title=src.title,
            property_id=src.property_id,
            community=src.community,
            listing_purpose=src.listing_purpose,
            cosine_similarity=src.cosine_similarity,
        )
        for src in rag_output.guarded_answer.citations
    ]


def _grounding_from_rag(rag_output: RAGPipelineOutput) -> GroundingMetadataResponse:
    gm = rag_output.guarded_answer.grounding_metadata
    return GroundingMetadataResponse(
        guard_status=gm.guard_status,
        citation_validation=gm.citation_validation,
        fallback_used=gm.fallback_used,
        abstained=gm.abstained,
        rejected_statements_count=gm.rejected_statements_count,
        rejection_reasons=gm.rejection_reasons,
    )


def handle_assistant_chat(
    db: Session,
    session_id: str,
    message: str,
    active_search_id: str | None = None,
    active_property_ids: list[str] | None = None,
    listing_purpose: Literal["buy", "rent"] | None = None,
    settings: Settings | None = None,
    rag_retriever: RagChunkRetriever | None = None,
    llm_client: GroundedGeneratorProtocol | None = None,
    encoder: TextEncoderProtocol | None = None,
) -> AssistantChatResponse:
    """Route conversational turn, run purpose-aware RAG/search/comparison, and persist AssistantTurn."""
    cfg = settings or get_settings()
    clean_session_id = _validate_session_uuid(session_id)

    search_id, context_pids, ranking_scores, session_purpose = _resolve_session_context(
        db=db,
        session_id=clean_session_id,
        explicit_search_id=active_search_id,
        explicit_property_ids=active_property_ids or [],
    )
    low_msg = message.lower()
    has_explicit_search_trigger = any(
        trigger in low_msg
        for trigger in _SEARCH_TRIGGER_PHRASES[:20]
    )
    resolved_pids, used_pronoun_or_ordinal = _resolve_referenced_properties(
        message,
        context_pids,
        has_explicit_search_trigger=has_explicit_search_trigger,
    )
    communities = _extract_communities_from_text(message)
    intent = classify_intent(
        message=message,
        explicit_or_resolved_pids=resolved_pids,
        has_pronoun_or_ordinal=used_pronoun_or_ordinal,
        communities=communities,
    )

    # Determine effective listing purpose without allowing silent Buy <-> Rent drift
    resolved_purpose: Literal["buy", "rent"] | None = listing_purpose
    if intent != "new_search" and resolved_purpose is None:
        resolved_purpose = session_purpose

    citations: list[CitationItem] = []
    relevant_pids: list[str] = []
    property_cards: list[PropertyResponse] = []
    extra_data: dict[str, Any] = {}
    suggestions: list[str] = []
    answer_text = ""
    grounding_meta = GroundingMetadataResponse(
        guard_status="passed",
        citation_validation="valid",
        fallback_used=False,
        abstained=False,
    )

    if intent == "new_search":
        augmented_query, target_search_purpose = _build_contextual_search_query(
            db=db,
            message=message,
            search_id=search_id,
            context_pids=context_pids,
            explicit_purpose=listing_purpose,
            session_purpose=session_purpose,
        )
        search_res = execute_hybrid_search(
            query=augmented_query,
            db=db,
            top_k=3,
            listing_purpose=target_search_purpose,
            settings=cfg,
        )
        search_id = search_res.search_id
        resolved_purpose = search_res.listing_purpose
        relevant_pids = [item.property.id for item in search_res.results]
        property_cards = [item.property for item in search_res.results]
        scores_meta = {
            item.property.id: {
                "final_score": item.final_score,
                "match_percentage": item.match_percentage,
            }
            for item in search_res.results
        }
        if relevant_pids:
            rag_out = run_grounded_rag(
                question=message,
                db=db,
                property_ids=relevant_pids,
                read_only_ranking_scores=scores_meta,
                listing_purpose=resolved_purpose,
                settings=cfg,
                retriever=rag_retriever,
                llm_client=llm_client,
                encoder=encoder,
            )
            answer_text = rag_out.guarded_answer.answer_text
            citations = _citations_from_rag(rag_out)
            grounding_meta = _grounding_from_rag(rag_out)
        else:
            answer_text = (
                "No properties in the demo dataset matched all explicit hard constraints "
                "(including your maximum budget)."
            )
            grounding_meta = GroundingMetadataResponse(
                guard_status="abstained",
                citation_validation="valid",
                fallback_used=False,
                abstained=True,
            )
        if resolved_purpose == "rent":
            suggestions = [
                "Which of these are furnished?",
                "Can I pay quarterly?",
                "Which one supports a 12-month lease?",
            ]
        else:
            suggestions = [
                "Why is the first one ranked highest?",
                "Compare the top two options.",
                "Does the first one have metro access?",
            ]

    elif intent == "comparison":
        compare_ids = resolved_pids if len(resolved_pids) >= 2 else context_pids[:2]
        if len(compare_ids) < 2:
            answer_text = (
                "Please specify or select at least two properties to compare side by side."
            )
            grounding_meta = GroundingMetadataResponse(
                guard_status="abstained",
                citation_validation="valid",
                fallback_used=False,
                abstained=True,
            )
        else:
            cmp_res = compare_properties(db, compare_ids[:4], search_id=search_id)
            relevant_pids = [p.id for p in cmp_res.properties]
            rows = list(
                db.scalars(select(Property).where(Property.id.in_(relevant_pids))).all()
            )
            by_id = {r.id: r for r in rows}
            if rows and rows[0].listing_purpose in ("buy", "rent"):
                resolved_purpose = rows[0].listing_purpose  # type: ignore[assignment]
            rag_out = run_grounded_rag(
                question=message,
                db=db,
                property_ids=relevant_pids,
                source_types=["property_facts", "property_story"],
                read_only_ranking_scores=ranking_scores or None,
                listing_purpose=resolved_purpose,
                settings=cfg,
                retriever=rag_retriever,
                llm_client=llm_client,
                encoder=encoder,
            )
            answer_text = f"{cmp_res.verdict} {rag_out.guarded_answer.answer_text}".strip()
            citations = _citations_from_rag(rag_out)
            grounding_meta = _grounding_from_rag(rag_out)
            extra_data["comparison"] = cmp_res.model_dump()
            property_cards = [
                PropertyResponse.model_validate(by_id[pid])
                for pid in relevant_pids
                if pid in by_id
            ]
        suggestions = (
            [
                "Which of these has the lowest monthly rent?",
                "What lease durations do they support?",
            ]
            if resolved_purpose == "rent"
            else [
                "Tell me more about the first one's neighborhood.",
                "How is gross rental yield calculated?",
            ]
        )

    elif intent in ("property_question", "follow_up", "ranking_explanation"):
        if used_pronoun_or_ordinal and not resolved_pids:
            answer_text = (
                "I could not identify which property you are referring to from your session "
                "history. Please mention a property ID or run a search first."
            )
            grounding_meta = GroundingMetadataResponse(
                guard_status="abstained",
                citation_validation="valid",
                fallback_used=False,
                abstained=True,
            )
        else:
            target_pids = resolved_pids or (
                context_pids[:1] if intent == "ranking_explanation" else []
            )
            # Prevent silent switching of session listing purpose on implicit follow-ups
            if used_pronoun_or_ordinal and session_purpose is not None and target_pids:
                has_buy_cue, has_rent_cue = detect_query_purpose_cues(message)
                if (session_purpose == "rent" and has_buy_cue and not has_rent_cue) or (
                    session_purpose == "buy" and has_rent_cue and not has_buy_cue
                ):
                    resolved_purpose = session_purpose

            if not target_pids and not communities:
                # General non-scoped RAG attempt (strict threshold & purpose isolation enabled)
                rag_out = run_grounded_rag(
                    question=message,
                    db=db,
                    listing_purpose=resolved_purpose,
                    settings=cfg,
                    retriever=rag_retriever,
                    llm_client=llm_client,
                    encoder=encoder,
                )
            else:
                src_types = (
                    ["property_facts", "kb_method", "property_story"]
                    if intent == "ranking_explanation"
                    else None
                )
                rag_out = run_grounded_rag(
                    question=message,
                    db=db,
                    property_ids=target_pids or None,
                    communities=communities or None,
                    source_types=src_types,
                    read_only_ranking_scores=ranking_scores or None,
                    listing_purpose=resolved_purpose,
                    settings=cfg,
                    retriever=rag_retriever,
                    llm_client=llm_client,
                    encoder=encoder,
                )

            if resolved_purpose is None and rag_out.context_pack.listing_purpose is not None:
                resolved_purpose = rag_out.context_pack.listing_purpose

            answer_text = rag_out.guarded_answer.answer_text
            citations = _citations_from_rag(rag_out)
            grounding_meta = _grounding_from_rag(rag_out)
            relevant_pids = list(rag_out.guarded_answer.referenced_property_ids) or target_pids
            if relevant_pids:
                rows = list(
                    db.scalars(select(Property).where(Property.id.in_(relevant_pids))).all()
                )
                by_id = {r.id: r for r in rows}
                property_cards = [
                    PropertyResponse.model_validate(by_id[pid])
                    for pid in relevant_pids
                    if pid in by_id
                ]
        suggestions = (
            [
                "What is the annual rent and payment frequency?",
                "Compare the top two rental options.",
            ]
            if resolved_purpose == "rent"
            else [
                "Compare this with another property.",
                "What are the service charges and estimated net yield?",
            ]
        )

    elif intent == "community_question":
        rag_out = run_grounded_rag(
            question=message,
            db=db,
            communities=communities,
            source_types=["area_guide"],
            listing_purpose=resolved_purpose,
            settings=cfg,
            retriever=rag_retriever,
            llm_client=llm_client,
            encoder=encoder,
        )
        answer_text = rag_out.guarded_answer.answer_text
        citations = _citations_from_rag(rag_out)
        grounding_meta = _grounding_from_rag(rag_out)
        suggestions = [
            f"Find properties in {communities[0]} under 2M AED.",
            f"Show me rental properties in {communities[0]}.",
        ]

    else:  # methodology_question
        rag_out = run_grounded_rag(
            question=message,
            db=db,
            source_types=["kb_method"],
            settings=cfg,
            retriever=rag_retriever,
            llm_client=llm_client,
            encoder=encoder,
        )
        answer_text = rag_out.guarded_answer.answer_text
        citations = _citations_from_rag(rag_out)
        grounding_meta = _grounding_from_rag(rag_out)
        suggestions = [
            "How does constraint relaxation work?",
            "Find a high-yield apartment under 1.5M AED.",
        ]

    turn = AssistantTurn(
        session_id=clean_session_id,
        user_message=message,
        intent=intent,
        response_text=answer_text,
        source_ids=[c.chunk_id for c in citations],
        relevant_property_ids=relevant_pids,
        active_search_id=search_id,
        grounding_metadata=grounding_meta.model_dump(),
    )
    db.add(turn)
    db.commit()
    db.refresh(turn)

    return AssistantChatResponse(
        session_id=clean_session_id,
        turn_id=turn.id,
        intent=intent,
        answer=answer_text,
        citations=citations,
        referenced_property_ids=relevant_pids,
        property_cards=property_cards,
        follow_up_suggestions=suggestions,
        grounding_metadata=grounding_meta,
        active_search_id=search_id,
        listing_purpose=resolved_purpose,
        extra_data=extra_data,
    )


def get_chunk_source(
    db: Session,
    chunk_id: str,
    session_id: str | None = None,
) -> ChunkSourceResponse:
    """Retrieve a knowledge-base chunk by safe identifier for citation inspection."""
    if session_id is not None and session_id.strip():
        _validate_session_uuid(session_id)

    cleaned_id = chunk_id.strip()
    if not _SAFE_CHUNK_ID_RE.match(cleaned_id):
        raise AppException(
            message="Invalid chunk_id format.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            error_code="INVALID_CHUNK_ID",
        )

    chunk = db.get(Chunk, cleaned_id)
    if chunk is None:
        raise AppException(
            message=f"Source chunk '{cleaned_id}' was not found.",
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="CHUNK_NOT_FOUND",
        )

    prop_purpose: Literal["buy", "rent"] | None = None
    if chunk.property_id:
        prop = db.get(Property, chunk.property_id)
        if prop is not None and prop.listing_purpose in ("buy", "rent"):
            prop_purpose = prop.listing_purpose  # type: ignore[assignment]

    return ChunkSourceResponse(
        chunk_id=chunk.chunk_id,
        source_type=chunk.source_type,
        source_id=chunk.source_id,
        title=chunk.title,
        content=chunk.content,
        property_id=chunk.property_id,
        community=chunk.community,
        listing_purpose=prop_purpose,
        token_estimate=chunk.token_estimate,
        dataset_version=chunk.dataset_version,
    )
