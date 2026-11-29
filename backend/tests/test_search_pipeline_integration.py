"""Integration tests for the complete Phase 4 POST /api/search pipeline."""

from __future__ import annotations

import hashlib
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

from app.ai.embeddings.index_manager import build_property_embeddings_and_index
from app.ai.extraction.gemini_extractor import GeminiExtractionResult
from app.ai.retrieval.faiss_retriever import get_default_property_retriever
from app.core.config import Settings
from app.db.init_db import init_db
from app.db.session import get_db
from app.main import app
from app.services.feedback_service import create_anonymous_user, record_feedback_signal
from app.services.hybrid_search_service import execute_hybrid_search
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


class _MockGeminiExtractor:
    def extract(
        self,
        query: str,
        correction_instruction: str | None = None,
    ) -> GeminiExtractionResult:
        del query, correction_instruction
        return GeminiExtractionResult(
            raw_data={
                "budget_min": None,
                "budget_max": 8_000_000,
                "bedrooms": 4,
                "property_type": "Villa",
                "communities": ["Arabian Ranches"],
                "max_metro_distance_m": None,
                "preferred_noise_level": "Quiet",
                "lifestyle_tags": ["family-friendly", "golf course"],
                "preferred_yield": None,
                "must_have": ["budget_max", "community"],
                "nice_to_have": ["quiet environment", "golf course"],
                "high_priority": ["lifestyle"],
                "soft_preference_text": "quiet family villa near golf course in Arabian Ranches",
                "residual_intent": None,
            },
            latency_ms=35.0,
        )


@pytest.fixture()
def integration_env(tmp_path: Path) -> Generator[tuple[Session, Settings], None, None]:
    db_path = tmp_path / "test_integration.db"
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
    settings = Settings(GEMINI_API_KEY="", INDEX_DIR=index_dir)

    with TestingSessionLocal() as session:
        seed_properties_session(session, payload)
        build_property_embeddings_and_index(
            db=session,
            force=True,
            encoder=_DeterministicEncoder(),
            settings=settings,
        )
        yield session, settings

    test_engine.dispose()


def test_complete_search_pipeline_with_personalization_and_compare_integration(
    integration_env: tuple[Session, Settings],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db, settings = integration_env
    encoder = _DeterministicEncoder()

    # Register anonymous user and record a reaction signal
    user = create_anonymous_user(db)
    record_feedback_signal(db, user.user_id, "pm-dxb-121", "like", settings=settings)

    # Verify direct service execution with mocked Gemini extractor
    gemini_res = execute_hybrid_search(
        query="Quiet 4BR villa in Arabian Ranches under 8M near golf course",
        db=db,
        user_id=user.user_id,
        top_k=5,
        settings=settings,
        extractor=_MockGeminiExtractor(),
    )
    assert gemini_res.extraction_source == "gemini"
    assert gemini_res.total_results > 0
    assert sum(gemini_res.active_weights.values()) == pytest.approx(1.0, abs=1e-5)
    assert gemini_res.active_weights["personalization"] <= 0.10
    for item in gemini_res.results:
        assert 0.0 <= item.final_score <= 1.0
        assert item.property.price_aed <= 8_000_000
        assert item.property.community == "Arabian Ranches"
        assert 2 <= len(item.positive_reasons) <= 3

    # Verify HTTP POST /api/search using fallback parser & isolated encoder
    get_default_property_retriever.cache_clear()
    monkeypatch.setattr("app.services.hybrid_search_service.get_settings", lambda: settings)
    monkeypatch.setattr("app.ai.retrieval.faiss_retriever.get_settings", lambda: settings)
    monkeypatch.setattr("app.ai.embeddings.embedding_service.get_default_encoder", lambda: encoder)
    monkeypatch.setattr("app.ai.retrieval.faiss_retriever.get_default_encoder", lambda: encoder)

    def _override_get_db() -> Generator[Session, None, None]:
        yield db

    app.dependency_overrides[get_db] = _override_get_db
    try:
        with TestClient(app) as client:
            search_resp = client.post(
                "/api/search",
                json={
                    "query": "Studio in JVC under 1M with good rental returns",
                    "user_id": user.user_id,
                    "top_k": 5,
                },
            )
            assert search_resp.status_code == 200
            body = search_resp.json()
            assert body["extraction_source"] == "fallback"
            assert body["applied_filters"]["budget_max"] == 1_000_000
            assert sum(body["active_weights"].values()) == pytest.approx(1.0, abs=1e-5)
            assert body["active_weights"]["personalization"] <= 0.10
            assert body["total_results"] >= 2

            # Pass search_id + top 2 property IDs to /api/properties/compare
            top_ids = [item["property"]["id"] for item in body["results"][:2]]
            compare_resp = client.post(
                "/api/properties/compare",
                json={"property_ids": top_ids, "search_id": body["search_id"]},
            )
            assert compare_resp.status_code == 200
            cmp_body = compare_resp.json()
            assert len(cmp_body["properties"]) == 2
            assert all(p["recommendation_score"] is not None for p in cmp_body["properties"])
    finally:
        app.dependency_overrides.clear()
        get_default_property_retriever.cache_clear()
