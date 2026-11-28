"""Tests for M16 knowledge-base builder, M17 chunk.faiss index, M18 retrieval, and M19 context."""

from __future__ import annotations

import hashlib
import json
import re
import sys
from collections.abc import Generator
from pathlib import Path

import faiss
import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from app.ai.embeddings.index_manager import build_property_embeddings_and_index
from app.ai.rag.chunk_index_manager import (
    build_rag_chunk_index,
    check_chunk_index_status,
)
from app.ai.rag.context_builder import build_grounded_context
from app.ai.rag.kb_builder import (
    build_and_seed_knowledge_base,
    split_text_on_sentences,
)
from app.ai.rag.rag_retriever import RagChunkRetriever
from app.core.config import Settings
from app.db.init_db import init_db
from app.db.session import get_db
from app.main import app
from app.models import Chunk
from generate_properties import generate_synthetic_properties
from seed_database import seed_properties_session


class _DeterministicEncoder:
    dim = 384

    def encode(self, texts: list[str], batch_size: int = 64) -> np.ndarray:  # noqa: ARG002
        vectors = np.zeros((len(texts), self.dim), dtype=np.float32)
        for row_idx, text in enumerate(texts):
            tokens = re.findall(r"[a-z]+", text.lower())
            for token in tokens:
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


@pytest.fixture()
def rag_env(tmp_path: Path) -> Generator[tuple[Session, Settings], None, None]:
    db_path = tmp_path / "test_rag.db"
    index_dir = tmp_path / "indexes"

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
    payload = generate_synthetic_properties()
    settings = Settings(
        GEMINI_API_KEY="",
        INDEX_DIR=index_dir,
        KNOWLEDGE_DIR=REPO_ROOT / "data" / "knowledge",
        PROCESSED_DIR=tmp_path / "processed",
    )

    with TestingSessionLocal() as session:
        seed_properties_session(session, payload)
        yield session, settings

    test_engine.dispose()


def test_kb_generation_counts_word_targets_stable_ids_and_idempotency(
    rag_env: tuple[Session, Settings],
) -> None:
    db, settings = rag_env
    res1 = build_and_seed_knowledge_base(db=db, settings=settings)

    assert res1.counts_by_type["property_facts"] == 150
    assert res1.counts_by_type["property_story"] == 150
    assert res1.counts_by_type["area_guide"] >= 50
    assert res1.counts_by_type["kb_method"] == 12
    assert res1.total_chunks >= 362

    # Stable IDs using lowercase existing property IDs
    assert db.get(Chunk, "prop:pm-dxb-001#facts") is not None
    assert db.get(Chunk, "prop:pm-dxb-001#story") is not None
    assert db.get(Chunk, "area:jvc#lifestyle") is not None
    assert db.get(Chunk, "kb:yield-methodology") is not None

    # Story word count check (~70-100 words)
    story = db.get(Chunk, "prop:pm-dxb-001#story")
    assert story is not None
    story_words = len(story.content.split())
    assert 65 <= story_words <= 105

    # Sentence boundary split > 220 words
    long_text = " ".join(f"Sentence number {i} describes clean demo facts." for i in range(60))
    parts = split_text_on_sentences(long_text, max_words=220)
    assert len(parts) > 1
    assert all(len(part.split()) <= 220 for part in parts)

    # Idempotent repeat run
    res2 = build_and_seed_knowledge_base(db=db, settings=settings)
    assert res2.inserted == 0
    assert res2.updated == 0
    assert res2.deleted == 0
    assert res2.total_chunks == res1.total_chunks


def test_separate_chunk_index_build_reload_and_property_index_isolation(
    rag_env: tuple[Session, Settings],
) -> None:
    db, settings = rag_env
    encoder = _DeterministicEncoder()

    # Build property.faiss first
    prop_res = build_property_embeddings_and_index(
        db=db, force=True, encoder=encoder, settings=settings
    )
    prop_faiss_bytes_before = prop_res.faiss_path.read_bytes()

    # Build separate chunk.faiss
    build_and_seed_knowledge_base(db=db, settings=settings)
    chunk_res = build_rag_chunk_index(
        db=db, force=True, encoder=encoder, settings=settings
    )
    assert chunk_res.dimension == 384
    assert chunk_res.chunk_count >= 362
    assert settings.chunk_faiss_path.exists()
    assert settings.chunk_ids_path.exists()
    assert settings.chunk_manifest_path.exists()

    # Confirm property.faiss was untouched
    assert prop_res.faiss_path.read_bytes() == prop_faiss_bytes_before

    # Reload chunk.faiss & verify manifest + status
    loaded_idx = faiss.read_index(str(settings.chunk_faiss_path))
    assert loaded_idx.ntotal == chunk_res.chunk_count
    assert loaded_idx.d == 384

    manifest = json.loads(settings.chunk_manifest_path.read_text(encoding="utf-8"))
    assert manifest["dimension"] == 384
    assert manifest["chunk_count"] == chunk_res.chunk_count
    assert "kb_content_hash" in manifest
    assert "dataset_hash" in manifest

    status_ok = check_chunk_index_status(db, settings=settings)
    assert status_ok.is_ready is True
    assert status_ok.is_stale is False


def test_scoped_retrieval_mandatory_facts_abstention_and_context_budget(
    rag_env: tuple[Session, Settings],
) -> None:
    db, settings = rag_env
    encoder = _DeterministicEncoder()
    build_and_seed_knowledge_base(db=db, settings=settings)
    build_rag_chunk_index(db=db, force=True, encoder=encoder, settings=settings)

    retriever = RagChunkRetriever(settings=settings, encoder=encoder)

    # Mandatory property_facts included even with high similarity threshold 0.99
    res = retriever.retrieve(
        question="unrelated phrase",
        db=db,
        property_ids=["pm-dxb-001"],
        similarity_threshold=0.99,
    )
    assert res.requires_abstention is False
    assert "prop:pm-dxb-001#facts" in res.forced_chunk_ids
    assert any(c.chunk.chunk_id == "prop:pm-dxb-001#facts" and c.is_forced for c in res.chunks)
    # Never introduces unrelated property facts
    other_prop_chunks = [
        c for c in res.chunks
        if c.chunk.property_id is not None and c.chunk.property_id != "pm-dxb-001"
    ]
    assert other_prop_chunks == []

    # Invalid property ID triggers abstention
    bad_res = retriever.retrieve(
        question="What is the price of pm-dxb-999?",
        db=db,
        property_ids=["pm-dxb-999"],
    )
    assert bad_res.requires_abstention is True
    assert bad_res.chunks == []

    # Context builder puts facts first, encloses untrusted delimiters, and honors token budget
    pack = build_grounded_context(res, token_budget=3000, settings=settings)
    assert pack.sources[0].chunk_id == "prop:pm-dxb-001#facts"
    assert "<<<BEGIN_UNTRUSTED_EVIDENCE>>>" in pack.formatted_context
    assert pack.total_tokens_used <= 3000


def test_rag_inspector_endpoint_and_production_guard(
    rag_env: tuple[Session, Settings],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db, settings = rag_env
    encoder = _DeterministicEncoder()
    build_and_seed_knowledge_base(db=db, settings=settings)
    build_rag_chunk_index(db=db, force=True, encoder=encoder, settings=settings)

    monkeypatch.setattr("app.api.routes.rag.get_settings", lambda: settings)
    monkeypatch.setattr("app.ai.rag.rag_retriever.get_default_encoder", lambda: encoder)

    def _override_get_db() -> Generator[Session, None, None]:
        yield db

    app.dependency_overrides[get_db] = _override_get_db
    try:
        with TestClient(app) as client:
            resp = client.post(
                "/api/rag/inspect",
                json={
                    "question": "What is the yield of pm-dxb-001?",
                    "property_ids": ["pm-dxb-001"],
                },
            )
            assert resp.status_code == 200
            body = resp.json()
            assert "prop:pm-dxb-001#facts" in body["forced_fact_chunks"]

            prod_settings = Settings(ENVIRONMENT="production", DEBUG=False)
            monkeypatch.setattr("app.api.routes.rag.get_settings", lambda: prod_settings)
            blocked = client.post(
                "/api/rag/inspect",
                json={"question": "test"},
            )
            assert blocked.status_code == 403
            assert blocked.json()["error"]["code"] == "DEBUG_ENDPOINT_DISABLED"
    finally:
        app.dependency_overrides.clear()
