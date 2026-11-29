"""M18: Separate scoped RAG retriever operating exclusively on chunk.faiss."""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any, Literal

import faiss
from fastapi import status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.embeddings.embedding_service import (
    EmbeddingUnavailableError,
    TextEncoderProtocol,
    _ensure_normalized_float32,
    get_default_encoder,
)
from app.ai.extraction.validator import detect_query_purpose_cues
from app.ai.rag.chunk_index_manager import (
    build_rag_chunk_index,
    check_chunk_index_status,
)
from app.core.config import Settings, get_settings
from app.core.exceptions import AppException
from app.models.chunk import Chunk
from app.models.property import Property

DEFAULT_TYPE_QUOTAS: dict[str, int] = {
    "property_facts": 6,
    "property_story": 3,
    "area_guide": 3,
    "kb_method": 4,
}


@dataclass(frozen=True)
class RetrievedChunk:
    """A retrieved knowledge chunk with cosine similarity and scoping provenance."""

    chunk: Chunk
    cosine_similarity: float
    is_forced: bool = False


@dataclass
class RAGRetrievalResult:
    """Output of M18 scoped RAG retrieval including abstention and audit metadata."""

    question: str
    chunks: list[RetrievedChunk]
    forced_chunk_ids: list[str] = field(default_factory=list)
    applied_scopes: dict[str, Any] = field(default_factory=dict)
    threshold_decisions: dict[str, Any] = field(default_factory=dict)
    requires_abstention: bool = False
    abstention_reason: str | None = None
    listing_purpose: Literal["buy", "rent"] | None = None


class RagChunkRetriever:
    """Dedicated FAISS IndexFlatIP retriever for knowledge-base chunks (separate from property.faiss)."""

    def __init__(
        self,
        settings: Settings | None = None,
        encoder: TextEncoderProtocol | None = None,
    ) -> None:
        self._settings = settings or get_settings()
        self._encoder = encoder
        self._index: faiss.Index | None = None
        self._chunk_ids: list[str] = []
        self._loaded_kb_hash: str | None = None
        self._last_status_check_ts: float = 0.0

    def _get_encoder(self) -> TextEncoderProtocol:
        return self._encoder or get_default_encoder()

    def load_index(
        self,
        db: Session | None = None,
        auto_build_if_stale: bool = True,
        force_check: bool = False,
    ) -> None:
        """Load chunk.faiss and chunk_ids.json, rebuilding if missing or stale."""
        now_ts = time.monotonic()
        if (
            self._index is not None
            and not force_check
            and (now_ts - self._last_status_check_ts) < 30.0
        ):
            return

        if db is not None:
            status_info = check_chunk_index_status(db, settings=self._settings)
            self._last_status_check_ts = now_ts
            if not status_info.is_ready:
                if not auto_build_if_stale:
                    raise AppException(
                        message=status_info.reason or "RAG chunk index is not ready.",
                        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                        error_code="CHUNK_INDEX_NOT_READY",
                    )
                build_rag_chunk_index(
                    db=db,
                    force=True,
                    rebuild_kb=status_info.expected_chunk_count == 0,
                    encoder=self._get_encoder(),
                    settings=self._settings,
                )
            elif (
                self._index is not None
                and self._loaded_kb_hash == status_info.expected_kb_hash
            ):
                return

        faiss_path = self._settings.chunk_faiss_path
        ids_path = self._settings.chunk_ids_path
        manifest_path = self._settings.chunk_manifest_path

        if not (faiss_path.exists() and ids_path.exists() and manifest_path.exists()):
            raise AppException(
                message="RAG chunk index files were not found. Run scripts/build_rag_index.py.",
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                error_code="CHUNK_INDEX_NOT_FOUND",
            )

        chunk_ids = json.loads(ids_path.read_text(encoding="utf-8"))
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        index = faiss.read_index(str(faiss_path))

        if index.ntotal != len(chunk_ids):
            raise AppException(
                message="chunk.faiss size does not match chunk_ids.json length.",
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                error_code="CHUNK_INDEX_CORRUPTED",
            )

        self._index = index
        self._chunk_ids = list(chunk_ids)
        self._loaded_kb_hash = str(manifest.get("kb_content_hash", ""))

    def retrieve(
        self,
        question: str,
        db: Session,
        property_ids: list[str] | None = None,
        communities: list[str] | None = None,
        source_types: list[str] | None = None,
        top_k: int | None = None,
        similarity_threshold: float | None = None,
        quotas: dict[str, int] | None = None,
        listing_purpose: Literal["buy", "rent"] | None = None,
    ) -> RAGRetrievalResult:
        """Execute purpose-aware, scoped semantic retrieval with mandatory property_facts inclusion."""
        cfg = self._settings
        effective_top_k = top_k if top_k is not None else cfg.RAG_TOP_K
        effective_threshold = (
            similarity_threshold
            if similarity_threshold is not None
            else cfg.RAG_SIMILARITY_THRESHOLD
        )
        effective_quotas = dict(DEFAULT_TYPE_QUOTAS)
        if quotas:
            effective_quotas.update(quotas)

        clean_prop_ids = [pid.strip() for pid in (property_ids or []) if pid and pid.strip()]
        clean_communities = [c.strip() for c in (communities or []) if c and c.strip()]
        clean_types = [t.strip() for t in (source_types or []) if t and t.strip()]

        applied_scopes = {
            "property_ids": clean_prop_ids,
            "communities": clean_communities,
            "source_types": clean_types,
            "listing_purpose": listing_purpose,
            "top_k": effective_top_k,
            "similarity_threshold": effective_threshold,
            "quotas": effective_quotas,
        }

        self.load_index(db=db, auto_build_if_stale=True)
        assert self._index is not None

        all_chunks = {
            chunk.chunk_id: chunk
            for chunk in db.scalars(select(Chunk)).all()
        }
        prop_purpose_by_id: dict[str, Literal["buy", "rent"]] = {
            str(pid): ("rent" if str(lp) == "rent" else "buy")
            for pid, lp in db.execute(select(Property.id, Property.listing_purpose)).all()
        }

        # Validate requested property IDs against stored chunks.
        forced_fact_chunks: list[Chunk] = []
        valid_prop_id_set: set[str] = set()
        inferred_communities: set[str] = set(c.lower() for c in clean_communities)

        if clean_prop_ids:
            for chunk in all_chunks.values():
                if chunk.property_id in clean_prop_ids:
                    valid_prop_id_set.add(chunk.property_id)
                    if chunk.community:
                        inferred_communities.add(chunk.community.lower())
                    if chunk.source_type == "property_facts":
                        forced_fact_chunks.append(chunk)

            if not valid_prop_id_set:
                return RAGRetrievalResult(
                    question=question,
                    chunks=[],
                    forced_chunk_ids=[],
                    applied_scopes=applied_scopes,
                    threshold_decisions={
                        "total_indexed": self._index.ntotal,
                        "passed_threshold": 0,
                        "rejected_below_threshold": 0,
                        "forced_count": 0,
                    },
                    requires_abstention=True,
                    abstention_reason="Requested property ID(s) were not found in the knowledge base.",
                    listing_purpose=listing_purpose,
                )

        # Resolve effective listing_purpose while preventing silent Buy/Rent evidence mixing.
        effective_purpose: Literal["buy", "rent"] | None = listing_purpose
        if clean_prop_ids:
            scoped_purposes = {
                prop_purpose_by_id[pid]
                for pid in valid_prop_id_set
                if pid in prop_purpose_by_id
            }
            if len(scoped_purposes) > 1:
                return RAGRetrievalResult(
                    question=question,
                    chunks=[],
                    forced_chunk_ids=[],
                    applied_scopes=applied_scopes,
                    threshold_decisions={
                        "total_indexed": self._index.ntotal,
                        "passed_threshold": 0,
                        "rejected_below_threshold": 0,
                        "forced_count": 0,
                    },
                    requires_abstention=True,
                    abstention_reason=(
                        "Cannot mix Buy and Rent property evidence in a single grounded retrieval. "
                        "Please specify properties from either Buy or Rent listings."
                    ),
                    listing_purpose=listing_purpose,
                )
            if scoped_purposes:
                inferred_prop_purpose = next(iter(scoped_purposes))
                if effective_purpose is not None and effective_purpose != inferred_prop_purpose:
                    return RAGRetrievalResult(
                        question=question,
                        chunks=[],
                        forced_chunk_ids=[],
                        applied_scopes=applied_scopes,
                        threshold_decisions={
                            "total_indexed": self._index.ntotal,
                            "passed_threshold": 0,
                            "rejected_below_threshold": 0,
                            "forced_count": 0,
                        },
                        requires_abstention=True,
                        abstention_reason=(
                            f"Requested property IDs belong to '{inferred_prop_purpose}' listings, "
                            f"which conflicts with listing_purpose='{effective_purpose}'."
                        ),
                        listing_purpose=effective_purpose,
                    )
                effective_purpose = inferred_prop_purpose
        elif effective_purpose is None:
            shared_only = bool(clean_types) and set(clean_types) <= {"area_guide", "kb_method"}
            if not shared_only:
                has_buy_cue, has_rent_cue = detect_query_purpose_cues(question)
                if has_buy_cue and has_rent_cue:
                    return RAGRetrievalResult(
                        question=question,
                        chunks=[],
                        forced_chunk_ids=[],
                        applied_scopes=applied_scopes,
                        threshold_decisions={
                            "total_indexed": self._index.ntotal,
                            "passed_threshold": 0,
                            "rejected_below_threshold": 0,
                            "forced_count": 0,
                        },
                        requires_abstention=True,
                        abstention_reason=(
                            "Your question references both buying and renting. "
                            "Please clarify whether you are asking about Buy or Rent properties."
                        ),
                        listing_purpose=None,
                    )
                if has_rent_cue:
                    effective_purpose = "rent"
                elif has_buy_cue:
                    effective_purpose = "buy"

        applied_scopes["listing_purpose"] = effective_purpose

        # Embed question and search chunk.faiss
        similarity_by_id: dict[str, float] = {}
        ordered_hits: list[tuple[Chunk, float]] = []
        try:
            query_vec = _ensure_normalized_float32(
                self._get_encoder().encode([question], batch_size=1)
            )
            scores, indices = self._index.search(query_vec, self._index.ntotal)
            for raw_score, idx in zip(scores[0], indices[0], strict=True):
                if idx < 0 or idx >= len(self._chunk_ids):
                    continue
                cid = self._chunk_ids[idx]
                chunk = all_chunks.get(cid)
                if chunk is None:
                    continue
                sim = round(float(raw_score), 6)
                similarity_by_id[cid] = sim
                ordered_hits.append((chunk, sim))
        except EmbeddingUnavailableError:
            if not forced_fact_chunks:
                return RAGRetrievalResult(
                    question=question,
                    chunks=[],
                    forced_chunk_ids=[],
                    applied_scopes=applied_scopes,
                    threshold_decisions={
                        "total_indexed": self._index.ntotal,
                        "passed_threshold": 0,
                        "rejected_below_threshold": 0,
                        "forced_count": 0,
                    },
                    requires_abstention=True,
                    abstention_reason=(
                        "Semantic embedding service is unavailable (HF_TOKEN missing or inference API unreachable); "
                        "cannot perform open-ended knowledge base search."
                    ),
                    listing_purpose=effective_purpose,
                )

        # Order forced property_facts deterministically (by requested property_ids order, then chunk_id)
        prop_order = {pid: i for i, pid in enumerate(clean_prop_ids)}
        forced_fact_chunks.sort(
            key=lambda c: (prop_order.get(c.property_id or "", 999), c.chunk_id)
        )

        # Filter forced facts if source_types explicitly excluded property_facts?
        # Requirement: "When answering questions about specific properties, include their property_facts chunks regardless of semantic similarity."
        forced_ids = {c.chunk_id for c in forced_fact_chunks}
        selected: list[RetrievedChunk] = [
            RetrievedChunk(
                chunk=chunk,
                cosine_similarity=similarity_by_id.get(chunk.chunk_id, 0.0),
                is_forced=True,
            )
            for chunk in forced_fact_chunks
        ]

        type_counts: dict[str, int] = {}
        for item in selected:
            st = item.chunk.source_type
            type_counts[st] = type_counts.get(st, 0) + 1

        passed_threshold_count = 0
        rejected_below_threshold = 0
        allowed_comm_lower = inferred_communities

        for chunk, sim in ordered_hits:
            if chunk.chunk_id in forced_ids:
                continue

            # Apply source_types scope
            if clean_types and chunk.source_type not in clean_types:
                continue

            # Exclude Buy-investment methodology formulas during rental property queries unless explicitly requested
            if (
                effective_purpose == "rent"
                and chunk.source_type == "kb_method"
                and "kb_method" not in clean_types
            ):
                continue

            # Enforce strict Buy/Rent isolation on property chunks
            if chunk.source_type in ("property_facts", "property_story") and chunk.property_id:
                chunk_purpose = prop_purpose_by_id.get(chunk.property_id)
                if effective_purpose is not None and chunk_purpose != effective_purpose:
                    continue

            # Never allow scoped retrieval to introduce unrelated property facts or stories
            if clean_prop_ids:
                if chunk.source_type in ("property_facts", "property_story"):
                    if chunk.property_id not in valid_prop_id_set:
                        continue
                elif chunk.source_type == "area_guide":
                    if not chunk.community or chunk.community.lower() not in allowed_comm_lower:
                        continue
            elif clean_communities:
                if chunk.source_type in ("property_facts", "property_story", "area_guide"):
                    if not chunk.community or chunk.community.lower() not in allowed_comm_lower:
                        continue

            if sim < effective_threshold:
                rejected_below_threshold += 1
                continue

            passed_threshold_count += 1

            quota_limit = effective_quotas.get(chunk.source_type, effective_top_k)
            if type_counts.get(chunk.source_type, 0) >= quota_limit:
                continue

            # Reserve capacity while honoring top_k for non-forced + forced
            if len(selected) >= max(effective_top_k, len(forced_fact_chunks) + 2):
                break

            selected.append(
                RetrievedChunk(
                    chunk=chunk,
                    cosine_similarity=sim,
                    is_forced=False,
                )
            )
            type_counts[chunk.source_type] = type_counts.get(chunk.source_type, 0) + 1

        # Ambiguous unscoped property retrieval: prevent silent Buy/Rent property fact mixing.
        if effective_purpose is None and not clean_prop_ids:
            prop_purposes_selected = {
                prop_purpose_by_id[item.chunk.property_id]
                for item in selected
                if item.chunk.property_id and item.chunk.property_id in prop_purpose_by_id
            }
            if len(prop_purposes_selected) > 1:
                non_prop_selected = [
                    item
                    for item in selected
                    if item.chunk.source_type not in ("property_facts", "property_story")
                ]
                if non_prop_selected:
                    selected = non_prop_selected
                else:
                    return RAGRetrievalResult(
                        question=question,
                        chunks=[],
                        forced_chunk_ids=[],
                        applied_scopes=applied_scopes,
                        threshold_decisions={
                            "total_indexed": self._index.ntotal,
                            "passed_threshold": passed_threshold_count,
                            "rejected_below_threshold": rejected_below_threshold,
                            "forced_count": 0,
                        },
                        requires_abstention=True,
                        abstention_reason=(
                            "Your question could match both Buy and Rent listings. "
                            "Please clarify whether you mean Buy or Rent properties."
                        ),
                        listing_purpose=None,
                    )

        requires_abstention = len(selected) == 0
        abstention_reason: str | None = None
        if requires_abstention:
            abstention_reason = (
                "Insufficient evidence in the PropMatch AI knowledge base above the "
                f"similarity threshold ({effective_threshold})."
            )

        return RAGRetrievalResult(
            question=question,
            chunks=selected,
            forced_chunk_ids=[c.chunk_id for c in forced_fact_chunks],
            applied_scopes=applied_scopes,
            threshold_decisions={
                "total_indexed": self._index.ntotal,
                "passed_threshold": passed_threshold_count,
                "rejected_below_threshold": rejected_below_threshold,
                "forced_count": len(forced_fact_chunks),
            },
            requires_abstention=requires_abstention,
            abstention_reason=abstention_reason,
            listing_purpose=effective_purpose,
        )


@lru_cache
def get_default_rag_retriever() -> RagChunkRetriever:
    """Return a cached RagChunkRetriever instance for default settings."""
    return RagChunkRetriever()
