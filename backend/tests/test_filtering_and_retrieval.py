"""Tests for M7 SQL filtering, M5 semantic embeddings, M6 FAISS retrieval, and search endpoint."""

from __future__ import annotations

import hashlib
import json
import re
import sys
from collections.abc import Generator
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from app.ai.embeddings.document_builder import build_property_semantic_document
from app.ai.embeddings.index_manager import (
    build_property_embeddings_and_index,
    check_index_status,
)
from app.ai.retrieval.faiss_retriever import (
    PropertyFaissRetriever,
    get_default_property_retriever,
    resolve_property_retriever,
)
from app.core.config import Settings, get_settings
from app.db.init_db import init_db
from app.db.session import get_db
from app.main import app
from app.models.property import Property
from app.schemas.preferences import ExtractedPreferences
from app.services.candidate_search_service import search_property_candidates
from app.services.filtering_service import filter_properties_with_relaxation
from generate_properties import generate_synthetic_properties
from seed_database import seed_properties_session


class _DeterministicTestEncoder:
    """Fast 384-dim normalized float32 keyword-aware encoder for unit tests."""

    dim = 384

    def encode(self, texts: list[str], batch_size: int = 64) -> np.ndarray:  # noqa: ARG002
        vectors = np.zeros((len(texts), self.dim), dtype=np.float32)
        for row_idx, text in enumerate(texts):
            tokens = re.findall(r"[a-z]+", text.lower())
            if not tokens:
                vectors[row_idx, 0] = 1.0
                continue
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
def seeded_env(tmp_path: Path) -> Generator[tuple[Session, Settings], None, None]:
    """Create isolated SQLite DB (150 properties) + temp index directory."""
    db_path = tmp_path / "test_retrieval.db"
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
        MIN_SQL_SURVIVORS=3,
    )

    with TestingSessionLocal() as session:
        seed_properties_session(session, payload)
        yield session, settings

    test_engine.dispose()


def test_sql_filtering_constraints_and_no_violations(
    seeded_env: tuple[Session, Settings],
) -> None:
    db, _ = seeded_env
    prefs = ExtractedPreferences(
        budget_min=1_000_000,
        budget_max=2_500_000,
        bedrooms=1,
        property_type="Apartment",
        communities=["Dubai Marina"],
        max_metro_distance_m=900,
        must_have=["budget_max", "near_metro"],
    )
    res = filter_properties_with_relaxation(db, prefs, min_survivors=1, allow_relaxation=False)
    assert len(res.properties) > 0
    for prop in res.properties:
        assert 1_000_000 <= prop.price_aed <= 2_500_000
        assert prop.bedrooms == 1
        assert prop.property_type == "Apartment"
        assert prop.community == "Dubai Marina"
        assert prop.metro_distance_m <= 900


def test_sql_filtering_metro_only_applied_when_must_have(
    seeded_env: tuple[Session, Settings],
) -> None:
    db, _ = seeded_env
    prefs_soft_metro = ExtractedPreferences(
        communities=["Dubai Marina"],
        max_metro_distance_m=100,
        must_have=[],
    )
    res = filter_properties_with_relaxation(db, prefs_soft_metro, allow_relaxation=False)
    assert "max_metro_distance_m" not in res.applied_filters
    assert len(res.properties) == 15


def test_sql_filtering_zero_matches_never_relaxes_budget_max(
    seeded_env: tuple[Session, Settings],
) -> None:
    db, _ = seeded_env
    prefs = ExtractedPreferences(
        budget_max=100_000,
        bedrooms=2,
        communities=["Dubai Marina"],
        must_have=["budget_max"],
    )
    res = filter_properties_with_relaxation(db, prefs, min_survivors=3, allow_relaxation=True)
    assert res.properties == []
    assert res.candidate_ids == []
    assert res.applied_filters["budget_max"] == 100_000


def test_sql_filtering_relaxation_ladder_records_relaxed_steps(
    seeded_env: tuple[Session, Settings],
) -> None:
    db, _ = seeded_env
    # Impossible combo (2BR Apartment in Dubai Marina under 1.5M), but budget_max=1.5M has >=3 matches elsewhere.
    prefs = ExtractedPreferences(
        budget_max=1_500_000,
        bedrooms=2,
        property_type="Apartment",
        communities=["Dubai Marina"],
        max_metro_distance_m=500,
        must_have=["budget_max", "near_metro"],
    )
    res = filter_properties_with_relaxation(db, prefs, min_survivors=3, allow_relaxation=True)
    assert len(res.properties) >= 3
    assert len(res.relaxed_filters) >= 1
    assert res.applied_filters["budget_max"] == 1_500_000
    assert all(p.price_aed <= 1_500_000 for p in res.properties)


def test_semantic_document_excludes_numerical_price_bedrooms_and_yield(
    seeded_env: tuple[Session, Settings],
) -> None:
    db, _ = seeded_env
    sample = db.get(Property, "pm-dxb-001")
    assert sample is not None

    doc = build_property_semantic_document(sample)
    assert str(sample.price_aed) not in doc
    assert str(sample.rental_yield) not in doc
    assert "bedroom" not in doc.lower()
    assert "sq ft" not in doc.lower()
    assert sample.community in doc


def test_embeddings_faiss_build_reload_and_staleness_detection(
    seeded_env: tuple[Session, Settings],
) -> None:
    db, settings = seeded_env
    encoder = _DeterministicTestEncoder()

    status_initial = check_index_status(db, settings=settings)
    assert status_initial.is_ready is False
    assert status_initial.is_stale is True

    build_res = build_property_embeddings_and_index(
        db=db, force=True, encoder=encoder, settings=settings
    )
    assert build_res.count == 150
    assert build_res.dimension == 384

    embeddings = np.load(settings.property_embeddings_path)
    assert embeddings.shape == (150, 384)
    assert embeddings.dtype == np.float32
    norms = np.linalg.norm(embeddings, axis=1)
    assert np.allclose(norms, 1.0, atol=1e-5)

    id_map = json.loads(settings.property_id_map_path.read_text(encoding="utf-8"))
    assert id_map["count"] == 150
    assert len(id_map["property_ids"]) == 150
    assert id_map["property_ids"][0] == "pm-dxb-001"

    status_ready = check_index_status(db, settings=settings)
    assert status_ready.is_ready is True
    assert status_ready.is_stale is False

    # Reload via retriever and test intersection + similarity ordering
    retriever = PropertyFaissRetriever(settings=settings, encoder=encoder)
    retriever.load_index(db=db, auto_build_if_stale=False)

    allowed = {"pm-dxb-001", "pm-dxb-016", "pm-dxb-121"}
    matches = retriever.search_and_intersect(
        preferences=ExtractedPreferences(
            soft_preference_text="quiet golf course villa in Arabian Ranches",
        ),
        allowed_property_ids=allowed,
        top_k=10,
        db=db,
    )
    assert {m.property_id for m in matches} == allowed
    scores = [m.similarity_score for m in matches]
    assert scores == sorted(scores, reverse=True)

    # Empty SQL survivor set returns empty safely
    assert (
        retriever.search_and_intersect(
            preferences=ExtractedPreferences(soft_preference_text="marina"),
            allowed_property_ids=set(),
            top_k=10,
            db=db,
        )
        == []
    )

    # Mutate ID map hash to verify stale detection triggers
    id_map["dataset_hash"] = "0" * 64
    settings.property_id_map_path.write_text(json.dumps(id_map), encoding="utf-8")
    status_stale = check_index_status(db, settings=settings)
    assert status_stale.is_ready is False
    assert status_stale.is_stale is True


def test_candidate_search_service_and_endpoint_end_to_end(
    seeded_env: tuple[Session, Settings],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db, settings = seeded_env
    encoder = _DeterministicTestEncoder()
    build_property_embeddings_and_index(
        db=db, force=True, encoder=encoder, settings=settings
    )
    retriever = PropertyFaissRetriever(settings=settings, encoder=encoder)

    result = search_property_candidates(
        query="Quiet 4BR villa in Arabian Ranches under 9M near golf course",
        db=db,
        top_k=10,
        settings=settings,
        retriever=retriever,
    )
    assert result.extraction_source == "fallback"
    assert result.total_candidates > 0
    for cand in result.candidates:
        assert cand.property.community == "Arabian Ranches"
        assert cand.property.price_aed <= 9_000_000
        assert isinstance(cand.semantic_similarity, float)

    # Also test HTTP POST /api/search/candidates using dependency overrides & isolated test encoder
    get_default_property_retriever.cache_clear()
    monkeypatch.setattr("app.services.candidate_search_service.get_settings", lambda: settings)
    monkeypatch.setattr("app.ai.retrieval.faiss_retriever.get_settings", lambda: settings)
    monkeypatch.setattr("app.ai.embeddings.embedding_service.get_default_encoder", lambda: encoder)
    monkeypatch.setattr("app.ai.retrieval.faiss_retriever.get_default_encoder", lambda: encoder)

    def _override_get_db() -> Generator[Session, None, None]:
        yield db

    app.dependency_overrides[get_db] = _override_get_db
    try:
        with TestClient(app) as client:
            response = client.post(
                "/api/search/candidates",
                json={"query": "Studio in JVC under 1M", "top_k": 5},
            )
            assert response.status_code == 200
            body = response.json()
            assert body["extraction_source"] == "fallback"
            assert body["preferences"]["property_type"] == "Studio"
            assert body["preferences"]["communities"] == ["Jumeirah Village Circle (JVC)"]
            assert len(body["candidates"]) <= 5
            assert all(c["property"]["price_aed"] <= 1_000_000 for c in body["candidates"])
    finally:
        app.dependency_overrides.clear()
        get_default_property_retriever.cache_clear()


def _file_sha256_or_none(path: Path) -> str | None:
    if not path.exists():
        return None
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_candidate_and_hybrid_search_never_modify_workspace_index(
    seeded_env: tuple[Session, Settings],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Regression test: isolated tests must never overwrite workspace property.faiss/id_map."""
    from app.services.hybrid_search_service import execute_hybrid_search

    db, settings = seeded_env
    encoder = _DeterministicTestEncoder()
    build_property_embeddings_and_index(
        db=db, force=True, encoder=encoder, settings=settings
    )

    workspace_settings = get_settings()
    ws_faiss = workspace_settings.property_faiss_path
    ws_id_map = workspace_settings.property_id_map_path
    pre_faiss_hash = _file_sha256_or_none(ws_faiss)
    pre_map_hash = _file_sha256_or_none(ws_id_map)

    # Intentionally warm default retriever cache BEFORE patching service settings to verify
    # resolve_property_retriever still refuses the cached workspace index when test settings differ.
    get_default_property_retriever.cache_clear()
    warmed_default = get_default_property_retriever()
    assert warmed_default._settings.INDEX_DIR == workspace_settings.INDEX_DIR

    monkeypatch.setattr("app.services.candidate_search_service.get_settings", lambda: settings)
    monkeypatch.setattr("app.services.hybrid_search_service.get_settings", lambda: settings)
    monkeypatch.setattr("app.ai.embeddings.embedding_service.get_default_encoder", lambda: encoder)
    monkeypatch.setattr("app.ai.retrieval.faiss_retriever.get_default_encoder", lambda: encoder)

    resolved = resolve_property_retriever(active_settings=settings)
    assert resolved._settings.INDEX_DIR == settings.INDEX_DIR
    assert resolved is not warmed_default

    def _override_get_db() -> Generator[Session, None, None]:
        yield db

    app.dependency_overrides[get_db] = _override_get_db
    try:
        # Exercise both service calls (settings=None) and HTTP endpoints
        cand_res = search_property_candidates(query="Studio in JVC under 1M", db=db, top_k=5)
        assert cand_res.total_candidates > 0

        hyb_res = execute_hybrid_search(query="Studio in JVC under 1M", db=db, top_k=5)
        assert hyb_res.total_results > 0

        with TestClient(app) as client:
            r1 = client.post("/api/search/candidates", json={"query": "Studio in JVC under 1M", "top_k": 5})
            r2 = client.post("/api/search", json={"query": "Studio in JVC under 1M", "top_k": 5})
            assert r1.status_code == 200
            assert r2.status_code == 200
    finally:
        app.dependency_overrides.clear()
        get_default_property_retriever.cache_clear()

    assert _file_sha256_or_none(ws_faiss) == pre_faiss_hash
    assert _file_sha256_or_none(ws_id_map) == pre_map_hash
