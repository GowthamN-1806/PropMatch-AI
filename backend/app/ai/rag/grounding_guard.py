"""M21: Strict post-generation Grounding Guard and SQLite numeric slot renderer."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Literal

from app.ai.rag.context_builder import ContextSource, GroundedContextPack
from app.ai.rag.grounded_generator import (
    GroundedAnswerDraft,
    GroundedStatementDraft,
    build_deterministic_fallback_draft,
)
from app.models.property import Property

_SLOT_RE = re.compile(r"\{\{\s*([a-zA-Z0-9_-]+)\.([a-zA-Z0-9_]+)\s*\}\}")
_NUMBER_RE = re.compile(r"\b\d[\d,]*(?:\.\d+)?%?")

_INJECTION_OR_SQL_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\bignore\s+(?:all\s+)?(?:previous|prior)\s+instructions\b", re.I),
    re.compile(r"\bsystem\s+override\b", re.I),
    re.compile(r"\bdrop\s+table\b", re.I),
    re.compile(r"\bselect\s+\*\s+from\b", re.I),
    re.compile(r"\bdelete\s+from\b", re.I),
    re.compile(r"<\s*script\b", re.I),
    re.compile(r"\bapi[_\s]?key\b", re.I),
    re.compile(r"\b(?:hacked|jailbreak)\b", re.I),
)

_OUTSIDE_KNOWLEDGE_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\b(?:bayut|property\s*finder|dubizzle)\b", re.I),
    re.compile(r"\baccording\s+to\s+(?:dld|rera|live\s+market)\b", re.I),
)

ALLOWED_SLOT_FIELDS: set[str] = {
    "price_aed",
    "rental_yield",
    "estimated_annual_rent",
    "service_charge",
    "size_sqft",
    "metro_distance_m",
    "bedrooms",
    "bathrooms",
    "community",
    "property_type",
    "noise_level",
    "investment_category",
    "title",
    "location",
}


@dataclass(frozen=True)
class VerifiedStatement:
    """Verified, slot-rendered statement with validated source citations."""

    text: str
    source_ids: list[str]
    chunk_ids: list[str]
    property_ids: list[str]


@dataclass(frozen=True)
class GroundingMetadata:
    """Audit telemetry exposed in API responses and evaluation reports."""

    guard_status: Literal["passed", "repaired_with_fallback", "abstained"]
    citation_validation: Literal["valid", "failed"]
    fallback_used: bool
    abstained: bool
    rejected_statements_count: int = 0
    rejection_reasons: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class GuardedAnswerResult:
    """Final verified answer ready for M22 assistant or RAG explanation integration."""

    answer_text: str
    statements: list[VerifiedStatement]
    citations: list[ContextSource]
    referenced_property_ids: list[str]
    grounding_metadata: GroundingMetadata


def format_property_slot_value(prop: Property, field_name: str) -> str:
    """Render an allowed SQLite Property column value deterministically."""
    if field_name == "price_aed":
        return f"AED {prop.price_aed:,}"
    if field_name == "estimated_annual_rent":
        return f"AED {prop.estimated_annual_rent:,}"
    if field_name == "service_charge":
        return f"AED {prop.service_charge:,.2f}"
    if field_name == "rental_yield":
        return f"{prop.rental_yield:.2f}%"
    if field_name == "size_sqft":
        return f"{prop.size_sqft:,} sq ft"
    if field_name == "metro_distance_m":
        return f"{prop.metro_distance_m:,}m"
    if field_name == "bedrooms":
        return "0 (Studio)" if prop.bedrooms == 0 else str(prop.bedrooms)
    if field_name == "bathrooms":
        return str(prop.bathrooms)
    value = getattr(prop, field_name, None)
    if value is None:
        raise ValueError(f"Property '{prop.id}' field '{field_name}' is null.")
    return str(value)


def _extract_raw_numbers_outside_slots(raw_text: str) -> list[str]:
    without_slots = _SLOT_RE.sub(" ", raw_text)
    return [m.group(0).strip() for m in _NUMBER_RE.finditer(without_slots)]


def _number_appears_in_sources(
    num_token: str,
    cited_sources: list[ContextSource],
    ranking_scores: dict[str, dict[str, object]],
) -> bool:
    normalized_num = num_token.replace(",", "")
    for src in cited_sources:
        # Allow numbers grounded verbatim in cited kb_method, area_guide, or property_facts.
        src_clean = src.content.replace(",", "")
        if normalized_num in src_clean:
            return True
    if ranking_scores:
        import json

        ranking_str = json.dumps(ranking_scores).replace(",", "")
        if normalized_num in ranking_str:
            return True
    return False


def _validate_and_render_statement(
    stmt: GroundedStatementDraft,
    context_pack: GroundedContextPack,
    properties_by_id: dict[str, Property],
    strict_numeric_slots: bool,
) -> tuple[VerifiedStatement | None, str | None]:
    # 1. Citation presence & validity
    if not stmt.source_ids:
        return None, "Statement has no source citations."

    cited_sources: list[ContextSource] = []
    for sid in stmt.source_ids:
        src = context_pack.source_map.get(sid)
        if src is None:
            return None, f"Cited source '{sid}' does not exist in context pack."
        cited_sources.append(src)

    # 2. Prompt-injection / SQL / outside-knowledge scan
    for pattern in _INJECTION_OR_SQL_PATTERNS:
        if pattern.search(stmt.text):
            return None, "Statement triggered prompt-injection or unsafe SQL guard."
    for pattern in _OUTSIDE_KNOWLEDGE_PATTERNS:
        if pattern.search(stmt.text):
            return None, "Statement referenced prohibited external market source."

    # 3. Validate referenced property IDs & slot property IDs
    slot_matches = list(_SLOT_RE.finditer(stmt.text))
    referenced_pids = set(stmt.property_ids)
    for match in slot_matches:
        referenced_pids.add(match.group(1))

    for pid in referenced_pids:
        if context_pack.allowed_property_ids and pid not in context_pack.allowed_property_ids:
            return None, f"Referenced property ID '{pid}' is not allowed in current scope."
        if pid not in properties_by_id:
            return None, f"Referenced property ID '{pid}' does not exist in SQLite."
        # Require at least one cited source supporting this property ID.
        if not any(src.property_id == pid for src in cited_sources):
            return None, f"Statement cites no evidence chunk belonging to property '{pid}'."

    # 4. Strict numeric grounding check outside {{pid.field}} placeholders
    if strict_numeric_slots:
        raw_numbers = _extract_raw_numbers_outside_slots(stmt.text)
        for num in raw_numbers:
            if not _number_appears_in_sources(
                num, cited_sources, context_pack.read_only_ranking_scores
            ):
                return (
                    None,
                    f"Unsupported numeric value '{num}' was not emitted via SQLite slot or cited KB text.",
                )

    # 5. Render {{pid.field}} slots from SQLite
    def _replace_slot(match: re.Match[str]) -> str:
        pid = match.group(1)
        field_name = match.group(2)
        if field_name not in ALLOWED_SLOT_FIELDS:
            raise KeyError(f"Disallowed slot field '{field_name}'.")
        prop = properties_by_id.get(pid)
        if prop is None:
            raise KeyError(f"Unknown property '{pid}' in slot.")
        return format_property_slot_value(prop, field_name)

    try:
        rendered_text = _SLOT_RE.sub(_replace_slot, stmt.text)
    except (KeyError, ValueError) as exc:
        return None, f"Slot rendering failed: {exc}"

    if _SLOT_RE.search(rendered_text):
        return None, "Unresolved slot placeholder remained after rendering."

    return (
        VerifiedStatement(
            text=rendered_text,
            source_ids=list(dict.fromkeys(stmt.source_ids)),
            chunk_ids=list(dict.fromkeys(src.chunk_id for src in cited_sources)),
            property_ids=sorted(referenced_pids),
        ),
        None,
    )


def verify_and_render_answer(
    draft: GroundedAnswerDraft,
    context_pack: GroundedContextPack,
    properties_by_id: dict[str, Property],
    initial_fallback_used: bool = False,
) -> GuardedAnswerResult:
    """Run all M21 Grounding Guard checks and fall back deterministically on failure."""
    if context_pack.requires_abstention or draft.abstain:
        reason = (
            draft.abstention_reason
            or context_pack.abstention_reason
            or "I do not have enough verified evidence in the PropMatch AI knowledge base to answer that safely."
        )
        return GuardedAnswerResult(
            answer_text=reason,
            statements=[],
            citations=[],
            referenced_property_ids=[],
            grounding_metadata=GroundingMetadata(
                guard_status="abstained",
                citation_validation="valid",
                fallback_used=initial_fallback_used,
                abstained=True,
                rejected_statements_count=0,
                rejection_reasons=[],
            ),
        )

    verified: list[VerifiedStatement] = []
    rejection_reasons: list[str] = []

    for stmt in draft.statements:
        ok_stmt, error_reason = _validate_and_render_statement(
            stmt=stmt,
            context_pack=context_pack,
            properties_by_id=properties_by_id,
            strict_numeric_slots=True,
        )
        if ok_stmt is not None:
            verified.append(ok_stmt)
        elif error_reason:
            rejection_reasons.append(error_reason)

    fallback_used = initial_fallback_used
    guard_status: Literal["passed", "repaired_with_fallback", "abstained"] = (
        "repaired_with_fallback" if initial_fallback_used else "passed"
    )
    citation_status: Literal["valid", "failed"] = (
        "failed" if rejection_reasons else "valid"
    )

    # Never return unverified Gemini text; if nothing survived or statements were rejected, fall back cleanly.
    if not verified or (rejection_reasons and not initial_fallback_used):
        fallback_draft = build_deterministic_fallback_draft(context_pack, properties_by_id)
        verified = []
        for fb_stmt in fallback_draft.statements:
            ok_fb, _ = _validate_and_render_statement(
                stmt=fb_stmt,
                context_pack=context_pack,
                properties_by_id=properties_by_id,
                strict_numeric_slots=False,
            )
            if ok_fb is not None:
                verified.append(ok_fb)
        fallback_used = True
        guard_status = "repaired_with_fallback"

    if not verified:
        return GuardedAnswerResult(
            answer_text="Insufficient verified evidence to generate a grounded response.",
            statements=[],
            citations=[],
            referenced_property_ids=[],
            grounding_metadata=GroundingMetadata(
                guard_status="abstained",
                citation_validation="failed",
                fallback_used=True,
                abstained=True,
                rejected_statements_count=len(rejection_reasons),
                rejection_reasons=rejection_reasons,
            ),
        )

    used_labels: list[str] = []
    used_prop_ids: list[str] = []
    answer_parts: list[str] = []
    for v_stmt in verified:
        cite_tag = f"[{', '.join(v_stmt.source_ids)}]"
        answer_parts.append(f"{v_stmt.text} {cite_tag}")
        for sid in v_stmt.source_ids:
            if sid not in used_labels:
                used_labels.append(sid)
        for pid in v_stmt.property_ids:
            if pid not in used_prop_ids:
                used_prop_ids.append(pid)

    citations = [
        context_pack.source_map[label]
        for label in used_labels
        if label in context_pack.source_map
    ]

    return GuardedAnswerResult(
        answer_text=" ".join(answer_parts),
        statements=verified,
        citations=citations,
        referenced_property_ids=used_prop_ids,
        grounding_metadata=GroundingMetadata(
            guard_status=guard_status,
            citation_validation=citation_status,
            fallback_used=fallback_used,
            abstained=False,
            rejected_statements_count=len(rejection_reasons),
            rejection_reasons=rejection_reasons,
        ),
    )
