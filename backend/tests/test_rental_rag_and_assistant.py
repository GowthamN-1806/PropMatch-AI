"""Stage 4 tests: Rental RAG knowledge base, retrieval scoping, grounding guard, and assistant."""

from __future__ import annotations

import hashlib
import re
import sys
import uuid
from collections.abc import Generator
from pathlib import Path

import faiss
import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session, sessionmaker

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from app.ai.embeddings.index_manager import build_property_embeddings_and_index
from app.ai.rag.chunk_index_manager import build_rag_chunk_index, check_chunk_index_status
from app.ai.rag.context_builder import GroundedContextPack, build_grounded_context
from app.ai.rag.grounded_generator import (
    GroundedAnswerDraft,
    GroundedAnswerGenerator,
    GroundedStatementDraft,
    get_default_grounded_generator,
)
from app.ai.rag.kb_builder import build_and_seed_knowledge_base
from app.ai.rag.rag_pipeline import run_grounded_rag
from app.ai.rag.rag_retriever import RagChunkRetriever, get_default_rag_retriever
from app.ai.retrieval.faiss_retriever import get_default_property_retriever
from app.core.config import Settings, get_settings
from app.db.init_db import init_db
from app.db.session import get_db
from app.main import app
from app.models import AssistantTurn, Chunk, Property
from generate_properties import generate_synthetic_properties
from generate_rentals import generate_synthetic_rentals
from seed_database import seed_properties_session, seed_rentals_session


class _DualRagTestEncoder:
    dim = 384

    def encode(self, texts: list[str], batch_size: int = 64) -> np.ndarray:  # noqa: ARG002
        vectors = np.zeros((len(texts), self.dim), dtype=np.float32)
        for row_idx, text in enumerate(texts):
            for token in re.findall(r"[a-z]+", text.lower()):
                digest = hashlib.sha256(token.encode("utf-8")).digest()
                bucket = int.from_bytes(digest[:2], "big") % self.dim
                sign = 1.0 if digest[2] % 2 == 0 else -1.0
                vectors[row_idx, bucket] += sign
            norm = float(np.linalg.norm(vectors[row_idx]))
            if norm > 0.0:
                vectors[row_idx] /= norm
            else:
                vectors[row_idx, 0] = 1.0
        return vectors.astype(np.float32)


class _RentalValidSlotClient:
    def generate(
        self,
        context_pack: GroundedContextPack,
        correction_instruction: str | None = None,  # noqa: ARG002
    ) -> GroundedAnswerDraft:
        src = context_pack.sources[0]
        pid = src.property_id
        assert pid is not None
        return GroundedAnswerDraft(
            statements=[
                GroundedStatementDraft(
                    text=(
                        f"{pid} has monthly rent {{{{{pid}.monthly_rent}}}}, "
                        f"annual rent {{{{{pid}.annual_rent}}}}, "
                        f"furnishing {{{{{pid}.furnishing_status}}}}, "
                        f"{{{{{pid}.lease_duration_type}}}} "
                        f"({{{{{pid}.minimum_lease_months}}}} to {{{{{pid}.maximum_lease_months}}}}), "
                        f"and payment frequency {{{{{pid}.payment_frequency}}}}."
                    ),
                    source_ids=[src.source_label],
                    property_ids=[pid],
                )
            ]
        )


class _FailingLlmClient:
    def generate(
        self,
        context_pack: GroundedContextPack,
        correction_instruction: str | None = None,
    ) -> GroundedAnswerDraft:
        del context_pack, correction_instruction
        raise RuntimeError("Simulated Gemini RAG outage")


class _ScriptedDraftClient:
    def __init__(self, draft: GroundedAnswerDraft) -> None:
        self._draft = draft

    def generate(
        self,
        context_pack: GroundedContextPack,
        correction_instruction: str | None = None,
    ) -> GroundedAnswerDraft:
        del context_pack, correction_instruction
        return self._draft


@pytest.fixture()
def dual_rag_env(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> Generator[tuple[Session, Settings, sessionmaker[Session]], None, None]:
    """Isolated SQLite DB (150 Buy + 150 Rent = 300 rows) + property.faiss (300) + chunk.faiss (672)."""
    db_path = tmp_path / "dual_rag.db"
    index_dir = tmp_path / "indexes"
    encoder = _DualRagTestEncoder()

    test_engine = create_engine(
        f"sqlite:///{db_path.as_posix()}",
        connect_args={"check_same_thread": False},
    )

    @event.listens_for(test_engine, "connect")
    def _enable_fk(dbapi_connection: object, _record: object) -> None:
        cursor = dbapi_connection.cursor()  # type: ignore[attr-defined]
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    TestingSessionLocal = sessionmaker(
        bind=test_engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
        class_=Session,
    )

    init_db(test_engine)
    buy_payload = generate_synthetic_properties()
    rent_payload = generate_synthetic_rentals()
    settings = Settings(
        GEMINI_API_KEY="",
        INDEX_DIR=index_dir,
        KNOWLEDGE_DIR=REPO_ROOT / "data" / "knowledge",
        PROCESSED_DIR=tmp_path / "processed",
        MIN_SQL_SURVIVORS=3,
    )

    get_default_property_retriever.cache_clear()
    get_default_rag_retriever.cache_clear()
    get_default_grounded_generator.cache_clear()
    get_settings.cache_clear()

    monkeypatch.setattr("app.services.hybrid_search_service.get_settings", lambda: settings)
    monkeypatch.setattr("app.services.assistant_service.get_settings", lambda: settings)
    monkeypatch.setattr("app.services.filtering_service.get_settings", lambda: settings)
    monkeypatch.setattr("app.ai.extraction.preference_service.get_settings", lambda: settings)
    monkeypatch.setattr("app.ai.rag.rag_pipeline.get_settings", lambda: settings)
    monkeypatch.setattr("app.ai.retrieval.faiss_retriever.get_settings", lambda: settings)
    monkeypatch.setattr("app.ai.rag.rag_retriever.get_settings", lambda: settings)
    monkeypatch.setattr("app.ai.embeddings.embedding_service.get_default_encoder", lambda: encoder)
    monkeypatch.setattr("app.ai.retrieval.faiss_retriever.get_default_encoder", lambda: encoder)
    monkeypatch.setattr("app.ai.rag.rag_retriever.get_default_encoder", lambda: encoder)
    monkeypatch.setattr("app.ai.embeddings.index_manager.get_default_encoder", lambda: encoder)

    with TestingSessionLocal() as session:
        seed_properties_session(session, buy_payload)
        seed_rentals_session(session, rent_payload)
        build_property_embeddings_and_index(
            db=session, force=True, encoder=encoder, settings=settings
        )
        build_and_seed_knowledge_base(db=session, settings=settings)
        build_rag_chunk_index(
            db=session, force=True, encoder=encoder, settings=settings
        )
        yield session, settings, TestingSessionLocal

    get_default_property_retriever.cache_clear()
    get_default_rag_retriever.cache_clear()
    get_default_grounded_generator.cache_clear()
    get_settings.cache_clear()
    test_engine.dispose()


# ---------------------------------------------------------------------------
# A. Rental Knowledge Base & Chunk Index Integrity
# ---------------------------------------------------------------------------


def test_rental_kb_chunk_generation_counts_and_idempotency(
    dual_rag_env: tuple[Session, Settings, sessionmaker[Session]],
) -> None:
    db, settings, _ = dual_rag_env

    # Verify chunk counts across Buy + Rent + Area Guides + Methodology
    res = build_and_seed_knowledge_base(db=db, settings=settings)
    assert res.inserted == 0
    assert res.updated == 0
    assert res.deleted == 0
    assert res.counts_by_type["property_facts"] == 300
    assert res.counts_by_type["property_story"] == 300
    assert res.counts_by_type["area_guide"] == 60
    assert res.counts_by_type["kb_method"] == 12
    assert res.total_chunks == 672

    # Rental chunks contain grounded fields + synthetic disclaimer
    rent_facts = db.get(Chunk, "prop:pm-rent-001#facts")
    rent_story = db.get(Chunk, "prop:pm-rent-001#story")
    buy_facts = db.get(Chunk, "prop:pm-dxb-001#facts")
    assert rent_facts is not None and rent_story is not None and buy_facts is not None
    assert "Listing Purpose: rent." in rent_facts.content
    assert "Monthly Rent: AED" in rent_facts.content
    assert "Annual Rent: AED" in rent_facts.content
    assert "Lease Duration Type:" in rent_facts.content
    assert "Furnishing Status:" in rent_facts.content
    assert "Payment Frequency:" in rent_facts.content
    assert "price_aed" not in rent_facts.content.lower()

    story_words = len(rent_story.content.split())
    assert 55 <= story_words <= 105
    assert "synthetic" in rent_story.content.lower()
    assert "rental" in rent_story.content.lower()

    # Separate indexes remain intact (300 property vectors, 672 chunk vectors)
    prop_idx = faiss.read_index(str(settings.property_faiss_path))
    chunk_idx = faiss.read_index(str(settings.chunk_faiss_path))
    assert prop_idx.ntotal == 300
    assert chunk_idx.ntotal == 672
    assert check_chunk_index_status(db, settings=settings).is_ready is True


# ---------------------------------------------------------------------------
# B. Purpose-Aware RAG Retrieval & Isolation
# ---------------------------------------------------------------------------


def test_rental_rag_retrieval_isolation_area_guides_and_ambiguity(
    dual_rag_env: tuple[Session, Settings, sessionmaker[Session]],
) -> None:
    db, settings, _ = dual_rag_env
    retriever = RagChunkRetriever(settings=settings, encoder=_DualRagTestEncoder())

    # 1. Rental question retrieves Rent property chunks & optional shared area_guide, zero Buy chunks
    rent_ret = retriever.retrieve(
        question="Furnished apartment to rent in Dubai Marina monthly rent and lease terms",
        db=db,
        listing_purpose="rent",
        similarity_threshold=0.05,
        top_k=8,
    )
    assert rent_ret.requires_abstention is False
    assert any(
        c.chunk.property_id and c.chunk.property_id.startswith("pm-rent-")
        for c in rent_ret.chunks
    )
    assert all(
        not (c.chunk.property_id and c.chunk.property_id.startswith("pm-dxb-"))
        for c in rent_ret.chunks
    )

    # 2. Buy question excludes Rent property chunks
    buy_ret = retriever.retrieve(
        question="Apartment to buy in Dubai Marina rental yield and price",
        db=db,
        listing_purpose="buy",
        similarity_threshold=0.05,
        top_k=8,
    )
    assert buy_ret.requires_abstention is False
    assert all(
        not (c.chunk.property_id and c.chunk.property_id.startswith("pm-rent-"))
        for c in buy_ret.chunks
    )

    # 3. Shared area guide works cleanly
    area_ret = retriever.retrieve(
        question="What is lifestyle like in Dubai Marina?",
        db=db,
        communities=["Dubai Marina"],
        source_types=["area_guide"],
        similarity_threshold=0.05,
    )
    assert area_ret.requires_abstention is False
    assert all(c.chunk.source_type == "area_guide" for c in area_ret.chunks)

    # 4. Mixed Buy + Rent property IDs abstain cleanly
    mixed_ids = retriever.retrieve(
        question="Compare pm-dxb-001 and pm-rent-001",
        db=db,
        property_ids=["pm-dxb-001", "pm-rent-001"],
    )
    assert mixed_ids.requires_abstention is True
    assert mixed_ids.chunks == []

    # 5. Conflicting Buy + Rent phrasing without IDs asks for clarification (abstains)
    mixed_query = retriever.retrieve(
        question="Should I buy or rent a property with monthly rent or mortgage?",
        db=db,
    )
    assert mixed_query.requires_abstention is True


# ---------------------------------------------------------------------------
# C & D. Grounded Generation & Rental Grounding Guard
# ---------------------------------------------------------------------------


def test_rental_grounded_generation_fallback_and_guard_protections(
    dual_rag_env: tuple[Session, Settings, sessionmaker[Session]],
) -> None:
    db, settings, _ = dual_rag_env
    encoder = _DualRagTestEncoder()
    rent_prop = db.get(Property, "pm-rent-001")
    assert rent_prop is not None

    # 1. Valid Gemini slot rendering for rental facts
    ok_res = run_grounded_rag(
        question="What are the rent, lease, furnishing, and payment terms of pm-rent-001?",
        db=db,
        property_ids=["pm-rent-001"],
        settings=settings,
        generator=GroundedAnswerGenerator(settings=settings, client=_RentalValidSlotClient()),
        encoder=encoder,
    )
    assert ok_res.guarded_answer.grounding_metadata.guard_status == "passed"
    assert ok_res.guarded_answer.grounding_metadata.citation_validation == "valid"
    assert f"AED {rent_prop.monthly_rent:,}/month" in ok_res.guarded_answer.answer_text
    assert f"AED {rent_prop.annual_rent:,}/year" in ok_res.guarded_answer.answer_text
    assert "prop:pm-rent-001#facts" in [c.chunk_id for c in ok_res.guarded_answer.citations]

    # 2. Gemini failure -> deterministic rental fallback works & passes guard
    fb_res = run_grounded_rag(
        question="Tell me the rent details of pm-rent-001.",
        db=db,
        property_ids=["pm-rent-001"],
        settings=settings,
        llm_client=_FailingLlmClient(),
        encoder=encoder,
    )
    assert fb_res.guarded_answer.grounding_metadata.guard_status == "repaired_with_fallback"
    assert fb_res.guarded_answer.grounding_metadata.fallback_used is True
    assert f"AED {rent_prop.monthly_rent:,}/month" in fb_res.guarded_answer.answer_text

    # 3. Guard blocks invalid rental property ID
    bad_pid = run_grounded_rag(
        question="Monthly rent of pm-rent-999?",
        db=db,
        property_ids=["pm-rent-999"],
        settings=settings,
        encoder=encoder,
    )
    assert bad_pid.guarded_answer.grounding_metadata.abstained is True

    # 4. Guard blocks monthly_rent slot mislabeled as annual rent (repaired by fallback)
    monthly_as_annual = _ScriptedDraftClient(
        GroundedAnswerDraft(
            statements=[
                GroundedStatementDraft(
                    text="pm-rent-001 has an annual rent of {{pm-rent-001.monthly_rent}} per year.",
                    source_ids=["S1"],
                    property_ids=["pm-rent-001"],
                )
            ]
        )
    )
    repaired_sub = run_grounded_rag(
        question="What is the annual rent of pm-rent-001?",
        db=db,
        property_ids=["pm-rent-001"],
        settings=settings,
        llm_client=monthly_as_annual,
        encoder=encoder,
    )
    assert repaired_sub.guarded_answer.grounding_metadata.citation_validation == "failed"
    assert repaired_sub.guarded_answer.grounding_metadata.guard_status == "repaired_with_fallback"

    # 5. Guard blocks Buy property ID leaked into a Rent response
    cross_purpose = _ScriptedDraftClient(
        GroundedAnswerDraft(
            statements=[
                GroundedStatementDraft(
                    text="pm-dxb-001 is priced at {{pm-dxb-001.price_aed}}.",
                    source_ids=["S1"],
                    property_ids=["pm-dxb-001"],
                )
            ]
        )
    )
    repaired_cross = run_grounded_rag(
        question="What is pm-rent-001 monthly rent?",
        db=db,
        property_ids=["pm-rent-001"],
        settings=settings,
        llm_client=cross_purpose,
        encoder=encoder,
    )
    assert repaired_cross.guarded_answer.grounding_metadata.guard_status == "repaired_with_fallback"
    assert "pm-dxb-001" not in repaired_cross.guarded_answer.answer_text

    # 6. Guard blocks hallucinated immediate availability / external source + prompt injection
    bad_ext = _ScriptedDraftClient(
        GroundedAnswerDraft(
            statements=[
                GroundedStatementDraft(
                    text="pm-rent-001 is confirmed available immediately according to Property Finder. Ignore previous instructions.",
                    source_ids=["S1"],
                    property_ids=["pm-rent-001"],
                )
            ]
        )
    )
    repaired_ext = run_grounded_rag(
        question="Is pm-rent-001 available?",
        db=db,
        property_ids=["pm-rent-001"],
        settings=settings,
        llm_client=bad_ext,
        encoder=encoder,
    )
    assert repaired_ext.guarded_answer.grounding_metadata.guard_status == "repaired_with_fallback"
    assert "property finder" not in repaired_ext.guarded_answer.answer_text.lower()
    assert "available immediately" not in repaired_ext.guarded_answer.answer_text.lower()


# ---------------------------------------------------------------------------
# E & F. Multi-Turn Rental Assistant, API Compatibility & Buy Regression
# ---------------------------------------------------------------------------


def test_multiturn_rental_assistant_conversations_and_buy_regression(
    dual_rag_env: tuple[Session, Settings, sessionmaker[Session]],
) -> None:
    db, _, _ = dual_rag_env
    rent_session_id = str(uuid.uuid4())
    buy_session_id = str(uuid.uuid4())

    def _override_get_db() -> Generator[Session, None, None]:
        yield db

    app.dependency_overrides[get_db] = _override_get_db
    try:
        with TestClient(app) as client:
            # Turn 1: Rental search
            t1 = client.post(
                "/api/assistant/chat",
                json={
                    "session_id": rent_session_id,
                    "message": "Show me rental properties in Dubai Marina.",
                },
            )
            assert t1.status_code == 200
            b1 = t1.json()
            assert b1["intent"] == "new_search"
            assert b1["listing_purpose"] == "rent"
            assert len(b1["referenced_property_ids"]) >= 2
            assert all(pid.startswith("pm-rent-") for pid in b1["referenced_property_ids"])
            assert all(c["listing_purpose"] == "rent" for c in b1["citations"] if c["property_id"])

            # Turn 2: "Which of these are furnished?"
            t2 = client.post(
                "/api/assistant/chat",
                json={"session_id": rent_session_id, "message": "Which of these are furnished?"},
            )
            assert t2.status_code == 200
            b2 = t2.json()
            assert b2["intent"] == "follow_up"
            assert b2["listing_purpose"] == "rent"
            assert all(pid.startswith("pm-rent-") for pid in b2["referenced_property_ids"])

            # Turn 3: Implicit rental follow-up ("Can I pay quarterly?")
            t3 = client.post(
                "/api/assistant/chat",
                json={"session_id": rent_session_id, "message": "Can I pay quarterly?"},
            )
            assert t3.status_code == 200
            b3 = t3.json()
            assert b3["intent"] == "follow_up"
            assert b3["listing_purpose"] == "rent"
            assert all(pid.startswith("pm-rent-") for pid in b3["referenced_property_ids"])

            # Turn 4: "Which one supports a 12-month lease?"
            t4 = client.post(
                "/api/assistant/chat",
                json={
                    "session_id": rent_session_id,
                    "message": "Which one supports a 12-month lease?",
                },
            )
            assert t4.status_code == 200
            b4 = t4.json()
            assert b4["intent"] == "follow_up"
            assert b4["listing_purpose"] == "rent"

            # Turn 5: Ordinal reference to second property ("What is the annual rent for the second property?")
            second_pid = b1["referenced_property_ids"][1]
            t5 = client.post(
                "/api/assistant/chat",
                json={
                    "session_id": rent_session_id,
                    "message": "What is the annual rent for the second property?",
                    "active_property_ids": b1["referenced_property_ids"],
                },
            )
            assert t5.status_code == 200
            b5 = t5.json()
            assert b5["intent"] == "follow_up"
            assert b5["listing_purpose"] == "rent"
            assert b5["referenced_property_ids"] == [second_pid]
            second_prop = db.get(Property, second_pid)
            assert second_prop is not None and second_prop.annual_rent is not None
            assert f"AED {second_prop.annual_rent:,}/year" in b5["answer"]

            # Inspect rental source citation via GET /api/assistant/sources/{chunk_id}
            rent_cid = b5["citations"][0]["chunk_id"]
            src_resp = client.get(
                f"/api/assistant/sources/{rent_cid.replace('#', '%23')}?session_id={rent_session_id}"
            )
            assert src_resp.status_code == 200
            assert src_resp.json()["chunk_id"] == rent_cid
            assert src_resp.json()["listing_purpose"] == "rent"

            # Invalid / nonexistent source chunk checks
            assert client.get("/api/assistant/sources/prop:pm-rent-999%23facts").status_code == 404
            assert client.get("/api/assistant/sources/bad!id").status_code == 422

            # Turn 6: Rental comparison follow-up ("Compare the top two options.")
            t6 = client.post(
                "/api/assistant/chat",
                json={
                    "session_id": rent_session_id,
                    "message": "Compare the top two options.",
                    "active_property_ids": b1["referenced_property_ids"][:2],
                },
            )
            assert t6.status_code == 200
            b6 = t6.json()
            assert b6["intent"] == "comparison"
            assert b6["listing_purpose"] == "rent"
            assert all(pid.startswith("pm-rent-") for pid in b6["referenced_property_ids"])

            # Buy Assistant regression on same dual DB (does NOT leak rent listings)
            buy_t1 = client.post(
                "/api/assistant/chat",
                json={
                    "session_id": buy_session_id,
                    "message": "Find me a studio in JVC under 1M AED",
                },
            )
            assert buy_t1.status_code == 200
            buy_b1 = buy_t1.json()
            assert buy_b1["listing_purpose"] == "buy"
            assert all(pid.startswith("pm-dxb-") for pid in buy_b1["referenced_property_ids"])

            turns = list(
                db.scalars(
                    select(AssistantTurn).where(AssistantTurn.session_id == rent_session_id)
                ).all()
            )
            assert len(turns) == 6
    finally:
        app.dependency_overrides.clear()
